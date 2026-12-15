"""Phòng dữ liệu /du-lieu (v1.22.0, 14/12/2026 — đợt D của file full upgrade): DuckDB-WASM trong trình duyệt + Parquet.

Máy chủ không chạy DuckDB nên bài kiểm ở đây ghim DỮ LIỆU: tệp Parquet tĩnh phải đúng là kho đóng băng analog_v1 (SHA-256
nguồn + tệp), đủ 1 098 dòng, đúng cột trang mô tả; và bản đồ công nghệ ghi DuckDB 'đang dùng' kèm nơi dùng thật.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARQUET = ROOT / "frontend" / "public" / "data" / "diem-radar-1098.parquet"
MANIFEST = ROOT / "frontend" / "public" / "data" / "diem-radar-1098.json"
CORPUS = ROOT / "backend" / "data" / "analog_corpus.npz"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_parquet_dung_kho_dong_bang_va_ma_bam():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["rows"] == 1098 and m["name"] == "diem_radar"
    assert m["source_sha256"] == _sha(CORPUS)            # dựng từ đúng kho đã đóng băng, không đọc lại radar
    assert m["parquet_sha256"] == _sha(PARQUET)          # tệp công khai không bị sửa tay sau khi dựng
    assert PARQUET.read_bytes()[:4] == b"PAR1" and PARQUET.read_bytes()[-4:] == b"PAR1"
    names = [c["name"] for c in m["columns"]]
    assert names[:6] == ["ma_diem", "bo", "tinh_cu", "huyen_cu", "vi_do", "kinh_do"]
    assert {"so_dot_nuoc", "so_canh_radar", "tung_co_nuoc", "cao_do_m", "cach_song_km"} <= set(names)
    assert all(len(c["desc"]) > 5 for c in m["columns"])  # cột nào cũng có mô tả tiếng Việt hiện trên trang


def test_cau_mau_chi_dung_cot_co_that():
    """Câu mẫu trên trang chỉ được gọi cột có trong tệp Parquet (bảng diem_radar)."""
    import re
    src = (ROOT / "frontend" / "lib" / "dataRoom.ts").read_text(encoding="utf-8")
    cols = {c["name"] for c in json.loads(MANIFEST.read_text(encoding="utf-8"))["columns"]}
    used = set(re.findall(r"\b(tinh_cu|huyen_cu|vi_do|kinh_do|cao_do_m|do_doc_do|chenh_cao_m|cach_bien_km|cach_song_km|so_dot_nuoc|"
                          r"so_canh_radar|tung_co_nuoc|ma_diem)\b", src))
    assert used and used <= cols


def test_duckdb_tu_host_khong_mo_cdn():
    pkg = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert pkg["dependencies"]["@duckdb/duckdb-wasm"] == "1.32.0"      # ghim bản ổn định (thẻ latest trên npm là bản dev)
    assert "copy-duckdb.mjs" in pkg["scripts"]["postinstall"]
    assert "frontend/public/duckdb/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    csp = (ROOT / "frontend" / "next.config.mjs").read_text(encoding="utf-8")
    # bộ máy wasm + phần mở rộng parquet/json đều tự host → CSP không thêm host nào cho DuckDB
    assert "jsdelivr" not in csp and "unpkg" not in csp and '"https://extensions.duckdb.org"' not in csp


def test_phan_mo_rong_tu_host_ghim_ma_bam():
    """Thử bản xem trước 15/12/2026: tải phần mở rộng thẳng từ extensions.duckdb.org trong trình duyệt hỏng → tự host, kiểm SHA-256."""
    import re
    script = (ROOT / "frontend" / "scripts" / "copy-duckdb.mjs").read_text(encoding="utf-8")
    assert 'DUCKDB_CORE = "v1.4.3"' in script                              # @duckdb/duckdb-wasm 1.32.0 = DuckDB v1.4.3
    pins = dict(re.findall(r"(parquet|json): \"([0-9a-f]{64})\"", script))
    assert set(pins) == {"parquet", "json"}
    assert "sha(buf) !== want" in script                                  # lệch mã băm thì không ghi tệp
    room = (ROOT / "frontend" / "lib" / "dataRoom.ts").read_text(encoding="utf-8")
    assert "custom_extension_repository" in room and "/duckdb/ext" in room
    page = (ROOT / "frontend" / "app" / "du-lieu" / "page.tsx").read_text(encoding="utf-8")
    assert "await loadTable(d, tb.name)" in page                          # nạp bảng lần lượt, không song song


def test_ban_do_cong_nghe_ghi_duckdb_dang_dung():
    d = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    x = next(i for i in d["items"] if i["item"] == "DuckDB")
    assert x["status"] == "used" and "/du-lieu" in x["note"] and "roadmap" not in x
