"""Máy chủ MCP (routes_mcp.py): giao thức JSON-RPC đúng chuẩn + bốn công cụ chỉ đọc."""
from __future__ import annotations

import json

import pytest

from tests.test_dossier import _issue, env  # noqa: F401 — dùng lại fixture hồ sơ (CSDL SQLite tạm, khoá ký tạm)

H = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _rpc(c, method, params=None, id_=1, headers=None):
    msg = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
    if id_ is not None:
        msg["id"] = id_
    return c.post("/mcp", content=json.dumps(msg), headers={**H, **(headers or {})})


def _tool(c, name, args):
    r = _rpc(c, "tools/call", {"name": name, "arguments": args})
    assert r.status_code == 200, r.text
    return r.json()["result"]


def test_bat_tay_va_danh_sach_cong_cu(env):  # noqa: F811
    c, _ = env
    r = _rpc(c, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
    res = r.json()["result"]
    assert res["protocolVersion"] == "2025-06-18" and res["capabilities"] == {"tools": {"listChanged": False}}
    assert res["serverInfo"]["name"] == "terratwin" and res["instructions"]
    # phiên bản lạ → máy chủ đưa bản nó hỗ trợ
    assert _rpc(c, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-06-18"
    assert _rpc(c, "notifications/initialized", id_=None).status_code == 202
    assert _rpc(c, "ping").json()["result"] == {}
    tools = _rpc(c, "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} == {"get_dossier", "verify_dossier_document", "check_listing", "water_history",
                                          "rice_calendar", "flood_index_backtest", "price_reference"}
    assert all(t["annotations"]["readOnlyHint"] and t["inputSchema"]["type"] == "object" for t in tools)


def test_loi_giao_thuc(env):  # noqa: F811
    c, _ = env
    assert c.post("/mcp", content="{not json", headers=H).json()["error"]["code"] == -32700
    assert c.post("/mcp", content=json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"}]), headers=H).json()["error"]["code"] == -32600
    assert _rpc(c, "resources/list").json()["error"]["code"] == -32601
    assert _rpc(c, "tools/call", {"name": "xoa_ho_so", "arguments": {}}).json()["error"]["code"] == -32602
    assert c.get("/mcp").status_code == 405
    # trang lạ trong trình duyệt gọi vào: chặn (chống DNS rebinding); máy chủ gọi máy chủ (không Origin) và claude.ai: cho
    from app import main
    if "*" not in main._ORIGINS:
        assert _rpc(c, "ping", headers={"Origin": "https://evil.example"}).status_code == 403
    assert _rpc(c, "ping", headers={"Origin": "https://claude.ai"}).status_code == 200


def test_tra_ho_so_theo_ma_hoac_link(env):  # noqa: F811
    c, _ = env
    d = _issue(c)
    for ref in (d["id"], d["id"].upper(), f"https://terratwin-web.vercel.app/h/{d['id']}?d=x"):
        res = _tool(c, "get_dossier", {"dossier_id": ref})
        assert res["isError"] is False, (ref, res["content"][0]["text"][:300])
        sc = res["structuredContent"]
        assert sc["id"] == d["id"] and sc["verification"]["valid"] is True and "qr" not in sc
        assert json.loads(res["content"][0]["text"])["id"] == d["id"]
    miss = _tool(c, "get_dossier", {"dossier_id": "KHONGCOMA123"})
    assert miss["isError"] is True and "khongcoma123" in miss["content"][0]["text"]


def test_kiem_tep_ho_so(env):  # noqa: F811
    c, _ = env
    d = _issue(c)
    doc = c.get(f"/api/dossier/{d['id']}").json()
    ok = _tool(c, "verify_dossier_document", {"document": doc})["structuredContent"]
    assert ok == c.post("/api/dossier/verify", json=doc).json()        # cùng một phép kiểm với trang /kiem
    doc["facts"]["location"]["area_ha"] = 99                           # sửa một con số
    bad = _tool(c, "verify_dossier_document", {"document": doc})["structuredContent"]
    assert bad != ok
    assert _tool(c, "verify_dossier_document", {"document": "abc"})["isError"] is True


def test_kiem_tin_rao_khong_ghi_dau_van_tay(env, monkeypatch):  # noqa: F811
    c, _ = env
    from app.services import listing_check, listing_print
    monkeypatch.setattr(listing_check, "check", lambda text, lat, lon: {"claims": [{"text": text}], "lat": lat, "lon": lon})
    called = []
    monkeypatch.setattr(listing_print, "record_and_compare", lambda *a, **k: called.append(a))
    res = _tool(c, "check_listing", {"text": "Đất cao ráo, không bao giờ ngập", "lat": 16.46, "lon": 107.59})
    assert res["isError"] is False and res["structuredContent"]["claims"][0]["text"].startswith("Đất cao ráo")
    assert called == []                                                 # MCP chỉ đọc: không lưu MinHash
    assert _tool(c, "check_listing", {"text": "x", "lat": 16.4, "lon": 107.5})["isError"] is True
    assert _tool(c, "check_listing", {"text": "Đất cao", "lat": 40.0, "lon": 107.5})["isError"] is True   # ngoài VN


def test_lich_su_nuoc_chi_doc_bo_nho_dem(env, monkeypatch):  # noqa: F811
    c, _ = env
    from app import routes_water
    from app.services import water_history
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(water_history, "summary", lambda lat, lon: {"lat": lat, "lon": lon, "cached": False})
    sc = _tool(c, "water_history", {"lat": 16.46, "lon": 107.59})["structuredContent"]
    assert sc == {"enabled": True, "lat": 16.46, "lon": 107.59, "cached": False}
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})
    assert _tool(c, "water_history", {"lat": 16.46, "lon": 107.59})["structuredContent"]["enabled"] is False


def test_lich_vu_va_chi_so_bao_hiem_qua_mcp_chi_doc_bo_nho_dem(env, monkeypatch):  # noqa: F811
    """v1.1 (9/12/2026): hai công cụ mới đọc ĐÚNG kết quả đã có, không khởi chạy radar."""
    c, _ = env
    from app import routes_water
    from app.services import cache_store, rice_calendar, water_history
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(water_history, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    a = {"lat": 10.295, "lon": 105.23}
    store = {}
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k))
    assert _tool(c, "rice_calendar", a)["structuredContent"]["cached"] is False
    series = [[f"{y}-{m:02d}-01", -9.0, -20.0 if m in (4, 8, 12) else -11.0] for y in range(2018, 2022) for m in range(1, 13)]
    hist = {"available": True, "first": "2018-01-01", "last": "2021-12-01", "series": series,
            "events": [{"start": "2019-10-01", "end": "2019-10-01", "peak_cover": "≥50%", "n_scenes": 2}],
            "flood_season": {"months": [9, 10, 11]}}
    hist["rice_calendar"] = rice_calendar.build({"available": True, "series": series}, 90.0)
    store[water_history.cache_key(10.295, 105.23)] = hist
    monkeypatch.setattr(water_history, "_annotate", lambda r, la=None, lo=None: r)
    rc = _tool(c, "rice_calendar", a)["structuredContent"]
    assert rc["cached"] and len(rc["rice_calendar"]["seasons"]) == 12
    fi = _tool(c, "flood_index_backtest", {**a, "cover": "50"})["structuredContent"]
    assert fi["ok"] and fi["years_triggered"] == 1 and fi["years_observed"] == 4
    bad = _tool(c, "flood_index_backtest", {**a, "months": [13]})
    assert bad["isError"]


