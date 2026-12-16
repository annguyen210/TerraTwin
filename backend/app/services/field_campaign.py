"""KẾ HOẠCH ĐI THỰC ĐỊA (10/12/2026, trang /thuc-dia) — chọn thửa cần hỏi + lộ trình đi, để có SỰ THẬT MẶT ĐẤT cho radar
(điểm yếu lớn nhất hiện nay: thực địa 0/30). Chỉ đọc lịch sử nước đã có — không khởi chạy radar.

ỨNG VIÊN (thửa đã lưu của người dùng, radar đọc được, không thuộc vùng radar không nhìn thấy: đô thị, tán cây, mặt nước):
  · mỗi ĐỢT NƯỚC radar trong `years` năm gần nhất mà chính người dùng chưa xác nhận → câu hỏi "đợt này ruộng có ngập không"
    (trả lời ghi vào /api/water/confirm có sẵn);
  · thửa KHÔNG có đợt nào trong khoảng đó → CA ĐỐI CHỨNG: "có ngập mà radar không thấy không" (đo cả bỏ sót; trả lời ghi vào
    /api/observations có sẵn).
TẦNG: mức phủ của đợt (≥ 50 % / < 50 %) × trong / ngoài / chưa rõ mùa lũ của điểm, và tầng đối chứng.

HẬU NGHIỆM (định lý Bayes, tiên nghiệm đều Beta(1, 1)): mỗi tầng Beta(1 + số lần radar SAI, 1 + số lần radar ĐÚNG), đếm từ
xác nhận đã có của mọi người (chỉ số đếm, không lộ ai trả lời gì).

HAI CÁCH CHỌN:
  · "estimate" — lấy mẫu phân tầng, phân bổ Neyman (n_h ∝ N_h · σ_h, σ_h = độ lệch chuẩn Bernoulli theo trung bình hậu nghiệm)
    → ước lượng độ chính xác KHÔNG thiên lệch khi gộp có trọng số N_h / N;
  · "hunt" — Thompson Sampling (bandit nhiều tay): mỗi tầng một tay, phần thưởng = radar SAI; mỗi vòng rút θ_h ~ Beta hậu
    nghiệm, chọn tầng có θ lớn nhất → dồn vào nhóm dễ sai mà vẫn thăm dò nhóm chưa biết. Thiên lệch CÓ CHỦ ĐÍCH (tìm lỗi để
    sửa mô hình) — KHÔNG dùng kết quả chế độ này để báo độ chính xác.
LỘ TRÌNH: services/route_opt.py — chia đội (Kruskal), điểm tập kết (Weiszfeld + PSO), nhiều bộ giải TSP.
Mọi bước ngẫu nhiên nhận `seed` → lập lại đúng kế hoạch.
"""
from __future__ import annotations

import math
import random
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

MAX_PLOTS = 150            # số thửa đọc tối đa để dựng tập ứng viên
LANDCOVER_FETCHES = 10
STRATA = ("hi_in", "hi_out", "hi_unk", "lo_in", "lo_out", "lo_unk", "control")
LABELS = {
    "hi_in": ("đợt phủ ≥ 50 % trong mùa lũ", "≥ 50 % cover, in flood season"),
    "hi_out": ("đợt phủ ≥ 50 % ngoài mùa lũ", "≥ 50 % cover, outside flood season"),
    "hi_unk": ("đợt phủ ≥ 50 %, chưa rõ mùa lũ", "≥ 50 % cover, season unknown"),
    "lo_in": ("đợt phủ < 50 % trong mùa lũ", "< 50 % cover, in flood season"),
    "lo_out": ("đợt phủ < 50 % ngoài mùa lũ", "< 50 % cover, outside flood season"),
    "lo_unk": ("đợt phủ < 50 %, chưa rõ mùa lũ", "< 50 % cover, season unknown"),
    "control": ("đối chứng: radar không thấy đợt nào", "control: radar saw no event"),
}
STATES = ("planned", "visited", "answered", "skipped")
# Máy trạng thái của một điểm dừng (dùng cả ở trang, kiểm ở bài kiểm): không nhảy lùi, không trả lời khi chưa tới.
TRANSITIONS = {"planned": {"visited", "skipped"}, "visited": {"answered", "skipped"}, "answered": {"answered"}, "skipped": {"planned"}}


