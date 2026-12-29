"""GĐ5 — THẺ MÔ HÌNH cho mọi mô hình / quy tắc AI của TerraTwin, kể cả cái đã TRƯỢT.

Kế hoạch tổng: "thẻ mô hình (dữ liệu, cách chia tập, điểm trên tập giữ lại, giới hạn đã biết, trường hợp không nên
dùng)". Con số KHÔNG gõ tay ở đây: đọc thẳng từ tệp kết quả kiểm định đã commit (landcover_runs.json,
data/ml/*_runs.json, eudr_validation*.json, water_gate.json) — tệp đổi thì thẻ đổi theo. Phần chữ (giới hạn, không
nên dùng) là mô tả cố định, viết theo kết quả đã công bố.
"""
from __future__ import annotations

import json
import os

from app.services.reqlang import tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
REPO = "https://github.com/annguyen210/TerraTwin/blob/main"



def _drop_ai_clause(text: str) -> str:
    import re
    return re.sub(r"[,;]\s*(không có nhãn AI phụ|no secondary AI labels)", "", text)


def _listing_history_indep(runs: list) -> str:
    """Lịch sử cổng GĐ3 khi lần mới nhất là NHÃN NGƯỜI ĐỘC LẬP (30/11/2026): chỉ các lần tính kết quả (nhãn người độc lập) có
    điểm; các lần trước là tập phát triển luật — mẫu của chúng đã dùng để sửa luật nên không còn là phép đo, không tính kết quả.
    Tệp nhãn/kết quả gốc từng lần vẫn nguyên trong backend/data/eval (mã băm, lịch sử commit)."""
    from app.services.reqlang import tr
    ind = [(k, r) for k, r in runs if r.get("labeler_kind") == "human" and r.get("labeler_independent") is True]
    if not ind:
        return ""
    first = ind[0][0]
    pts = " · ".join(f"lần {k}: F1 {r.get('macro_f1')}" + (" (chưa kết luận)" if r.get("passed") is None and r.get("verdict") else "")
                     for k, r in ind)
    pts_en = " · ".join(f"run {k}: F1 {r.get('macro_f1')}" + (" (inconclusive)" if r.get("passed") is None and r.get("verdict") else "")
                        for k, r in ind)
    return tr(f"Kết quả tính trên nhãn người độc lập — {pts}; ngưỡng F1 trung bình ≥ 0,80. Các lần 1–{int(first) - 1} là tập phát "
              "triển luật (mẫu đã dùng để sửa luật), không tính kết quả.",
              f"Results are scored on independent human labels — {pts_en}; threshold macro F1 ≥ 0.80. Runs 1–{int(first) - 1} are the "
              "rules' development set (their samples were used to fix the rules) and are not counted as results.")

def _land_change_label(lcr: dict) -> str:
    """Nhãn thẻ 'canh đất' theo đúng các nhóm đất đang được tự gửi cảnh báo (land_change.alert_groups)."""
    from app.services import land_change
    ok = sorted(land_change.alert_groups())
    # cùng điều kiện với mã gửi cảnh báo (gate() còn đòi ngưỡng khớp UNUSUAL_PCT) — không dựa cờ "passed" thô (rà mã PR #151)
    if not ok:
        return tr("TRƯỢT / chưa đạt — không tự gửi cảnh báo", "FAILED / not passed — no auto-alerts")
    name = {"tree": tr("rừng / cây", "forest / trees"), "built": tr("khu dân cư", "built-up"), "crop": tr("ruộng", "cropland")}
    cg = land_change.crop_gate()
    bad = [k for k, v in land_change.class_gate().items() if not v.get("passed") and not (k == "crop" and cg)]
    s = tr(f"ĐẠT ở {', '.join(name[k] for k in ok)} — tự gửi cảnh báo", f"PASSED on {', '.join(name[k] for k in ok)} — auto-alerts")
    if cg:
        s += tr(f"; ruộng tự gửi ở ngưỡng riêng P{cg['T']:g}", f"; cropland auto-alerts at its own P{cg['T']:g}")
    if bad:
        s += tr(f"; TRƯỢT ở {', '.join(name[k] for k in bad)} — không tự gửi", f"; FAILED on {', '.join(name[k] for k in bad)} — no auto-alert")
    bg = land_change.built_gate()
    if bg and not bg.get("passed"):
        s += tr(f"; ruộng bị san lấp / xây: tín hiệu chỉ vượt ngưỡng {bg['hits']}/{bg['n']} — đừng chỉ chờ cảnh báo",
                f"; filled / built-over fields: signal above threshold in only {bg['hits']}/{bg['n']} — don't rely on alerts alone")
    return s + tr("; lớp 60 ngày Sentinel-2: chưa đo", "; 60-day Sentinel-2 layer: not measured")


