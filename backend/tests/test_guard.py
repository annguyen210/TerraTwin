"""A2 — rào chắn con số cho LLM: số bịa KHÔNG được lọt tới người dùng."""
from app.services import guard


def test_gives_number_present_in_source_through():
    src = "TerraScore: 72/100. Độ mặn đo được 3,1 phần nghìn."
    out, removed = guard.strip_invented_numbers(
        "Điểm của bạn là 72/100, độ mặn 3,1‰.", guard.numbers_in(src))
    assert removed == []
    assert "72" in out and "3,1" in out


def test_invented_number_is_redacted():
    # Nguồn KHÔNG hề nhắc tới 8,5 hay 96% — model bịa ra.
    src = "TerraScore: 72/100. Nguy cơ xâm nhập mặn ở mức trung bình."
    out, removed = guard.strip_invented_numbers(
        "Độ mặn hiện tại là 8,5 phần nghìn, khả năng thiệt hại 96%.",
        guard.numbers_in(src))
    assert "8,5" not in out
    assert "96" not in out
    assert guard.REDACT in out
    assert len(removed) == 2


def test_benign_days_and_years_pass():
    out, removed = guard.strip_invented_numbers(
        "Trong 7 ngày tới, tương tự mùa lũ 2020.", allowed=set())
    assert removed == []
    assert "7" in out and "2020" in out


def test_stats_counts_redactions():
    before = guard.stats()["numbers_removed"]
    guard.strip_invented_numbers("giá trị 4321 đồng", allowed=set())
    after = guard.stats()["numbers_removed"]
    assert after == before + 1


def test_copilot_output_is_guarded(monkeypatch):
    """Đầu-cuối: LLM trả câu có số bịa → answer() phải ẩn nó trước khi tới người."""
    from app.services import copilot, llm
    from app.schemas import Location

    # LLM giả bịa một con số tiền lớn KHÔNG thể có trong facts (vốn là chỉ số 0–100).
    monkeypatch.setattr(llm, "complete",
                        lambda *a, **k: "Thiệt hại ước tính lên tới 4.321.000 đồng.")
    res = copilot.answer("ruộng tôi có mặn không?", Location(lat=10.24, lon=106.38))
    assert "4.321.000" not in res.answer
    assert guard.REDACT in res.answer



def test_so_am_noi_bang_chu_giam_khong_bi_che():
    """Kiểm trên production 29/11/2026: nguồn '-2.5 ngày', LLM viết 'giảm 2,5 ngày' → từng bị che thành '[số đã ẩn]'."""
    from app.services import guard
    src = "Ngày mưa rất to: 7.7 → 5.2 ngày; -2.5 ngày (3 mô hình: -2.9 đến +0.3)"
    out, rm = guard.guard_llm("Số ngày mưa rất to giảm 2,5 ngày, các mô hình từ giảm 2,9 ngày đến tăng 0,3 ngày.", src)
    assert rm == [] and "2,5" in out and "2,9" in out
    out, rm = guard.guard_llm("Số ngày mưa rất to tăng 2,5 ngày.", src)          # đảo chiều: chữ 'tăng' với số âm → vẫn che
    assert rm == ["2,5"]
    out, rm = guard.guard_llm("Giảm 9,9 ngày.", src)                             # số bịa không có trong nguồn → che
    assert rm == ["9,9"]



def test_dau_am_unicode_va_co_dau_cach():
    """Kiểm trên Chrome 29/11/2026: '(… từ ‑ 43.1 % đến + 43.5 %)' — dấu âm U+2011 cách số một dấu cách bị che nhầm."""
    from app.services import guard
    src = "Lượng mưa ngày lớn nhất: +23% (3 mô hình: -43.1% đến +43.5%)"
    for ans in ("thay đổi từ ‑ 43.1 % đến + 43.5 %", "từ − 43,1 % đến 43,5 %", "từ - 43.1% đến 43.5%", "từ –43,1 %"):
        out, rm = guard.guard_llm(ans, src)
        assert rm == [], (ans, rm)
    out, rm = guard.guard_llm("SSP5‑8.5 và 2041‑2050", "phát thải cao (SSP5-8.5); 2041–2050")
    assert rm == []
    out, rm = guard.guard_llm("từ ‑ 77.7 %", src)                       # số bịa vẫn bị che
    assert rm == ["77.7"]



def test_gach_dau_dong_khong_phai_dau_am():
    """Kiểm production 1/1/2027: "- 12 / 7 / 2017" trong danh sách bị che ngày vì gạch đầu dòng đọc thành dấu âm."""
    from app.services.guard import guard_llm
    src = "Đợt nước: 2017-07-12 đến 2017-09-13 phủ 25-50%; 2018-07-20; chỉ số -2.5 ngày"
    text = "Các đợt:\n- 12 / 7 / 2017 – 13 / 9 / 2017, phủ 25–50 %;\n  - 20 / 7 / 2018.\nMùa khô - 2.5 ngày."
    out, removed = guard_llm(text, src)
    assert "[số đã ẩn]" not in out and removed == []
    # dấu âm thật giữa câu vẫn là dấu âm: nguồn không có -7.3 thì "- 7.3" bị che
    out2, removed2 = guard_llm("Nhiệt độ thay đổi - 7.3 độ.", src)
    assert removed2 == ["7.3"]
    # rà mã PR #168: dấu trừ toán học "−" đầu dòng và "năm 2050 −2,5" (dấu dính vào số) vẫn là số âm → khớp nguồn -2.5, không bị che
    assert guard_llm("Mùa khô:\n− 2,5 ngày so với nay.", src)[1] == []
    assert guard_llm("Thay đổi năm 2050 −2,5 ngày.", src)[1] == []
