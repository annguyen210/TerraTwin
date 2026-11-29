"""26/11/2026 — /metrics định dạng Prometheus: cần khoá cron/admin; đếm theo MẪU route, không lộ toạ độ."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services import metrics


def test_can_khoa(monkeypatch):
    c = TestClient(app)
    assert c.get("/metrics").status_code == 401
    monkeypatch.setenv("TERRATWIN_CRON_KEY", "k-123")
    assert c.get("/metrics", headers={"X-Cron-Key": "sai"}).status_code == 401


def test_dinh_dang_va_mau_route(monkeypatch):
    monkeypatch.setenv("TERRATWIN_CRON_KEY", "k-123")
    c = TestClient(app)
    c.get("/api/high-ground?lat=99&lon=99")                 # 422 — toạ độ ngoài VN, không gọi mạng
    r = c.get("/metrics", headers={"X-Cron-Key": "k-123"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    t = r.text
    assert '# TYPE terratwin_http_requests_total counter' in t
    assert 'route="/api/high-ground",method="GET",status="422"' in t
    assert "lat=99" not in t and "99" not in t.split("terratwin_http_requests_total")[1].split("\n")[0]
    assert 'terratwin_http_request_duration_seconds_bucket{route="/api/high-ground",le="+Inf"}' in t


def test_histogram_cong_don():
    metrics.observe("/x", "GET", 200, 0.2)
    metrics.observe("/x", "GET", 200, 3.0)
    t = metrics.render()
    assert 'terratwin_http_request_duration_seconds_bucket{route="/x",le="0.25"} 1' in t
    assert 'terratwin_http_request_duration_seconds_count{route="/x"} 2' in t


def test_chuoi_theo_phut_p95_va_lap_phut_trong(monkeypatch):
    """29/11/2026 — bảng giám sát /admin: chuỗi theo phút, phút không có request = 0, p95 đúng, 5xx đếm riêng."""
    monkeypatch.setattr(metrics, "_series", [])
    monkeypatch.setattr(metrics, "_cur", {"minute": None, "n": 0, "c4": 0, "c5": 0, "samples": [], "max": 0.0})
    monkeypatch.setattr(metrics, "_START", 6000.0 * 60)
    t0 = 6000 * 60 + 5
    with metrics._lock:
        for i in range(100):
            metrics._tick(200, (i + 1) / 1000, now=t0)          # 1…100 ms
        metrics._tick(503, 0.5, now=t0 + 1)
        metrics._tick(404, 0.01, now=t0 + 120)                  # phút thứ 3; phút thứ 2 trống
    s = metrics.ops_summary(minutes=10, now=t0 + 125)
    rows = s["series"]
    assert [r["n"] for r in rows] == [101, 0, 1]
    assert rows[0]["c5"] == 1 and rows[2]["c4"] == 1 and rows[1]["p95_ms"] is None
    assert 94 <= rows[0]["p95_ms"] <= 97 and 49 <= rows[0]["p50_ms"] <= 53
    assert s["totals"]["requests"] == 102 and s["totals"]["errors_5xx"] == 1


def test_lay_mau_ho_chua_gioi_han_bo_nho(monkeypatch):
    monkeypatch.setattr(metrics, "_cur", {"minute": None, "n": 0, "c4": 0, "c5": 0, "samples": [], "max": 0.0})
    monkeypatch.setattr(metrics, "_series", [])
    with metrics._lock:
        for i in range(5000):
            metrics._tick(200, 0.1, now=60.0)
    assert len(metrics._cur["samples"]) == metrics._CAP and metrics._cur["n"] == 5000


def test_api_bang_giam_sat_can_quan_tri():
    c = TestClient(app)
    assert c.get("/api/admin/ops-metrics").status_code == 401
