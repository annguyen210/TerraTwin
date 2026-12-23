"""CI bỏ qua CVE-2026-137940 (Pillow ≤ 13.0.0, ImageMath chia số nguyên làm sập tiến trình) vì TerraTwin không gọi ImageMath.

Bài này giữ lời đó đúng: ai thêm ImageMath vào backend hoặc ops thì CI đỏ — khi đó phải nâng Pillow ≥ 13.1.0 và gỡ
--ignore-vuln trong .github/workflows/ci.yml, không được giữ cả hai.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_khong_dung_imagemath():
    hits = []
    for base in (ROOT / "backend" / "app", ROOT / "ops"):
        for p in base.rglob("*.py"):
            if "ImageMath" in p.read_text(encoding="utf-8", errors="ignore"):
                hits.append(str(p.relative_to(ROOT)))
    assert not hits, f"Dùng ImageMath ở {hits}: nâng Pillow ≥ 13.1.0 rồi gỡ --ignore-vuln CVE-2026-137940 trong ci.yml"


def test_bo_qua_chi_khi_con_pillow_cu():
    # Đã nâng Pillow mà còn dòng bỏ qua → nhắc gỡ (bỏ qua thừa che lỗ hổng mới cùng mã).
    req = (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    if "--ignore-vuln CVE-2026-137940" in ci:
        assert "Pillow==13.0.0" in req, "Đã nâng Pillow — gỡ --ignore-vuln CVE-2026-137940 trong ci.yml"
