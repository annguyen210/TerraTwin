"""SBOM CycloneDX + phân loại giấy phép thư viện (ops/sbom.py) — 8/12/2026."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("sbom", ROOT / "ops" / "sbom.py")
sbom = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sbom)


def test_phan_loai_giay_phep():
    c = sbom.classify
    assert c("MIT") == c("Apache-2.0") == c("BSD-3-Clause") == c("ISC") == "permissive"
    assert c("LGPL-3.0-or-later") == c("MPL-2.0") == "weak"
    assert c("GPL-3.0-only") == "copyleft" and c("GNU General Public License v3 (GPLv3)") == "copyleft"
    assert c("AGPL-3.0") == c("SSPL-1.0") == c("BUSL-1.1") == "deny"
    assert c("") == c("UNKNOWN") == c("SEE LICENSE IN LICENSE.txt") == "unknown"
    assert c("(MIT OR GPL-3.0)") == "permissive"                       # OR → lựa chọn dễ nhất
    assert c("Apache-2.0 AND LGPL-3.0-or-later") == "weak"               # AND → điều kiện khó nhất
    assert c("MIT AND AGPL-3.0") == "deny"


def test_doc_package_lock_va_sinh_cyclonedx(tmp_path):
    lock = {"lockfileVersion": 3, "packages": {
        "": {"name": "frontend", "version": "1.0.0"},
        "node_modules/next": {"version": "16.4.6", "license": "MIT"},
        "node_modules/@img/sharp-libvips-linux-x64": {"version": "1.2.0", "license": "LGPL-3.0-or-later"},
        "node_modules/xau": {"version": "0.1.0", "license": "AGPL-3.0", "dev": True},
        "node_modules/la": {"version": "2.0.0"}}}
    p = tmp_path / "package-lock.json"
    p.write_text(json.dumps(lock), encoding="utf-8")
    comps = sbom.npm_components(str(p))
    by = {x["name"]: x for x in comps}
    assert by["next"]["purl"] == "pkg:npm/next@16.4.6" and by["next"]["class"] == "permissive"
    assert by["@img/sharp-libvips-linux-x64"]["purl"] == "pkg:npm/%40img/sharp-libvips-linux-x64@1.2.0"
    assert by["@img/sharp-libvips-linux-x64"]["class"] == "weak" and by["la"]["class"] == "unknown"
    s = sbom.summary(comps)
    assert s["deny"] == []                                               # gói AGPL chỉ ở nhóm dev → không chặn bản chạy thật
    bom = sbom.cyclonedx("terratwin-frontend", "1.0.0", comps)
    assert bom["bomFormat"] == "CycloneDX" and bom["specVersion"] == "1.5" and bom["serialNumber"].startswith("urn:uuid:")
    assert bom["metadata"]["component"] == {"type": "application", "name": "terratwin-frontend", "version": "1.0.0"}
    nx = next(x for x in bom["components"] if x["name"] == "next")
    assert nx["licenses"] == [{"license": {"id": "MIT"}}]
    assert next(x for x in bom["components"] if x["name"] == "xau")["scope"] == "optional"


def test_chan_khi_ban_chay_that_co_agpl(tmp_path, monkeypatch):
    monkeypatch.setattr(sbom, "python_components", lambda: [
        {"type": "library", "name": "goi-xau", "version": "1", "purl": "pkg:pypi/goi-xau@1", "license": "AGPL-3.0",
         "class": "deny", "dev": False}])
    assert sbom.main(["--out", str(tmp_path), "--check"]) == 1
    assert (tmp_path / "terratwin-backend.cdx.json").exists() and (tmp_path / "terratwin-frontend.cdx.json").exists()
    # dự án thật hôm nay: không gói nào bị chặn
    monkeypatch.undo()
    assert sbom.main(["--out", str(tmp_path), "--check"]) == 0
