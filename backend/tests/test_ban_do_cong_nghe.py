"""26/11/2026 — bản đồ công nghệ phải TRUNG THỰC: đủ mục, mỗi mục có lý do, tệp mã được dẫn phải tồn tại thật."""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
PATH = re.compile(r"((?:backend/|frontend/|ops/|app/|services/|components/|lib/|public/|data/|tests/|\.github/)[\w./*-]+\.(?:py|tsx?|json|js|yml|onnx|md))(?!\w)")   # json TRƯỚC js: không thì ".json" bị cắt thành ".js"


def test_du_muc_va_co_ly_do():
    assert len(D["items"]) == 413
    assert all(x["status"] in ("used", "platform", "plan", "no") and len(x["note"]) > 15 for x in D["items"])
    assert sum(D["counts"].values()) == 413
    from collections import Counter
    assert D["counts"] == dict(Counter(x["status"] for x in D["items"]))   # số đếm khớp từng mục, không ghi tay


def test_co_ke_hoach_phai_ghi_dieu_kien():
    """2/12/2026: 'Có kế hoạch' không được là lời hứa suông — mỗi mục ghi rõ điều kiện (tài khoản, GPU, máy chủ…)."""
    plan = [x for x in D["items"] if x["status"] == "plan"]
    assert plan and all("Điều kiện" in x["note"] or "Khi " in x["note"] for x in plan), [x["item"] for x in plan]


def test_tep_duoc_dan_ton_tai():
    missing = []
    for x in D["items"]:
        for ref in PATH.findall(x["note"]):
            cands = [ROOT / ref, ROOT / "backend" / ref, ROOT / "backend" / "app" / ref, ROOT / "frontend" / ref]
            if "*" in ref:
                ok = any(glob.glob(str(c)) for c in cands)
            else:
                ok = any(c.exists() for c in cands)
            if not ok:
                missing.append((x["item"], ref))
    assert not missing, missing


def test_muc_khong_dung_deu_co_lo_trinh():
    """8/12/2026: mỗi mục 'không dùng' ghi KHI NÀO cần (quy mô / dữ liệu), đã có cách khác, hay không bao giờ — số đếm khớp."""
    from collections import Counter
    no = [x for x in D["items"] if x["status"] == "no"]
    assert no and all(x.get("roadmap", {}).get("kind") in ("scale", "data", "replaced", "never") for x in no)
    assert all(len(x["roadmap"]["when"]) > 15 for x in no)
    assert not [x["item"] for x in D["items"] if x["status"] != "no" and "roadmap" in x]
    assert D["roadmap_counts"] == dict(Counter(x["roadmap"]["kind"] for x in no))
    by = {x["item"]: x for x in D["items"]}
    assert by["Server-Sent Events (SSE)"]["status"] == "used" and by["Monte Carlo Simulation (MCMC)"]["status"] == "used"