def can_move(a: str, b: str) -> bool:
    return b in TRANSITIONS.get(a, set())


def stratum(ev: dict, season: dict | None) -> str:
    hi = ev.get("peak_cover") == "≥50%"
    if not season:
        return "hi_unk" if hi else "lo_unk"
    inside = int(ev["start"][5:7]) in season["months"]
    return ("hi_" if hi else "lo_") + ("in" if inside else "out")


def _priors(db: Session) -> dict[str, list[int]]:
    """[sai, đúng] của radar theo tầng, từ xác nhận đợt nước (mọi người) + quan sát lũ ở ca đối chứng."""
    from app.db import Observation, WaterConfirm
    from app.services import cache_store, flood_season, water_history
    out = {s: [0, 0] for s in STRATA}
    gate = flood_season.gate_passed()
    for w in db.execute(select(WaterConfirm).where(WaterConfirm.answer != "unsure").limit(5000)).scalars():
        h = cache_store.get(water_history.cache_key(w.lat, w.lon))
        ev = next((e for e in (h or {}).get("events") or [] if e["start"] == w.event_start), None)
        if not ev:
            continue
        s = stratum(ev, flood_season.season_cached(w.lat, w.lon) if gate else None)
        out[s][0 if w.answer == "no" else 1] += 1
    for o in db.execute(select(Observation).where(Observation.module_id == "flood").limit(5000)).scalars():
        h = cache_store.get(water_history.cache_key(o.lat, o.lon))
        if not h or not h.get("available"):
            continue
        near = any(abs((date.fromisoformat(e["start"]) - date.fromisoformat(o.observed_on)).days) <= 20 for e in h.get("events") or [])
        if not near:                       # radar không có đợt nào quanh ngày đó → ca đối chứng
            out["control"][0 if o.outcome == "occurred" else 1] += 1
    return out


