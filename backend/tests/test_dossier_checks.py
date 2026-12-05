"""Đếm lượt BÊN KHÁC kiểm hồ sơ (services/dossier_checks.py): trung thực — không tính chủ hồ sơ, máy tự động, mở lại."""
from __future__ import annotations

import json

from tests.test_dossier import _issue, env  # noqa: F401 — fixture CSDL SQLite tạm + khoá ký tạm

UA_A = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) Chrome/131 Mobile Safari/537.36"}
UA_B = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1) Safari/604.1"}


def _checks(c, did, **kw):
    return c.get(f"/api/dossier/{did}", **kw).json()["checks"]


def test_mot_thiet_bi_mot_luot_moi_ngay(env):  # noqa: F811
    c, _ = env
    d = _issue(c)
    assert _checks(c, d["id"], headers=UA_A)["others"] == 1
    assert _checks(c, d["id"], headers=UA_A)["others"] == 1           # mở lại: không tăng
    s = _checks(c, d["id"], headers=UA_B)                             # thiết bị khác: tăng
    assert s["others"] == 2 and s["by_via"] == {"web": 2, "file": 0, "ai": 0} and len(s["last"]) == 10


def test_khong_tinh_chu_ho_so_va_may_tu_dong(env):  # noqa: F811
    c, _ = env
    d = _issue(c)
    assert _checks(c, d["id"], params={"self": "1"}, headers=UA_A)["others"] == 0          # trình duyệt đã phát hành
    for ua in ("Mozilla/5.0 HeadlessChrome/131", "facebookexternalhit/1.1", "curl/8.4", "python-requests/2.32", ""):
        assert _checks(c, d["id"], headers={"User-Agent": ua})["others"] == 0, ua
    assert _checks(c, d["id"], params={"e2e": "1"}, headers=UA_A)["others"] == 0
    assert _checks(c, d["id"], headers={**UA_A, "Cookie": "tt_e2e=1"})["others"] == 0


def test_kiem_tep_va_tro_ly_ai_tinh_rieng(env):  # noqa: F811
    c, _ = env
    d = _issue(c)
    doc = c.get(f"/api/dossier/{d['id']}", params={"self": "1"}).json()
    c.post("/api/dossier/verify", json=doc, headers=UA_A)
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_dossier", "arguments": {"dossier_id": d["id"]}}}
    r = c.post("/mcp", content=json.dumps(msg), headers={**UA_B, "Content-Type": "application/json"}).json()
    assert r["result"]["structuredContent"]["checks"]["by_via"]["ai"] == 1
    s = _checks(c, d["id"], params={"self": "1"})
    assert s["by_via"] == {"web": 0, "file": 1, "ai": 1} and s["others"] == 2


def test_rieng_tu_chi_luu_ma_bam(env):  # noqa: F811
    c, Session = env
    d = _issue(c)
    _checks(c, d["id"], headers=UA_A)
    from app.db import DossierCheck
    with Session() as s:
        row = s.query(DossierCheck).one()
    assert len(row.visitor) == 32 and "testclient" not in row.visitor and "Android" not in row.visitor
    assert set(vars(row)) - {"_sa_instance_state"} == {"id", "dossier_id", "day", "visitor", "via"}   # không có cột IP/UA


def test_dem_nhieu_ho_so_cho_bang_tien_do_htx(env):  # noqa: F811
    c, Session = env
    a, b = _issue(c), _issue(c, lat=16.47, lon=107.6)
    _checks(c, a["id"], headers=UA_A)
    _checks(c, a["id"], headers=UA_B)
    from app.services import dossier_checks
    with Session() as s:
        assert dossier_checks.counts(s, [a["id"], b["id"], "khongco"]) == {a["id"]: 2}
        assert dossier_checks.counts(s, []) == {}


def test_khong_tinh_tai_khoan_quan_tri(env, monkeypatch):  # noqa: F811
    c, Session = env
    d = _issue(c)
    from app import auth
    from app.main import app

    class Admin:
        id, role = 999, "admin"

    app.dependency_overrides[auth.optional_user] = lambda: Admin()
    try:
        assert _checks(c, d["id"], headers=UA_A)["others"] == 0          # nhân viên hỗ trợ mở hồ sơ: không đếm
    finally:
        app.dependency_overrides.pop(auth.optional_user, None)
    assert _checks(c, d["id"], headers=UA_A)["others"] == 1              # người ngoài cùng thiết bị: vẫn đếm


def test_ho_so_cua_toi_kem_luot_kiem(env):  # noqa: F811
    c, _ = env
    tok = c.post("/api/auth/register", json={"email": "ban@terratwin.vn", "password": "MatKhau#2026x", "name": "B"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    d = c.post("/api/dossier", json={"lat": 16.46, "lon": 107.59, "area_ha": 0.5}, headers=h).json()
    _issue(c, lat=16.5, lon=107.6)                                       # hồ sơ ẩn danh — không phải của người này
    _checks(c, d["id"], headers=UA_A)                                    # một người mua mở
    _checks(c, d["id"], headers={**UA_A, **h})                           # chủ hồ sơ mở lại: không đếm
    r = c.get("/api/dossiers/mine", headers=h).json()
    assert [x["id"] for x in r["items"]] == [d["id"]] and r["items"][0]["checks"] == 1 and r["total_checks"] == 1
    assert r["items"][0]["title"] == "16.46000, 107.59000" and r["items"][0]["url"].endswith("/h/" + d["id"])
    assert c.get("/api/dossiers/mine").status_code == 401


def test_snapshot_chi_phan_dong_bang_va_khong_dem(env):  # noqa: F811
    """5/12/2026: bộ đệm Vercel gọi /snapshot — không phải người kiểm, nên không đếm; không có phần SỐNG."""
    c, _ = env
    d = _issue(c)
    s = c.get(f"/api/dossier/{d['id']}/snapshot", headers=UA_A).json()
    assert s["id"] == d["id"] and s["facts_canonical"] and s["proof"]["signature"] and s["qr"].startswith("data:image")
    assert not {"verification", "checks", "transparency", "anchor", "monitor", "narrative", "revealed"} & set(s)
    full = c.get(f"/api/dossier/{d['id']}", params={"self": "1"}).json()
    assert full["checks"]["others"] == 0                                     # snapshot không cộng lượt
    assert {k: full[k] for k in s} == s                                      # đúng từng trường với bản đầy đủ
    assert c.get("/api/dossier/khongcoma123/snapshot").status_code == 404
