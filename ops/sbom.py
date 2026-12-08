"""SBOM + QUÉT GIẤY PHÉP THƯ VIỆN (8/12/2026) — danh mục thành phần phần mềm theo chuẩn CycloneDX 1.5 (JSON).

Ngân hàng, doanh nghiệp mua phần mềm ngày càng đòi SBOM (danh sách MỌI thư viện kèm phiên bản, giấy phép) để rà lỗ hổng và
rủi ro pháp lý. Tự sinh bằng thư viện chuẩn của Python — không phụ thuộc công cụ ngoài:
  · backend: mọi gói Python ĐANG CÀI (importlib.metadata — gồm cả gói kéo theo), giấy phép lấy từ License-Expression →
    License → phân loại Trove "License :: …".
  · frontend: package-lock.json (lockfileVersion 3) — mọi gói kèm phiên bản, giấy phép, cờ dev.
Phân loại (không phải tư vấn pháp lý — luật sư duyệt trước khi bán):
  · deny       AGPL, SSPL, BUSL, Commons Clause — chạy dịch vụ mạng là có thể buộc công khai mã / cấm dùng thương mại.
  · copyleft   GPL (không phải LGPL) — phải xem cách dùng.
  · weak       LGPL, MPL, EPL — dùng thương mại được khi liên kết động / không sửa thư viện; ghi nhận.
  · unknown    không khai giấy phép — liệt kê để người duyệt.
  · permissive MIT, BSD, Apache, ISC… — biểu thức "A OR B" lấy lựa chọn dễ nhất, "A AND B" lấy điều kiện khó nhất.
Dùng:  python ops/sbom.py --out sbom [--check]     (--check: thoát mã 1 nếu có gói "deny" ngoài nhóm dev)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RANK = {"permissive": 0, "weak": 1, "unknown": 2, "copyleft": 3, "deny": 4}


def classify_one(lic: str) -> str:
    s = (lic or "").strip().strip("()").upper()
    if not s or s in ("UNKNOWN", "NONE", "UNLICENSED") or s.startswith("SEE LICENSE"):
        return "unknown"
    if re.search(r"AGPL|AFFERO|SSPL|SERVER SIDE PUBLIC|BUSL|BUSINESS SOURCE|COMMONS.CLAUSE", s):
        return "deny"
    if re.search(r"LGPL|LESSER GENERAL|MPL|MOZILLA|EPL|ECLIPSE", s):
        return "weak"
    if re.search(r"\bGPL|GENERAL PUBLIC LICENSE", s):
        return "copyleft"
    return "permissive"


def classify(expr: str) -> str:
    """Biểu thức SPDX đơn giản: OR → lựa chọn dễ nhất; AND → điều kiện khó nhất."""
    e = (expr or "").strip()
    if not e:
        return "unknown"
    if re.search(r"\s+OR\s+", e, re.I):
        return min((classify(p) for p in re.split(r"\s+OR\s+", e.strip("()"), flags=re.I)), key=RANK.get)
    if re.search(r"\s+AND\s+", e, re.I):
        return max((classify(p) for p in re.split(r"\s+AND\s+", e.strip("()"), flags=re.I)), key=RANK.get)
    return classify_one(e)


def _py_license(md) -> str:
    expr = md.get("License-Expression")
    if expr:
        return expr.strip()
    lic = (md.get("License") or "").strip()
    if lic and len(lic) <= 60 and "\n" not in lic and lic.upper() != "UNKNOWN":
        return lic
    tro = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
    tro = [t for t in tro if t not in ("OSI Approved",)]
    return " OR ".join(tro) if tro else (lic[:60] if lic and "\n" not in lic else "")


def python_components() -> list[dict]:
    seen, out = set(), []
    for d in metadata.distributions():
        name = (d.metadata.get("Name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        lic = _py_license(d.metadata)
        out.append({"type": "library", "name": name, "version": d.version or "",
                    "purl": f"pkg:pypi/{name.lower()}@{d.version}", "license": lic, "class": classify(lic), "dev": False})
    return sorted(out, key=lambda c: c["name"].lower())


def npm_components(lock_path: str) -> list[dict]:
    with open(lock_path, encoding="utf-8") as f:
        lock = json.load(f)
    out = []
    for path, p in (lock.get("packages") or {}).items():
        if not path:
            continue
        name = p.get("name") or path.rsplit("node_modules/", 1)[-1]
        lic = p.get("license")
        lic = lic if isinstance(lic, str) else (lic or {}).get("type", "") if isinstance(lic, dict) else ""
        out.append({"type": "library", "name": name, "version": p.get("version", ""),
                    "purl": f"pkg:npm/{name.replace('@', '%40', 1) if name.startswith('@') else name}@{p.get('version', '')}",
                    "license": lic, "class": classify(lic), "dev": bool(p.get("dev"))})
    return sorted(out, key=lambda c: (c["name"].lower(), c["version"]))


def cyclonedx(app: str, version: str, comps: list[dict]) -> dict:
    def lic_block(l: str) -> list[dict]:
        if not l:
            return []
        if re.fullmatch(r"[A-Za-z0-9.+-]+", l):
            return [{"license": {"id": l}}]
        return [{"expression": l}] if re.search(r"\s(OR|AND)\s", l) else [{"license": {"name": l}}]
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                     "tools": [{"vendor": "TerraTwin", "name": "ops/sbom.py"}],
                     "component": {"type": "application", "name": app, "version": version}},
        "components": [{"type": c["type"], "name": c["name"], "version": c["version"], "purl": c["purl"],
                        "licenses": lic_block(c["license"]),
                        **({"scope": "optional"} if c["dev"] else {})} for c in comps],
    }


def summary(comps: list[dict]) -> dict:
    by: dict[str, int] = {}
    for c in comps:
        by[c["class"]] = by.get(c["class"], 0) + 1
    flag = [f"{c['name']}@{c['version']} ({c['license'] or 'không khai'})" for c in comps
            if c["class"] in ("deny", "copyleft") and not c["dev"]]
    return {"n": len(comps), "by_class": by, "review": flag,
            "deny": [c for c in comps if c["class"] == "deny" and not c["dev"]]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="sbom")
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    sets = {"backend": python_components(),
            "frontend": npm_components(os.path.join(ROOT, "frontend", "package-lock.json"))}
    bad = 0
    for part, comps in sets.items():
        with open(os.path.join(a.out, f"terratwin-{part}.cdx.json"), "w", encoding="utf-8") as f:
            json.dump(cyclonedx(f"terratwin-{part}", a.version, comps), f, ensure_ascii=False, indent=1)
        s = summary(comps)
        print(f"{part}: {s['n']} thành phần · " + " · ".join(f"{k} {v}" for k, v in sorted(s["by_class"].items(), key=lambda kv: RANK[kv[0]])))
        for r in s["review"]:
            print(f"   CẦN XEM: {r}")
        weak = [c for c in comps if c["class"] == "weak" and not c["dev"]]
        if weak:
            print(f"   giấy phép yếu LGPL/MPL ({len(weak)} — dùng được khi liên kết động, ghi nhận): "
                  + ", ".join(sorted({c['name'] for c in weak})[:15]))
        unknown = [c for c in comps if c["class"] == "unknown" and not c["dev"]]
        if unknown:
            print(f"   không khai giấy phép ({len(unknown)}): " + ", ".join(f"{c['name']}@{c['version']}" for c in unknown[:15]))
        bad += len(s["deny"])
    if a.check and bad:
        print(f"CHẶN: {bad} thư viện giấy phép AGPL/SSPL/BUSL trong bản chạy thật.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