@pytest.mark.parametrize("args", [{}, {"lat": "16", "lon": 107.5}, {"lat": 16.4}])
def test_toa_do_sai(env, args):  # noqa: F811
    c, _ = env
    assert _tool(c, "water_history", args)["isError"] is True


def test_mcp_chi_so_tu_choi_true_lam_so(env, monkeypatch):  # noqa: F811
    """Rà mã 9/12/2026 (PR #77): [true] không được thành tháng 1; "false" (chuỗi) không được thành bỏ đợt trùng đầu vụ."""
    c, _ = env
    from app import routes_water
    from app.services import cache_store, water_history
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    hist = {"available": True, "first": "2018-01-01", "last": "2022-12-01", "events": [], "flood_season": {"months": [9, 10]}}
    monkeypatch.setattr(cache_store, "get", lambda k: hist if k.startswith("water:") else None)
    monkeypatch.setattr(water_history, "_annotate", lambda r, la=None, lo=None: r)
    a = {"lat": 10.3, "lon": 105.2}
    assert _tool(c, "flood_index_backtest", {**a, "months": [True]})["isError"]
    assert _tool(c, "flood_index_backtest", {**a, "min_scenes": True})["isError"]
    assert _tool(c, "flood_index_backtest", {**a, "exclude_crop_starts": "false"})["isError"]
    assert not _tool(c, "flood_index_backtest", {**a, "exclude_crop_starts": False}).get("isError")


def test_gia_rao_khu_vuc_qua_mcp(env):  # noqa: F811
    """24/12/2026: công cụ price_reference — giá RAO (không phải định giá); có diện tích thì kèm khoảng giá tổng đúng nhóm cỡ."""
    c, _ = env
    r = _tool(c, "price_reference", {"lat": 20.9716, "lon": 106.2834})
    d = json.loads(r["content"][0]["text"]) if "content" in r else r
    assert d["available"] and {b["band"] for b in d["bands"]} <= {"nho", "lon"} and "RAO" in d["note"]
    r = _tool(c, "price_reference", {"lat": 20.9716, "lon": 106.2834, "area_m2": 250})
    e = (json.loads(r["content"][0]["text"]) if "content" in r else r)["estimate"]
    assert e["band"] == "nho" and e["low_vnd"] <= e["median_vnd"] <= e["high_vnd"] and "RAO" in e["text"]
    assert _rpc(c, "tools/call", {"name": "price_reference", "arguments": {"lat": 20.97, "lon": 106.28, "area_m2": -5}}).json()["result"]["isError"]
    assert _rpc(c, "tools/call", {"name": "price_reference", "arguments": {"lat": 20.97, "lon": 106.28, "area_m2": 0.5}}).json()["result"]["isError"]


def test_uoc_gia_rao_chon_dung_nhom_co():
    from app.services import price_ref
    small = price_ref.estimate(20.9716, 106.2834, 250)
    big = price_ref.estimate(20.9716, 106.2834, 5000)
    assert small["band"] == "nho"
    # Tuệ Tĩnh chỉ có nhóm lô nhỏ: thửa 5.000 m² KHÔNG được ra con số lấy giá/m² lô nhỏ (rà mã PR #122) — nói rõ thiếu dữ liệu
    assert (big["available"] and big["band"] == "lon") or (not big["available"] and "Chưa đủ" in big["message"])
    assert not price_ref.estimate(20.9716, 106.2834, 5)["available"]   # dưới 10 m²: dữ liệu không có, không ra "0 triệu"
    assert abs(small["median_vnd"] / 250 - price_ref.at(20.9716, 106.2834)["bands"][0]["p50"]) < 1
