"""BẢNG ĐẤU DỰ BÁO MƯA THÁNG (v1) — chạy đúng giao thức đăng ký trước backend/data/eval/rain_forecast_v1_protocol.json
(commit 375f78f, trước khi tải dữ liệu). Chạy NGOÀI máy chủ (statsmodels, prophet, torch — ops/requirements-arena.txt):

    python ops/rain_forecast_arena.py fetch-raw        # tải mưa theo khúc (tôn trọng hạn mức Open-Meteo, chạy tiếp được)
    python ops/rain_forecast_arena.py fetch            # ghép MỘT lần → backend/data/eval/rain_forecast_v1_series.json
    python ops/rain_forecast_arena.py run <mô_hình>    # climatology, seasonal_naive, arima, sarima, sarimax_enso,
                                                       # holt_winters, prophet, rnn, lstm, bilstm, gru
    python ops/rain_forecast_arena.py report           # chọn ứng viên trên kiểm định, chấm cổng trên kiểm tra

Dự báo của từng mô hình lưu ở D:/tt-scratch/rfc/<mô_hình>.json để chạy tiếp được khi máy bị ngắt (không đổi kết quả).
Không rò rỉ tương lai: dự báo mục tiêu T với tầm h chỉ dùng dữ liệu đến điểm gốc O = T − h; tham số ARIMA họ chỉ ước lượng
trên dữ liệu đến tháng 12 năm trước năm của O.
"""
from __future__ import annotations

import hashlib
import os
import json
import math
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "backend" / "data" / "eval"
PROTO = EV / "rain_forecast_v1_protocol.json"
# RFC_DRYRUN=1: chạy thử mã trên chuỗi GIẢ LẬP (RFC_SERIES/RFC_CACHE/RFC_OUT trỏ sang thư mục tạm) để bắt lỗi trước lần chạy
# thật duy nhất — không đọc dữ liệu thật, không ghi kết quả thật.
DRY = os.environ.get("RFC_DRYRUN") == "1"
SERIES = Path(os.environ["RFC_SERIES"]) if DRY else EV / "rain_forecast_v1_series.json"
OUT = Path(os.environ["RFC_OUT"]) if DRY else EV / "rain_forecast_v1_result.json"
CACHE = Path(os.environ["RFC_CACHE"]) if DRY else Path("D:/tt-scratch/rfc")
if DRY:
    _real = {(EV / "rain_forecast_v1_series.json").resolve(), (EV / "rain_forecast_v1_result.json").resolve(), Path("D:/tt-scratch/rfc").resolve()}
    if {SERIES.resolve(), OUT.resolve(), CACHE.resolve()} & _real or EV.resolve() in OUT.resolve().parents:
        sys.exit("DỪNG — chạy thử phải trỏ RFC_SERIES / RFC_OUT / RFC_CACHE ra NGOÀI dữ liệu, kết quả và bộ nhớ đệm thật (rà mã PR #90).")
SEED = 20261211
START, END = (1991, 1), (2025, 12)
PERIODS = {"validation": ((2016, 1), (2020, 12)), "test": ((2021, 1), (2025, 12))}
HORIZONS = (1, 3)
MODELS = ("climatology", "seasonal_naive", "arima", "sarima", "sarimax_enso", "holt_winters", "prophet", "rnn", "lstm", "bilstm", "gru")
BASELINES = ("climatology", "seasonal_naive")


def mi(y: int, m: int) -> int:                       # chỉ số tháng kể từ 1991-01
    return (y - START[0]) * 12 + (m - 1)


def ym(i: int) -> tuple[int, int]:
    return START[0] + i // 12, i % 12 + 1


N = mi(*END) + 1


def _committed(path: Path) -> str:
    if DRY:
        return "dry-run"
    rel = path.relative_to(ROOT).as_posix()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    body = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True).stdout if commit else b""
    if dirty or not commit or body != path.read_bytes():
        sys.exit(f"DỪNG — {rel} có sửa chưa commit hoặc khác bản đã commit.")
    return commit


# ---------------------------------------------------------------- tải dữ liệu (một lần)
def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "TerraTwin-research/1.0 (rain forecast arena)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


RAW = Path("D:/tt-scratch/rfc_raw")
CHUNKS = [(1991, 1997), (1998, 2004), (2005, 2011), (2012, 2018), (2019, 2025)]


