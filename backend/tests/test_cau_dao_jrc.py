"""v1.62.0 — cầu dao chung cho WMS của JRC: máy chủ JRC tạm ngưng thì sàng lọc EUDR không chờ nguồn chắc chắn hỏng."""
from __future__ import annotations

import io as _io

from app.services import jrc_wms


class _Resp(_io.BytesIO):
    def __init__(self, url: str, ctype: str, body: bytes = b"x"):
        super().__init__(body)
        self._url, self.headers = url, {"Content-Type": ctype}

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _reset(monkeypatch):
    monkeypatch.setattr(jrc_wms, "_down_until", 0.0)


def test_trang_tam_ngung_mo_cau_dao_va_khong_goi_lai(monkeypatch):
    _reset(monkeypatch)
    calls = []

    def fake(req, timeout=0):
        calls.append(req.full_url)
        return _Resp("https://joint-research-centre.ec.europa.eu/temporary-unavailability-services_en", "text/html")
    monkeypatch.setattr(jrc_wms.urllib.request, "urlopen", fake)
    assert jrc_wms.get_png("https://ies-ows.jrc.ec.europa.eu/x", {}, tries=2) is None
    assert len(calls) == 1 and not jrc_wms.available()          # bị chuyển hướng: không thử lượt 2
    assert jrc_wms.get_png("https://ies-ows.jrc.ec.europa.eu/y", {}) is None
    assert len(calls) == 1                                       # cầu dao mở: không gọi mạng


def test_loi_xml_khong_mo_cau_dao_png_tra_ve(monkeypatch):
    _reset(monkeypatch)
    monkeypatch.setattr(jrc_wms.urllib.request, "urlopen",
                        lambda req, timeout=0: _Resp("https://ies-ows.jrc.ec.europa.eu/x", "application/vnd.ogc.se_xml"))
    assert jrc_wms.get_png("https://ies-ows.jrc.ec.europa.eu/x", {}) is None and jrc_wms.available()
    monkeypatch.setattr(jrc_wms.urllib.request, "urlopen",
                        lambda req, timeout=0: _Resp("https://ies-ows.jrc.ec.europa.eu/x", "image/png", b"PNG"))
    assert jrc_wms.get_png("https://ies-ows.jrc.ec.europa.eu/x", {}) == b"PNG"


def test_het_gio_mo_cau_dao_roi_tu_dong_lai(monkeypatch):
    _reset(monkeypatch)
    now = [1000.0]
    monkeypatch.setattr(jrc_wms.time, "monotonic", lambda: now[0])

    def boom(req, timeout=0):
        raise TimeoutError("timed out")
    monkeypatch.setattr(jrc_wms.urllib.request, "urlopen", boom)
    assert jrc_wms.get_png("https://ies-ows.jrc.ec.europa.eu/x", {}, tries=2) is None and not jrc_wms.available()
    now[0] += jrc_wms.OPEN_S + 1
    assert jrc_wms.available()                                   # hết hạn: thử lại được
