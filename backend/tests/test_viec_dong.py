"""Việc đồng 7 ngày (services/field_week.py, 24/12/2026): quy tắc phun / bón / gặt / tưới theo dự báo, ngưỡng công khai."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _rows(spec):
    return [{"date": f"2026-12-{24 + i:02d}", "precip": p, "et0": e, "tmax": t, "source": "open-meteo"}
            for i, (p, e, t) in enumerate(spec)]


def test_quy_tac_phun_bon_gat_tuoi():
    from app.services import field_week as fw
    r = fw.plan(_rows([(0, 3, 30), (8, 2, 28), (60, 1, 26), (0, 5, 36), (0, 5, 33), (0, 6, 34), (2, 4, 31)]))
    d = {x["date"]: x for x in r["days"]}
    assert d["2026-12-24"]["spray"] == "avoid"            # hôm sau mưa 8 mm → không phun hôm nay
    assert d["2026-12-26"]["spray"] == "avoid" and d["2026-12-26"]["fertilize"] == "avoid"   # mưa 60 mm
    assert d["2026-12-25"]["fertilize"] == "avoid"        # 8 + 60 mm trong 2 ngày
    assert d["2026-12-27"]["spray"] == "cool"             # 36 °C → chỉ phun sáng sớm / chiều mát
    assert d["2026-12-28"]["spray"] == "ok" and d["2026-12-28"]["irrigate"]   # khô, bốc hơi lớn → tưới
    assert any("TRƯỚC ngày đó" in s for s in r["summary"])                   # mưa ≥ 50 mm trong 3 ngày → nhắc gặt trước
    assert "CHƯA xét gió" in r["note"] and r["rules"]["spray_rain_mm"] == 5.0
    assert r["days"][0]["label"].startswith("Thứ 5")      # 24/12/2026 là thứ Năm
    # Ngày cuối: hôm sau ngoài dự báo → KHÔNG được coi là khô (rà mã PR #124)
    assert r["days"][-1]["spray"] == "unknown" and r["days"][-1]["fertilize"] == "unknown"
    assert r["days"][-1]["irrigate"] is None and r["days"][-2]["irrigate"] is None   # cửa sổ 3 ngày bị cụt → không kết luận


def test_o_thieu_khong_phai_bang_0():
    from app.services import field_week as fw
    rows = _rows([(0, 6, 30)] * 7)
    rows[1]["missing"] = ["precip"]                       # nguồn không có mưa ngày 2 (realdata điền 0.0)
    rows[3]["missing"] = ["et0"]
    r = fw.plan(rows)
    assert r["days"][0]["spray"] == "unknown" and r["days"][1]["spray"] == "unknown"
    assert r["days"][1]["precip_mm"] is None
    assert r["days"][2]["irrigate"] is None               # cửa sổ có ô et0 thiếu
    short = fw.plan(_rows([(0, 3, 30)] * 5))
    assert short["n_days"] == 5 and any("chỉ có 5 ngày" in s for s in short["summary"])


def test_thieu_du_bao_thi_noi_ro():
    from app.services import field_week as fw
    assert not fw.plan(None)["available"] and not fw.plan(_rows([(0, 1, 30)]))["available"]


def test_duong_api(monkeypatch):
    from app.main import app
    from app.services import realdata
    monkeypatch.setattr(realdata, "weather_7d", lambda la, lo: _rows([(0, 3, 30)] * 7))
    c = TestClient(app)
    j = c.get("/api/field-week?lat=20.9716&lon=106.2834").json()
    assert j["available"] and len(j["days"]) == 7 and all(x["spray"] == "ok" for x in j["days"][:-1])
    assert c.get("/api/field-week?lat=1&lon=106").status_code == 422