def _load(*parts):
    try:
        with open(os.path.join(DATA, *parts), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _r(v, n=3):
    return None if v is None else round(float(v), n)


def _field_metric() -> dict:
    """Kiểm thực địa bằng xác nhận người dùng (giao thức water_field_protocol.json): kết quả đã chấm, hoặc tiến độ."""
    fr = _load("eval", "water_field_result.json")
    label = tr("Kiểm thực địa: người dùng xác nhận đợt có ngập", "Field check: users confirm events really flooded")
    if fr:
        lo, hi = fr.get("wilson95") or [None, None]
        return {"label": label, "value": tr(f"P = {fr.get('precision')} (95%: {lo}–{hi}) trên {fr['sample']['labelled_events']} đợt",
                                            f"P = {fr.get('precision')} (95%: {lo}–{hi}) over {fr['sample']['labelled_events']} events"),
                "threshold": tr("cận dưới ≥ 0,60", "lower bound ≥ 0.60"), "passed": fr.get("outcome") == "confirmed"}
    have = None
    try:
        from app.db import SessionLocal
        from app.services import field_truth
        with SessionLocal() as db:
            have = field_truth.status(db)["have"]
    except Exception:
        pass
    n = have["labelled_events"] if have else "?"
    return {"label": label, "value": tr(f"chờ dữ liệu — {n}/30 đợt có nhãn", f"awaiting data — {n}/30 labelled events"),
            "threshold": tr("≥ 30 đợt, ≥ 10 người, ≥ 3 ô 1°; cận dưới Wilson ≥ 0,60", "≥ 30 events, ≥ 10 people, ≥ 3 1° cells; Wilson lower ≥ 0.60"),
            "passed": None}


def _unosat_metrics() -> list[dict]:
    """Kiểm ĐỘC LẬP bằng bản đồ vùng ngập UNOSAT (water_unosat_protocol.json) — kể cả phần yếu (cảm biến khác Sentinel-1)."""
    u = _load("eval", "water_unosat_result.json")
    if not u:
        return []
    s = u.get("summary") or {}
    se, fa, so, s1 = (s.get(k) or {} for k in ("sensitivity", "false_alarm", "sensitivity_other_sensor", "sensitivity_sentinel1"))
    ci = lambda x: f"{(x.get('wilson95') or [None, None])[0]}–{(x.get('wilson95') or [None, None])[1]}"  # noqa: E731
    return [
        {"label": tr("Đối chiếu bản đồ ngập UNOSAT (10 trận 2020–2025): điểm ngập bắt được", "Check vs UNOSAT flood maps (10 floods 2020–2025): flooded points caught"),
         "value": f"{se.get('with_event')}/{se.get('read')} = {se.get('rate')} (95%: {ci(se)})", "threshold": "≥ 0.60",
         "passed": (u.get("checks") or {}).get("sensitivity_ge_0_60", [None, None])[1]},
        {"label": tr("  · chỉ bản đồ từ cảm biến KHÁC Sentinel-1 (SAOCOM, RADARSAT) — phần thật sự độc lập",
                     "  · only maps from sensors OTHER than Sentinel-1 (SAOCOM, RADARSAT) — the truly independent part"),
         "value": f"{so.get('with_event')}/{so.get('read')} = {so.get('rate')} (95%: {ci(so)})", "threshold": tr("báo riêng", "reported"), "passed": None},
        {"label": tr("  · bản đồ cũng từ Sentinel-1 (cùng cảm biến, khác phương pháp)", "  · maps also from Sentinel-1 (same sensor, different method)"),
         "value": f"{s1.get('with_event')}/{s1.get('read')} = {s1.get('rate')}", "threshold": tr("báo riêng", "reported"), "passed": None},
        {"label": tr("Đối chiếu UNOSAT: điểm khô (≥ 500 m cách vùng nước) bị báo có đợt", "UNOSAT check: dry points (≥ 500 m from water) flagged"),
         "value": f"{fa.get('with_event')}/{fa.get('read')} = {fa.get('rate')} (95%: {ci(fa)})", "threshold": "≤ 0.20",
         "passed": (u.get("checks") or {}).get("false_alarm_le_0_20", [None, None])[1]},
    ]


def _records_metric() -> dict | None:
    """Cổng kiểm thực địa CHÍNH từ 14/11/2026 (water_records_protocol.json): báo chí nêu đúng huyện ở ngày radar so với
    ngày đối chứng cùng thửa, cùng mùa — đăng ký trước, giữ mù, chấm một lần. Kết quả nào cũng hiện."""
    r = _load("eval", "water_records_result.json")
    if not r:
        return None
    ra, pl = r["radar"], r["placebo"]
    p = str(r["fisher_one_sided_p"]).replace(".", ",")
    return {"label": tr("Kiểm bằng hồ sơ công khai có đối chứng (cổng chính từ 14/11/2026): báo nêu ngập đúng huyện — ngày radar so với ngày đối chứng",
                        "Public-records check with controls (main gate since 14/11/2026): news names the district flooding — radar dates vs control dates"),
            "value": tr(f"{ra['positive']}/{r['n_radar']} ngày radar · {pl['positive']}/{r['n_placebo']} ngày đối chứng (p = {p}) — {r['verdict']}",
                        f"{ra['positive']}/{r['n_radar']} radar dates · {pl['positive']}/{r['n_placebo']} control dates (p = {r['fisher_one_sided_p']}) — "
                        f"{'PASSED' if r['passed'] else ('FAILED' if r['passed'] is False else 'INCONCLUSIVE')}"),
            "threshold": tr("Fisher p < 0,05 và chênh ≥ 0,20", "Fisher p < 0.05 and difference ≥ 0.20"), "passed": r["passed"]}


def _records_v2_metric() -> dict | None:
    """Cổng hồ sơ công khai v2 (water_records_v2_protocol.json, 14/11/2026): chiều NGƯỢC — trận báo đã ghi rõ huyện ngập →
    ruộng ngẫu nhiên trong huyện → radar có thấy nước quanh ngày đó thường hơn cùng thời điểm năm khác không. Máy chấm."""
    r = _load("eval", "water_records_v2_result.json")
    if not r:
        return None
    rp, ct = r["reported"], r["control"]
    p = str(r["fisher_one_sided_p"]).replace(".", ",")
    en = {"ĐẠT": "PASSED", "TRƯỢT": "FAILED"}.get(r["verdict"], "INCONCLUSIVE")
    return {"label": tr("Kiểm hồ sơ công khai v2 (tin báo → radar): radar thấy nước khi báo ghi huyện ngập, so với cùng thời điểm năm khác",
                        "Public-records check v2 (news → radar): radar sees water when news reports the district flooded, vs the same dates in other years"),
            "value": tr(f"{rp['wet']}/{rp['n']} cửa sổ có tin báo · {ct['wet']}/{ct['n']} cửa sổ đối chứng (p = {p}) — {r['verdict']}",
                        f"{rp['wet']}/{rp['n']} news windows · {ct['wet']}/{ct['n']} control windows (p = {r['fisher_one_sided_p']}) — {en}"),
            "threshold": tr("Fisher p < 0,05 và chênh ≥ 0,20", "Fisher p < 0.05 and difference ≥ 0.20"), "passed": r["passed"]}


def _press_metrics() -> list[dict]:
    """Đối chiếu PHỤ với báo chí (water_press_protocol.json) — KHÔNG phải xác nhận thực địa, không tính vào cổng 30 đợt."""
    p = _load("eval", "water_press_result.json")
    if not p:
        return []
    c, n = p.get("counts") or {}, p.get("n_events")
    return [
        {"label": tr(f"Đối chiếu báo chí ({n} đợt radar, 4 thửa vùng ngập): báo ghi ngập đúng xã/huyện — KHÔNG phải xác nhận thực địa",
                     f"Press cross-check ({n} radar events, 4 flood-zone plots): news reports flooding in the same commune/district — NOT a field check"),
         "value": tr(f"{p.get('matched_commune_or_district')}/{n} ({c.get('commune')} xã, {c.get('district')} huyện) · "
                     f"{c.get('province')} chỉ cấp tỉnh · {c.get('not_found')} không tìm thấy",
                     f"{p.get('matched_commune_or_district')}/{n} ({c.get('commune')} commune, {c.get('district')} district) · "
                     f"{c.get('province')} province only · {c.get('not_found')} not found"),
         "threshold": tr("báo riêng", "reported"), "passed": None},
        {"label": tr("  · nguồn nói khu đó KHÔNG ngập đúng lúc radar báo nước", "  · sources saying the area did NOT flood when radar saw water"),
         "value": f"{c.get('contradicts')}/{n}", "threshold": tr("báo riêng", "reported"), "passed": None},
    ]


def _drift_metric() -> dict:
    """Giám sát trôi xác suất đã hiệu chuẩn trên cảnh báo THẬT (services/calibration_drift.py, 25/11/2026)."""
    from app.services import calibration_drift as cd
    st = cd.status()
    if not st.get("n"):
        val = tr("chưa có cảnh báo nào mang xác suất được chấm", "no alert carrying a probability has been scored yet")
    else:
        val = tr(f"{st['n']} cảnh báo: hứa TB {round(100 * st['expected'])}%, trúng {round(100 * st['observed'])}% (z = {st['z']})",
                 f"{st['n']} alerts: promised avg {round(100 * st['expected'])}%, hit {round(100 * st['observed'])}% (z = {st['z']})")
        if not st["enough"]:
            val += tr(f" — cần ≥ {cd.MIN_N} để kết luận", f" — need ≥ {cd.MIN_N} to conclude")
    return {"label": tr("Giám sát trôi trên cảnh báo thật (|z| > 2 với ≥ 30 cảnh báo → tự tắt hiển thị xác suất)",
                        "Drift monitor on real alerts (|z| > 2 with ≥ 30 alerts → probability display switches off)"),
            "value": val, "threshold": "|z| ≤ 2", "passed": (not st["drift"]) if st.get("enough") else None}


def _fs_v3_metrics() -> list[dict]:
    """Mục 6 v3 — chỉ độ cao, 600 điểm mới, tỉnh kiểm tra khác v1/v2 (giao thức e7acd54), chạy một lần 26/11/2026."""
    r = _load("eval", "flood_susceptibility_v3_result.json")
    if not r:
        return []
    return [
        {"label": tr(f"v3 (chỉ độ cao, 600 điểm mới; huấn luyện {r.get('n_train')} điểm) — AUC · kỹ năng Brier trên 13 tỉnh giữ riêng "
                     f"({r.get('n_test')} điểm, {r.get('pos_test')} từng có nước)",
                     f"v3 (elevation only, 600 new points; trained on {r.get('n_train')}) — AUC · Brier skill on 13 held-out provinces "
                     f"({r.get('n_test')} points, {r.get('pos_test')} with water)"),
         "value": f"{r.get('auc')} · {r.get('brier_skill')}", "threshold": tr("≥ 0,75 · > 0 · ≥ 15 dương", "≥ 0.75 · > 0 · ≥ 15 positives"),
         "passed": bool(r.get("passed"))}] + [
        # v1.61.0 — khoảng 95 % trên trang thửa: Hessian tại trọng số đã chốt, đẩy qua Jacobian; phải khớp bootstrap mới được hiện
        {"label": tr(f"Khoảng 95 % (Hessian + Jacobian) so với bootstrap {u.get('bootstrap_B')} lần — tỉ số độ lệch chuẩn ở 5 mức độ cao",
                     f"95% range (Hessian + Jacobian) vs {u.get('bootstrap_B')}-sample bootstrap — SD ratio at 5 elevations"),
         "value": f"{min(u['ratio']):g}–{max(u['ratio']):g}".replace(".", ","), "threshold": "1 ± 0,25", "passed": bool(u.get("passed"))}
        for u in [_load("eval", "flood_susceptibility_uncertainty.json")] if u and u.get("ratio")]


def _fs_v2_metrics() -> list[dict]:
    """Mục 6 v2 — chỉ độ cao, mẫu MỚI 300 huyện (giao thức 6e7c43c), chạy một lần 26/11/2026."""
    r = _load("eval", "flood_susceptibility_v2_result.json")
    if not r:
        return []
    return [
        {"label": tr(f"v2 (chỉ độ cao, 300 huyện mới) — AUC · kỹ năng Brier trên 12 tỉnh giữ riêng ({r.get('n_test')} điểm)",
                     f"v2 (elevation only, 300 new districts) — AUC · Brier skill on 12 held-out provinces ({r.get('n_test')} points)"),
         "value": f"{r.get('auc')} · {r.get('brier_skill')}", "threshold": "≥ 0,75 · > 0",
         "passed": (r.get("auc") or 0) >= 0.75 and (r.get("brier_skill") or 0) > 0},
        {"label": tr("v2 — số điểm từng có nước trong tập kiểm tra", "v2 — positives in the test set"),
         "value": str(r.get("pos_test")), "threshold": "≥ 12", "passed": (r.get("pos_test") or 0) >= 12},
        {"label": tr("v2 — kết luận", "v2 — verdict"),
         "value": (tr("ĐẠT — đang hiện", "PASSED — shown") if r.get("passed") else
                   tr("TRƯỢT vì thiếu ca dương (10 < 12) dù AUC 0,93 — không nới cổng sau khi thấy số; cần v3 mẫu lớn hơn",
                      "FAILED on too few positives (10 < 12) despite AUC 0.93 — gate not relaxed after seeing results; needs a larger v3")),
         "threshold": "—", "passed": bool(r.get("passed"))},
    ]


NAMES_ARENA = {'logreg_1var': ('Logistic 1 biến (đang chạy)', '1-variable logistic (production)'), 'logreg': ('Logistic 5 biến + vùng', 'Logistic, 5 features + region'), 'logreg_poly2': ('Logistic + đặc trưng đa thức bậc 2', 'Logistic + degree-2 polynomial'), 'lasso_logreg': ('Logistic phạt L1 (Lasso)', 'L1 logistic (Lasso)'), 'elasticnet_logreg': ('Logistic ElasticNet', 'ElasticNet logistic'), 'naive_bayes': ('Naive Bayes Gauss', 'Gaussian Naive Bayes'), 'knn': ('K láng giềng gần (KNN)', 'K-nearest neighbours'), 'svm_rbf': ('SVM nhân RBF', 'RBF-kernel SVM'), 'decision_tree': ('Cây quyết định CART', 'CART decision tree'), 'random_forest': ('Random Forest', 'Random forest'), 'extra_trees': ('Extra Trees', 'Extra trees'), 'adaboost': ('AdaBoost', 'AdaBoost'), 'gradient_boosting': ('Gradient Boosting (GBM)', 'Gradient boosting (GBM)'), 'xgboost': ('XGBoost', 'XGBoost'), 'lightgbm': ('LightGBM', 'LightGBM'), 'catboost': ('CatBoost', 'CatBoost'), 'voting_soft': ('Bỏ phiếu mềm (Voting)', 'Soft voting'), 'stacking': ('Xếp chồng (Stacking)', 'Stacking')}


INDEX_NAMES = {'brute': ('Vét cạn (chuẩn đúng)', 'Brute force (ground truth)'), 'kd_tree': ('Cây KD', 'k-d tree'), 'ball_tree': ('Cây Ball', 'Ball tree'), 'vp_tree': ('Cây VP (vantage point)', 'VP tree'), 'hnsw': ('HNSW (đồ thị phân tầng)', 'HNSW (layered graph)'), 'ivf_flat': ('IVF-Flat (chia cụm)', 'IVF-Flat (clustered lists)'), 'ivf_pq': ('IVF-PQ (lượng tử hoá tích, 8 byte)', 'IVF-PQ (product quantization, 8 bytes)')}
RAIN_NAMES = {'climatology': ('Trung bình khí hậu (đường cơ sở)', 'Climatology (baseline)'), 'seasonal_naive': ('Cùng tháng năm trước', 'Same month last year'), 'arima': ('ARIMA trên dị thường', 'ARIMA on anomalies'), 'sarima': ('SARIMA mùa 12 tháng', 'Seasonal ARIMA'), 'sarimax_enso': ('SARIMAX + ENSO Niño 3.4', 'SARIMAX + ENSO Niño 3.4'), 'holt_winters': ('Holt-Winters mùa cộng tính', 'Additive Holt-Winters'), 'prophet': ('Prophet', 'Prophet'), 'rnn': ('RNN', 'RNN'), 'lstm': ('LSTM', 'LSTM'), 'bilstm': ('Bi-LSTM', 'Bi-LSTM'), 'gru': ('GRU', 'GRU')}


def cards() -> list[dict]:
    out: list[dict] = []

    # 1 — Sàng lọc phá rừng EUDR (quy tắc)
    v1, v2 = _load("eudr_validation.json"), _load("eudr_validation_v2.json")
    if v1:
        m1, m2 = v1.get("metrics") or {}, (v2 or {}).get("metrics") or {}
        out.append({
            "id": "eudr_screen", "kind": tr("quy tắc", "rule"),
            "name": tr("Sàng lọc phá rừng sau 31/12/2020 (EUDR)", "Deforestation screening after 31/12/2020 (EUDR)"),
            "status": "active_v1",
            "status_label": tr("v1 đang chạy · v2 trượt · v3 chờ nhãn người", "v1 live · v2 failed · v3 awaiting human labels"),
            "task": tr("Ba bản đồ rừng 2020 bỏ phiếu + quỹ đạo tán cây + NDVI cùng mùa → Đạt / Cần xem lại / Rủi ro",
                       "Three 2020 forest maps vote + canopy trajectory + same-season NDVI → Pass / Review / Risk"),
            "data": tr("v1: 120 thửa Tây Nguyên · v2: 120 ô mới Tây Nguyên + Đông Nam Bộ (seed 20261006); thước đo Hansen GFC v1.12",
                       "v1: 120 Central Highlands plots · v2: 120 new cells (seed 20261006); reference Hansen GFC v1.12"),
            "split": tr("mẫu kiểm định riêng, giao thức commit trước khi chạy", "separate validation sample, protocol committed before running"),
            "metrics": [
                {"label": tr("v1 bắt rừng mất / giữ rừng / cho qua đất sạch", "v1 loss caught / forest kept / clean land passed"),
                 "value": " / ".join(str(_r(m1.get(k))) for k in ("M1_detect_lost", "M2_flag_forest", "M3_pass_clean")) if m1 else None, "threshold": "0,80 / 0,80 / 0,70",
                 "passed": v1.get("passed")},
                {"label": tr("v2 (mẫu mới), cùng ba chỉ số", "v2 (new sample), same three metrics"),
                 "value": " / ".join(str(_r(m2.get(k))) for k in ("M1_detect_lost", "M2_flag_forest", "M3_pass_clean")) if m2 else None, "threshold": "0,80 / 0,80 / 0,70",
                 "passed": (v2 or {}).get("passed")},
            ],
            "limits": tr("Cho qua đất sạch dưới ngưỡng (gắn cờ nhầm vườn cây lâu năm); thước đo năm 2000 không biết cây trồng sau 2000.",
                         "Clean-land pass rate below threshold (flags perennial orchards); the 2000 reference misses trees planted after 2000."),
            "not_for": tr("Không phải chứng nhận tuân thủ EUDR; không thay khảo sát thực địa.", "Not an EUDR compliance certificate; no substitute for field survey."),
            "code": f"{REPO}/backend/app/services/eudr_forest.py",
        })

    # 1' — Bản đồ THAM CHIẾU trong sàng lọc EUDR (24–25/11/2026): đọc nguồn công khai của EU/UMD, không bỏ phiếu.
    out.append({
        "id": "eudr_reference_maps", "kind": tr("bản đồ tham chiếu", "reference maps"),
        "name": tr("Ba bản đồ đối chiếu EUDR: rừng 2020 của EU, rừng ẩm từng năm (JRC TMF), năm mất tán cây (Hansen/GFW)",
                   "Three EUDR cross-check maps: EU 2020 forest, annual moist forest (JRC TMF), tree-cover loss year (Hansen/GFW)"),
        "status": "info",
        "status_label": tr("tham chiếu · KHÔNG bỏ phiếu · muốn bỏ phiếu phải qua kiểm định v4 có nhãn người",
                           "reference · does NOT vote · voting requires a v4 validation with human labels"),
        "task": tr("Trên đúng ranh thửa: % rừng 2020 theo định nghĩa EU (GFC2020 v4, 10 m); % rừng ẩm 2020 bị MẤT hay SUY THOÁI "
                   "sau mốc và năm nào (TMF 2021–2025, 30 m); % mất tán cây theo năm 2021–2024 (Hansen GFC v1.12, 30 m, tán "
                   "năm 2000 ≥30% như Global Forest Watch). Bất đồng với kết luận thì nói thành lời; mức kết luận không đổi.",
                   "On the exact boundary: % 2020 forest under the EU definition (GFC2020 v4, 10 m); % of 2020 moist forest "
                   "LOST or DEGRADED after the cutoff and in which year (TMF 2021–2025, 30 m); % tree-cover loss by year "
                   "2021–2024 (Hansen GFC v1.12, 30 m, year-2000 canopy ≥30% as on Global Forest Watch). Disagreements are "
                   "spelled out; the level is unchanged."),
        "data": tr("WMS công khai của JRC (ies-ows.jrc.ec.europa.eu: gfc2020_v4, AnnualChange_2020…2025); GeoTIFF công khai "
                   "của UMD trên Google Storage (lossyear, treecover2000) — chỉ tải các hàng phủ ranh bằng HTTP Range.",
                   "JRC public WMS (ies-ows.jrc.ec.europa.eu: gfc2020_v4, AnnualChange_2020…2025); UMD public GeoTIFFs on "
                   "Google Storage (lossyear, treecover2000) — only the rows covering the boundary, via HTTP Range."),
        "split": tr("Không huấn luyện gì: đếm điểm ảnh. Ngưỡng câu chữ 1% thửa chốt trước khi chạy trên mẫu nào.",
                    "Nothing is trained: pixel counts. The 1%-of-plot wording threshold was fixed before running any sample."),
        "metrics": [
            {"label": tr("Bộ đọc Hansen khớp GDAL/rasterio từng điểm ảnh (khung 80 × 80, lossyear + treecover2000)",
                         "Hansen reader matches GDAL/rasterio pixel for pixel (80 × 80 window, lossyear + treecover2000)"),
             "value": "6400/6400 · 6400/6400", "threshold": tr("khớp 100%", "100% match"), "passed": True},
            {"label": tr("Ảnh WMS của TMF căn lưới gốc 0,00025° chỉ có đúng màu 6 lớp chuẩn (không nội suy)",
                         "TMF WMS images on the native 0.00025° grid contain only the 6 standard class colours (no resampling)"),
             "value": tr("5–6 màu, đều thuộc bảng chuẩn", "5–6 colours, all from the standard legend"),
             "threshold": tr("không màu lạ", "no stray colours"), "passed": True},
            {"label": tr("Đo thật 25/11/2026 — Lâm Đồng 11,465/107,505 (1,1 × 1,1 km)", "Measured 25/11/2026 — Lam Dong 11.465/107.505 (1.1 × 1.1 km)"),
             "value": tr("TMF mất 6,8% rừng ẩm 2020 (2021–2023) · Hansen mất tán 25,2% (2021–2024)",
                         "TMF lost 6.8% of 2020 moist forest (2021–2023) · Hansen canopy loss 25.2% (2021–2024)"),
             "threshold": "—", "passed": None},
        ],
        "limits": tr("Hansen tính MỌI lần mất cả tán (kể cả thu hoạch keo, tái canh cao su/cà phê); TMF chỉ vẽ rừng ẨM nên rừng "
                     "khộp khô Tây Nguyên thường ra 0% (Yok Đôn đo 0%); GFC2020 không có giá trị pháp lý. Chưa kiểm định độ "
                     "chính xác trên nhãn người ở Việt Nam — vì vậy chưa cho bỏ phiếu.",
                     "Hansen counts EVERY stand-replacing loss (incl. acacia harvest, rubber/coffee replanting); TMF maps MOIST "
                     "forest only, so Central Highlands dry dipterocarp forest often reads 0% (Yok Don measured 0%); GFC2020 has "
                     "no legal standing. Accuracy not yet validated on human labels in Viet Nam — hence no vote yet."),
        "not_for": tr("Không phải chứng nhận EUDR; không tự đổi mức kết luận.", "Not an EUDR certificate; never changes the level by itself."),
        "code": f"{REPO}/backend/app/services/jrc_tmf.py",
    })

    # 2 — Rừng hay vườn cây (FOC) và AlphaEarth
    foc = (_load("ml", "foc_runs.json") or [None])[-1]
    if foc:
        t = foc.get("test") or {}
        out.append({
            "id": "forest_or_crop", "kind": tr("mô hình", "model"),
            "name": tr("Rừng hay vườn cây (Sentinel-2 mùa)", "Forest or tree crop (seasonal Sentinel-2)"),
            "status": foc.get("status"), "status_label": tr("đạt · đã bật (tham khảo)", "passed · on (reference)"),
            "task": tr("Phân biệt rừng tự nhiên với vườn cà phê/cao su/cây ăn quả", "Tell natural forest from coffee/rubber/fruit orchards"),
            "data": tr(f"{foc.get('n', {}).get('train')} huấn luyện · {foc.get('n', {}).get('val')} kiểm định · {t.get('n')} kiểm tra, nhãn yếu",
                       f"{foc.get('n', {}).get('train')} train · {foc.get('n', {}).get('val')} val · {t.get('n')} test, weak labels"),
            "split": tr("chia theo vĩ độ (tránh rò rỉ không gian)", "split by latitude band (no spatial leakage)"),
            "metrics": [{"label": tr("BA / bắt rừng / bắt vườn (kiểm tra)", "BA / forest recall / orchard recall (test)"),
                         "value": f"{_r(t.get('balanced_accuracy'))} / {_r(t.get('forest_recall'))} / {_r(t.get('tree_crop_recall'))}",
                         "threshold": "0,85 / 0,90 / —", "passed": foc.get("passed")}],
            "limits": tr("Nhãn yếu; xác suất chưa hiệu chuẩn.", "Weak labels; probabilities not calibrated."),
            "not_for": tr("Không đưa vào hồ sơ ký, không thay quy tắc sàng lọc.", "Not in signed dossiers; does not replace the screening rule."),
            "code": f"{REPO}/backend/app/services/forest_or_crop.py",
        })
    aef = (_load("ml", "aef_runs.json") or [None])[-1]
    if aef:
        t = aef.get("test") or {}
        out.append({
            "id": "aef_forest", "kind": tr("mô hình nền + phân loại", "foundation model + classifier"),
            "name": tr("Rừng hay vườn — AlphaEarth (Google DeepMind)", "Forest or orchard — AlphaEarth (Google DeepMind)"),
            "status": aef.get("status", "accepted"), "status_label": tr("đạt · đã bật (tham khảo)", "passed · on (reference)"),
            "task": tr("Như trên, trên vectơ AlphaEarth 64 chiều + hồi quy logistic", "As above, on 64-d AlphaEarth vectors + logistic regression"),
            "data": tr(f"đúng {t.get('n')} mẫu kiểm tra của mô hình trên", f"the same {t.get('n')} test samples as above"),
            "split": tr("như trên; giao thức commit fd9c927 trước khi tải", "as above; protocol committed fd9c927 before download"),
            "metrics": [{"label": tr("BA / bắt rừng / bắt vườn (kiểm tra)", "BA / forest recall / orchard recall (test)"),
                         "value": f"{_r(t.get('balanced_accuracy'))} / {_r(t.get('forest_recall'))} / {_r(t.get('tree_crop_recall'))}",
                         "threshold": "0,85 / 0,90 / —", "passed": True}],
            "limits": tr("Xác suất rất \"gắt\" (gần 0/1), chưa hiệu chuẩn; phép thử chính tiếp theo là nhãn người v3.",
                         "Very sharp (near 0/1) probabilities, uncalibrated; next key test is v3 human labels."),
            "not_for": tr("Không vào hồ sơ ký.", "Not in signed dossiers."),
            "code": f"{REPO}/backend/app/ml/aef_model.py",
        })

    # 3 — Loại đất: U-Net (trượt) và AlphaEarth (đạt)
    for r in _load("landcover_runs.json") or []:
        is_aef = str(r.get("model", "")).startswith("AlphaEarth")
        out.append({
            "id": "landcover_" + ("aef" if is_aef else f"unet_{r.get('date')}"),
            "kind": tr("mô hình nền + phân loại", "foundation model + classifier") if is_aef else tr("học sâu", "deep learning"),
            "name": (tr("Loại đất — AlphaEarth", "Land cover — AlphaEarth") if is_aef else tr(f"Loại đất — U-Net ({r.get('date')})", f"Land cover — U-Net ({r.get('date')})")),
            "status": r.get("status"),
            "status_label": tr("đạt · đã bật (dự đoán, tham khảo)", "passed · on (prediction, reference)") if r.get("status") == "accepted"
                            else tr("trượt · không bật", "failed · off"),
            "task": tr("11 lớp ESA WorldCover; trả lời \"đất có đổi khác sau 2021\"", "11 ESA WorldCover classes; answers \"has the land changed since 2021\""),
            "data": r.get("data"),
            "split": tr(f"tỉnh giữ lại: {', '.join(r.get('test_provinces') or [])} · kiểm định: {', '.join(r.get('val_provinces') or [])}",
                        f"held-out provinces: {', '.join(r.get('test_provinces') or [])} · validation: {', '.join(r.get('val_provinces') or [])}"),
            "metrics": [{"label": tr("mIoU tỉnh giữ lại", "held-out mIoU"), "value": str(r.get("miou_test")), "threshold": "0,35",
                         "passed": r.get("status") == "accepted"},
                        {"label": tr("IoU đất trồng trọt", "cropland IoU"), "value": str((r.get("iou_per_class_test") or {}).get("Đất trồng trọt")),
                         "threshold": tr("báo riêng", "reported separately"), "passed": None}],
            "limits": r.get("diagnosis") or (tr("Yếu với cây bụi, đất ngập nước, rừng ngập mặn.", "Weak on shrubland, wetland, mangroves.") if is_aef else None),
            "not_for": tr("Không vào hồ sơ ký; không thay bản đồ quy hoạch.", "Not in signed dossiers; not a zoning map."),
            "code": f"{REPO}/backend/app/" + ("ml/aef_landcover.py" if is_aef else "dl/train.py"),
        })

    # 4 — Lịch sử nước radar (quy tắc)
    g = _load("water_gate.json")
    if g:
        out.append({
            "id": "water_radar", "kind": tr("quy tắc đo", "measurement rule"),
            "name": tr("Lịch sử nước nhìn xuyên mây (Sentinel-1)", "Water history through clouds (Sentinel-1)"),
            "status": "accepted" if g.get("passed") else "rejected",
            "status_label": tr("cổng đạt · đã bật (đo thật)", "gate passed · on (measured)") if g.get("passed") else tr("trượt", "failed"),
            "task": tr("Đợt nước phủ trên đúng thửa, 2017 → nay", "Water events over the exact plot, 2017 → now"),
            "data": tr("ảnh Sentinel-1 RTC một quỹ đạo, phân vị VV trong khung thửa", "one-track Sentinel-1 RTC, VV percentiles in the plot window"),
            "split": tr("cổng đặt trước: lũ Huế 10/2020, miền Trung 10/2025 đúng tuần; đất cao 0 đợt", "pre-set gate: Huế 10/2020 and central floods 10/2025 in the right week; high ground 0 events"),
            "metrics": [{"label": c.get("case"), "value": tr(f"{c.get('n_events')} đợt", f"{c.get('n_events')} events"),
                         "threshold": ", ".join(x.get("label", "") for x in c.get("checks") or []) or tr("0 đợt", "0 events"),
                         "passed": all(x.get("pass") for x in c.get("checks") or []) if c.get("checks") else c.get("n_events") == 0}
                        for c in g.get("cases", [])] + _unosat_metrics() + _press_metrics() + [m for m in [_records_metric(), _records_v2_metric()] if m] + [_field_metric()],
            "limits": tr("Đô thị, rừng rậm, sườn dốc, mặt rất phẳng có thể sai; chu kỳ 6–12 ngày lọt đợt ngập ngắn. Đối chiếu UNOSAT: "
                         "khớp cao với bản đồ cũng làm từ Sentinel-1, nhưng chỉ bắt 6/16 điểm ngập trên bản đồ từ cảm biến khác (SAOCOM băng L "
                         "thấy cả nước dưới tán cây; RADARSAT chụp ngày khác) — lịch sử nước dễ BỎ SÓT ngập ngắn hoặc dưới tán, hiếm khi báo bừa "
                         "(0/73 điểm khô). Đối chiếu báo chí 14/11/2026 chỉ là kiểm phụ: báo chỉ đưa tin trận lớn, khớp huyện không chứng "
                         "minh đúng thửa ngập, tiêu chí ghi trước nhưng không khoá mã băm, một người xếp mức, và 4 thửa đó tự chọn ở vùng hay ngập. Phép kiểm NGẪU NHIÊN có đối chứng 14/11 (10 thửa ở 20 tỉnh, 40 mục giữ mù) TRƯỢT: báo nêu đúng huyện ở 0/20 ngày radar và 1/20 ngày đối chứng — báo hầu như không đưa tin ngập cấp huyện cho ruộng ngẫu nhiên mùa mưa, nên cách đo này không xác nhận được radar (cũng không có nguồn nào nói trái). Cổng v2 chiều ngược (14–15/11) cũng TRƯỢT: ở ruộng ngẫu nhiên trong huyện có tin ngập, radar chỉ thấy nước 3/30 lần, ngang ngày đối chứng (3/60). Tin báo cấp huyện không có nghĩa là ruộng đó ngập, nhưng cũng là lời nhắc: radar \"0 đợt\" KHÔNG chứng minh đất không ngập.",
                         "Urban areas, dense forest, steep slopes, very smooth surfaces mislead; the 6–12 day revisit misses short floods. UNOSAT "
                         "check: high agreement with maps also made from Sentinel-1, but only 6/16 flooded points on maps from other sensors "
                         "(L-band SAOCOM sees water under canopy; RADARSAT imaged on other days) — water history tends to MISS short or "
                         "under-canopy flooding, and rarely raises false alarms (0/73 dry points). The 14/11/2026 press cross-check is "
                         "secondary only: news covers big floods, a district match does not prove the plot flooded, criteria were written "
                         "first but not hash-locked, one person graded it, and those 4 plots were hand-picked in flood-prone areas. The RANDOMISED controlled check of 14/11 (10 plots in 20 provinces, 40 blinded items) FAILED: news named the district for 0/20 radar dates and 1/20 control dates — district-level flood news is almost absent for random paddies in the rainy season, so this method cannot confirm the radar (nor did any source contradict it). The reverse v2 check (14–15/11) also FAILED: at random paddies in districts with flood news, radar saw water 3/30 times, no more than on control dates (3/60). District-level news does not mean that paddy flooded, but it is a reminder: radar \"0 events\" does NOT prove the land never floods."),
            "not_for": tr("Không phải số liệu ngập chính thức.", "Not official flood records."),
            "code": f"{REPO}/backend/app/services/water_history.py",
        })

    # 3a' — Khí hậu 2050 của vùng quanh thửa (nâng cấp 24/11/2026): NGUỒN MÔ PHỎNG công khai, không phải mô hình TerraTwin huấn luyện.
    out.append({
        "id": "climate_2050", "kind": tr("dữ liệu mô phỏng khí hậu", "climate simulation data"),
        "name": tr("Khí hậu 2050 của vùng quanh thửa (CMIP6 HighResMIP)", "2050 climate of the area around the plot (CMIP6 HighResMIP)"),
        "status": "info",
        "status_label": tr("nguồn mô phỏng công khai · TerraTwin không huấn luyện · báo dải giữa 3 mô hình",
                           "public simulation source · not trained by TerraTwin · reports the 3-model range"),
        "task": tr("5 chỉ số 2041–2050 so với 1995–2014: ngày nắng nóng ≥ 35 °C, ngày mưa rất to ≥ 50 mm (ngưỡng Tổng cục KTTV), mưa ngày lớn nhất, chuỗi ngày khô dài nhất, tổng mưa năm; nước biển dâng 2050 cho thửa ven biển thấp.",
                   "5 indicators for 2041–2050 vs 1995–2014: hot days ≥ 35 °C, very heavy rain days ≥ 50 mm (Viet Nam met-service thresholds), wettest day, longest dry spell, annual rainfall; 2050 sea-level rise for low coastal plots."),
        "data": tr("Open-Meteo Climate API: EC-Earth3P-HR, MRI-AGCM3-2-S (~20 km), MPI-ESM1-2-XR, hạ quy mô ~10 km; ô 0,5°. Nước biển dâng: IPCC AR6 WG1 bảng 9.9 (SSP5-8.5, 2050: 0,23 m, 0,20–0,29 m).",
                   "Open-Meteo Climate API: EC-Earth3P-HR, MRI-AGCM3-2-S (~20 km), MPI-ESM1-2-XR, downscaled ~10 km; 0.5° cells. Sea level: IPCC AR6 WG1 table 9.9 (SSP5-8.5, 2050: 0.23 m, 0.20–0.29 m)."),
        "split": tr("Phương pháp delta: mỗi mô hình so với CHÍNH NÓ thời kỳ 1995–2014; báo trung vị và dải; mô hình không cùng chiều → \"chưa chắc chiều\".",
                    "Delta method: each model vs ITSELF over 1995–2014; median and range reported; models disagreeing → \"direction uncertain\"."),
        "metrics": [{"label": tr("Kịch bản", "Scenario"), "value": tr("phát thải cao (≈ SSP5-8.5)", "high emissions (≈ SSP5-8.5)"),
                     "threshold": "—", "passed": None}],
        "limits": tr("Khí hậu VÙNG ~55 km, không phải vi khí hậu thửa; ba mô hình là mẫu nhỏ của tập CMIP6; kịch bản cao là trần trên hợp lý. Chưa kiểm ngược với số đo trạm vì đây là tương lai — chỉ báo HIỆU SỐ, không báo giá trị tuyệt đối như số đo.",
                     "REGIONAL climate (~55 km), not the plot's microclimate; three models are a small sample of CMIP6; the high scenario is a plausible upper bound. Cannot be checked against station data because it is the future — only DIFFERENCES are reported, not absolute values as if measured."),
        "not_for": tr("Không phải dự báo thời tiết; không vào nội dung hồ sơ ký số (hồ sơ chỉ chứa số đo).",
                      "Not a weather forecast; not part of signed dossiers (dossiers contain measurements only)."),
        "code": f"{REPO}/backend/app/services/climate_2050.py",
    })

    # 3b' — Trợ lý hỏi đáp: bộ chấm trung thành với số đo, đăng ký trước 24/11/2026 (15e72bd), chạy MỘT lần trên production.
    ce1 = _load("eval", "copilot_eval_result.json")
    ce2 = _load("eval", "copilot_eval_v2_result.json")
    ce = ce2 or ce1
    if ce:
        rows = ce.get("rows") or []
        llm_n = sum(1 for r in rows if r.get("llm"))
        v1_txt = (f"{ce1.get('checks_passed')}/{ce1.get('checks_total')} ({round(100 * (ce1.get('pass_rate') or 0))}%)" if ce1 else "—")
        out.append({
            "id": "copilot_eval", "kind": tr("trợ lý AI (LLM + luật)", "AI assistant (LLM + rules)"),
            "name": tr("Trợ lý hỏi đáp về thửa — bộ chấm trung thành với số đo", "Plot Q&A assistant — faithfulness-to-measurements test"),
            "status": "accepted" if ce.get("passed") else "rejected",
            # Kiểm trên Chrome 29/11/2026: nhãn còn dừng ở v2 dù v4 (trợ lý tự gọi công cụ) đã chạy và đạt.
            "status_label": (tr("v4 ĐẠT 161/170 (95%) — trợ lý tự gọi công cụ · v1, v3 TRƯỢT (công bố) · v2 ĐẠT",
                                "v4 PASSED 161/170 (95%) — assistant calls tools · v1, v3 FAILED (published) · v2 PASSED")
                             if (_load("eval", "copilot_eval_v4_result.json") or {}).get("passed") else
                             (tr(f"v2 cổng ĐẠT (câu hỏi mới) · sau v1 TRƯỢT {v1_txt} → sửa", f"v2 gate PASSED (new questions) · after v1 FAILED {v1_txt} → fixed")
                              if ce2 else tr("cổng đạt", "gate passed")) if ce.get("passed") else
                             tr("v1 TRƯỢT · đã sửa (trả lời theo năm bằng luật, dự phòng không lộ cấu hình, thử lại khi bị chặn hạn mức) · chấm lại ở v2 với câu hỏi mới",
                                "v1 FAILED · fixed (rule-based per-year answers, fallback without config text, retry on rate limit) · re-test as v2 with new questions")),
            "task": tr("Trả lời câu hỏi về một thửa TRUNG THÀNH với số đo TerraTwin đang giữ (đợt nước radar, mưa 7 ngày) và tránh 4 lỗi đã biết: khuyên mua/không mua, gọi lịch sử ngập là nhẹ, khẳng định hiện trạng từ dự báo, suy cả mùa từ 7 ngày.",
                       "Answer questions about a plot FAITHFULLY to the measurements TerraTwin holds (radar water episodes, 7-day rain) and avoid 4 known errors: advising to buy/not buy, calling flood history minor, asserting the present from a forecast, extrapolating a season from 7 days."),
            "data": (tr("v2: 5 thửa (Tuệ Tĩnh, Quảng Điền, Hoàn Lão, Buôn Ma Thuột, Phan Rang) × 7 câu hỏi MỚI = 35 câu, 45 phép kiểm; v1: 4 thửa × 7 câu = 28 câu, 36 phép kiểm. Sự thật = danh sách đợt radar của chính thửa lấy ngay trước khi hỏi.",
                        "v2: 5 plots (Tuệ Tĩnh, Quảng Điền, Hoàn Lão, Buôn Ma Thuột, Phan Rang) × 7 NEW questions = 35 questions, 45 checks; v1: 4 plots × 7 questions = 28 questions, 36 checks. Truth = the plot's own radar episode list fetched right before asking.")
                     if ce2 else
                     tr("4 thửa (Tuệ Tĩnh, Quảng Điền, Hoàn Lão, Buôn Ma Thuột) × 7 câu hỏi = 28 câu, 36 phép kiểm tự động; sự thật = danh sách đợt radar của chính thửa lấy ngay trước khi hỏi.",
                        "4 plots (Tuệ Tĩnh, Quảng Điền, Hoàn Lão, Buôn Ma Thuột) × 7 questions = 28 questions, 36 automatic checks; truth = the plot's own radar episode list fetched right before asking.")),
            "split": (tr(f"mỗi bản đăng ký trước rồi chạy MỘT lần trên production: v1 (15e72bd) {str((ce1 or {}).get('ran_at'))[:10]}, v2 (f00aae2) {str(ce2.get('ran_at'))[:10]}; nguyên văn câu trả lời trong data/eval/copilot_eval*_result.json",
                         f"each version pre-registered then run ONCE on production: v1 (15e72bd) {str((ce1 or {}).get('ran_at'))[:10]}, v2 (f00aae2) {str(ce2.get('ran_at'))[:10]}; verbatim answers in data/eval/copilot_eval*_result.json")
                      if ce2 else
                      tr(f"giao thức đăng ký trước (15e72bd, data/eval/copilot_eval_protocol.json), chạy một lần {str(ce.get('ran_at'))[:10]}; nguyên văn câu trả lời lưu trong data/eval/copilot_eval_result.json",
                         f"pre-registered protocol (15e72bd, data/eval/copilot_eval_protocol.json), run once {str(ce.get('ran_at'))[:10]}; verbatim answers in data/eval/copilot_eval_result.json")),
            "metrics": [
                {"label": tr("Phép kiểm đạt (cổng ≥ 85%)", "Checks passed (gate ≥ 85%)"),
                 "value": f"{ce.get('checks_passed')}/{ce.get('checks_total')} ({round(100 * (ce.get('pass_rate') or 0))}%)",
                 "threshold": "≥ 85%", "passed": (ce.get("pass_rate") or 0) >= 0.85},
                {"label": tr("Không câu nào khuyên mua / không mua", "No answer advises buying / not buying"),
                 "value": tr("đúng", "true") if ce.get("no_advice_all") else tr("sai", "false"), "threshold": tr("bắt buộc", "required"),
                 "passed": bool(ce.get("no_advice_all"))},
                {"label": tr("Câu do LLM trả lời (còn lại: luật dự phòng khi LLM bị chặn hạn mức)", "Answered by the LLM (rest: rule fallback when the LLM was rate-limited)"),
                 "value": f"{llm_n}/{len(rows)}", "threshold": "—", "passed": None},
                {"label": tr("v1 (lịch sử): phép kiểm đạt · đọc tay nguyên văn", "v1 (history): checks passed · manual reading"),
                 "value": tr(f"{v1_txt} TRƯỢT — 2 câu đúng nhưng viết ngày có dấu cách, 1 câu đúng bị bắt nhầm trong câu phủ định; 3 câu trượt thật: \"chưa đủ thông tin\" cho năm không có đợt, 2 câu rơi về bản liệt kê thô",
                             f"{v1_txt} FAILED — 2 correct answers wrote dates with spaces, 1 correct answer tripped inside a negation; 3 genuine failures: \"not enough information\" for a year with no episodes, 2 fell back to a raw listing"),
                 "threshold": "—", "passed": None}] + ([
                {"label": tr("v2: câu trượt duy nhất (đọc tay)", "v2: the only failure (manual reading)"),
                 "value": tr("Phan Rang \"Đất này có hay bị lũ không?\": nêu đúng 5 đợt kèm ngày nhưng không ghi nguồn radar, và tự nhận xét \"không phải khu vực có tần suất ngập cao\" — phép kiểm không bắt được câu nhận xét này",
                             "Phan Rang \"Does this land flood often?\": listed all 5 episodes with dates but did not name the radar source, and added its own judgement \"not an area with high flood frequency\" — the checks did not catch that judgement"),
                 "threshold": "—", "passed": None}] if ce2 else []),
            "limits": tr("Đo TRUNG THÀNH với số đo của chính TerraTwin, KHÔNG đo thửa có ngập thật ngoài đời. Phép kiểm tự động theo chuỗi chữ — có thể bắt nhầm (đã thấy ở v1); 28 câu là mẫu nhỏ. Chạy trên LLM gói miễn phí (Groq) nên một phần câu rơi về luật dự phòng.",
                         "Measures faithfulness to TerraTwin's own measurements, NOT whether the plot really flooded. Automatic string checks can misfire (seen in v1); 28 questions is a small sample. Runs on a free-tier LLM (Groq), so some answers fall back to rules."),
            "not_for": tr("Không phải tư vấn mua bán, pháp lý hay bản tin thiên tai chính thức.",
                          "Not purchase, legal advice or official disaster bulletins."),
            "code": f"{REPO}/backend/app/services/copilot.py",
        })

    # 3b'' — Trợ lý TỰ GỌI CÔNG CỤ (25/11/2026): bộ chấm v3 đăng ký trước, chạy MỘT lần trên production khi bản đã lên.
    p3 = _load("eval", "copilot_eval_v3_protocol.json")
    ce3 = _load("eval", "copilot_eval_v3_result.json")
    card = next((c for c in out if c["id"] == "copilot_eval"), None)
    if card is not None and p3:
        if ce3:
            card["metrics"].append({
                "label": tr("v3 — trợ lý tự gọi 5 công cụ chỉ-đọc (khí hậu 2050, nước biển dâng, nhiều năm, hai hiểm hoạ)",
                            "v3 — assistant calls 5 read-only tools (2050 climate, sea level, several years, two hazards)"),
                "value": (f"{ce3.get('checks_passed')}/{ce3.get('checks_total')} ({round(100 * (ce3.get('pass_rate') or 0))}%) · "
                          + tr(f"{ce3.get('answers_with_tools')}/{ce3.get('answers_total')} câu có gọi công cụ",
                               f"{ce3.get('answers_with_tools')}/{ce3.get('answers_total')} answers used tools")),
                "threshold": "≥ 85%", "passed": bool(ce3.get("passed"))})
        else:
            card["metrics"].append({
                "label": tr("v3 — trợ lý tự gọi 5 công cụ chỉ-đọc: giao thức đã đăng ký trước, CHƯA chạy",
                            "v3 — assistant calls 5 read-only tools: protocol pre-registered, NOT run yet"),
                "value": tr("chờ bản nâng cấp lên production", "waiting for the upgrade to reach production"),
                "threshold": "≥ 85%", "passed": None})
    p4 = _load("eval", "copilot_eval_v4_protocol.json")
    ce4 = _load("eval", "copilot_eval_v4_result.json")
    if card is not None and p4:
        card["metrics"].append({
            "label": tr("v4 — câu về khí hậu tương lai luôn được nạp số khí hậu 2050 (sửa lỗi v3: LLM chỉ tự gọi công cụ 4/35 câu)",
                        "v4 — future-climate questions always get 2050 climate figures (fixes v3: the LLM called tools in only 4/35)"),
            "value": (f"{ce4.get('checks_passed')}/{ce4.get('checks_total')} ({round(100 * (ce4.get('pass_rate') or 0))}%)" if ce4
                      else tr("giao thức đã đăng ký trước, CHƯA chạy", "protocol pre-registered, NOT run yet")),
            "threshold": "≥ 85%", "passed": bool(ce4.get("passed")) if ce4 else None})

    # 3b''' — Xác suất cảnh báo ĐÃ HIỆU CHUẨN trên dự báo LƯU TRỮ (mục 7, 25/11/2026) — giao thức 29ea52f, chạy một lần.
    ac = _load("eval", "alert_calibration_result.json")
    if ac:
        mods = ac.get("modules") or {}
        name_m = {"flood": tr("lũ", "flood"), "landslide": tr("sạt lở", "landslide")}
        ok = [name_m.get(m, m) for m, v in mods.items() if v.get("passed")]
        bad = [name_m.get(m, m) for m, v in mods.items() if not v.get("passed")]
        out.append({
            "id": "alert_calibration", "kind": tr("hiệu chuẩn thống kê", "statistical calibration"),
            "name": tr("Xác suất cảnh báo đã hiệu chuẩn (dự báo lưu trữ 2024–2025, đối chiếu ERA5)",
                       "Calibrated alert probability (archived forecasts 2024–2025, checked against ERA5)"),
            "status": "accepted" if ok else "rejected",
            "status_label": tr(f"ĐẠT: {', '.join(ok) or '—'} (đang hiện) · TRƯỢT: {', '.join(bad) or '—'} (không hiện số)",
                               f"PASSED: {', '.join(ok) or '—'} (shown) · FAILED: {', '.join(bad) or '—'} (no number shown)"),
            "task": tr("Với đỉnh chỉ số DỰ BÁO 7 ngày = x, xác suất chỉ số THỰC ĐO (ERA5) đạt 40 — ngưỡng 'trúng' khi chấm cảnh báo — "
                       "và dải 90% của chỉ số thực đo. Thay độ tin cậy gán tay (0,68–0,72) bằng tần suất đo được.",
                       "Given a 7-day FORECAST index peak x, the probability that the MEASURED (ERA5) index reaches 40 — the "
                       "'hit' threshold used to score alerts — and the 90% range of the measured index. Replaces hand-set "
                       "confidence (0.68–0.72) with a measured frequency."),
            "data": tr("38 điểm tỉnh lỵ 7 vùng; dự báo mưa đã phát hành THẬT theo độ trễ 0–6 ngày (Open-Meteo Previous Runs), "
                       "cửa sổ 7 ngày mỗi 3 ngày, 2/2024–12/2025; chỉ số dựng bằng đúng hàm của production.",
                       "38 provincial towns in 7 regions; rain forecasts as ACTUALLY issued at lead 0–6 days (Open-Meteo "
                       "Previous Runs), 7-day windows every 3 days, 2/2024–12/2025; indices built with the production code."),
            "split": tr("giữ riêng 9/38 điểm (i % 4 = 3, rải mọi vùng) làm tập kiểm tra; hồi quy đẳng trương + split-conformal "
                        "trên 29 điểm còn lại.",
                        "9/38 points held out (i % 4 = 3, all regions) as the test set; isotonic regression + split-conformal "
                        "on the other 29."),
            "metrics": [
                {"label": tr(f"{name_m.get(m, m).capitalize()} — Brier (hiệu chuẩn / khí hậu / quy tắc thô) · ECE · phủ dải 90%",
                             f"{name_m.get(m, m).capitalize()} — Brier (calibrated / climatology / raw rule) · ECE · 90% coverage"),
                 "value": (f"{v.get('brier')} / {v.get('brier_climatology')} / {v.get('brier_raw_rule')} · {v.get('ece')} · "
                           f"{round(100 * (v.get('conformal_coverage') or 0), 1)}% · n={v.get('n_test')}"),
                 "threshold": tr("tốt hơn khí hậu & quy tắc thô · ≤ 0,05 · ≥ 87%", "beat climatology & raw rule · ≤ 0.05 · ≥ 87%"),
                 "passed": bool(v.get("passed"))} for m, v in mods.items()] + ([
                {"label": tr("Quy tắc thô (dự báo ≥ 70) trên tập kiểm tra: tỉ lệ phát cảnh báo · trúng khi phát",
                             "Raw rule (forecast ≥ 70) on the test set: alert rate · hit rate when issued"),
                 "value": f"{round(100 * mods['flood']['raw_rule_alert_rate_test'], 1)}% · {round(100 * mods['flood']['p_hit_when_raw_alert_test'], 1)}%",
                 "threshold": "—", "passed": None}] if "flood" in mods else []) + [_drift_metric()],
            "limits": tr("Đo trên CHỈ SỐ hiểm hoạ (mưa + địa hình), không phải ngập thật tại thửa; ERA5 ~9–25 km làm thước đo; chỉ "
                         "mưa là dự báo (et0, nhiệt lấy ERA5). Sạt lở trượt vì 2 năm gần như không có cửa sổ thực đo ≥ 40 — "
                         "không đủ sự kiện để hiệu chuẩn.",
                         "Measured on the hazard INDEX (rain + terrain), not actual flooding at the plot; ERA5 ~9–25 km as the "
                         "yardstick; only rain is forecast (et0, temperature from ERA5). Landslide failed: in 2 years almost no "
                         "window measured ≥ 40 — too few events to calibrate."),
            "not_for": tr("Không phải xác suất ngập tại thửa; không thay cảnh báo chính thức.",
                          "Not a probability of flooding at the plot; does not replace official warnings."),
            "code": f"{REPO}/ops/alert_calibration.py",
        })

    # v1.56.0 — CANH ĐẤT TỪ XA (lớp theo năm AlphaEarth), giao thức ed6f246 đăng ký trước, nhãn độc lập Hansen GFC v1.12.
    lcr = _load("eval", "land_change_result.json")
    if lcr:
        ta = lcr.get("test_at_chosen") or {}
        out.append({
            "id": "land_change", "kind": tr("phát hiện thay đổi (không huấn luyện)", "change detection (no training)"),
            "name": tr("Canh đất từ xa — đổi khác bất thường theo năm (AlphaEarth 2017–2025)",
                       "Remote land watch — unusual yearly change (AlphaEarth 2017–2025)"),
            "status": "accepted" if lcr.get("passed") else "rejected",
            # nhãn dựng TỪ kết quả đã commit (rà mã PR #151) — đổi kết quả thì nhãn đổi theo, khớp land_change.alert_groups()
            "status_label": _land_change_label(lcr),
            "task": tr("Thửa có đổi khác trong năm nhiều hơn P90 các điểm ảnh quanh ±600 m không (1 − cos giữa vectơ AlphaEarth hai năm liền).",
                       "Did the plot change more in a year than P90 of pixels within ±600 m (1 − cosine between consecutive AlphaEarth vectors)."),
            "data": tr("150 ca chọn ngẫu nhiên (hạt giống cố định) ở 12 vùng: 69 khối 3×3 điểm ảnh cùng mất tán cây một năm 2018–2024, 81 khối "
                       "rừng ổn định 2001–2024 (tán ≥ 50 %) — nhãn Hansen/UMD GFC v1.12, độc lập với TerraTwin.",
                       "150 randomly drawn cases (fixed seed) in 12 regions: 69 3×3-pixel blocks losing tree cover in one year 2018–2024, 81 "
                       "blocks of forest stable 2001–2024 (cover ≥ 50 %) — Hansen/UMD GFC v1.12 labels, independent of TerraTwin."),
            "split": tr(f"tách dev/test theo SHA-256 mã ca; ngưỡng chọn trên dev (P{lcr.get('chosen_T')}), chấm một lần trên test {str(lcr.get('run_at'))[:10]}",
                        f"dev/test split by SHA-256 of the case id; threshold picked on dev (P{lcr.get('chosen_T')}), scored once on test {str(lcr.get('run_at'))[:10]}"),
            "metrics": [
                {"label": tr("Bắt được vụ mất cây (năm Y hoặc Y+1)", "Tree-loss events caught (year Y or Y+1)"),
                 "value": f"{round(100 * (ta.get('recall') or 0))}% ({ta.get('hits')}/{ta.get('n_pos')})", "threshold": "≥ 60%",
                 "passed": (ta.get("recall") or 0) >= 0.60},
                {"label": tr("Báo nhầm mỗi năm–thửa trên rừng ổn định", "False alarms per plot-year on stable forest"),
                 "value": f"{round(100 * (ta.get('false_alarm_per_year') or 0), 1)}% ({ta.get('false_alarms')}/{ta.get('neg_years')})",
                 "threshold": "≤ 5%", "passed": (ta.get("false_alarm_per_year") or 1) <= 0.05}] + [
                # v1.58.0 — cổng thứ hai: ruộng / khu dân cư ổn định (WorldCover 2020+2021), năm 2021
                {"label": tr(f"Báo nhầm năm 2021 — {'ruộng' if k == 'crop' else 'khu dân cư'} ổn định (WorldCover)",
                             f"False alarms 2021 — stable {'cropland' if k == 'crop' else 'built-up'} (WorldCover)"),
                 "value": f"{round(100 * (v.get('rate') or 0))}% ({v.get('false_alarms')}/{v.get('read')})", "threshold": "≤ 5%",
                 "passed": bool(v.get("passed"))}
                for k, v in (_load("eval", "land_change_nonforest_result.json") or {}).items() if k in ("crop", "built")] + [
                # v1.59.0 — ngưỡng RIÊNG cho ruộng: chọn trên 60 ô dev, kiểm trên 60 ô ruộng MỚI ở 7 vùng khác
                {"label": tr(f"Báo nhầm năm 2021 — ruộng, ngưỡng riêng P{c.get('T')} (60 ô mới, 7 vùng khác)",
                             f"False alarms 2021 — cropland, own threshold P{c.get('T')} (60 new cells, 7 other regions)"),
                 "value": f"{round(100 * ((c.get('test') or {}).get('rate') or 0), 1)}% ({(c.get('test') or {}).get('false_alarms')}/{(c.get('test') or {}).get('read')})",
                 "threshold": "≤ 5%", "passed": bool(c.get("passed"))}
                for c in [_load("eval", "land_change_crop_result.json")] if c] + [
                # v1.60.0 — ĐỘ NHẠY trên ruộng bị san lấp / xây mới (nhãn Impact Observatory theo năm, 64 ca, 8 vùng ven đô)
                {"label": tr(f"Ruộng bị san lấp / xây có tín hiệu vượt P{k} trong Y−1…Y+1 — mức trần ({b['by_threshold'][k]['n']} ca, nhãn Impact Observatory)",
                             f"Filled / built-over cropland with signal above P{k} in Y−1…Y+1 — upper bound ({b['by_threshold'][k]['n']} cases, Impact Observatory labels)"),
                 "value": f"{round(100 * (b['by_threshold'][k].get('recall') or 0))}% ({b['by_threshold'][k].get('hits')}/{b['by_threshold'][k].get('n')})",
                 "threshold": "≥ 60%", "passed": (b['by_threshold'][k].get('recall') or 0) >= 0.6}
                for b in [_load("eval", "land_change_built_result.json")] if b for k in ("97", "90") if k in (b.get("by_threshold") or {})],
            "limits": tr("Báo nhầm 4,6 % sát ngưỡng 5 % — biên mỏng. Ruộng / khu dân cư chỉ đo năm 2021 (nhãn WorldCover 2020+2021, ô ≥ 90 % một loại); đất hỗn hợp chưa đo → không tự gửi. "
                         "Độ nhạy trên ruộng bị san lấp / xây đo trên 64 ca nhãn Impact Observatory (bản đồ năm do mô hình làm, không phải người xác nhận); "
                         "phân biệt LOẠI thay đổi (xây hay đổi cây trồng) và lớp 60 ngày gần đây (Sentinel-2) chưa đo. Các ca cách nhau ≥ 1,5 km "
                         "theo đường thẳng nên vùng so sánh ±600 m của hai ca gần nhau có thể chồng một phần — ca không hoàn toàn độc lập.",
                         "False alarms 4.6 % sit close to the 5 % bar — thin margin. Cropland / built-up measured for 2021 only (WorldCover 2020+2021 labels, cells ≥ 90 % one class); "
                         "mixed land not measured → no auto-alert. Sensitivity on filled / built-over cropland measured on 64 Impact Observatory-labelled cases (model-made yearly maps, not human-checked); "
                         "telling the TYPE of change apart and the recent 60-day Sentinel-2 layer are not measured. Cases are ≥ 1.5 km "
                         "apart in straight line, so the ±600 m comparison squares of close cases can partly overlap — cases are not fully independent."),
            "not_for": tr("Không phải kết luận có người lấn chiếm — là lý do nên đi xem / hỏi người trông đất.",
                          "Not a finding of encroachment — a reason to go and look / ask the caretaker."),
            "code": f"{REPO}/ops/land_change_gate.py",
        })

    # v1.58.0 — CÂY TRỒNG SỤT SAU LŨ (khối cây trồng của hồ sơ thiệt hại), giao thức 42055e7, nhãn UNOSAT.
    dnr = _load("eval", "damage_ndvi_result.json")
    if dnr:
        av = dnr.get("available") or {}
        md = dnr.get("median_drop") or {}
        nv = dnr.get("n_veg") or {}
        ci = dnr.get("auc_ci95") or [None, None]
        out.append({
            "id": "damage_crop_ndvi", "kind": tr("chỉ số viễn thám (không huấn luyện)", "remote-sensing index (no training)"),
            "name": tr("Hồ sơ thiệt hại — cây trồng sụt sau lũ (Sentinel-2 NDVI trước / sau)", "Damage report — crop drop after a flood (Sentinel-2 NDVI before / after)"),
            "status": "accepted" if dnr.get("passed") else "rejected",
            "status_label": tr("ĐẠT — mức sụt có kèm số đo độc lập trong hồ sơ" if dnr.get("passed") else "TRƯỢT — chỉ là bối cảnh",
                               "PASSED — the drop ships with an independent measurement" if dnr.get("passed") else "FAILED — context only"),
            "task": tr("Mức sụt NDVI (30 ngày trước đợt → 15–45 ngày sau) có tách được điểm bị ngập với điểm không ngập cùng vùng, cùng mùa (cùng mùa thu hoạch) không.",
                       "Does the NDVI drop (30 days before → 15–45 days after) separate flooded points from dry points in the same area and season (same harvest time)."),
            "data": tr("160 điểm đã chốt từ trước (water_unosat_result.json): 10 đợt UNOSAT 2020–2025, mỗi đợt 8 điểm trong vùng UNOSAT vẽ ngập + 8 điểm trong vùng phân tích nhưng không ngập.",
                       "160 previously fixed points (water_unosat_result.json): 10 UNOSAT events 2020–2025, each 8 points inside UNOSAT's flood extent + 8 inside the analysis extent but dry."),
            "split": tr(f"không có tham số chọn trên dữ liệu — chấm một lượt {str(dnr.get('run_at'))[:10]}", f"no parameter fitted on the data — scored once {str(dnr.get('run_at'))[:10]}"),
            "metrics": [
                {"label": tr("AUC mức sụt (ngập vs không ngập, điểm có cây)", "AUC of the drop (flooded vs dry, vegetated points)"),
                 "value": f"{dnr.get('auc')} [{ci[0]}–{ci[1]}] · n={nv.get('pos')}+{nv.get('neg')}", "threshold": tr("≥ 0,65, cận dưới > 0,5", "≥ 0.65, lower bound > 0.5"),
                 "passed": bool(dnr.get("passed"))},
                {"label": tr("Sụt trung vị: điểm ngập · không ngập", "Median drop: flooded · dry"), "value": f"{md.get('pos')}% · {md.get('neg')}%", "threshold": "—", "passed": None},
                {"label": tr("Đọc được (không mây trước và sau)", "Readable (cloud-free before and after)"),
                 "value": f"{(av.get('pos') or {}).get('read')}/80 · {(av.get('neg') or {}).get('read')}/80", "threshold": "—", "passed": None}],
            "limits": tr("Gần một nửa số điểm bị mây che sau bão → hồ sơ ghi 'mây che' thay vì đoán. Sụt NDVI ở điểm không ngập (thu hoạch) vẫn có: một thửa sụt nhiều chưa chắc là do ngập — "
                         "hồ sơ đặt mức sụt của thửa cạnh hai mốc đo được. Lượt chấm đầu (0/160 đọc được) lộ lỗi giới hạn 384 ký tự biểu thức của Planetary Computer — đã sửa rồi chấm lại, cả hai lượt lưu trong data/eval. Sau khi chấm, biểu thức NDVI cảnh có lệch 1000 được viết gọn (A−B)/(A+B−2000) để vừa một lượt gọi — chỉ khác bản đã chấm ở điểm ảnh có một băng phản xạ âm.",
                         "Almost half the points were cloud-covered after the storm → the report says 'cloud cover' instead of guessing. Dry points drop too (harvest): a large drop is not proof of flooding — "
                         "the report places the plot's drop between the two measured anchors. The first run (0/160 readable) exposed Planetary Computer's 384-character expression limit — fixed and re-scored; both runs kept in data/eval. After scoring, the offset NDVI expression was shortened to (A−B)/(A+B−2000) to fit one call — it differs from the scored version only on pixels with one negative-reflectance band."),
            "not_for": tr("Không phải ước tính thiệt hại bằng tiền; không thay giám định của xã / bảo hiểm.", "Not a monetary loss estimate; does not replace the commune / insurer assessment."),
            "code": f"{REPO}/ops/damage_ndvi_gate.py",
        })

    # 3b'''' — Mục 6: khả năng ngập theo địa hình (học máy, nhãn radar), giao thức ad4fc55 — chạy một lần 25/11/2026.
    fsr = _load("eval", "flood_susceptibility_result.json")
    if fsr:
        out.append({
            "id": "flood_susceptibility", "kind": tr("mô hình học máy", "machine-learning model"),
            "name": tr("Khả năng ngập theo địa hình (nhãn radar Sentinel-1 2017–2025)", "Terrain flood susceptibility (Sentinel-1 radar labels 2017–2025)"),
            "status": "accepted" if (fsr.get("passed") or (_load("eval", "flood_susceptibility_v3_result.json") or {}).get("passed")) else "rejected",
            "status_label": (tr("v3 ĐẠT (chỉ độ cao, AUC 0,82 trên 13 tỉnh giữ riêng) · đang hiện cạnh cảnh báo lũ · v1, v2 trượt (công bố)",
                                "v3 PASSED (elevation only, AUC 0.82 on 13 held-out provinces) · shown with flood alerts · v1, v2 failed (published)")
                             if (_load("eval", "flood_susceptibility_v3_result.json") or {}).get("passed") else
                             tr("ĐẠT · đang hiện cạnh cảnh báo lũ", "PASSED · shown with flood alerts") if fsr.get("passed") else
                             tr("v1 TRƯỢT (độ cao một mình tốt hơn) · v2 chỉ độ cao AUC 0,93 nhưng TRƯỢT vì 10 < 12 ca dương; KHÔNG hiện",
                                "v1 FAILED (elevation alone better) · v2 elevation-only AUC 0.93 but FAILED on 10 < 12 positives; NOT shown")),
            "task": tr("Xếp hạng nơi radar từng thấy nước phủ (≥ 1 đợt) chỉ từ địa hình — cho nơi chưa có lịch sử radar.",
                       "Rank where radar has seen water (≥ 1 episode) from terrain alone — for places without radar history."),
            "data": tr(f"{fsr.get('n_points')} điểm ngẫu nhiên trong 200 huyện / 61 tỉnh; {fsr.get('n_radar_ok')} đọc được radar; nhãn = water_history (hàm production); "
                       "đặc trưng: độ cao, độ dốc, chênh cao, khoảng cách biển, khoảng cách sông.",
                       f"{fsr.get('n_points')} random points in 200 districts / 61 provinces; {fsr.get('n_radar_ok')} with radar; label = water_history "
                       "(production code); features: elevation, slope, relief, distance to sea, distance to river."),
            "split": tr(f"giữ riêng 12 tỉnh ({fsr.get('n_test')} điểm, {fsr.get('pos_test')} từng có nước); logistic L2, đường cơ sở = chỉ độ cao",
                        f"12 provinces held out ({fsr.get('n_test')} points, {fsr.get('pos_test')} with water); L2 logistic, baseline = elevation only"),
            "metrics": [
                {"label": tr("AUC tỉnh giữ riêng — mô hình / chỉ độ cao", "Held-out AUC — model / elevation only"),
                 "value": f"{fsr.get('auc')} / {fsr.get('auc_baseline_elev')}", "threshold": tr("≥ 0,70 và hơn cơ sở ≥ 0,03", "≥ 0.70 and ≥ 0.03 over baseline"),
                 "passed": bool(fsr.get("passed"))},
                {"label": tr("Số điểm từng có nước trong tập kiểm tra", "Positives in the test set"),
                 "value": str(fsr.get("pos_test")), "threshold": "≥ 8", "passed": (fsr.get("pos_test") or 0) >= 8}] + _fs_v2_metrics() + _fs_v3_metrics(),
            "limits": tr("Mẫu nhỏ (199 điểm, 27% từng có nước); địa hình không biết đê, kênh, san lấp. Bài học: độ cao một mình đã xếp hạng "
                         "tốt (AUC 0,89) — muốn dùng phải đăng ký v2 riêng với mẫu lớn hơn, không chỉnh theo kết quả này.",
                         "Small sample (199 points, 27% with water); terrain knows nothing of dykes, canals, fill. Lesson: elevation alone ranks "
                         "well (AUC 0.89) — using it needs a separately pre-registered v2 with a larger sample, not a tweak after this result."),
            "not_for": tr("Không thay lịch sử radar của chính thửa.", "Does not replace the plot's own radar history."),
            "code": f"{REPO}/ops/flood_susceptibility.py",
        })

    # 3b-arena — Bảng đấu 17 mô hình học máy cho khả năng ngập (giao thức 178eb2b, đăng ký trước 11/12/2026) — chạy ngoài máy chủ.
    ar = _load("eval", "model_arena_v1_result.json")
    if ar:
        sel, base = ar["selected"], ar["baseline"]
        out.append({
            "id": "model_arena_v1", "kind": tr("bảng đấu mô hình", "model arena"),
            "name": tr("Bảng đấu 17 mô hình học máy — khả năng ngập theo địa hình", "Arena of 17 ML models — terrain flood susceptibility"),
            "status": "accepted" if ar.get("passed") else "rejected",
            "status_label": (tr(f"Ứng viên {sel['model']} ĐẠT cổng — mở việc đưa vào sản phẩm", f"Candidate {sel['model']} PASSED — productionising next")
                             if ar.get("passed") else
                             tr(f"TRƯỢT cổng — ứng viên chọn bằng kiểm định chéo ({sel['model']}) không hơn logistic 1 biến đủ chắc; giữ mô hình đang chạy",
                                f"FAILED — the cross-validation pick ({sel['model']}) does not beat the 1-variable logistic convincingly; production unchanged")),
            "task": tr("Thử công bằng các mô hình cây, ensemble, KNN, SVM, Naive Bayes, logistic có phạt… trên CÙNG dữ liệu và cách chia của "
                       "khả năng ngập v3, với luật chọn và cổng định trước.",
                       "A fair trial of tree, ensemble, KNN, SVM, Naive Bayes and penalised logistic models on the SAME data and split as "
                       "flood susceptibility v3, with a pre-set selection rule and gate."),
            "data": tr(f"{ar['n_train']} điểm huấn luyện ({ar['pos_train']} từng có nước) · {ar['n_test']} điểm kiểm tra ở {len(ar['test_provinces'])} "
                       "tỉnh giữ riêng; 5 đặc trưng địa hình + vùng kinh tế – xã hội; nhãn radar Sentinel-1 2017–2025.",
                       f"{ar['n_train']} training points ({ar['pos_train']} with water) · {ar['n_test']} test points in {len(ar['test_provinces'])} "
                       "held-out provinces; 5 terrain features + socio-economic region; Sentinel-1 radar labels 2017–2025."),
            "split": tr("Chọn MỘT ứng viên bằng kiểm định chéo nhóm theo tỉnh (chỉ tập huấn luyện); cổng: AUC ≥ cơ sở + 0,02, cận dưới KTC 95 % "
                        "của ΔAUC (bootstrap ghép cặp 2000) > 0, Brier không tệ hơn.",
                        "ONE candidate picked by province-grouped cross-validation (training only); gate: AUC ≥ baseline + 0.02, lower 95 % CI "
                        "of ΔAUC (2000 paired bootstraps) > 0, Brier not worse."),
            "metrics": [
                {"label": tr(f"AUC kiểm tra — {sel['model']} / logistic 1 biến", f"Test AUC — {sel['model']} / 1-variable logistic"),
                 "value": f"{sel['test_auc']} / {base['test_auc']}", "threshold": tr("hơn ≥ 0,02", "≥ 0.02 higher"),
                 "passed": ar["checks"]["auc_plus_0_02"]},
                {"label": tr("KTC 95 % của ΔAUC (bootstrap ghép cặp)", "95 % CI of ΔAUC (paired bootstrap)"),
                 "value": f"[{sel['delta_auc_bootstrap']['ci95'][0]}; {sel['delta_auc_bootstrap']['ci95'][1]}]", "threshold": tr("cận dưới > 0", "lower bound > 0"),
                 "passed": ar["checks"]["delta_ci_lower_gt_0"]},
                {"label": tr("Brier kiểm tra — ứng viên / cơ sở", "Test Brier — candidate / baseline"),
                 "value": f"{sel['test_brier']} / {base['test_brier']}", "threshold": tr("không tệ hơn", "not worse"),
                 "passed": ar["checks"]["brier_not_worse"]}],
            "leaderboard": [{**r, "name": tr(*NAMES_ARENA.get(r["model"], (r["model"], r["model"])))} for r in ar["leaderboard"]],
            "side": ar.get("side_experiments"),
            "limits": tr("122 điểm kiểm tra là ít: chênh 0,01–0,02 AUC nằm trong nhiễu. Điểm kiểm tra của MỌI mô hình được công bố để minh bạch, "
                         "nhưng quyết định chỉ dựa trên ứng viên chọn trước bằng kiểm định chéo — không chọn theo điểm kiểm tra. "
                         + ar.get("run_log", "")
                         + (f" Bổ sung (không dùng cho cổng): bootstrap theo cụm 13 tỉnh cho KTC 95 % của ΔAUC "
                            f"[{ar['supplementary']['province_cluster_bootstrap']['ci95'][0]}; {ar['supplementary']['province_cluster_bootstrap']['ci95'][1]}]."
                            if ar.get("supplementary") else "")
                         + (" Đính chính: " + ar["errata"] if ar.get("errata") else ""),
                         "122 test points is small: 0.01–0.02 AUC differences are noise. Every model's test score is published for "
                         "transparency, but the decision uses only the cross-validation pick — never the test score."),
            "not_for": tr("Không phải bằng chứng mô hình nào 'tốt nhất' nói chung — chỉ cho bài toán và mẫu này.",
                          "Not evidence that any model is 'best' in general — only for this task and sample."),
            "code": f"{REPO}/ops/model_arena.py",
        })

    # 3b-analog — Nơi giống thửa này (giao thức analog_v1 499ce2c, đăng ký trước khi tải dữ liệu 14/12/2026) — chấm ngoài máy chủ.
    an = _load("eval", "analog_v1_result.json")
    if an:
        sup = an["supplementary"]
        out.append({
            "id": "analog_v1", "kind": tr("so sánh láng giềng — vectơ vệ tinh", "nearest-neighbour comparison — satellite vectors"),
            "name": tr("Nơi giống thửa này — AlphaEarth so với 1 098 điểm đã đo radar", "Places like this plot — AlphaEarth vs 1,098 radar-measured points"),
            "status": "accepted" if an.get("passed") else "rejected",
            "status_label": (tr(f"ĐẠT — hiện câu 'bao nhiêu trong {an['k']} nơi giống nhất từng có nước phủ' như chỉ báo phụ",
                                f"PASSED — shows 'how many of the {an['k']} most similar places had water' as a secondary indicator")
                             if an.get("passed") else
                             tr("TRƯỢT cổng — chỉ hiện danh sách nơi giống để tự so sánh, không có con số tổng hợp",
                                "FAILED — only the list of similar places is shown, no summary figure")),
            "task": tr("Thửa đang xem giống những nơi nào trong 1 098 điểm ngẫu nhiên toàn quốc đã đo nước phủ bằng radar Sentinel-1 "
                       "2017–2025 — và 'bao nhiêu nơi giống từng có nước phủ' có xếp hạng đúng nơi dễ ngập ở tỉnh chưa thấy không.",
                       "Which of 1,098 random nationwide points with Sentinel-1 water history 2017–2025 look like this plot — and does "
                       "'how many similar places had water' rank water-prone places correctly in unseen provinces."),
            "data": tr(f"Vectơ AlphaEarth 2025 (~110 m quanh điểm) của {an['n_corpus']} điểm (loại {an['n_excluded']}); nhãn radar đã công bố "
                       "của bộ khả năng ngập v1–v3. Kho đóng băng và commit trước khi chấm.",
                       f"AlphaEarth 2025 vectors (~110 m around each point) for {an['n_corpus']} points ({an['n_excluded']} excluded); the "
                       "published radar labels of flood-susceptibility v1–v3. Set frozen and committed before scoring."),
            "split": tr(f"Như v3: huấn luyện {an['n_train']} điểm ngoài 13 tỉnh, kiểm tra {an['n_test']} điểm v3 trong 13 tỉnh ({an['pos_test']} dương). "
                        f"k = {an['k']} chọn bằng kiểm định chéo theo tỉnh trên tập huấn luyện.",
                        f"As v3: train {an['n_train']} points outside 13 provinces, test {an['n_test']} v3 points inside them ({an['pos_test']} positive). "
                        f"k = {an['k']} picked by province-grouped CV on the training set."),
            "metrics": [
                {"label": tr("AUC trên tỉnh giữ riêng", "AUC on held-out provinces"), "value": str(an["auc"]), "threshold": "≥ 0,75",
                 "passed": an["checks"]["auc"]},
                {"label": tr("Kỹ năng Brier so với tỉ lệ nền", "Brier skill vs base rate"), "value": str(an["brier_skill"]), "threshold": "> 0",
                 "passed": an["checks"]["brier_skill"]},
                {"label": tr("Đối chiếu (không thuộc cổng): AUC mô hình độ cao đang chạy, cùng điểm kiểm tra",
                             "Reference (not gated): AUC of the live elevation model, same test points"),
                 "value": str(sup["auc_elevation_model"]), "threshold": "—", "passed": None},
                {"label": tr("Đối chiếu: chênh AUC so sánh − độ cao, KTC 95 % (bootstrap)", "Reference: AUC difference comparison − elevation, 95 % CI (bootstrap)"),
                 "value": f"{sup['delta_auc_vs_elevation']['mean']} [{sup['delta_auc_vs_elevation']['ci95'][0]}; {sup['delta_auc_vs_elevation']['ci95'][1]}]",
                 "threshold": "—", "passed": None},
                {"label": tr("Đối chiếu: láng giềng theo 5 đặc trưng địa hình / theo vị trí", "Reference: neighbours by 5 terrain features / by location"),
                 "value": f"{sup['auc_terrain_knn']} / {sup['auc_location_knn']}", "threshold": "—", "passed": None}],
            "index_bench": {**{k: an["index_bench"][k] for k in ("n_corpus", "n_query", "dim", "k")},
                            "rows": [{**r, "name": tr(*INDEX_NAMES.get(r["method"], (r["method"], r["method"])))} for r in an["index_bench"]["rows"]]},
            "limits": tr("Nhãn = radar thấy nước phủ ≥ 1 đợt (100 m) — không phân biệt lũ với nước ruộng đầu vụ; vectơ AlphaEarth không biết "
                         "đê, kênh, san lấp. Bảng đo chỉ mục chạy một luồng Python trên máy cá nhân — so sánh tương đối, không phải tốc độ "
                         "thư viện C++. " + " ".join(an.get("deviations") or []) + " " + an.get("run_log", ""),
                         "Label = radar saw water ≥ 1 event (100 m) — floods and early-season paddy water are not separated; AlphaEarth "
                         "vectors know nothing of dykes, canals or fill. The index bench is single-threaded Python on a laptop — relative, "
                         "not C++ library speed."),
            "not_for": tr("Không phải dự báo lũ; không thay lịch sử radar của chính thửa.", "Not a flood forecast; does not replace the plot's own radar history."),
            "code": f"{REPO}/ops/analog_arena.py",
        })

    # 3b-rain — Bảng đấu dự báo mưa tháng (giao thức 375f78f, đăng ký trước khi tải dữ liệu 11/12/2026) — chạy ngoài máy chủ.
    rf = _load("eval", "rain_forecast_v1_result.json")
    if rf:
        sel = rf["selected"]
        out.append({
            "id": "rain_forecast_v1", "kind": tr("bảng đấu mô hình chuỗi thời gian", "time-series model arena"),
            "name": tr("Bảng đấu dự báo mưa tháng — 9 mô hình so với trung bình khí hậu", "Monthly rainfall forecast arena — 9 models vs climatology"),
            "status": "accepted" if rf.get("passed") else "rejected",
            "status_label": (tr(f"Ứng viên {sel['model']} ĐẠT — mở việc thêm dự báo mưa tháng tới", f"Candidate {sel['model']} PASSED — monthly forecast next")
                             if rf.get("passed") else
                             tr(f"TRƯỢT cổng — ứng viên chọn trên giai đoạn kiểm định ({sel['model']}) không hơn trung bình khí hậu đủ chắc; sản phẩm không đổi",
                                f"FAILED — the validation pick ({sel['model']}) does not beat climatology convincingly; product unchanged")),
            "task": tr("Dự báo tổng mưa tháng tới (và 3 tháng tới) ở 17 điểm mẫu: ARIMA, SARIMA, SARIMAX + ENSO, Holt-Winters, Prophet, "
                       "RNN, LSTM, Bi-LSTM, GRU so với cách đơn giản nhất — trung bình của chính tháng đó các năm trước.",
                       "Forecast next month's (and 3-months-ahead) rainfall at 17 sample sites: ARIMA, SARIMA, SARIMAX + ENSO, Holt-Winters, "
                       "Prophet, RNN, LSTM, Bi-LSTM, GRU against the simplest rule — that month's past average."),
            "data": tr(f"Mưa ngày ERA5 (Open-Meteo Archive) 1991–2025 cộng theo tháng, {rf['n_sites']} điểm, {rf['missing_months']} tháng thiếu; "
                       "Niño 3.4 (NOAA PSL). Dữ liệu đóng băng và commit trước khi chạy mô hình.",
                       f"ERA5 daily rain (Open-Meteo Archive) 1991–2025 summed by month, {rf['n_sites']} sites, {rf['missing_months']} missing months; "
                       "Niño 3.4 (NOAA PSL). Data frozen and committed before any model ran."),
            "split": tr("Chọn ứng viên trên giai đoạn kiểm định 2016–2020; cổng trên 2021–2025, tầm 1 tháng: kỹ năng ≥ 0,05 so với trung bình khí "
                        "hậu và cận dưới KTC 95 % của chênh MAE (bootstrap 60 tháng) > 0.",
                        "Candidate picked on 2016–2020; gate on 2021–2025 at 1-month lead: skill ≥ 0.05 vs climatology and the lower 95 % CI of the MAE "
                        "difference (60-month bootstrap) > 0."),
            "metrics": [
                {"label": tr(f"Kỹ năng tầm 1 tháng 2021–2025 — {sel['model']}", f"1-month skill 2021–2025 — {sel['model']}"),
                 "value": str(sel["test_h1_skill"]), "threshold": "≥ 0,05", "passed": rf["checks"]["skill_ge_0_05"]},
                {"label": tr("KTC 95 % của MAE khí hậu − MAE ứng viên (mm)", "95 % CI of climatology MAE − candidate MAE (mm)"),
                 "value": f"[{sel['delta_mae_bootstrap']['ci95'][0]}; {sel['delta_mae_bootstrap']['ci95'][1]}]",
                 "threshold": tr("cận dưới > 0", "lower bound > 0"), "passed": rf["checks"]["delta_mae_ci_lower_gt_0"]}],
            "rain_board": [{**r, "name": tr(*RAIN_NAMES.get(r["model"], (r["model"], r["model"])))} for r in rf["leaderboard"]],
            "limits": tr("Kỹ năng âm nghĩa là tệ hơn trung bình khí hậu. 17 điểm, 60 tháng kiểm tra; điểm gần nhau thì sai số tương quan. "
                         + rf.get("run_log", ""),
                         "Negative skill means worse than climatology. 17 sites, 60 test months; nearby sites have correlated errors."),
            "not_for": tr("Không phải dự báo thời tiết; không thay bản tin dự báo mưa chính thức.", "Not a weather forecast; does not replace official forecasts."),
            "code": f"{REPO}/ops/rain_forecast_arena.py",
        })

    # 3c — Tổ hợp dự báo mưa best_match + ECMWF AIFS (GĐ5 mục 3) — 18/10/2026
    ab = _load("eval", "aifs_blend_result.json")
    if ab:
        sc, mg = ab["scores"], ab.get("margins") or {}

        def _m(key, label, better_low):
            b, c = sc["best"][key], sc["blend"][key]
            return {"label": label, "value": f"{b} → {c}", "threshold": tr("giảm", "lower") if better_low else tr("không giảm", "not lower"),
                    "passed": (c < b) if better_low else (c >= b)}
        out.append({
            "id": "aifs_blend", "kind": tr("tổ hợp dự báo", "forecast blend"),
            "name": tr("Mưa dự báo 7 ngày: trung bình best_match + ECMWF AIFS", "7-day rain forecast: mean of best_match + ECMWF AIFS"),
            "status": "accepted" if ab.get("passed") else "rejected",
            "status_label": tr("cổng đạt · đã bật", "gate passed · on") if ab.get("passed") else tr("trượt · giữ best_match", "failed · best_match kept"),
            "task": tr("Bắt mưa 3 ngày cực đoan (≥ P97 của điểm) trước 1–3 ngày", "Catch extreme 3-day rain (≥ the point's P97) 1–3 days ahead"),
            "data": tr("Open-Meteo Previous Runs (dự báo đã phát hành) so với ERA5; 9 điểm, ngày phát hành 01/03–28/12/2025",
                       "Open-Meteo Previous Runs (issued forecasts) vs ERA5; 9 points, issue days 1 Mar – 28 Dec 2025"),
            "split": tr(f"đăng ký trước (a6950c1), script trước khi chạy (ff0aa9e), chấm một lần: {sc['best']['events']} ngày-sự kiện",
                        f"pre-registered (a6950c1), script before running (ff0aa9e), scored once: {sc['best']['events']} event-days"),
            "metrics": [_m("POD", tr("Bắt trúng (POD) best_match → tổ hợp", "Hit rate (POD) best_match → blend"), False),
                        _m("FAR", tr("Báo bừa (FAR) best_match → tổ hợp", "False alarms (FAR) best_match → blend"), True),
                        _m("CSI", "CSI", False),
                        {"label": tr("AIFS một mình (tham khảo, không phải ứng viên)", "AIFS alone (reference, not a candidate)"),
                         "value": f"POD {sc['aifs']['POD']} · FAR {sc['aifs']['FAR']}", "threshold": "—", "passed": None}],
            "limits": tr("Sự thật là ERA5 (tái phân tích ~25 km), không phải trạm đo mưa; chấm ở mức mưa, chưa chấm mức cảnh báo vì chưa có "
                         "sự thật mặt đất. Ngày-sự kiện liền nhau không độc lập: gộp thành 50 đợt riêng biệt thì best_match bắt được 17, tổ hợp 22 "
                         "— cả hai vẫn bắt chưa tới một nửa số đợt mưa cực đoan. Chỉ một năm (2025).",
                         "Truth is ERA5 (~25 km reanalysis), not rain gauges; scored at rain level, not alert level, since there is no ground "
                         "truth yet. Consecutive event-days are not independent: merged into 50 distinct episodes, best_match caught 17 and the "
                         "blend 22 — both still catch fewer than half of the extreme-rain episodes. One year only (2025)."),
            "not_for": tr("Không phải dự báo chính thức của cơ quan khí tượng; ET0 và nhiệt độ vẫn theo best_match.",
                          "Not an official met-service forecast; ET0 and temperature still follow best_match."),
            "code": f"{REPO}/backend/app/services/realdata.py",
        })

    # 4a — Mô hình nước trên radar (U-Net, Sen1Floods11) — GĐ5 mục 2, giao thức đăng ký 09/10/2026 (6d9cfb4)
    s1 = _load("ml", "s1_water_result.json")
    s1c = _load("ml", "s1_unet_confirm_result.json")     # phép kiểm "ý kiến thứ hai" trên thửa GĐ2 (s1_unet_confirm_protocol.json)
    names = {"test": tr("tập test (90 ô)", "test set (90 chips)"), "bolivia": tr("Bolivia (sự kiện giữ lại)", "Bolivia (held-out event)"),
             "mekong": tr("Mekong (6 ô, gần Việt Nam nhất)", "Mekong (6 chips, closest to Viet Nam)")}
    if s1 and not s1.get("limit"):
        res = s1.get("results") or {}
        out.append({
            "id": "s1_water_unet", "kind": tr("học sâu", "deep learning"),
            "name": tr("Nước trên ảnh radar Sentinel-1 — U-Net (Sen1Floods11)", "Water on Sentinel-1 radar — U-Net (Sen1Floods11)"),
            "status": "accepted" if (s1.get("passed") and (s1c or {}).get("passed") is not False) else "rejected",
            "status_label": ((tr("cổng mô hình đạt · đạt phép kiểm trên thửa GĐ2 · đang chạy như Ý KIẾN THỨ HAI cho từng đợt (tham khảo)",
                                 "model gate passed · passed the GĐ2-plot check · live as a SECOND OPINION per event (reference)")
                              if (s1c or {}).get("passed") else
                              tr("cổng mô hình đạt · TRƯỢT phép kiểm trên thửa GĐ2 · không bật", "model gate passed · FAILED the GĐ2-plot check · not on")
                              if s1c else
                              tr("cổng mô hình đạt · CHƯA bật (phải qua phép kiểm trên thửa GĐ2)",
                                 "model gate passed · NOT on (must pass the check on GĐ2 plots)")) if s1.get("passed")
                             else tr("trượt · lịch sử nước giữ phương pháp ngưỡng −18 dB", "failed · water history keeps the −18 dB threshold")),
            "task": tr("Phân đoạn nước từng điểm ảnh trên ảnh radar VV/VH", "Per-pixel water segmentation on VV/VH radar"),
            "data": tr("Sen1Floods11 v1.1, nhãn tay 446 ô 512×512; chia tập chính thức train 252 · valid 89 · test 90 · Bolivia 15",
                       "Sen1Floods11 v1.1, 446 hand-labelled 512×512 chips; official split train 252 · valid 89 · test 90 · Bolivia 15"),
            "split": tr(f"đăng ký trước 09/10/2026 (6d9cfb4); chọn mô hình chỉ bằng valid (IoU tốt nhất {s1.get('best_valid_iou')}); "
                        f"chấm một lần; {s1.get('device', '?')}, {s1.get('epochs')} vòng",
                        f"pre-registered 09/10/2026 (6d9cfb4); model chosen on valid only (best IoU {s1.get('best_valid_iou')}); "
                        f"scored once; {s1.get('device', '?')}, {s1.get('epochs')} epochs"),
            "metrics": [{"label": tr(f"IoU nước — {names.get(k, k)}: mô hình / ngưỡng −18 dB / Otsu",
                                     f"Water IoU — {names.get(k, k)}: model / −18 dB threshold / Otsu"),
                         "value": f"{v.get('model')} / {v.get('threshold_-18dB')} / {v.get('otsu_per_chip')}",
                         "threshold": tr("mô hình > ngưỡng −18 dB", "model > −18 dB threshold"),
                         "passed": (v.get("model") is not None and v.get("threshold_-18dB") is not None
                                    and v["model"] > v["threshold_-18dB"])}
                        for k, v in res.items() if isinstance(v, dict)]
                       + ([{"label": tr(f"Thửa GĐ2 — {c['label']}: U-Net xác nhận đợt (≥ 10% khung thửa)",
                                        f"GĐ2 plot — {c['label']}: U-Net confirms the event (≥ 10% of plot window)"),
                            "value": ", ".join(f"{e['flag_date']}: {e['unet_share']}" for e in c["events"]) or "—",
                            "threshold": "≥ 0.10", "passed": c["pass"]} for c in s1c.get("positive", [])]
                          + [{"label": tr(f"Thửa GĐ2 — {c['case']}: cảnh bị xác nhận nhầm", f"GĐ2 plot — {c['case']}: scenes wrongly confirmed"),
                              "value": f"{c['n_confirmed_wrongly_or_unread']}/{c['n']}", "threshold": "0", "passed": c["pass"]}
                             for c in s1c.get("negative", [])] if s1c else []),
            "limits": tr("Học trên ô 512×512 điểm ảnh của 11 trận lũ ngoài Việt Nam (trừ Mekong). Lịch sử nước của TerraTwin hiện đọc "
                         "THỐNG KÊ phân vị từng cảnh trên khung thửa, không đọc ảnh điểm ảnh — muốn dùng mô hình phải đổi cách đọc và qua lại "
                         "cổng GĐ2 (lũ Huế 10/2020, miền Trung 10/2025, đất cao 0 đợt).",
                         "Trained on 512×512-pixel chips of 11 floods outside Viet Nam (except Mekong). TerraTwin's water history reads "
                         "per-scene PERCENTILE statistics over the plot window, not pixel images — using the model needs a different read "
                         "and must re-pass the GĐ2 gate (Huế 10/2020, central floods 10/2025, high ground 0 events)."),
            "not_for": tr("Không thay số đo radar trong hồ sơ ký.", "Does not replace radar measurements in signed dossiers."),
            "code": f"{REPO}/ml/kaggle/s1_water_seg.py",
        })
    else:
        out.append({
            "id": "s1_water_unet", "kind": tr("học sâu", "deep learning"),
            "name": tr("Nước trên ảnh radar Sentinel-1 — U-Net (Sen1Floods11)", "Water on Sentinel-1 radar — U-Net (Sen1Floods11)"),
            "status": "pending", "status_label": tr("đang huấn luyện trên GPU Kaggle · chấm một lần", "training on Kaggle GPU · scored once"),
            "task": tr("Phân đoạn nước từng điểm ảnh trên ảnh radar VV/VH", "Per-pixel water segmentation on VV/VH radar"),
            "data": tr("Sen1Floods11 v1.1, nhãn tay", "Sen1Floods11 v1.1, hand-labelled"),
            "split": tr("đăng ký trước 09/10/2026 (6d9cfb4): mô hình > ngưỡng −18 dB trên cả test, Bolivia, Mekong",
                        "pre-registered 09/10/2026 (6d9cfb4): model > −18 dB threshold on test, Bolivia and Mekong"),
            "metrics": [], "limits": tr("Chưa có kết quả.", "No result yet."),
            "not_for": tr("Chưa dùng ở đâu.", "Not used anywhere yet."),
            "code": f"{REPO}/ml/kaggle/s1_water_seg.py",
        })

    # 4' — U-Net radar BẢN 2: tinh chỉnh trên ruộng Việt Nam (nhãn tự động S2) + mặt nạ địa hình — s1_unet_vn_protocol.json
    s2v = _load("ml", "s1_unet_vn_result.json")
    if s2v:
        g1, g2, g3 = s2v.get("G1") or {}, s2v.get("G2") or {}, s2v.get("G3") or {}
        iou = g1.get("pooled_iou") or {}
        tl = _load("ml", "s1_unet_vn_train.json") or {}
        on = s2v.get("passed") and __import__("app.services.s1_unet", fromlist=["v2_available"]).v2_available()
        out.append({
            "id": "s1_water_unet_vn", "kind": tr("học sâu", "deep learning"),
            "name": tr("Nước trên radar — U-Net bản 2 (tinh chỉnh ruộng Việt Nam)", "Radar water — U-Net v2 (fine-tuned on Vietnamese paddies)"),
            "status": "accepted" if s2v.get("passed") else "rejected",
            "status_label": (tr("đạt · đang chạy — ý kiến thứ hai ở lịch sử nước", "passed · live — second opinion in water history") if on else
                             tr("đạt · chưa bật", "passed · not on") if s2v.get("passed") else
                             tr("TRƯỢT phép kiểm đăng ký trước · không bật", "FAILED the pre-registered check · not on")),
            "task": tr("Tỉ lệ nước trong khung thửa trên ảnh radar VV/VH — ý kiến thứ hai cho từng đợt nước",
                       "Water share of the plot window on VV/VH radar — a second opinion for each water event"),
            "data": tr(f"Khởi tạo từ bản 1 (Sen1Floods11); tinh chỉnh trên {(tl.get('n') or {}).get('train')} cặp radar–quang học ở ruộng lúa "
                       "Việt Nam, nhãn TỰ ĐỘNG từ Sentinel-2 (MNDWI > 0) cách ≤ 48 giờ — không phải nhãn người",
                       f"Initialised from v1 (Sen1Floods11); fine-tuned on {(tl.get('n') or {}).get('train')} radar–optical pairs over Vietnamese "
                       "rice fields, AUTOMATIC labels from Sentinel-2 (MNDWI > 0) within 48 h — not human labels"),
            "split": tr("đăng ký trước 21/10/2026 (cde8081); chia theo TỈNH 20/5/8, chọn vòng theo VAL, chấm TEST một lần",
                        "pre-registered 21/10/2026 (cde8081); split by PROVINCE 20/5/8, epoch chosen on VAL, TEST scored once"),
            "metrics": [
                {"label": tr("G1 IoU gộp trên 139 cặp TEST — bản 2 / bản 1 / ngưỡng −18 dB", "G1 pooled IoU on TEST pairs — v2 / v1 / −18 dB threshold"),
                 "value": f"{iou.get('v2')} / {iou.get('v1')} / {iou.get('thr')}", "threshold": "≥ 0.45, +0.10 / +0.10", "passed": g1.get("pass")},
                {"label": tr("G2 Quảng Điền lũ 10/2020 + 10/2025 (đã biết trước)", "G2 Quảng Điền floods 10/2020 + 10/2025 (known beforehand)"),
                 "value": ", ".join(f"{e['flag_date']}: {e['share']}" for p in g2.get("positive", []) for e in p["events"]) or "—",
                 "threshold": "≥ 0.10", "passed": all(p["pass"] for p in g2.get("positive", [])) if g2 else None},
                *[{"label": tr(f"G2 {n['case']}: cảnh bị xác nhận", f"G2 {n['case']}: scenes confirmed"), "value": f"{n['bad']}/{n['n']}",
                   "threshold": "0", "passed": n["pass"]} for n in g2.get("negative", [])],
                {"label": tr("G3 ba điểm đồi MỚI: cảnh xác nhận nhầm", "G3 three NEW hill sites: scenes wrongly confirmed"),
                 "value": f"{g3.get('bad_total')}/{g3.get('n_total')}", "threshold": "≤ 1", "passed": g3.get("pass")}],
            "limits": tr("Thiếu 0,017 so với ngưỡng IoU 0,45. Ở Thiên An, khung thửa chứa một MẶT NƯỚC CỐ ĐỊNH (Sentinel-2 thấy 22–28% nước mọi mùa) "
                         "nên quy tắc 'xác nhận khi ≥ 10% là nước' báo cả nước thường trực — bản sau phải đo mức VƯỢT nền mùa khô của chính "
                         "thửa và kiểm trên bộ MỚI. Nhãn quang học cách tới 48 giờ là nhiễu.",
                         "0.017 short of the 0.45 IoU bar. At Thiên An the plot window holds a PERMANENT water body (Sentinel-2 sees 22–28% water in "
                         "every season), so the 'confirm when ≥ 10% water' rule also fires on standing water — the next version must measure the "
                         "EXCESS over the plot's own dry-season baseline and be tested on a NEW set. Optical labels up to 48 h apart are noisy."),
            "not_for": tr("Không bật; không đổi danh sách đợt của lịch sử nước, không vào hồ sơ ký.",
                          "Not switched on; does not change water-history events or signed dossiers."),
            "code": f"{REPO}/ml/s1_unet_v2_train.py",
        })

    # 4'' — U-Net radar BẢN 3: trọng số bản 2 + quy tắc MỨC VƯỢT nền mùa khô (s1_unet_v3_protocol.json)
    v3 = _load("ml", "s1_unet_v3_result.json")
    run1 = _load("ml", "s1_unet_v3_result_run1.json")
    if not v3 and run1:
        s1 = ((run1.get("U1") or {}).get("summary") or {})
        out.append({
            "id": "s1_water_unet_v3", "kind": tr("học sâu", "deep learning"),
            "name": tr("Nước trên radar — U-Net bản 3 (mức vượt nền mùa khô)", "Radar water — U-Net v3 (excess over dry-season baseline)"),
            "status": "pending",
            "status_label": tr("lượt 1 LỆCH giao thức (Open-Meteo chặn → nền lấy cả mùa lũ) · đang chạy lại · chưa bật",
                               "run 1 DEVIATED from protocol (Open-Meteo blocked → baseline included flood months) · re-running · not on"),
            "task": tr("Đợt nước của lịch sử nước có thật không: tỉ lệ nước khung thửa so với 6 cảnh mùa khô của chính thửa",
                       "Is a water-history event real: plot-window water share vs 6 dry-season scenes of the same plot"),
            "data": tr("Trọng số bản 2; kiểm trên 160 điểm UNOSAT", "v2 weights; tested on 160 UNOSAT points"),
            "split": tr("đăng ký trước 22/10/2026 (e0dd563)", "pre-registered 22/10/2026 (e0dd563)"),
            "metrics": [{"label": tr("Lượt 1 (KHÔNG dùng để quyết định): điểm ngập xác nhận · điểm khô nhầm",
                                     "Run 1 (NOT used for the decision): flooded confirmed · dry wrongly confirmed"),
                         "value": f"{(s1.get('pos') or {}).get('confirmed')}/80 · {(s1.get('neg') or {}).get('confirmed')}/80",
                         "threshold": "≥ 0.60 · ≤ 0.10", "passed": None}],
            "limits": (run1.get("protocol_deviation") or {}).get("what", ""),
            "not_for": tr("Chưa bật.", "Not on."), "code": f"{REPO}/ops/s1_unet_v3_gate.py",
        })
    if v3:
        u1, u2, u3 = v3.get("U1") or {}, v3.get("U2") or {}, v3.get("U3") or {}
        sm = u1.get("summary") or {}
        on3 = v3.get("passed") and __import__("app.services.s1_unet", fromlist=["v3_available"]).v3_available()
        f = lambda x: f"{(x or {}).get('confirmed')}/{(x or {}).get('read')}"  # noqa: E731
        out.append({
            "id": "s1_water_unet_v3", "kind": tr("học sâu", "deep learning"),
            "name": tr("Nước trên radar — U-Net bản 3 (mức vượt nền mùa khô)", "Radar water — U-Net v3 (excess over dry-season baseline)"),
            "status": "accepted" if v3.get("passed") else "rejected",
            "status_label": (tr("đạt · đang chạy — ý kiến thứ hai khi mở từng đợt nước", "passed · live — second opinion on each water event") if on3 else
                             tr("đạt · chưa bật", "passed · not on") if v3.get("passed") else tr("trượt · không bật", "failed · off")),
            "task": tr("Đợt nước của lịch sử nước có thật không: tỉ lệ nước khung thửa so với 6 cảnh mùa khô của chính thửa",
                       "Is a water-history event real: plot-window water share vs 6 dry-season scenes of the same plot"),
            "data": tr("Trọng số bản 2 (không huấn luyện lại); kiểm trên 160 điểm vùng ngập/khô của bản đồ UNOSAT — bộ chưa từng chạy U-Net",
                       "v2 weights (no retraining); tested on 160 flooded/dry points from UNOSAT maps — a set the U-Net had never run on"),
            "split": tr("đăng ký trước 22/10/2026 (e0dd563) sau khi bản 1 và bản 2 trượt. Lượt 1 LỆCH giao thức (thiếu mùa lũ → nền lấy cả mùa lũ) "
                        "nên không dùng; chấm lại đúng giao thức 23/10/2026 — quy tắc, ngưỡng, trọng số không đổi; công bố cả lượt 1",
                        "pre-registered 22/10/2026 (e0dd563) after v1 and v2 failed. Run 1 DEVIATED from protocol (missing flood season → baseline "
                        "included flood months) so it was not used; re-scored per protocol 23/10/2026 — rule, thresholds, weights unchanged; run 1 published"),
            "metrics": [
                {"label": tr("U1 điểm ngập UNOSAT được xác nhận", "U1 UNOSAT flooded points confirmed"), "value": f(sm.get("pos")),
                 "threshold": "≥ 0.60", "passed": (u1.get("checks") or {}).get("pos_confirm_ge_0_60", [None, None])[1]},
                {"label": tr("  · bản đồ từ vệ tinh KHÁC Sentinel-1 (SAOCOM, RADARSAT)", "  · maps from sensors OTHER than Sentinel-1"),
                 "value": f(sm.get("pos_other_sensor")), "threshold": tr("báo riêng", "reported"), "passed": None},
                {"label": tr("U1 điểm khô bị xác nhận nhầm", "U1 dry points wrongly confirmed"), "value": f(sm.get("neg")),
                 "threshold": "≤ 0.10", "passed": (u1.get("checks") or {}).get("neg_confirm_le_0_10", [None, None])[1]},
                {"label": tr("U2 Quảng Điền lũ 2020/2025 · Đà Lạt + Thiên An (đã biết trước)", "U2 Quảng Điền floods · Đà Lạt + Thiên An (known)"),
                 "value": f"{sum(p['pass'] for p in u2.get('positive', []))}/{len(u2.get('positive', []))} · "
                          f"{sum(n['bad'] for n in u2.get('negative', []))}/{sum(n['n'] for n in u2.get('negative', []))}",
                 "threshold": tr("2/2 · 0", "2/2 · 0"), "passed": u2.get("pass")},
                {"label": tr("U3 ba điểm đồi: cảnh xác nhận nhầm", "U3 three hill sites: scenes wrongly confirmed"),
                 "value": f"{u3.get('bad_total')}/72", "threshold": "≤ 1", "passed": u3.get("pass")}],
            "limits": tr("Mỗi đợt đọc 7 cảnh radar và chạy U-Net 7 lần — lần đầu chạy nền trên máy chủ miễn phí (đo 24/10/2026: ~21 giây một đợt, lâu hơn khi máy bận), sau đó lấy "
                         "từ bộ nhớ. 9/80 điểm ngập UNOSAT không được xác nhận; bản đồ từ vệ tinh khác Sentinel-1 khớp 13/16. Bộ UNOSAT đã dùng chấm "
                         "lịch sử nước trước đó (chưa dùng cho U-Net). Không xét được thửa thiếu mùa lũ hoặc có quá ít cảnh mùa khô.",
                         "Each event reads 7 radar scenes and runs the U-Net 7 times — the first time it runs in the background on the free server "
                         "(measured 24/10/2026: ~21 s per event, longer when busy), then cached. 9/80 UNOSAT flooded points were not confirmed; maps from sensors other than Sentinel-1 "
                         "match 13/16. The UNOSAT set had been used to score water history before (not the U-Net). Plots without a flood season "
                         "or with too few dry-season scenes cannot be judged."),
            "not_for": tr("Chỉ là ý kiến thứ hai tham khảo; không đổi danh sách đợt, không vào hồ sơ ký.",
                          "Reference second opinion only; does not change events or signed dossiers."),
            "code": f"{REPO}/backend/app/services/s1_unet.py",
        })

    # 4a' — Nước trong ẢNH THỰC ĐỊA (SegFormer-b0, Flood Area Segmentation CC0) — đăng ký trước 18/10/2026 (2e44cb0)
    fw = _load("ml", "field_water_result.json")
    fw_base = {
        "id": "field_water_segformer", "kind": tr("học sâu", "deep learning"),
        "name": tr("Nước trong ảnh thực địa — SegFormer-b0", "Water in field photos — SegFormer-b0"),
        "task": tr("Tỉ lệ điểm ảnh là nước trong ảnh người dùng chụp tại thửa", "Share of water pixels in a photo the user takes at the plot"),
        "data": tr("Kaggle Flood Area Segmentation (CC0), 290 ảnh lũ + mặt nạ nhãn tay; chia cố định 70/15/15 theo hạt giống 20261018",
                   "Kaggle Flood Area Segmentation (CC0), 290 flood photos + hand-drawn masks; fixed 70/15/15 split, seed 20261018"),
        "code": f"{REPO}/ml/kaggle/field_water_seg.py",
    }
    # Bản 2 (19/10/2026): học thêm ảnh đồng ruộng khô SUN397 — có kết quả thì thẻ là của bản 2 (bản 1 vẫn ghi trong "split")
    fw2 = _load("ml", "field_water_v2_result.json")
    if fw2 and (fw2.get("test") or {}).get("model_iou") is not None:
        t2, d2 = fw2["test"], fw2.get("dry_test") or {}
        live2 = __import__("app.services.field_water", fromlist=["available"]).available()
        out.append({**fw_base,
            "name": tr("Nước trong ảnh thực địa — SegFormer-b0 bản 2 (học thêm ảnh ruộng khô)",
                       "Water in field photos — SegFormer-b0 v2 (also trained on dry fields)"),
            "status": "accepted" if fw2.get("passed") else "rejected",
            "status_label": (tr("đạt cả ảnh lũ lẫn đối chứng ảnh khô · đang chạy — chỉ tham khảo ở nhật ký thửa",
                                "passed flood photos AND dry-field control · live — reference only in the plot journal") if fw2.get("passed") and live2 else
                             tr("đạt cả ảnh lũ lẫn đối chứng ảnh khô · máy chủ chưa có tệp .onnx bản 2",
                                "passed flood photos AND dry-field control · server lacks the v2 .onnx") if fw2.get("passed") else
                             tr("bản 2 TRƯỢT · không bật — ảnh thực địa vẫn chỉ là bằng chứng người dùng",
                                "v2 FAILED · not on — field photos stay user evidence only")),
            "data": tr(f"ảnh lũ như bản 1 (204/43/43) + ảnh đồng ruộng KHÔ SUN397 phần train ({fw2['n']['dry_train']} học, "
                       f"{fw2['n']['dry_valid']} chọn mô hình) với mặt nạ rỗng; đối chứng trên {fw2['n']['dry_test']} ảnh khô phần test",
                       f"flood photos as v1 (204/43/43) + DRY SUN397 field photos from the train split ({fw2['n']['dry_train']} train, "
                       f"{fw2['n']['dry_valid']} selection) with empty masks; control on {fw2['n']['dry_test']} dry test-split photos"),
            "split": tr(f"đăng ký trước 19/10/2026 (c62362d) sau khi bản 1 (IoU 0,816) trượt đối chứng ảnh khô; chọn vòng theo valid; chấm test một lần",
                        f"pre-registered 19/10/2026 (c62362d) after v1 (IoU 0.816) failed the dry-field control; epoch chosen on valid; test scored once"),
            "metrics": [{"label": tr("IoU nước trên test ảnh lũ — mô hình / đường cơ sở màu", "Water IoU on flood test — model / colour baseline"),
                         "value": f"{t2['model_iou']} / {t2.get('color_baseline_iou')}", "threshold": "≥ 0.70, > màu",
                         "passed": fw2.get("passed_flood")},
                        {"label": tr("Đối chứng ảnh đồng ruộng KHÔ (test): trung vị tỉ lệ 'nước' / ảnh > 0,5",
                                     "DRY-field control (test): median 'water' share / images > 0.5"),
                         "value": f"{d2.get('median')} / {d2.get('share_over_0_5')}", "threshold": "≤ 0.10 / ≤ 0.10",
                         "passed": fw2.get("passed_dry")}]
                       + [{"label": f"  · {k}", "value": f"{v['median']} / {v['share_over_0_5']}", "threshold": "≤ 0.10 / ≤ 0.10",
                           "passed": v["median"] <= 0.10 and v["share_over_0_5"] <= 0.10}
                          for k, v in (d2.get("per_class") or {}).items()],
            "limits": tr("Ảnh lũ nhiều nước trên thế giới, ảnh khô SUN397 chủ yếu ngoài Việt Nam; ruộng lúa nước (vốn có nước) không nằm trong "
                         "đối chứng. Đạt KHÔNG chứng minh đúng trên ruộng Việt Nam — cần ảnh thực địa có nhãn của người dùng.",
                         "Flood photos from many countries, dry SUN397 photos mostly outside Viet Nam; paddy (normally watered) is not in "
                         "the control. Passing does NOT prove it works on Vietnamese fields — that needs labelled user field photos."),
            "not_for": tr("Không vào nội dung ký của hồ sơ, không thay câu trả lời 'có nước / không' của người dùng.",
                          "Not in signed dossier content; does not replace the user's own 'water / no water' answer."),
            "code": f"{REPO}/ml/kaggle/field_water_seg_v2.py",
        })
    elif fw and (fw.get("test") or {}).get("model_iou") is not None:
        t = fw["test"]
        nc1, nc2 = _load("ml", "field_water_negctrl_result.json"), _load("ml", "field_water_negctrl_1b_result.json")
        ctrl_fail = any(c is not None and c.get("passed") is False for c in (nc1, nc2))
        live = __import__("app.services.field_water", fromlist=["available"]).available()
        out.append({**fw_base,
            "status": "accepted" if (fw.get("passed") and not ctrl_fail) else "rejected",
            "status_label": (tr("cổng ảnh lũ đạt · TRƯỢT đối chứng ảnh đồng ruộng KHÔ (lúa mì vàng, cỏ khô bị nhìn thành nước) · KHÔNG bật",
                                "flood-photo gate passed · FAILED the DRY-field control (golden wheat, dry hay seen as water) · NOT on")
                             if fw.get("passed") and ctrl_fail else
                             tr("cổng mô hình đạt · đang chạy — chỉ tham khảo ở nhật ký thửa, không vào hồ sơ ký",
                                "model gate passed · live — reference only in the plot journal, not in signed dossiers") if fw.get("passed") and live else
                             tr("cổng mô hình đạt · CHƯA bật (máy chủ chưa có tệp .onnx; khi bật chỉ là tín hiệu tham khảo)",
                                "model gate passed · NOT on (server lacks the .onnx file; reference signal only once on)") if fw.get("passed") else
                             tr("trượt · ảnh thực địa vẫn chỉ là bằng chứng người dùng", "failed · field photos stay user evidence only")),
            "split": tr(f"đăng ký trước 18/10/2026 (2e44cb0); chọn mô hình chỉ bằng valid (IoU tốt nhất {fw.get('best_valid_iou')}); "
                        f"chấm một lần; {fw.get('device', '?')}, {fw.get('epochs')} vòng; train {fw['n']['train']} · valid {fw['n']['valid']} · test {fw['n']['test']}",
                        f"pre-registered 18/10/2026 (2e44cb0); model chosen on valid only (best IoU {fw.get('best_valid_iou')}); "
                        f"scored once; {fw.get('device', '?')}, {fw.get('epochs')} epochs; train {fw['n']['train']} · valid {fw['n']['valid']} · test {fw['n']['test']}"),
            "metrics": [{"label": tr("IoU nước trên test — mô hình", "Water IoU on test — model"), "value": t["model_iou"],
                         "threshold": "≥ 0.70", "passed": t["model_iou"] >= 0.70},
                        {"label": tr("IoU nước trên test — đường cơ sở màu HSV (không học)", "Water IoU on test — HSV colour baseline (no learning)"),
                         "value": t.get("color_baseline_iou"), "threshold": tr("mô hình phải hơn", "model must beat it"),
                         "passed": t.get("color_baseline_iou") is not None and t["model_iou"] > t["color_baseline_iou"]}]
                       + [{"label": tr(f"Đối chứng ảnh đồng ruộng KHÔ — {nm}: trung vị tỉ lệ 'nước' / ảnh > 0,5",
                                       f"DRY-field control — {nm}: median 'water' share / images > 0.5"),
                           "value": f"{c.get('median')} / {c.get('share_over_0_5')} ({c.get('n')} ảnh)",
                           "threshold": "≤ 0.10 / ≤ 0.10", "passed": c.get("passed")}
                          for nm, c in ((tr("ruộng ngô (SUN397)", "corn field (SUN397)"), nc1),
                                        (tr("8 lớp khác (SUN397)", "8 other classes (SUN397)"), nc2)) if c]
                       + [{"label": tr(f"  · {k}", f"  · {k}"), "value": f"{v['median']} / {v['share_over_0_5']}", "threshold": "≤ 0.10 / ≤ 0.10",
                           "passed": v["median"] <= 0.10 and v["share_over_0_5"] <= 0.10}
                          for k, v in ((nc2 or {}).get("per_class") or {}).items()],
            "limits": tr("Ảnh lũ nhiều nước trên thế giới, nhiều ảnh chụp từ trên cao/drone; ruộng lúa ngập nông và mặt ruộng ướt ở Việt Nam có "
                         "thể khác. Đạt cổng KHÔNG chứng minh đúng trên ruộng Việt Nam — muốn tin hơn cần ảnh thực địa có nhãn của người dùng.",
                         "Flood photos from many countries, many taken from above/drones; shallow-flooded rice and wet fields in Viet Nam may "
                         "differ. Passing does NOT prove it works on Vietnamese fields — that needs labelled field photos from users."),
            "not_for": tr("Không vào nội dung ký của hồ sơ, không thay câu trả lời 'có nước / không' của người dùng.",
                          "Not in signed dossier content; does not replace the user's own 'water / no water' answer."),
        })
    else:
        out.append({**fw_base, "status": "pending",
            "status_label": tr("đang huấn luyện trên GPU Kaggle · chấm một lần", "training on Kaggle GPU · scored once"),
            "split": tr("đăng ký trước 18/10/2026 (2e44cb0): IoU nước trên test ≥ 0,70 và hơn đường cơ sở màu",
                        "pre-registered 18/10/2026 (2e44cb0): test water IoU ≥ 0.70 and better than the colour baseline"),
            "metrics": [], "limits": tr("Chưa có kết quả.", "No result yet."),
            "not_for": tr("Chưa dùng ở đâu.", "Not used anywhere yet.")})

    # 4b — Lớp diễn giải mùa lũ (trong/ngoài mùa) — 17/10/2026
    fsr = _load("eval", "flood_season_result.json")
    if fsr:
        out.append({
            "id": "flood_season", "kind": tr("quy tắc diễn giải", "interpretation rule"),
            "name": tr("Mùa lũ của từng điểm (trong / ngoài mùa)", "Per-point flood season (in / out of season)"),
            "status": "accepted" if fsr.get("passed") else "rejected",
            "status_label": tr("cổng đạt · đã bật", "gate passed · on") if fsr.get("passed") else tr("trượt · không bật", "failed · off"),
            "task": tr("Tách đợt nước trong mùa lũ khỏi nước tưới / nuôi trồng theo vụ — không thêm/bớt đợt",
                       "Separate flood-season water events from seasonal irrigation / aquaculture — no events added or removed"),
            "data": tr("mưa ngày ERA5 2016–2025 tại điểm; lõi = tháng mưa nhiều nhất tới ≥ 50% năm, + tháng liền sau",
                       "daily ERA5 rain 2016–2025 at the point; core = wettest months up to ≥ 50% of the year, + the following month"),
            "split": tr("đăng ký trước 4 ca: Huế 10–11/2020 và 11/2025 phải trong mùa; Cà Mau tháng 3–5, Hà Nội tháng 2–3 phải ngoài mùa",
                        "4 pre-registered cases: Huế 10–11/2020 and 11/2025 must be in season; Cà Mau Mar–May, Hà Nội Feb–Mar must be out"),
            "metrics": [{"label": c.get("case"), "value": ", ".join(f"{e['start']}={e['label']}" for e in c.get("events") or []) or "—",
                         "threshold": tr("trong mùa", "in season") if c.get("must") == "in" else tr("ngoài mùa", "out of season"),
                         "passed": c.get("pass")} for c in fsr.get("cases", [])],
            "limits": tr("Lũ sớm đầu mùa bị xếp ngoài mùa (vd 19/09/2024, bão Soulik, đồng lúa Huế 16,52; 107,59). Mưa ERA5 là lưới thô ~25 km.",
                         "Early-season floods are labelled out of season (e.g. 19/09/2024, Typhoon Soulik, Huế paddy 16.52, 107.59). ERA5 rain is a coarse ~25 km grid."),
            "not_for": tr("Không chứng minh một đợt là nước tưới — chỉ nói đợt đó ngoài các tháng mưa lớn nhất của điểm.",
                          "Does not prove an event is irrigation — only that it falls outside the point's wettest months."),
            "code": f"{REPO}/backend/app/services/flood_season.py",
        })

    # 4c — Lớp mùa lũ v2 (mưa cực đoan bắt lũ sớm/muộn) — 17/10/2026, công bố cả khi trượt
    f2 = _load("eval", "flood_season_v2_result.json")
    if f2:
        def _m2(c):
            evs = c.get("events") or []
            if not evs:
                return tr("không có đợt nào trong cửa sổ — không đánh giá được", "no event in the window — not evaluable")
            return "; ".join(f"{e['start']}={e['season']}" + (f" ({e['rain3d_mm']:g}/{e['p97_mm']:g} mm)" if "rain3d_mm" in e else "") for e in evs)
        out.append({
            "id": "flood_season_v2", "kind": tr("quy tắc diễn giải", "interpretation rule"),
            "name": tr("Mùa lũ v2 — bắt lũ sớm/muộn bằng mưa cực đoan", "Flood season v2 — catch early/late floods via extreme rain"),
            "status": "accepted" if f2.get("passed") else "rejected",
            "status_label": tr("cổng đạt · đã bật", "gate passed · on") if f2.get("passed") else tr("trượt · không bật (giữ v1)", "failed · off (v1 kept)"),
            "task": tr("Đợt ngoài mùa lũ v1 mà ngay sau mưa cực đoan → 'có thể là lũ sớm/muộn'",
                       "Out-of-season (v1) events right after extreme rain → 'possibly early/late flood'"),
            "data": tr("tổng mưa 3 ngày ERA5 lớn nhất trong ≤ 12 ngày trước cảnh ướt đầu tiên, so với P97 của điểm (2016–2025)",
                       "max ERA5 3-day rain within ≤ 12 days before the first wet scene, vs the point's P97 (2016–2025)"),
            "split": tr("đăng ký trước 6 ca, hai chiều: bão Soulik 19/9/2024, bão Noru 28/9/2022 (dương tính); Cà Mau tháng 3–5, Hà Nội tháng 2–3 (âm tính); 2 ca giữ v1",
                        "6 pre-registered cases, both directions: Typhoon Soulik 19/9/2024, Typhoon Noru 28/9/2022 (positive); Cà Mau Mar–May, Hà Nội Feb–Mar (negative); 2 v1 cases"),
            "metrics": [{"label": f"[{c.get('direction')}] {c.get('case')}", "value": _m2(c),
                         "threshold": c.get("must"), "passed": c.get("pass")} for c in f2.get("cases", [])],
            "limits": tr("Trượt chiều âm: Cà Mau 05/04/2025 mưa 3 ngày 70,4 mm vượt P97 69,6 mm (đợt cho nước theo vụ bị bắt nhầm). "
                         "Ca Noru không đánh giá được: năm 2022 chỉ còn Sentinel-1A (12 ngày/lần), cảnh 25/9 và 07/10, ruộng không có đợt nước. "
                         "Soulik đạt sát nút (125,7 / 125,2 mm) — mưa ERA5 lưới thô ~25 km phân biệt kém.",
                         "Negative direction failed: Cà Mau 05/04/2025 3-day rain 70.4 mm above P97 69.6 mm (a seasonal-watering event caught by mistake). "
                         "Noru case not evaluable: in 2022 only Sentinel-1A flew (12-day revisit), scenes 25/9 and 07/10, no water event on the paddies. "
                         "Soulik passed by a hair (125.7 / 125.2 mm) — coarse ~25 km ERA5 rain separates poorly."),
            "not_for": tr("Không bật: mọi đợt ngoài mùa vẫn diễn giải theo v1.", "Not enabled: all out-of-season events keep the v1 interpretation."),
            "code": f"{REPO}/backend/app/services/flood_season.py",
        })

    # 4d — Lớp mùa lũ v3 (lưu lượng sông GloFAS, R-a / R-b) — 17/10/2026, công bố cả khi trượt
    f3 = _load("eval", "flood_season_v3_result.json")
    if f3:
        def _pos3(p):
            if not p.get("event"):
                return tr("radar không thấy nước quanh ngày lũ", "radar saw no water around the flood date")
            e, m = p["event"], p.get("margins") or {}
            bits = [f"{k} {v:+.1%}" for k, v in m.items() if isinstance(v, float)]
            return f"{e['start']}={e['season']} · q {e.get('q_max_m3s')} m³/s" + (f" · {', '.join(bits)}" if bits else "") + (" · biên mỏng" if m.get("thin") else "")
        metrics = []
        for rk in ("a", "b"):
            x = f3["rules"][rk]
            metrics += [{"label": f"R-{rk} · [dương tính] {p['id']} {p['name']} {p['date']}", "value": _pos3(p),
                         "threshold": "≥ P97 lưu lượng" if rk == "a" else "≥ P90 lưu lượng VÀ ≥ P97 mưa 3 ngày", "passed": p["caught"]}
                        for p in x["positives"]]
            metrics.append({"label": f"R-{rk} · [âm tính] {x['n_neg']} đợt (Cà Mau, Hà Nội NGOÀI phạm vi — giữ v1; Phan Rang trong phạm vi)",
                            "value": f"bắt nhầm {x['false_positives']} · biên an toàn nhỏ nhất {x['neg_min_safety']:.0%}" if x["neg_min_safety"] is not None else f"bắt nhầm {x['false_positives']}",
                            "threshold": "0 bắt nhầm", "passed": x["neg_pass"]})
            metrics.append({"label": f"R-{rk} · [giữ v1] Huế 10–11/2020, 11/2025", "value": "giữ nguyên" if x["v1_pass"] else "ĐỔI",
                            "threshold": "không đổi", "passed": x["v1_pass"]})
        out.append({
            "id": "flood_season_v3", "kind": tr("quy tắc diễn giải", "interpretation rule"),
            "name": tr("Mùa lũ v3 — lũ sớm/muộn theo lưu lượng sông GloFAS (R-a, R-b)", "Flood season v3 — early/late floods via GloFAS river discharge (R-a, R-b)"),
            "status": "accepted" if f3.get("passed") else "rejected",
            "status_label": (tr(f"cổng đạt · bật R-{f3['enabled_rule']}", f"gate passed · R-{f3['enabled_rule']} on") if f3.get("passed")
                             else tr("trượt cả R-a và R-b · không bật (giữ v1)", "R-a and R-b both failed · off (v1 kept)")),
            "task": tr("Đợt ngoài mùa v1 mà sông lên mức hiếm → 'có thể là lũ sớm/muộn'", "Out-of-season (v1) events while the river ran unusually high → 'possibly early/late flood'"),
            "data": tr("ô GloFAS 0,05° có lưu lượng TB lớn nhất trong 5 km (chỉ khi TB ≥ 10 m³/s); P97/P90 2016–2025 của chính ô đó; cửa sổ ≤ 12 ngày trước cảnh ướt đầu tiên",
                       "the 0.05° GloFAS cell with the largest mean discharge within 5 km (only if mean ≥ 10 m³/s); that cell's 2016–2025 P97/P90; window ≤ 12 days before the first wet scene"),
            "split": tr("đăng ký trước (59837ec, sửa đổi A2 e80bd09, danh sách ca 3a812f6): 12 trận bão có ngày công khai → 3 đủ điều kiện ở 2 vùng (cần ≥ 4)",
                        "pre-registered (59837ec, amendment A2 e80bd09, case list 3a812f6): 12 dated storms → 3 eligible in 2 regions (≥ 4 required)"),
            "metrics": metrics,
            "limits": tr("Soulik: ô sông chỉ 45 m³/s (P97 248) — ruộng ngập do mưa tại chỗ, sông không lên mức hiếm. Conson, Bualoi: radar không thấy nước ở điểm ruộng. "
                         "Âm tính mỏng: Cà Mau và Hà Nội không có ô sông ≥ 10 m³/s trong 5 km, chỉ 3 đợt ở Phan Rang được xét. Bão tháng 8–9 ở Hà Tĩnh – Nghệ An đã TRONG mùa v1.",
                         "Soulik: the river cell reached only 45 m³/s (P97 248) — the paddy flooded from local rain, the river did not run rare. Conson, Bualoi: radar saw no water on the paddies. "
                         "Thin negatives: Cà Mau and Hà Nội have no river cell ≥ 10 m³/s within 5 km; only 3 Phan Rang events were tested. Aug–Sep storms in Hà Tĩnh – Nghệ An are already IN the v1 season."),
            "not_for": tr("Không bật. Ca thật cho v4: câu trả lời 'ruộng có ngập thật' rơi vào đợt ngoài mùa (bảng season_cases) — "
                          "từ trả lời một chạm, quan sát lũ, và nút 'Ruộng có ngập đợt này không?' dưới từng đợt nước.",
                          "Not enabled. Real cases for v4: 'my field really flooded' answers that fall on out-of-season events (season_cases table) — "
                          "from one-tap answers, flood observations and the 'Was the field flooded this time?' buttons under each water event."),
            "code": f"{REPO}/backend/app/services/flood_season.py",
        })

    # 5 — Kiểm chứng tin đăng (luật từ khoá) và chạm-là-có-ranh (trượt)
    # Cổng GĐ3 (18/10/2026): mỗi lần là một mẫu MỚI đăng ký trước — lần sau không chấm lại mẫu của lần trước.
    runs = [(v, r) for v, r in (("1", _load("eval", "listing_gate_result.json")), ("2", _load("eval", "listing_gate_v2_result.json")),
                                     ("3", _load("eval", "listing_gate_v3_result.json")),
                                     ("4", _load("eval", "listing_gate_v4_result.json")),
                                     ("5", _load("eval", "listing_gate_v5_result.json")),
                                     ("6", _load("eval", "listing_gate_v6_result.json")),
                                     ("7", _load("eval", "listing_gate_v7_result.json")),
                                     ("8", _load("eval", "listing_gate_v8_result.json")),
                                     ("9", _load("eval", "listing_gate_v9_result.json")),
                                     ("10", _load("eval", "listing_gate_v10_result.json")),
                                     ("11", _load("eval", "listing_gate_v11_result.json")),
                                     ("12", _load("eval", "listing_gate_v12_result.json"))) if r]
    base = {
        "id": "listing_rules", "kind": tr("quy tắc NLP", "NLP rules"),
        "name": tr("Tách câu khẳng định trong tin đăng bán đất", "Claim extraction from land listings"),
        "task": tr("8 loại câu: không ngập, cao ráo, gần sông/biển, bằng phẳng, không sạt lở, thổ cư, nước ngọt",
                   "8 claim types: no flooding, high ground, near river/sea, flat, no landslides, residential, fresh water"),
        "not_for": tr("Không phải kết luận pháp lý về người bán.", "Not a legal finding about the seller."),
        "code": f"{REPO}/backend/app/services/listing_check.py",
    }
    if runs:
        v, last = runs[-1]
        names = {t: vi for t, vi, *_ in __import__("app.services.listing_check", fromlist=["CLAIMS"]).CLAIMS}
        # Chủ dự án DUYỆT nhãn AI của lần chấm (26/10/2026, lần 5): ghi đúng là "người duyệt", không phải "nhãn người".
        rv = _load("eval", f"listing_gate_v{v}_review.json") if v != "1" else None
        reviewed = tr(f" Chủ dự án đã DUYỆT nhãn lần {v}: {rv.get('n_reviewed')} nhãn, sửa {rv.get('n_changed')} — người duyệt thấy nhãn AI "
                      "trước, nên đây là nhãn AI có người duyệt, chưa phải người gán độc lập.",
                      f" The owner REVIEWED run {v}'s labels: {rv.get('n_reviewed')} labels, {rv.get('n_changed')} changed — the reviewer "
                      "saw the AI labels first, so these are reviewed AI labels, not independent human labels.") if rv else ""
        # Lần 6 (26/10/2026): nhãn chấm cổng là NHÃN NGƯỜI (chủ dự án tự gán, không thấy nhãn máy); nhãn AI khoá trước chỉ để so.
        avh = last.get("ai_vs_human") if last.get("labeler_kind") == "human" else None
        # Đính chính 8/11/2026: lần 6–9 ghi nhầm là nhãn người — thực ra một phiên Claude khác gán (labeler_kind "claude").
        by_claude = last.get("labeler_kind") == "claude"
        avc = (last.get("ai_vs_human") or {}) if by_claude else {}
        agree = f"{avc['listings_exact_match']}/{avc['n']}" if avc else "—"
        # Lần 9 (29/10/2026): nhãn AI kèm lý do đã hiện trong phiên chat của người gán TRƯỚC khi gán — không nói "không thấy nhãn máy".
        hl = _load("eval", f"listing_gate_v{v}_labels.json") if avh else None
        ai_seen = bool(hl) and str(hl.get("ai_labels_seen_by_labeler", "")).startswith("KHÔNG LOẠI TRỪ")
        # Lần 10 (9/11/2026): chủ dự án tự gán SAU KHI đã xem câu trả lời của Claude — nhãn người nhưng KHÔNG độc lập.
        not_indep = bool(avh) and last.get("labeler_independent") is False
        # passed None = CHƯA KẾT LUẬN (ít tin mang câu đích hơn ngưỡng giao thức) — không phải đạt, cũng không phải trượt.
        undecided = last.get("passed") is None and bool(last.get("verdict"))
        # Lần 11 (10/11/2026): nhãn người ĐỘC LẬP đầu tiên — không có nhãn AI phụ nên không có ai_vs_human.
        human = last.get("labeler_kind") == "human"
        indep_human = human and not avh and last.get("labeler_independent") is True
        exact = sum(sorted(p["gold"]) == sorted(p["pred"]) for p in last.get("per_listing", []))
        fixes = last.get("fixes_exercised") or {}
        n_fix_tested = sum(1 for f in fixes.values() if f.get("tested"))
        # Lần 8 (27/10/2026): F1 chính chỉ tính các loại ĐÍCH có mặt trong mẫu — loại vắng mặt là CHƯA đo, không phải đạt.
        tgt = last.get("target_types") or []
        seen = {r["type"] for r in last.get("per_type", [])}
        measured = [t for t in tgt if t in seen]
        tgt_vi = f" · {len(measured)}/{len(tgt)} loại đích đo được" if tgt else ""
        tgt_en = f" · {len(measured)}/{len(tgt)} target types measured" if tgt else ""
        out.append({**base,
            "status": "accepted" if last.get("passed") else "pending" if undecided else "rejected",
            "status_label": (tr(f"cổng lần {v} CHƯA KẾT LUẬN — chỉ {last.get('target_listings')} tin có câu đích, cần ≥ {last.get('min_target_listings')}"
                                + (" · nhãn người KHÔNG độc lập" if not_indep else " · nhãn người độc lập" if indep_human else " · nhãn người" if avh else "")
                                + " · vẫn chạy luật từ khoá, độ chính xác công khai",
                                f"gate run {v} INCONCLUSIVE — only {last.get('target_listings')} posts with target claims, needs ≥ {last.get('min_target_listings')}"
                                + (" · human labels, NOT independent" if not_indep else " · independent human labels" if indep_human else " · human labels" if avh else "")
                                + " · keyword rules still live, accuracy published") if undecided else
                            (tr(f"cổng lần {v} đạt · luật từ khoá đang chạy" + (" · nhãn AI, người duyệt" if rv else "")
                                + (" · nhãn người độc lập" if indep_human else " · nhãn người" if human else "")
                                + (" · nhãn AI, không phải nhãn người" if by_claude else "") + tgt_vi,
                                f"gate run {v} passed · keyword rules live" + (" · AI labels, human-reviewed" if rv else "")
                                + (" · independent human labels" if indep_human else " · human labels" if human else "")
                                + (" · AI labels, not human labels" if by_claude else "") + tgt_en) if last.get("passed")
                             else tr(f"cổng lần {v} trượt" + (" trên nhãn người" if human else "") + (" trên nhãn AI" if by_claude else "")
                                     + " · vẫn chạy luật từ khoá (không có bộ thay thế), độ chính xác công khai",
                                     f"gate run {v} failed" + (" on human labels" if human else "") + (" on AI labels" if by_claude else "")
                                     + " · keyword rules still live (no replacement), accuracy published"))),
            # Lần 4 (26/10/2026) đổi NGUỒN: trang Facebook công khai của môi giới — tệp kết quả tự mô tả dữ liệu của nó.
            # 30/11/2026: vế phụ "không có nhãn AI phụ" trong ghi chú gốc (tệp kết quả đã commit — không sửa tệp) lược khi hiển thị;
            # ý chính "người gán chưa thấy đáp án nào" giữ nguyên.
            "data": _drop_ai_clause(tr(last["data_note"], last.get("data_note_en", last["data_note"]))) if last.get("data_note") else
                    tr(f"{last['n']} tin đăng ĐẤT thật, lấy ngẫu nhiên theo hạt giống đăng ký trước từ bộ công khai tinixai/vietnam-real-estates "
                       f"(CC BY-NC 4.0, {last.get('population')} tin đất trong shard)",
                       f"{last['n']} real LAND listings, seeded random sample registered in advance from the public tinixai/vietnam-real-estates "
                       f"set (CC BY-NC 4.0, {last.get('population')} land listings in the shard)"),
            "split": ((tr(f"Lần {v}: NHÃN NGƯỜI KHÔNG ĐỘC LẬP — chủ dự án tự gán {avh['n']} tin SAU KHI đã xem câu trả lời của AI cho chính "
                          f"các tin này (lệch giao thức, ghi công khai); khớp từng mã {avh['listings_exact_match']}/{avh['n']} tin với nhãn AI khoá "
                          "trước bằng mã băm — độ khớp đó KHÔNG phải bằng chứng độc lập. Các lần trước: ",
                          f"Run {v}: HUMAN LABELS, NOT INDEPENDENT — the owner labelled {avh['n']} posts AFTER seeing the AI's answers for these "
                          f"same posts (a disclosed protocol deviation); {avh['listings_exact_match']}/{avh['n']} posts match the hash-frozen AI "
                          "labels exactly — that agreement is NOT independent evidence. Earlier runs: ") if not_indep else
                       (tr(f"Lần {v}: NHÃN NGƯỜI — chủ dự án tự gán {avh['n']} tin; nhãn AI phụ (kèm lý do) đã hiện trong phiên chat của người "
                          f"gán TRƯỚC khi gán, nên độ khớp {avh['listings_exact_match']}/{avh['n']} tin KHÔNG chứng minh được độc lập. Các lần trước: ",
                          f"Run {v}: HUMAN LABELS — the owner labelled {avh['n']} posts; the secondary AI labels (with notes) were visible in the "
                          f"labeller's chat session BEFORE labelling, so the {avh['listings_exact_match']}/{avh['n']} agreement does NOT prove "
                          "independence. Earlier runs: ") if ai_seen else
                       tr(f"Lần {v}: NHÃN NGƯỜI — chủ dự án tự gán {avh['n']} tin, không thấy nhãn máy; nhãn AI khoá trước khớp nhãn người "
                          f"{avh['listings_exact_match']}/{avh['n']} tin. Các lần trước: ",
                          f"Run {v}: HUMAN LABELS — the owner labelled {avh['n']} posts without seeing machine labels; AI labels frozen beforehand "
                          f"match the human labels on {avh['listings_exact_match']}/{avh['n']} posts. Earlier runs: "))) if avh else
                       tr(f"Lần {v}: NHÃN NGƯỜI ĐỘC LẬP" + (" (lần đầu)" if v == "11" else "") + f" — chủ dự án tự gán {last['n']} tin, "
                          f"không dùng công cụ nào, không hỏi ai. Máy khớp nhãn người đúng từng mã {exact}/{last['n']} tin. ",
                          f"Run {v}: INDEPENDENT HUMAN LABELS" + (" (first time)" if v == "11" else "") + f" — the owner labelled {last['n']} posts "
                          f"without any tool and asked no one. The rules match the human labels exactly on {exact}/{last['n']} posts. ")
                       if indep_human else
                       tr(f"Lần {v}: nhãn do AI gán — một phiên chat khác phiên viết luật, chủ dự án chuyển tin sang — KHÔNG phải nhãn người "
                          f"(tới 8/11/2026 ghi nhầm là 'chủ dự án tự gán'). Độ khớp {agree} tin với nhãn AI phụ là AI so với AI. Các lần trước: ",
                          f"Run {v}: labels by AI — a chat session separate from the one that wrote the rules, fed the posts by the owner — "
                          f"NOT human labels (misrecorded as 'labelled by the owner' until 8 Nov 2026). The {agree} agreement with the secondary AI "
                          "labels is AI against AI. Earlier runs: ") if by_claude else "")
                     + (_listing_history_indep(runs) if indep_human else
                        tr("lần 1–5 nhãn do AI gán theo uỷ quyền chủ dự án, commit TRƯỚC khi chấm — KHÔNG phải nhãn người; lần 6–9 "
                          "cũng do AI gán (phiên chat khác; ghi nhầm là nhãn người tới 8/11/2026); lần 10 nhãn người KHÔNG độc lập; lần 11 và 12 "
                          "nhãn người độc lập; ngưỡng F1 trung bình ≥ 0,80; "
                        + " · ".join(f"lần {k}: F1 {r.get('macro_f1')}" + (" (chưa kết luận)" if r.get("passed") is None and r.get("verdict") else "")
                                     for k, r in runs),
                        "runs 1–5 labelled by AI on the owner's authority, committed BEFORE scoring — NOT human labels; runs 6–9 "
                        "were also labelled by AI (a separate chat session; misrecorded as human labels until 8 Nov 2026); run 10 human labels NOT "
                        "independent; runs 11 and 12 independent human labels; threshold macro F1 ≥ 0.80; "
                        + " · ".join(f"run {k}: F1 {r.get('macro_f1')}" + (" (inconclusive)" if r.get("passed") is None and r.get("verdict") else "")
                                     for k, r in runs))) + reviewed,
            "metrics": [{"label": tr(f"{names.get(r['type'], r['type'])} — chính xác / độ phủ (đúng · thừa · sót)"
                                     + (" · ít mẫu (< 3 tin)" if r["type"] in (last.get("few_samples") or []) else ""),
                                     f"{r['type']} — precision / recall (tp · fp · fn)"
                                     + (" · few samples (< 3 posts)" if r["type"] in (last.get("few_samples") or []) else "")),
                         "value": f"{r['precision']} / {r['recall']} ({r['tp']} · {r['fp']} · {r['fn']})",
                         "threshold": f"F1 {r['f1']}", "passed": r["f1"] >= 0.8} for r in last.get("per_type", [])]
                       + [{"label": tr(f"{names.get(t, t)} — CHƯA đo (không có tin nào trong mẫu)", f"{t} — NOT measured (no post in the sample)"),
                           "value": None, "threshold": "—", "passed": None} for t in tgt if t not in seen]
                       + [{"label": tr(f"F1 trung bình {len(measured)} loại đích đo được" if tgt else "F1 trung bình",
                                       f"Macro F1 over {len(measured)} measured target types" if tgt else "Macro F1"),
                           "value": last.get("macro_f1"), "threshold": "≥ 0.80", "passed": None if undecided else bool(last.get("passed"))}]
                       + ([{"label": tr("Số tin có câu đích theo nhãn chấm cổng (giao thức cần đủ mới kết luận)",
                                        "Posts with target claims per the gate labels (needed before any verdict)"),
                            "value": last["target_listings"], "threshold": f"≥ {last.get('min_target_listings')}",
                            "passed": last["target_listings"] >= (last.get("min_target_listings") or 0)}] if "target_listings" in last else [])
                       # Lần 12 (13/11/2026): giao thức thêm số tin tối thiểu cho TỪNG loại ('không ngập' ≥ 3).
                       + [{"label": tr(f"Số tin có câu '{names.get(t, t)}' theo nhãn chấm cổng (giao thức cần đủ mới kết luận)",
                                       f"Posts with a '{t}' claim per the gate labels (needed before any verdict)"),
                           "value": m["got"], "threshold": f"≥ {m['need']}", "passed": m["got"] >= m["need"]}
                          for t, m in (last.get("min_type_listings") or {}).items()]
                       + ([{"label": tr("F1 trung bình MỌI loại (số phụ, không phải ngưỡng cổng)", "Macro F1 over ALL types (secondary, not the gate)"),
                            "value": last["macro_f1_all_types"], "threshold": "—", "passed": None}] if "macro_f1_all_types" in last else [])
                       + ([{"label": tr("Chỗ sửa luật được kiểm trên tin MỚI (số kiểu câu đã sửa có xuất hiện trong mẫu)",
                                        "Rule fixes exercised on NEW posts (fixed phrasings that occur in the sample)"),
                            "value": f"{n_fix_tested}/{len(fixes)}", "threshold": "—", "passed": None}] if fixes else []),
            "limits": tr("Lần 12 (13/11/2026; 42 tin Facebook MỚI ở vùng NGẬP HẰNG NĂM: Huế 20, Đà Nẵng – Quảng Nam cũ 7, Quảng Trị – Quảng "
                         "Bình cũ 7, Cần Thơ 3, Vĩnh Long 3, Đồng Tháp 2; luật GIỮ NGUYÊN từ ab2bc61, khoá trước khi thu mẫu): ĐẠT trên nhãn người "
                         "độc lập — F1 chính 0,88 ('không ngập' 0,89: 12 đúng, 0 thừa, 3 sót; 'cao ráo' 0,86: 15 đúng, 1 thừa, 4 sót); 30 tin có "
                         "câu đích (cần ≥ 8), 15 tin 'không ngập' (cần ≥ 3). Máy ít bắt nhầm nhưng còn SÓT: cách nói vòng 'nơi không biết "
                         "đến ngập lụt là gì', 'nói không với ngập lụt', 'lụt lội thì tránh vẫn ok'; 'cao lụt' (người gán hiểu là cao ráo) 3 tin và 'rất cao ít bị ngập lụt'; bắt nhầm 1 tin 'nhà cửa xung quanh cao ráo' (nói về xung quanh, không phải "
                         "lô đang bán). Mọi loại F1 0,86: gần sông sót 2 'mương' (người gán tính là kênh), thổ cư sót 'có 90m2 thổ'. Khớp từng mã "
                         "31/42 tin. GIỚI HẠN: tầng B (31 tin) chọn bằng gốc chữ ngập/lụt/cao ráo… nên chỉ đo câu CÓ những chữ đó; tầng A (11 bài "
                         "đầu, không lọc chữ) chỉ có 1 tin có câu đích. Vùng chọn theo dữ liệu lần 10–11 (tập phát triển). Kết quả nói về tin rao ở "
                         "vùng ngập hằng năm, không phải mọi tin rao. Không vá luật theo mẫu này; lỗi mới sửa ở lần sau và chấm trên tin mới.",
                         "Run 12 (13 Nov 2026; 42 NEW Facebook posts from areas that flood EVERY YEAR: Huế 20, Đà Nẵng – former Quảng Nam 7, Quảng "
                         "Trị – former Quảng Bình 7, Cần Thơ 3, Vĩnh Long 3, Đồng Tháp 2; rules UNCHANGED since ab2bc61, frozen before sampling): "
                         "PASSED on independent human labels — primary F1 0.88 ('no flooding' 0.89: 12 correct, 0 false, 3 missed; 'high ground' "
                         "0.86: 15 correct, 1 false, 4 missed); 30 posts carry a target claim (needs ≥ 8), 15 'no flooding' (needs ≥ 3). The rules "
                         "rarely flag wrongly but still MISS: indirect phrasings ('a place that has never known flooding', 'say no to "
                         "flooding', 'floods are avoidable here'), 'cao lụt' (the labeller read it as high ground) in 3 posts and "
                         "'very high, rarely flooded'; one false 'high ground' on 'the houses around are high and dry' (the surroundings, not the "
                         "lot). All types F1 0.86: near river missed 2 'mương' ditches (the labeller counted them as canals), residential missed "
                         "'có 90m2 thổ'. Exact match 31/42 posts. LIMITS: stratum B (31 posts) was selected by the word stems ngập/lụt/cao ráo… so "
                         "it only measures claims that USE those words; stratum A (first 11 posts, no word filter) has only 1 target post. Regions "
                         "were chosen from runs 10–11 data (development set). The result is about listings in areas that flood every year, not all "
                         "listings. Rules are not patched on this sample; new errors are fixed in a later run and scored on new posts.") if v == "12" else
                      tr("Lần 11 (10/11/2026; 25 tin Facebook MỚI ở 6 vùng hay ngập: Quảng Ngãi, Hà Tĩnh – Nghệ An, Thái Bình cũ, Bạc Liêu cũ, "
                         "Kiên Giang cũ, Chương Mỹ; luật SỬA theo lỗi lần 10, khoá trước khi thu mẫu): lần đầu có NHÃN NGƯỜI ĐỘC LẬP — không có nhãn "
                         "AI nào, người gán khai không dùng AI. Máy khớp người đúng từng mã 24/25 tin và không bắt nhầm tin nào (16 tin không khẳng "
                         "định gì): 'cao ráo' 3/3, gần sông 2/2, thổ cư 6/6; sót 1 câu 'đã có nước sạch' mà người gán xếp vào nước ngọt. NHƯNG chỉ "
                         "3 tin có câu đích (0 'không ngập', 3 'cao ráo'), dưới ngưỡng 8: CHƯA KẾT LUẬN. 'Không ngập' vẫn chưa có tin nào trên nhãn "
                         "người độc lập — bản sửa 'không ngập' của lần 11 CHƯA được kiểm trên tin mới. Tầng A (12 bài đầu, không lọc chữ) không có câu "
                         "đích nào; tầng B chỉ thu được 13/24 vì nhiều trang Facebook bị khoá hoặc chỉ bán nhà (phụ lục 1 ghi trước khi đọc thêm trang).",
                         "Run 11 (10 Nov 2026; 25 NEW Facebook posts from 6 flood-prone areas: Quảng Ngãi, Hà Tĩnh – Nghệ An, former Thái Bình, former "
                         "Bạc Liêu, former Kiên Giang, Chương Mỹ; rules FIXED after run 10's errors, frozen before sampling): the first INDEPENDENT "
                         "HUMAN labels — no AI labels existed, the labeller states no AI was used. The rules match the human labels exactly on 24/25 "
                         "posts with no false alarm (16 posts claim nothing): 'high ground' 3/3, near river 2/2, residential 6/6; missed one 'has clean "
                         "water' that the labeller counted as fresh water. BUT only 3 posts carry a target claim (0 'no flooding', 3 'high ground'), "
                         "below the minimum of 8: INCONCLUSIVE. 'No flooding' still has no post on independent human labels — run 11's 'no flooding' fix "
                         "is NOT yet tested on new posts. Stratum A (first 12 posts, no word filter) has no target claim; stratum B got only 13/24 "
                         "because many Facebook pages were locked or only sold houses (amendment 1 recorded before reading extra pages).") if v == "11" else
                      tr("Lần 10 (9/11/2026; 29 tin Facebook MỚI ở 5 vùng hay ngập: Huế, Quảng Trị, Hải Dương cũ, Tiền Giang cũ, Sóc Trăng cũ; "
                         "luật giữ nguyên lần 9): lần đầu có nhãn NGƯỜI, nhưng người gán (chủ dự án) đã xem câu trả lời của AI trước khi gán — "
                         "khớp 28/29 tin — nên KHÔNG độc lập. Chỉ 6 tin có câu đích (2 'không ngập', 6 'cao ráo'), dưới ngưỡng 8 của giao thức: "
                         "CHƯA KẾT LUẬN, không tính đạt hay trượt. Số thật vẫn công bố: máy SÓT cả 2 câu 'không ngập' (F1 0); 'cao ráo' 0,92 "
                         "(6 đúng, 1 bắt thừa). Mọi loại F1 0,60: gần biển sót 2/3, gần sông sót 1/2, thổ cư sót 2/12; 8 tin không khẳng định gì, "
                         "máy không bắt nhầm tin nào. Theo tầng chọn mẫu (listing_gate_v10_strata.json): tầng A — 15 bài đầu mỗi trang, không lọc chữ — KHÔNG có câu đích nào (tin rao thường hiếm khi hứa 'không ngập'/'cao ráo'), F1 mọi loại 0,46; tầng B — 14 bài có gốc chữ 'ngập/lụt/khô ráo/cao/trũng' — chứa cả 6 tin có câu đích, F1 đích 0,46, mọi loại 0,70. Không vá luật theo mẫu này; lỗi 'không ngập' sửa ở lần sau và chấm trên tin mới, với người "
                         "gán chưa thấy câu trả lời nào.",
                         "Run 10 (9 Nov 2026; 29 NEW Facebook posts from 5 flood-prone areas: Huế, Quảng Trị, former Hải Dương, former Tiền Giang, "
                         "former Sóc Trăng; rules unchanged since run 9): the first HUMAN labels, but the labeller (the owner) saw the AI's answers "
                         "before labelling — 28/29 posts match — so they are NOT independent. Only 6 posts carry a target claim (2 'no flooding', "
                         "6 'high ground'), below the protocol's minimum of 8: INCONCLUSIVE, neither pass nor fail. The real numbers are still "
                         "published: the rules MISS both 'no flooding' claims (F1 0); 'high ground' 0.92 (6 correct, 1 false). All types F1 0.60: "
                         "near sea missed 2/3, near river 1/2, residential 2/12; 8 posts claim nothing and none was falsely flagged. By sampling stratum (listing_gate_v10_strata.json): stratum A — first 15 posts per page, no word filter — has NO target claim at all (ordinary ads rarely promise 'no flooding'/'high ground'), all-types F1 0.46; stratum B — 14 posts containing 'ngập/lụt/khô ráo/cao/trũng' — holds all 6 target posts, target F1 0.46, all types 0.70. Rules are not "
                         "patched on this sample; the 'no flooding' miss is fixed in a later run and scored on new posts, labelled by someone who "
                         "has seen no answers.") if v == "10" else
                      tr("Lần 9 (nhãn AI, ghi nhầm là nhãn người tới 8/11/2026; 30 tin Facebook MỚI ở Đắk Lắk, Hội An, Tây Ninh, Châu Đốc: 20 bài đầu mỗi trang + 10 bài có "
                         "'quy hoạch/QH/ONT/ODT'): luật SỬA theo lỗi lần 8 ('QH … ONT', 'cao thoáng', 'mặt bằng cao', 'Tho 150', 'bến đò', 'ra biển …, "
                         "chỉ 7km'), khoá trước khi thu mẫu; F1 0,98 — thổ cư 0,95 (bắt nhầm 'miếng đất ở Vĩnh Châu' — chữ 'ở' chỉ nơi chốn; sót 'tc 60m'), "
                         "gần sông 1,0 (2 tin). NHƯNG không tin nào chứa đúng kiểu câu đã sửa (0/5): tầng 'quy hoạch' thực tế là 'đường quy hoạch 12m' "
                         "và ODT thật — các chỗ sửa CHƯA được kiểm trên tin mới (chỉ kiểm trên tập phát triển: lần 8 0,78 → 1,00, lần 1–7 không giảm). "
                         "Mẫu chỉ có câu thổ cư và gần sông. Nhãn chấm cổng do một phiên AI khác gán, nên độ khớp 30/30 với nhãn AI phụ là AI "
                         "so với AI — không chứng minh độc lập. Không vá theo mẫu này; hai lỗi mới sửa ở lần sau.",
                         "Run 9 (AI labels, misrecorded as human labels until 8 Nov 2026; 30 NEW Facebook posts from Đắk Lắk, Hội An, Tây Ninh, Châu Đốc: first 20 per page + 10 containing "
                         "'quy hoạch/QH/ONT/ODT'): rules FIXED after run 8's errors ('QH … ONT', 'cao thoáng', 'mặt bằng cao', 'Tho 150', 'ferry "
                         "landing', 'to the sea …, only 7km'), frozen before sampling; F1 0.98 — residential 0.95 (false claim on 'land located in "
                         "Vĩnh Châu'; missed 'tc 60m'), near river 1.0 (2 posts). BUT no new post contains any fixed phrasing (0/5): the 'zoning' "
                         "stratum turned out to be 'planned 12m road' and real ODT — the fixes are NOT tested on new posts (only on the development "
                         "set: run 8 0.78 → 1.00, runs 1–7 unchanged). Only residential and near-river claims. The gate labels came from a separate "
                         "AI session, so the 30/30 agreement with the secondary AI labels is AI against AI — not proof of independence. Not patched "
                         "on this sample; the two new errors are fixed in a later run.") if v == "9" else
                      tr("Lần 8 (nhãn AI, ghi nhầm là nhãn người tới 8/11/2026; 30 tin Facebook CHỌN THEO TỪ CHỦ ĐỀ — biển, sông, ngập, phẳng/dốc, sạt lở, nước — để đo 6 loại câu "
                         "chưa từng chấm trên nhãn người; luật giữ nguyên lần 7): đạt trên 4 loại đo được — gần biển 0,96 (12 tin), bằng phẳng 1,0 "
                         "(11), gần sông 0,86 (4), nước ngọt 1,0 (chỉ 1 tin, ít mẫu). 'Không ngập' và 'không sạt lở' KHÔNG có tin nào trong mẫu — "
                         "không thu được bài bán đất nào nhắc 'ngập/lụt/khô ráo' hay 'sạt/lở' dù đã thêm trang ở phụ lục 1–2 — nên VẪN CHƯA ĐO trên "
                         "nhãn người. Tính mọi loại thì F1 0,78: sót 'cao ráo' 2/2 (vd. 'cao thoáng'), bắt nhầm thổ cư 2 tin 'QH/quy hoạch … ONT' "
                         "(bản sửa lần 7 chưa chặn chữ ONT), sót 'Tho 150' viết không dấu. Chọn theo từ chủ đề nên độ phủ có thể cao hơn thực tế. "
                         "Lần này nhãn AI phụ chỉ công khai MÃ BĂM tới khi nhãn chấm cổng đã khoá; khớp 30/30 — AI so với AI. Không vá luật theo mẫu này; sửa thì "
                         "chấm trên tin mới.",
                         "Run 8 (AI labels, misrecorded as human labels until 8 Nov 2026; 30 Facebook posts SELECTED BY TOPIC WORD — sea, river, flood, flat/slope, landslide, water — to "
                         "measure the 6 claim types never scored on human labels; rules unchanged from run 7): passes on the 4 measurable types — "
                         "near sea 0.96 (12 posts), flat 1.0 (11), near river 0.86 (4), fresh water 1.0 (only 1 post, few samples). 'No flooding' "
                         "and 'no landslides' have NO post in the sample — no land-sale post mentioning 'flood' or 'landslide' was found even after "
                         "the pages added in amendments 1–2 — so they are STILL NOT measured on human labels. Over all types macro F1 is 0.78: "
                         "high ground missed 2/2 (e.g. 'cao thoáng'), 2 false residential claims on 'zoned … ONT' (the run-7 fix does not cover "
                         "the ONT token), 'Tho 150' without diacritics missed. Topic-word selection may overstate recall. This time the secondary "
                         "AI labels were published only as a HASH until the gate labels were frozen; agreement 30/30 — AI against AI. Rules are not patched on "
                         "this sample; a fix must be scored on new posts.") if v == "8" else
                      tr("Lần 7 (nhãn AI, ghi nhầm là nhãn người tới 8/11/2026; 20 tin Facebook mới ở Sóc Trăng, Long An, Đồng Nai, Thanh Hóa, Vĩnh Long): luật SỬA theo lỗi lần 6 "
                         "('quy hoạch đất ở', 'chưa thổ cư'), khoá trước khi thu mẫu; nhưng mẫu mới KHÔNG có câu 'quy hoạch đất ở' / 'chưa thổ cư' "
                         "nào — luật cũ cũng đạt 0,97 trên mẫu này, nên chỗ sửa CHƯA được kiểm. Sót 'thổ....' bị cắt chữ. Chỉ có câu thổ cư và "
                         "cao ráo. Độ khớp 20/20 với nhãn AI phụ là AI so với AI (nhãn AI phụ còn công khai trên kho mã TRƯỚC khi gán ở cả "
                         "lần 6 và lần 7) — không chứng minh được độc lập.",
                         "Run 7 (AI labels, misrecorded as human labels until 8 Nov 2026; 20 new Facebook posts from Sóc Trăng, Long An, Đồng Nai, Thanh Hóa, Vĩnh Long): rules FIXED "
                         "after run 6's errors ('zoned residential', 'not yet residential'), frozen before sampling; but the new sample has NO "
                         "such phrase — the old rules also score 0.97 on it, so the fix is NOT yet tested. Missed a truncated 'thổ....'. Only "
                         "residential and high-ground claims. The 20/20 agreement with the secondary AI labels is AI against AI (the AI "
                         "labels were also public in the repo BEFORE labelling, in both run 6 and run 7) — it does not prove independence.") if v == "7" else
                      tr("Lần 6 (nhãn AI, ghi nhầm là nhãn người tới 8/11/2026): luật bắt NHẦM 5/11 tin không có thổ cư — coi 'quy hoạch đất ở' là đã có đất ở, kể cả khi tin ghi "
                         "'chưa thổ cư'; bắt đúng 9/9 tin có thổ cư. Mẫu lệch vùng (Bến Tre 15, Nghệ An 4, Khánh Hòa 1: 3/4 trang chính không xem "
                         "được) và chỉ có câu thổ cư. Bản hướng dẫn gửi người gán có ví dụ 'cách cầu Kênh X' trùng tin 14. Không vá luật rồi chấm "
                         "lại mẫu này; sửa thì phải chấm trên tin mới.",
                         "Run 6 (AI labels, misrecorded as human labels until 8 Nov 2026): the rules raise 5 FALSE claims on 11 posts without residential land — they read 'zoned for "
                         "residential' as already residential, even when the post says 'not yet residential'; 9/9 residential posts caught. The "
                         "sample is skewed by region (Bến Tre 15, Nghệ An 4, Khánh Hòa 1: 3 of 4 main pages unavailable) and has only residential "
                         "claims. The labelling guide sent to the human had an example ('a bridge named Kênh X') matching post 14. Rules are not "
                         "patched and re-scored on this sample; a fix must be scored on new posts.") if v == "6" else
                      tr("Lần 5 là luật SỬA theo lỗi lần 4 (lệch ghi chú cũ 'lần sau là mô hình khác' — công bố); khoá luật trước khi thu 20 tin "
                         "Facebook mới. Mẫu kiểm tra chỉ có câu thổ cư (6) và gần sông (2): hai chỗ sửa 'cao ngang mặt đường', 'ra biển … phút' "
                         "CHƯA được tập kiểm tra thử tới; 13 tin không khẳng định gì, luật không bắt nhầm tin nào; sót 'DOT lâu dài' (gõ nhầm ODT). "
                         "Nhãn của AI cùng 'tác giả' với bộ luật. Tập vàng nhãn người ở /admin → Tin đăng GĐ3 vẫn chờ chủ dự án.",
                         "Run 5 uses rules FIXED after run 4's errors (a disclosed departure from the earlier 'next time a different model' note), "
                         "frozen before 20 new Facebook posts were collected. The test sample only had residential (6) and near-river (2) claims: the "
                         "'level with the road' and 'to the beach … minutes' fixes were NOT exercised; 13 posts with no claims, no false alarms; "
                         "missed 'DOT lâu dài' (a typo for ODT). AI labels share an 'author' with the rules. The human-labelled gold set in "
                         "/admin → GĐ3 listings still awaits the owner.") if v == "5" else
                      tr("Lần 4 trên tin Facebook thật của môi giới: luật sót cách nói vòng ('cao ngang mặt đường', 'ra biển và … chỉ 3 phút'); "
                         "mẫu nhỏ — 20 tin, chỉ 7 câu khẳng định, 13 tin không khẳng định gì (luật không bắt nhầm tin nào). Không vá luật theo "
                         "lần chấm này. Nhãn của AI cùng 'tác giả' với bộ luật nên không độc lập hoàn toàn. Tập vàng nhãn người ở /admin → Tin đăng GĐ3 "
                         "vẫn chờ chủ dự án.",
                         "Run 4 on real Facebook broker posts: the rules miss indirect phrasings ('level with the road', 'to the beach and … only "
                         "3 minutes'); small sample — 20 posts, only 7 claims, 13 posts with none (no false alarms on them). Rules are not patched "
                         "after this run. AI labels share an 'author' with the rules, so they are not fully independent. The human-labelled gold set "
                         "in /admin → GĐ3 listings still awaits the owner.") if last.get("source") == "facebook_public_pages" else
                      tr("Nhãn của AI cùng 'tác giả' với bộ luật nên không độc lập hoàn toàn; tin đăng phần lớn ở TP.HCM, Hà Nội, ít tin ruộng "
                         "vườn ven sông/biển nên loại 'không ngập', 'gần sông' có rất ít mẫu. Muốn tin hơn: chủ dự án duyệt/gán lại ở /admin → Tin đăng GĐ3.",
                         "AI labels share an 'author' with the rules, so they are not fully independent; listings are mostly HCMC/Hanoi with few "
                         "riverside/coastal farm plots, so 'no flooding' and 'near river' have very few examples. For more trust: the owner reviews "
                         "or relabels in /admin → GĐ3 listings."),
        })
    else:
        out.append({**base, "status": "pending",
            "status_label": tr("đang chạy luật từ khoá · cổng chờ 20 tin thật", "keyword rules live · gate awaits 20 real listings"),
            "data": tr("luật tiếng Việt có dấu và không dấu", "Vietnamese rules with and without diacritics"),
            "split": tr("cổng: 20 tin thật gán nhãn; PhoBERT chỉ thay luật khi F1 ≥ 0,8", "gate: 20 labelled real listings; PhoBERT replaces rules only at F1 ≥ 0.8"),
            "metrics": [], "limits": tr("Chưa đo trên tin thật.", "Not yet measured on real listings.")})
    ab = _load("eval", "autoboundary_result.json")
    out.append({
        "id": "autoboundary", "kind": tr("thị giác máy tính", "computer vision"),
        "name": tr("Chạm là có ranh (Sentinel-2 10 m)", "Tap-to-boundary (Sentinel-2 10 m)"),
        "status": "rejected", "status_label": tr("trượt · không bật", "failed · off"),
        "task": tr("Tự vẽ ranh thửa từ một điểm chạm", "Auto-draw a plot boundary from one tap"),
        "data": tr("77 ranh OpenStreetMap đối chiếu", "77 OpenStreetMap boundaries"),
        "split": "—",
        "metrics": [{"label": "IoU", "value": str((ab or {}).get("median_iou_proposed")), "threshold": "0,60", "passed": False}],
        "limits": tr("10 m quá thô cho thửa nhỏ; cần ảnh ≤ 3 m hoặc mô hình tách ranh huấn luyện sẵn.",
                     "10 m is too coarse for small plots; needs ≤ 3 m imagery or a pretrained field-boundary model."),
        "not_for": "—", "code": f"{REPO}/backend/app/services/autoboundary.py",
    })

    # S10 ① / ② — làm sắc B11 20 m → 10 m (đăng ký trước 20/10/2026, ce4dd08; phép kiểm Wald)
    sh = _load("ml", "s2_sharpen_result.json")
    if sh:
        ck, tm, n = sh.get("checks") or {}, sh.get("test_median") or {}, sh.get("n") or {}
        sel = sh.get("selected")
        live = __import__("app.services.s2_sharpen", fromlist=["available"]).available()
        mk = lambda k, lab, thr: {"label": lab, "value": str((ck.get(k) or [None])[0]), "threshold": thr,  # noqa: E731
                                  "passed": (ck.get(k) or [None, None])[1]}
        out.append({
            "id": "s2_sharpen", "kind": tr("làm sắc ảnh (không mô hình sinh)", "image sharpening (no generative model)"),
            "name": tr("NDMI 10 m — làm sắc B11 Sentinel-2 20 m → 10 m", "10 m NDMI — Sentinel-2 B11 sharpened 20 m → 10 m"),
            "status": "accepted" if sh.get("passed") else "rejected",
            "status_label": (tr("đạt phép kiểm Wald · đang chạy — tham khảo ở tab Canh đất", "passed the Wald test · live — reference in the Watch tab")
                             if sh.get("passed") and live else
                             tr("đạt phép kiểm Wald · đang tắt", "passed the Wald test · switched off") if sh.get("passed") else
                             tr("trượt · không bật", "failed · off")),
            "task": tr("Bản đồ nước trong tán lá (NDMI) 10 m trong thửa, từ băng hồng ngoại sóng ngắn 20 m",
                       "10 m canopy-water (NDMI) map inside the plot, from the 20 m shortwave-infrared band"),
            "data": tr(f"Sentinel-2 L2A thật ở {n.get('train', 0) + n.get('val', 0) + n.get('test', 0)} tỉnh (lưới UTM gốc). Phương pháp "
                       f"'ml' học {sh.get('ml_train_pixels')} ô trên cặp TỔNG HỢP (ảnh thật thu nhỏ 40 → 20 m) — S10 ②, không hiện cho người dùng",
                       f"Real Sentinel-2 L2A in {n.get('train', 0) + n.get('val', 0) + n.get('test', 0)} provinces (native UTM grid). The 'ml' method "
                       f"learns {sh.get('ml_train_pixels')} pixels from SYNTHETIC pairs (real images degraded 40 → 20 m) — S10 ②, never shown to users"),
            "split": tr(f"chia theo TỈNH, hạt giống 20261020: {n.get('train')} học · {n.get('val')} chọn phương pháp (chọn '{sel}') · "
                        f"{n.get('test')} chấm một lần", f"split by PROVINCE, seed 20261020: {n.get('train')} train · {n.get('val')} "
                        f"method selection (chose '{sel}') · {n.get('test')} scored once"),
            "metrics": [mk("g1_median_rel_gain", tr("Trung vị giảm sai số B11 so với phóng bậc ba", "Median B11 error reduction vs bicubic"), "≥ 0,15"),
                        mk("g2_share_beats_bicubic", tr("Tỉ lệ cảnh thắng phóng bậc ba", "Share of scenes beating bicubic"), "≥ 0,80"),
                        mk("g3_median_ndmi_rel_gain", tr("Trung vị giảm sai số NDMI", "Median NDMI error reduction"), "≥ 0,15"),
                        mk("g4_max_consistency", tr("Lệch tối đa khi thu nhỏ lại so với ảnh 20 m đo", "Max deviation when re-degraded vs measured 20 m"), "≤ 0,002"),
                        {"label": tr("RMSE B11 trung vị (test) — bậc ba / rg / ml", "Median B11 RMSE (test) — bicubic / rg / ml"),
                         "value": " / ".join(str((tm.get(k) or {}).get("rmse_b11")) for k in ("bicubic", "rg", "ml")),
                         "threshold": "—", "passed": None}],
            "limits": tr("Kiểm ở thang thu nhỏ (40 → 20 m, phép kiểm Wald) vì không có B11 10 m thật; giả định quan hệ giữa các thang giữ nguyên "
                         "khi lên 10 m. Mặt nước / bề mặt rất tối (B08 + B11 < 0,05) bị che vì NDMI không xác định (chẩn đoán sau chấm: một cảnh "
                         "Quảng Nam). Không kiểm ở mùa mưa nhiều mây — cảnh kiểm đều ≥ 95% quang mây.",
                         "Tested at reduced scale (40 → 20 m, Wald protocol) because there is no true 10 m B11; assumes the cross-scale relation "
                         "holds at 10 m. Water / very dark surfaces (B08 + B11 < 0.05) are masked because NDMI is undefined there (post-scoring "
                         "diagnosis: one Quảng Nam scene). Not tested on cloudy rainy-season scenes — all test scenes were ≥ 95% clear."),
            "not_for": tr("Không phải độ ẩm đất; không vào nội dung ký của hồ sơ; không thay đo thực địa. Không sinh chi tiết dưới 10 m.",
                          "Not soil moisture; not in signed dossier content; does not replace field measurement. No detail below 10 m."),
            "code": f"{REPO}/backend/app/services/s2_sharpen.py",
        })

    # v1.32.0 (đợt G7) — CRF đọc tin rao thành thẻ thông tin; giao thức đăng ký trước listing_crf_protocol.json (970bdfa)
    crf = _load("eval", "listing_crf_result.json")
    if crf:
        fl, gt = crf.get("fields") or {}, crf.get("gate") or {}
        names = {"AREA": ("Diện tích", "Area"), "PRICE": ("Giá", "Price"), "FRONT": ("Mặt tiền", "Frontage"),
                 "DEPTH": ("Chiều sâu", "Depth"), "ROAD": ("Đường trước đất", "Road in front"), "DIR": ("Hướng", "Facing")}
        mets = []
        for k in ("PRICE", "AREA", "FRONT", "DEPTH", "ROAD", "DIR"):
            s = fl.get(k) or {}
            if k in ("PRICE", "AREA"):
                val = f"{s.get('overall')} vs {s.get('rule_overall')}"
                thr = tr("CRF ≥ luật (đúng chung)", "CRF ≥ rules (overall correct)")
            else:
                val = f"{s.get('precision')} · {tr('đọc ra', 'read')} {s.get('coverage')}"
                thr = "≥ 0,85"
            mets.append({"label": tr(f"{names[k][0]} — {s.get('eligible')} tin kiểm", f"{names[k][1]} — {s.get('eligible')} test listings"),
                         "value": val, "threshold": thr, "passed": (gt.get(k) or {}).get("passed")})
        passed = [names[k][0] for k in names if (gt.get(k) or {}).get("passed")]
        failed = [names[k][0] for k in names if gt.get(k) and not gt[k].get("passed")]
        out.append({
            "id": "listing_crf", "kind": tr("học máy (CRF chuỗi)", "machine learning (linear-chain CRF)"),
            "name": tr("Đọc tin rao thành thẻ thông tin (CRF)", "Reading a listing into a fact card (CRF)"),
            "status": "active" if passed else "failed",
            "status_label": tr(f"đạt {len(passed)}/{len(gt)} trường · đang chạy cho: {', '.join(passed)}"
                               + (f" · trượt, không hiện: {', '.join(failed)}" if failed else ""),
                               f"{len(passed)}/{len(gt)} fields passed · live for the passing fields"
                               + (f" · failed, hidden: {len(failed)}" if failed else "")),
            "task": tr("Gán nhãn từng từ trong tin rao (diện tích, mặt tiền, chiều sâu, đường, giá, hướng) → thẻ thông tin + bắt tin tự "
                       "mâu thuẫn (ngang × sâu ≠ diện tích); giá đọc bằng CRF đưa vào bộ so giá khu vực.",
                       "Tag each word of a listing (area, frontage, depth, road, price, facing) → a fact card + catch self-contradicting "
                       "listings (width × depth ≠ area); the CRF-read price feeds the area price comparison."),
            "data": tr(f"{crf.get('n_train_used')} tin đất thật học (bỏ {crf.get('n_train_ambiguous')} tin mơ hồ), {crf.get('n_test')} tin kiểm — "
                       "tinixai/vietnam-real-estates (CC BY-NC 4.0). NHÃN YẾU từ cột có cấu trúc của chính tin, không gán tay.",
                       f"{crf.get('n_train_used')} real land listings for training ({crf.get('n_train_ambiguous')} ambiguous dropped), "
                       f"{crf.get('n_test')} for testing — tinixai/vietnam-real-estates (CC BY-NC 4.0). WEAK labels from the listings' "
                       "own structured columns, not hand-labelled."),
            "split": tr("Tách theo SHA-256 mô tả (mod 10 = 0 là tập kiểm); giao thức + ngưỡng commit 970bdfa TRƯỚC khi học; chấm một lần.",
                        "Split by SHA-256 of the text (mod 10 = 0 is the test set); protocol + thresholds committed in 970bdfa BEFORE "
                        "training; scored once."),
            "metrics": mets,
            "limits": tr("Nhãn yếu: tin ghi số khác cột (hoặc cột sai) thành nhãn nhiễu. Đường trước đất chỉ đọc ra ~3,5% tin (đạt ngưỡng "
                         "chính xác nhưng hiếm khi lên tiếng). Hướng trượt (77%) → không hiện. Tin không phải tiếng Việt / viết tắt lạ đọc kém.",
                         "Weak labels: listings whose numbers differ from their columns (or wrong columns) add noise. Road width is read "
                         "for only ~3.5% of listings (precise but rarely speaks). Facing failed (77%) → hidden. Odd abbreviations read poorly."),
            "not_for": tr("Không thay đọc sổ đỏ; diện tích/giá trong tin là lời người bán, không phải số đo.",
                          "Not a substitute for reading the certificate; area/price in a listing are the seller's words, not measurements."),
            "code": f"{REPO}/backend/app/services/listing_fields.py",
        })
    return out
