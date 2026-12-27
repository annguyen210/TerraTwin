"""v1.51.0 — bản tin sáng theo từng thửa: việc cần làm hôm nay, xếp theo ưu tiên công khai; email chỉ khi đã xác thực."""
from __future__ import annotations

from types import SimpleNamespace as NS

from app.services import brief_plan as bp, reqlang


def _rows(p0, p1=0.0):
    from datetime import date, timedelta
    return [{"date": (date(2026, 12, 27) + timedelta(days=i)).isoformat(), "precip": (p0 if i == 0 else p1 if i == 1 else 0.0),
             "et0": 3.0, "tmax": 30.0} for i in range(7)]


def test_muc_xep_theo_uu_tien_va_mua_lon(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(bp, "_weather", lambda lat, lon: _rows(40.0, 30.0))
    p = NS(id=1, name="Ruộng A", lat=10.0, lon=106.0)
    items = bp.plot_items(None, 1, p, {1: [{"level": "danger", "headline": "Ruộng A: lũ thượng nguồn 225 mm"}]})
    assert [i["kind"] for i in items][:2] == ["danger", "heavy_rain"]
    assert items[0]["text"] == "lũ thượng nguồn 225 mm"            # bỏ tên thửa lặp lại
    assert "70 mm" in items[1]["text"]


def test_yen_thi_noi_thang(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(bp, "_weather", lambda lat, lon: None)
    items = bp.plot_items(None, 1, NS(id=2, name="B", lat=10.0, lon=106.0), {})
    assert items == [{"kind": "calm", "score": 0, "text": "Không có gì bất thường."}]


def test_email_chi_khi_da_xac_thuc(monkeypatch):
    from app.services import brief
    u = NS(id=1, email_verified=0, consent_alerts=1)
    assert brief._email(None, u, "x") == 0