def fetch_raw() -> None:
    """Tải mưa ngày theo KHÚC 7 năm, lưu từng khúc (chạy tiếp được). Open-Meteo miễn phí tính mỗi 14 ngày dữ liệu là một lượt
    gọi (35 năm ≈ 913 lượt / điểm) với hạn 600 / phút, 5 000 / giờ, 10 000 / ngày → mỗi khúc ≈ 183 lượt, nghỉ 140 giây giữa
    hai khúc (≈ 26 khúc / giờ); chạm hạn ngày thì dừng, chạy lại sau 00:00 UTC. Cách tải không đổi dữ liệu theo giao thức."""
    import urllib.error
    _committed(PROTO)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.services.demo_plots import DEMO_PLOTS
    RAW.mkdir(parents=True, exist_ok=True)
    todo = [(i, lat, lon, a, b) for i, (lat, lon, _n) in enumerate(DEMO_PLOTS) for a, b in CHUNKS
            if not (RAW / f"{i:02d}_{a}.json").exists()]
    print(len(todo), "khúc còn thiếu", flush=True)
    for k, (i, lat, lon, a, b) in enumerate(todo):
        url = ("https://archive-api.open-meteo.com/v1/archive?latitude=%s&longitude=%s&start_date=%d-01-01&end_date=%d-12-31"
               "&daily=precipitation_sum&models=era5&timezone=Asia%%2FBangkok" % (lat, lon, a, b))
        for attempt in range(3):
            try:
                body = _get(url)
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")
                if e.code == 429 and ("Daily" in msg or "daily" in msg):
                    sys.exit(f"Chạm hạn NGÀY ({k}/{len(todo)} khúc xong lượt này) — chạy lại sau 00:00 UTC.")
                if e.code == 429:
                    print("429:", msg[:160], "— nghỉ 120 giây", flush=True)
                    time.sleep(120)
                    continue
                raise
        else:
            sys.exit("429 lặp lại — dừng, chạy lại sau.")
        (RAW / f"{i:02d}_{a}.json").write_bytes(body)
        print(f"điểm {i:02d} khúc {a}–{b} xong ({k + 1}/{len(todo)})", flush=True)
        if k + 1 < len(todo):
            time.sleep(140)