def candidates(db: Session, user, years: int = 3) -> tuple[list[dict], dict]:
    from app.db import Observation, Plot, WaterConfirm
    from app.services import cache_store, flood_season, water_history
    since = (date.today() - timedelta(days=365 * years)).isoformat()
    plots = db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.created_at).limit(MAX_PLOTS)).scalars().all()
    mine = {(w.cell, w.event_start) for w in db.execute(select(WaterConfirm).where(WaterConfirm.user_id == user.id)).scalars()}
    observed = {(round(o.lat, 3), round(o.lon, 3)) for o in db.execute(
        select(Observation).where(Observation.user_id == user.id, Observation.module_id == "flood",
                                  Observation.observed_on >= since)).scalars()}
    gate = flood_season.gate_passed()
    budget, out = [LANDCOVER_FETCHES], []
    skipped = {"unread": 0, "unavailable": 0, "blind": 0, "no_landcover": 0, "answered": 0}
    for p in plots:
        h = cache_store.get(water_history.cache_key(p.lat, p.lon))
        if h is None:
            skipped["unread"] += 1
            continue
        if not h.get("available"):
            skipped["unavailable"] += 1
            continue
        if not water_history.landcover_ready(p.lat, p.lon, budget):
            skipped["no_landcover"] += 1
            continue
        if water_history.urban(p.lat, p.lon) or water_history.canopy(p.lat, p.lon) or water_history.water_surface(h.get("baseline_db")):
            skipped["blind"] += 1
            continue
        season = flood_season.season_cached(p.lat, p.lon) if gate else None
        base = {"plot_id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon}
        cell = f"{p.lat:.3f},{p.lon:.3f}"
        recent = [e for e in h.get("events") or [] if e["start"] >= since]
        if not recent:
            if (round(p.lat, 3), round(p.lon, 3)) in observed:
                skipped["answered"] += 1
                continue
            out.append({**base, "kind": "control", "stratum": "control", "since": since})
            continue
        for e in recent:
            if (cell, e["start"]) in mine:
                skipped["answered"] += 1
                continue
            out.append({**base, "kind": "event", "stratum": stratum(e, season), "event_start": e["start"],
                        "event_end": e.get("end") or e["start"], "cover": e.get("peak_cover")})
    return out, skipped


def _neyman(counts: dict[str, int], post: dict[str, tuple[float, float]], n: int) -> dict[str, int]:
    """Phân bổ Neyman làm tròn theo phần dư lớn nhất, không vượt N_h."""
    w = {s: counts[s] * math.sqrt(max(1e-9, m * (1 - m))) for s, m in ((s, post[s][0] / sum(post[s])) for s in counts if counts[s])}
    tot = sum(w.values())
    if not tot:
        return {}
    raw = {s: n * w[s] / tot for s in w}
    alloc = {s: min(counts[s], int(raw[s])) for s in w}
    for s in sorted(w, key=lambda s: -(raw[s] - int(raw[s]))):
        if sum(alloc.values()) >= n:
            break
        if alloc[s] < counts[s]:
            alloc[s] += 1
    while sum(alloc.values()) < min(n, sum(counts.values())):     # tầng đã cạn → dồn sang tầng còn chỗ
        s = max((s for s in w if alloc[s] < counts[s]), key=lambda s: w[s])
        alloc[s] += 1
    return alloc


def select_stops(cands: list[dict], priors: dict[str, list[int]], mode: str, stops: int, seed: int) -> tuple[list[dict], list[dict]]:
    """Chọn ≤ `stops` THỬA. Mọi câu hỏi còn lại ở thửa đã chọn đi kèm luôn (đến một lần hỏi hết)."""
    rng = random.Random(seed)
    by_s: dict[str, list[dict]] = {s: [] for s in STRATA}
    for c in cands:
        by_s[c["stratum"]].append(c)
    for s in by_s:
        rng.shuffle(by_s[s])
    post = {s: (1 + priors[s][0], 1 + priors[s][1]) for s in STRATA}           # (α = 1 + sai, β = 1 + đúng)
    chosen: list[int] = []
    log: list[dict] = []
    if mode == "estimate":
        alloc = _neyman({s: len(v) for s, v in by_s.items()}, post, stops)
        for s, k in alloc.items():
            for c in by_s[s]:
                if k <= 0 or len(chosen) >= stops:
                    break
                if c["plot_id"] not in chosen:
                    chosen.append(c["plot_id"])
                    k -= 1
            log.append({"stratum": s, "allocated": alloc[s]})
        # Một thửa mang câu hỏi của nhiều tầng → tầng sau có thể hụt chỗ vì thửa đã được chọn ở tầng trước: bù cho đủ
        # số thửa từ ứng viên còn lại (đã xáo theo seed), ưu tiên tầng có trọng số Neyman lớn.
        for s in sorted(alloc, key=lambda s: -alloc[s]) + [s for s in STRATA if s not in alloc]:
            for c in by_s[s]:
                if len(chosen) >= stops:
                    break
                if c["plot_id"] not in chosen:
                    chosen.append(c["plot_id"])
    else:                                                                      # hunt — Thompson Sampling
        pools = {s: list(v) for s, v in by_s.items() if v}
        while pools and len(chosen) < stops:
            draw = {s: rng.betavariate(*post[s]) for s in pools}
            s = max(draw, key=draw.get)
            c = pools[s].pop()
            if not pools[s]:
                del pools[s]
            if c["plot_id"] in chosen:
                continue
            chosen.append(c["plot_id"])
            if len(log) < 30:
                log.append({"round": len(chosen), "draws": {k: round(v, 3) for k, v in draw.items()}, "picked": s})
    stops_out = []
    for pid in chosen:
        qs = [c for c in cands if c["plot_id"] == pid]
        stops_out.append({k: qs[0][k] for k in ("plot_id", "name", "lat", "lon")} | {
            "state": "planned",
            "questions": [{k: q.get(k) for k in ("kind", "stratum", "event_start", "event_end", "cover", "since") if q.get(k) is not None}
                          for q in sorted(qs, key=lambda q: q.get("event_start") or "")]})
    return stops_out, log


def plan(db: Session, user, mode: str = "estimate", stops: int = 12, teams: int = 1, seed: int = 0,
         base: tuple[float, float] | None = None, years: int = 3, split: str = "nearest", max_km: float | None = None) -> dict:
    from app.services import route_opt
    cands, skipped = candidates(db, user, years)
    priors = _priors(db)
    chosen, log = select_stops(cands, priors, mode, stops, seed)
    counts = {s: sum(1 for c in cands if c["stratum"] == s) for s in STRATA}
    strata = [{"key": s, "label": tr(*LABELS[s]), "candidates": counts[s],
               "chosen_questions": sum(1 for st in chosen for q in st["questions"] if q["stratum"] == s),
               "radar_wrong": priors[s][0], "radar_right": priors[s][1],
               "posterior_error_mean": round((1 + priors[s][0]) / (2 + sum(priors[s])), 3)} for s in STRATA if counts[s] or sum(priors[s])]
    team_out = []
    split_out = None
    if chosen:
        pts = [(s["lat"], s["lon"]) for s in chosen]
        # v1.26.0 (đợt G3): "balanced" = chia đều tải bằng luồng chi phí nhỏ nhất (+ Dinic cho bán kính tối đa);
        # "nearest" = cắt cây khung Kruskal như cũ (có thể lệch tải)
        if split == "balanced" or max_km:
            bal = route_opt.balance_teams(pts, teams, seed=seed, base=base, max_km=max_km, balanced=split == "balanced")
            groups, depots = bal["groups"], bal["depots"]
            name = lambda i: chosen[i]["name"]                                          # noqa: E731
            split_out = {"method": split, "cap": bal["cap"], "max_km": max_km, "iterations": bal["iterations"],
                         "sizes": bal["sizes"], "sum_km": bal["sum_km"], "sizes_nearest": bal["sizes_nearest"],
                         "sum_km_nearest": bal["sum_km_nearest"],
                         "out_of_reach": [name(i) for i in bal["out_of_reach"]], "over_capacity": [name(i) for i in bal["over_capacity"]]}
        else:
            groups = route_opt.split_teams(route_opt.dist_matrix(pts), teams)
            depots = [None] * len(groups)
            split_out = {"method": "nearest", "sizes": [len(g) for g in groups]}
        for k, g in enumerate(groups):
            if not g:
                continue
            gp = [pts[i] for i in g]
            dep = depots[k] or ({"lat": base[0], "lon": base[1], "method": "base"} if base else route_opt.depot(gp, seed))
            nodes = [(dep["lat"], dep["lon"])] + gp                     # nút 0 = điểm tập kết: đi rồi quay về
            sol = route_opt.solve_all(nodes, start=0, seed=seed + k)
            order = [g[i - 1] for i in sol["tour"] if i != 0]
            team_out.append({"team": k + 1, "depot": dep, "order": [chosen[i]["plot_id"] for i in order],
                             **{x: sol[x] for x in ("length_km", "best_solver", "optimal", "lower_bound_km", "gap_pct", "solvers")}})
    return {
        "mode": mode, "seed": seed, "years": years, "n_candidates": len(cands), "skipped": skipped, "strata": strata,
        "stops": chosen, "teams": team_out, "selection_log": log, "split": split_out,
        "total_km": round(sum(t["length_km"] for t in team_out), 2),
        "note": tr("Khoảng cách là đường chim bay — đường thật dài hơn. Chế độ \"ước lượng\" lấy mẫu phân tầng (Neyman) cho số đo "
                   "độ chính xác không thiên lệch; chế độ \"săn lỗi\" (Thompson Sampling) cố ý dồn vào nhóm dễ sai để sửa mô hình, "
                   "không dùng để báo độ chính xác. Câu trả lời ghi vào xác nhận đợt nước / quan sát thực địa sẵn có.",
                   "Distances are straight-line — roads are longer. \"Estimate\" uses stratified (Neyman) sampling for an unbiased "
                   "accuracy figure; \"hunt\" (Thompson Sampling) deliberately targets error-prone groups to fix the model and must "
                   "not be used to report accuracy. Answers go to the existing water-event confirmations / field observations."),
    }