def fetch() -> None:
    """Ghép các khúc đã tải thành tệp dữ liệu đóng băng (một lần)."""
    _committed(PROTO)
    if SERIES.exists():
        sys.exit("DỪNG — dữ liệu đã đóng băng; giao thức chỉ cho tải một lần.")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.services.demo_plots import DEMO_PLOTS
    missing = [f"{i:02d}_{a}" for i in range(len(DEMO_PLOTS)) for a, _ in CHUNKS if not (RAW / f"{i:02d}_{a}.json").exists()]
    if missing:
        sys.exit(f"DỪNG — còn {len(missing)} khúc chưa tải (chạy fetch-raw): {missing[:5]}…")
    sites = []
    for i, (lat, lon, name) in enumerate(DEMO_PLOTS):
        days, vals, grid = [], [], None
        for a, _ in CHUNKS:
            d = json.loads((RAW / f"{i:02d}_{a}.json").read_text(encoding="utf-8"))
            days += d["daily"]["time"]
            vals += d["daily"]["precipitation_sum"]
            grid = (d.get("latitude"), d.get("longitude"))
        acc: dict[str, list] = {}
        for t, v in zip(days, vals):
            acc.setdefault(t[:7], []).append(v)
        monthly, missing_m = {}, []
        for k, v in sorted(acc.items()):
            y, m = int(k[:4]), int(k[5:7])
            full = len(v) == [31, 29 if (y % 4 == 0 and (y % 100 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
            if full and all(x is not None for x in v):
                monthly[k] = round(sum(v), 2)
            else:
                missing_m.append(k)
        sites.append({"name": name, "lat": lat, "lon": lon, "grid_lat": grid[0], "grid_lon": grid[1], "monthly": monthly,
                      "missing_months": missing_m})
        print(name, len(monthly), "tháng,", len(missing_m), "thiếu", flush=True)
    enso, src = {}, None
    try:
        txt = _get("https://psl.noaa.gov/data/correlation/nina34.anom.data").decode("utf-8", "replace")
        for line in txt.splitlines()[1:]:
            p = line.split()
            if len(p) == 13 and p[0].isdigit():
                for m, v in enumerate(p[1:], 1):
                    if float(v) > -99:
                        enso[f"{p[0]}-{m:02d}"] = float(v)
        src = "NOAA PSL nina34.anom.data"
    except Exception as e:  # noqa: BLE001
        print("PSL lỗi:", e, "→ dùng CPC sstoi.indices", flush=True)
        txt = _get("https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices").decode("utf-8", "replace")
        for line in txt.splitlines()[1:]:
            p = line.split()
            if len(p) >= 10 and p[0].isdigit():
                enso[f"{p[0]}-{int(p[1]):02d}"] = float(p[9])
        src = "CPC sstoi.indices NINO3.4 ANOM"
    out = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "source": {"rain": "Open-Meteo Archive, models=era5, daily precipitation_sum, Asia/Bangkok (tải theo khúc 7 năm)", "enso": src},
           "sites": sites, "enso": enso}
    SERIES.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("ENSO", len(enso), "tháng từ", src)


# ---------------------------------------------------------------- dữ liệu dạng mảng
def load() -> tuple[np.ndarray, np.ndarray, list[str]]:
    d = json.loads(SERIES.read_text(encoding="utf-8"))
    Y = np.full((len(d["sites"]), N), np.nan)
    for s, site in enumerate(d["sites"]):
        for k, v in site["monthly"].items():
            Y[s, mi(int(k[:4]), int(k[5:7]))] = v
    E = np.array([d["enso"].get(f"{ym(i)[0]}-{ym(i)[1]:02d}", np.nan) for i in range(N)])
    return Y, E, [s["name"] for s in d["sites"]]


def targets(period: str) -> list[int]:
    a, b = PERIODS[period]
    return list(range(mi(*a), mi(*b) + 1))


def origins() -> list[int]:
    """Mọi điểm gốc cần cho cả hai giai đoạn và hai tầm."""
    return sorted({t - h for p in PERIODS for t in targets(p) for h in HORIZONS})


def _fill(y: np.ndarray, upto: int) -> np.ndarray:
    """Tháng thiếu trong dữ liệu khớp → trung bình cùng tháng đến điểm gốc (ghi trong kết quả; tháng thiếu không được chấm)."""
    z = y[: upto + 1].copy()
    for i in np.where(np.isnan(z))[0]:
        same = z[i % 12::12][: (i // 12)]
        z[i] = np.nanmean(same) if np.isfinite(same).any() else np.nanmean(z)
    return z


# ---------------------------------------------------------------- các mô hình — trả {(site, origin): {h: mm}}
def run_climatology(Y, E):
    out = {}
    for s in range(len(Y)):
        for o in origins():
            f = {}
            for h in HORIZONS:
                t = o + h
                past = Y[s, t % 12: o + 1: 12]
                f[h] = float(np.nanmean(past))
            out[(s, o)] = f
    return out


def run_seasonal_naive(Y, E):
    return {(s, o): {h: float(Y[s, o + h - 12]) for h in HORIZONS} for s in range(len(Y)) for o in origins()}


def _arima_family(Y, E, kind: str):
    import warnings
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    warnings.filterwarnings("ignore")
    lag4 = np.r_[np.full(4, np.nan), E[:-4]]                        # Niño 3.4 trễ 4 tháng
    out = {}
    for s in range(len(Y)):
        by_year: dict[int, list[int]] = {}
        for o in origins():
            by_year.setdefault(ym(o)[0], []).append(o)
        for R, os_ in sorted(by_year.items()):
            cut = mi(R - 1, 12)                                      # tham số: dữ liệu đến tháng 12 năm trước
            ly = np.log1p(_fill(Y[s], max(os_)))
            if kind == "arima":
                mu = np.array([np.mean(ly[m: cut + 1: 12]) for m in range(12)])
                a = ly - mu[np.arange(len(ly)) % 12]
                res = ARIMA(a[: cut + 1], order=(1, 0, 1)).fit()
            elif kind == "sarima":
                res = SARIMAX(ly[: cut + 1], order=(1, 0, 1), seasonal_order=(1, 1, 1, 12)).fit(disp=False)
            else:
                x = np.nan_to_num(lag4[: len(ly)], nan=0.0)
                res = SARIMAX(ly[: cut + 1], exog=x[: cut + 1, None], order=(1, 0, 0), seasonal_order=(1, 1, 1, 12)).fit(disp=False)
            for o in os_:
                if kind == "arima":
                    r = res.append(a[cut + 1: o + 1], refit=False) if o > cut else res
                    fc = r.forecast(max(HORIZONS))
                    out[(s, o)] = {h: float(np.expm1(mu[(o + h) % 12] + fc[h - 1])) for h in HORIZONS}
                elif kind == "sarima":
                    r = res.append(ly[cut + 1: o + 1], refit=False) if o > cut else res
                    fc = r.forecast(max(HORIZONS))
                    out[(s, o)] = {h: float(np.expm1(fc[h - 1])) for h in HORIZONS}
                else:
                    r = res.append(ly[cut + 1: o + 1], exog=x[cut + 1: o + 1, None], refit=False) if o > cut else res
                    # ENSO trễ 4 tháng cho bước j: E[o + 1 + j − 4] — luôn ≤ điểm gốc với h ≤ 3 (đã biết); lấy từ chuỗi gốc, không
                    # cắt mảng x (cuối chuỗi, bước dự báo vượt quá tháng cuối có dữ liệu mưa — lỗi bắt được khi chạy thử).
                    fx = np.nan_to_num(np.array([E[o + 1 + j - 4] for j in range(max(HORIZONS))], float), nan=0.0)[:, None]
                    fc = r.forecast(max(HORIZONS), exog=fx)
                    out[(s, o)] = {h: float(np.expm1(fc[h - 1])) for h in HORIZONS}
        print(kind, "điểm", s + 1, "/", len(Y), flush=True)
    return out


def run_holt_winters(Y, E):
    import warnings
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    warnings.filterwarnings("ignore")
    out = {}
    for s in range(len(Y)):
        for o in origins():
            ly = np.log1p(_fill(Y[s], o))
            res = ExponentialSmoothing(ly, trend="add", damped_trend=True, seasonal="add", seasonal_periods=12).fit()
            fc = res.forecast(max(HORIZONS))
            out[(s, o)] = {h: float(np.expm1(fc[h - 1])) for h in HORIZONS}
        print("holt_winters điểm", s + 1, flush=True)
    return out


def run_prophet(Y, E):
    import logging
    import pandas as pd
    from prophet import Prophet
    logging.getLogger("cmdstanpy").setLevel(logging.ERROR)
    logging.getLogger("prophet").setLevel(logging.ERROR)
    out = {}
    for s in range(len(Y)):
        for o in origins():
            ly = np.log1p(_fill(Y[s], o))
            ds = pd.to_datetime([f"{ym(i)[0]}-{ym(i)[1]:02d}-01" for i in range(o + 1)])
            m = Prophet(yearly_seasonality=True, weekly_seasonality=False, daily_seasonality=False, mcmc_samples=0,
                        uncertainty_samples=0)
            m.fit(pd.DataFrame({"ds": ds, "y": ly}))
            fut = pd.DataFrame({"ds": pd.to_datetime([f"{ym(o + h)[0]}-{ym(o + h)[1]:02d}-01" for h in range(1, max(HORIZONS) + 1)])})
            fc = m.predict(fut)["yhat"].to_numpy()
            out[(s, o)] = {h: float(np.expm1(fc[h - 1])) for h in HORIZONS}
        print("prophet điểm", s + 1, flush=True)
    return out


def _nn(Y, E, cell: str, periods=("validation", "test")):
    import torch
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    L = 24
    out = {}
    for period, cutoff in [(p, c) for p, c in (("validation", mi(2015, 12)), ("test", mi(2020, 12))) if p in periods]:
        ly = np.log1p(np.vstack([_fill(Y[s], N - 1) for s in range(len(Y))]))
        mu = ly[:, : cutoff + 1].mean(1, keepdims=True)
        sd = ly[:, : cutoff + 1].std(1, keepdims=True) + 1e-6
        Z = (ly - mu) / sd
        ang = 2 * np.pi * (np.arange(N) % 12) / 12

        def window(s, o):
            idx = np.arange(o - L + 1, o + 1)
            return np.stack([Z[s, idx], np.sin(ang[idx]), np.cos(ang[idx])], 1)
        X, T = [], []
        for s in range(len(Y)):
            for o in range(L - 1, cutoff - max(HORIZONS) + 1):
                X.append(window(s, o))
                T.append([Z[s, o + 1], Z[s, o + 3]])
        X, T = torch.tensor(np.array(X), dtype=torch.float32), torch.tensor(np.array(T), dtype=torch.float32)

        class Net(torch.nn.Module):
            def __init__(self):
                super().__init__()
                kw = dict(input_size=3, hidden_size=32, batch_first=True)
                self.rnn = {"rnn": torch.nn.RNN(**kw), "lstm": torch.nn.LSTM(**kw), "gru": torch.nn.GRU(**kw),
                            "bilstm": torch.nn.LSTM(bidirectional=True, **kw)}[cell]
                self.head = torch.nn.Linear(64 if cell == "bilstm" else 32, 2)

            def forward(self, x):
                h, _ = self.rnn(x)
                return self.head(h[:, -1])
        torch.manual_seed(SEED)
        net = Net()
        opt = torch.optim.Adam(net.parameters(), lr=1e-3)
        g = torch.Generator().manual_seed(SEED)
        for ep in range(80):
            perm = torch.randperm(len(X), generator=g)
            for i in range(0, len(X), 64):
                b = perm[i: i + 64]
                opt.zero_grad()
                loss = torch.nn.functional.mse_loss(net(X[b]), T[b])
                loss.backward()
                opt.step()
        net.eval()
        need = sorted({t - h for t in targets(period) for h in HORIZONS})
        with torch.no_grad():
            for s in range(len(Y)):
                W = torch.tensor(np.array([window(s, o) for o in need]), dtype=torch.float32)
                P = net(W).numpy()
                for o, p in zip(need, P):
                    out.setdefault((s, o), {})
                    for h, z in zip(HORIZONS, p):
                        out[(s, o)][h] = float(np.expm1(z * sd[s, 0] + mu[s, 0]))
        print(cell, period, "xong, mất mát cuối", float(loss), flush=True)
    return out


RUNNERS = {"climatology": run_climatology, "seasonal_naive": run_seasonal_naive,
           "arima": lambda Y, E: _arima_family(Y, E, "arima"), "sarima": lambda Y, E: _arima_family(Y, E, "sarima"),
           "sarimax_enso": lambda Y, E: _arima_family(Y, E, "sarimax"), "holt_winters": run_holt_winters, "prophet": run_prophet,
           "rnn": lambda Y, E, **k: _nn(Y, E, "rnn", **k), "lstm": lambda Y, E, **k: _nn(Y, E, "lstm", **k),
           "bilstm": lambda Y, E, **k: _nn(Y, E, "bilstm", **k), "gru": lambda Y, E, **k: _nn(Y, E, "gru", **k)}


PER_SITE = {"climatology", "seasonal_naive", "arima", "sarima", "sarimax_enso", "holt_winters", "prophet"}


def _atomic_write(path: Path, text: str) -> None:
    """Ghi tệp tạm cạnh đích rồi os.replace — bị cắt giữa chừng thì tệp cũ còn nguyên, lần sau vẫn chạy tiếp được (rà mã PR #90)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def run(model: str) -> None:
    """Mô hình theo từng điểm chạy từng điểm một, lưu phần đã xong (<mô_hình>.part.json) và tạm dừng sau RFC_BUDGET_S giây
    (mặc định 480) — gọi lại để chạy tiếp; dự báo mỗi điểm không phụ thuộc điểm khác nên kết quả không đổi. Mạng nơ-ron học
    chung mọi điểm → chạy một lần."""
    _committed(PROTO)
    _committed(SERIES)
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{model}.json"
    if f.exists():
        print(model, "đã có — bỏ qua")
        return
    Y, E, _ = load()
    t0 = time.perf_counter()
    part = CACHE / f"{model}.part.json"
    if model not in PER_SITE:
        # Mạng nơ-ron: mỗi giai đoạn (kiểm định / kiểm tra) học một mạng riêng, độc lập → lưu theo giai đoạn, chạy nối nhiều lượt.
        st = json.loads(part.read_text(encoding="utf-8")) if part.exists() else {"fc": {}, "seconds": 0.0, "periods": []}
        for period in ("validation", "test"):
            if period in st["periods"]:
                continue
            ts = time.perf_counter()
            res = RUNNERS[model](Y, E, periods=(period,))
            # khoá có tiền tố giai đoạn: kiểm định và kiểm tra dùng chung điểm gốc 10–11/2020 — không để mô hình học cho kiểm tra
            # (đã thấy dữ liệu đến 12/2020) ghi đè dự báo của giai đoạn kiểm định (rà mã PR #90)
            for (s_, o), v in res.items():
                st["fc"][f"{period}|{s_}|{o}"] = {str(h): x for h, x in v.items()}
            st["periods"].append(period)
            st["seconds"] += time.perf_counter() - ts
            _atomic_write(part, json.dumps(st))
            if len(st["periods"]) < 2 and time.perf_counter() - t0 > float(os.environ.get("RFC_BUDGET_S", "480")) / 2:
                print(model, f"tạm dừng — xong giai đoạn {st['periods']}; gọi lại để chạy tiếp")
                return
        f.write_text(json.dumps({"seconds": round(st["seconds"], 1), "fc": st["fc"]}), encoding="utf-8")
        part.unlink()
        print(model, "xong", round(st["seconds"], 1), "giây (cộng mọi lượt)")
        return
    st = json.loads(part.read_text(encoding="utf-8")) if part.exists() else {"fc": {}, "seconds": 0.0, "sites": []}
    budget = float(os.environ.get("RFC_BUDGET_S", "480"))
    for s in range(len(Y)):
        if s in st["sites"]:
            continue
        if time.perf_counter() - t0 > budget:
            print(model, f"tạm dừng — xong {len(st['sites'])}/{len(Y)} điểm; gọi lại để chạy tiếp")
            return
        ts = time.perf_counter()
        res = RUNNERS[model](Y[s:s + 1], E)
        st["fc"].update({f"{s}|{o}": v for (_, o), v in res.items()})
        st["sites"].append(s)
        st["seconds"] += time.perf_counter() - ts
        _atomic_write(part, json.dumps(st))
    f.write_text(json.dumps({"seconds": round(st["seconds"], 1), "fc": st["fc"]}), encoding="utf-8")
    part.unlink()
    print(model, "xong", round(st["seconds"], 1), "giây (cộng mọi lượt)")


# ---------------------------------------------------------------- tổng hợp + cổng
def _errors(Y, fc: dict, period: str, h: int) -> np.ndarray:
    """Ma trận |sai số| (số tháng mục tiêu × số điểm); NaN khi tháng mục tiêu thiếu dữ liệu."""
    T = targets(period)
    A = np.full((len(T), len(Y)), np.nan)
    for i, t in enumerate(T):
        for s in range(len(Y)):
            v = fc.get(f"{period}|{s}|{t - h}", fc.get(f"{s}|{t - h}", {})).get(str(h))
            if v is not None and np.isfinite(Y[s, t]):
                A[i, s] = abs(max(0.0, v) - Y[s, t])
    return A


def report() -> None:
    import statsmodels
    import prophet
    import torch
    proto = json.loads(PROTO.read_text(encoding="utf-8"))
    pc, sc = _committed(PROTO), _committed(SERIES)
    Y, E, names = load()
    fcs = {m: json.loads((CACHE / f"{m}.json").read_text(encoding="utf-8")) for m in MODELS}
    err = {m: {p: {h: _errors(Y, fcs[m]["fc"], p, h) for h in HORIZONS} for p in PERIODS} for m in MODELS}
    mae = {m: {p: {h: float(np.nanmean(err[m][p][h])) for h in HORIZONS} for p in PERIODS} for m in MODELS}
    skill = {m: {p: {h: 1 - mae[m][p][h] / mae["climatology"][p][h] for h in HORIZONS} for p in PERIODS} for m in MODELS}
    cands = [m for m in MODELS if m not in BASELINES]
    chosen = max(cands, key=lambda m: skill[m]["validation"][1])
    rng = np.random.default_rng(SEED)
    ec, ek = err["climatology"]["test"][1], err[chosen]["test"][1]
    d = []
    for _ in range(2000):
        k = rng.integers(0, len(ec), len(ec))
        d.append(np.nanmean(ec[k]) - np.nanmean(ek[k]))
    lo, hi = float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
    checks = {"skill_ge_0_05": skill[chosen]["test"][1] >= 0.05, "delta_mae_ci_lower_gt_0": lo > 0}
    rows = [{"model": m, "baseline": m in BASELINES, "seconds": fcs[m]["seconds"],
             **{f"{p}_h{h}_mae": round(mae[m][p][h], 2) for p in PERIODS for h in HORIZONS},
             **{f"{p}_h{h}_skill": round(skill[m][p][h], 4) for p in PERIODS for h in HORIZONS}} for m in MODELS]
    per_site = [{"site": names[s], "clim_mae": round(float(np.nanmean(ec[:, s])), 1), "cand_mae": round(float(np.nanmean(ek[:, s])), 1)}
                for s in range(len(Y))]
    out = {
        "protocol": PROTO.name, "protocol_commit": pc, "protocol_sha256": hashlib.sha256(PROTO.read_bytes()).hexdigest(),
        "series_commit": sc, "series_sha256": hashlib.sha256(SERIES.read_bytes()).hexdigest(),
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "software": {"statsmodels": statsmodels.__version__, "prophet": prophet.__version__, "torch": torch.__version__, "numpy": np.__version__},
        "n_sites": len(Y), "missing_months": int(np.isnan(Y).sum()),
        "leaderboard": sorted(rows, key=lambda r: -r["test_h1_skill"]),
        "selected": {"model": chosen, "by": "kỹ năng h = 1 trên giai đoạn kiểm định 2016–2020",
                     "validation_h1_skill": round(skill[chosen]["validation"][1], 4), "test_h1_skill": round(skill[chosen]["test"][1], 4),
                     "test_h1_mae": round(mae[chosen]["test"][1], 2), "climatology_test_h1_mae": round(mae["climatology"]["test"][1], 2),
                     "delta_mae_bootstrap": {"mean": round(float(np.mean(d)), 3), "ci95": [round(lo, 3), round(hi, 3)], "n": 2000}},
        "per_site_test_h1": per_site,
        "checks": checks, "passed": all(checks.values()),
        "decision": proto["gate"]["if_pass"] if all(checks.values()) else proto["gate"]["if_fail"],
        "run_log": ("Đính chính (rà mã PR #90): lần tổng hợp đầu, dự báo mạng nơ-ron ở 2 điểm gốc chung của hai giai đoạn "
                    "(10–11/2020) bị mô hình học cho giai đoạn kiểm tra ghi đè lên giai đoạn kiểm định (rò rỉ 2/60 tháng kiểm định, chỉ "
                    "RNN / LSTM / Bi-LSTM / GRU, theo hướng có lợi cho chúng). Sửa (lưu dự báo theo giai đoạn), chạy lại 4 mạng nơ-ron và "
                    "tổng hợp. "
                    "Dữ liệu tải theo khúc 7 năm qua nhiều phiên (hạn mức miễn phí Open-Meteo), đóng băng và commit (18f3f99) trước khi "
                    "chạy mô hình. Trước lần chạy thật, chạy thử mã trên chuỗi GIẢ LẬP bắt được lỗi cắt mảng ENSO cho bước dự báo của "
                    "SARIMAX ở cuối chuỗi — sửa cú pháp lấy dữ liệu, không đổi mô hình. Các mô hình chạy theo từng điểm / từng giai "
                    "đoạn qua nhiều lượt (lưu phần đã xong); một lượt bị cắt giữa chừng thì điểm đó chạy lại từ đầu — kết quả không "
                    "phụ thuộc cách chia lượt. Tổng hợp và chấm cổng chạy một lần."),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for r in out["leaderboard"]:
        print(f"{r['model']:16s} kiểm định h1 {r['validation_h1_skill']:+.3f} | kiểm tra h1 {r['test_h1_skill']:+.3f} h3 {r['test_h3_skill']:+.3f}")
    print(json.dumps({k: out[k] for k in ("selected", "checks", "passed", "decision")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch-raw":
        fetch_raw()
    elif cmd == "fetch":
        fetch()
    elif cmd == "run" and len(sys.argv) > 2 and sys.argv[2] in RUNNERS:
        run(sys.argv[2])
    elif cmd == "report":
        report()
    else:
        sys.exit(__doc__)
