"""CÁC BƯỚC MUA ĐẤT AN TOÀN, XẾP THEO KẾT QUẢ KIỂM TIN (v1.27.0, 16/12/2026 — đợt G4 của file full upgrade).

Kiểm tin rao cho ra dấu hiệu rủi ro (giấy tờ — services/listing_risk.py; số đo — services/listing_check.py). Người mua cần biết
LÀM GÌ, THEO THỨ TỰ NÀO: bước nền (xem sổ gốc → hỏi văn phòng đăng ký → đặt cọc có điều kiện → công chứng → sang tên) cộng các
bước chỉ thêm khi tin có dấu hiệu tương ứng (giải chấp, tách thửa, chờ có sổ, hỏi chuyển mục đích, xem lại mùa lũ…). Mỗi bước có
danh sách "phải làm sau bước nào"; thứ tự in ra là một SẮP XẾP TÔ-PÔ (Kahn) của đồ thị đó — bước nào cũng đứng sau mọi bước nó
phụ thuộc; giữa các bước cùng sẵn sàng thì ưu tiên bước sinh ra từ rủi ro mức cao. Đồ thị có vòng là lỗi lập trình → báo ngay.

Lời khuyên viết chung theo quy trình chuyển nhượng phổ biến, không trích điều khoản; không thay luật sư/công chứng viên.
"""
from __future__ import annotations

import heapq

from app.services.reqlang import tr

# (mã, VI, EN, vì sao VI, vì sao EN, phải sau, khi nào thêm: None = luôn có; tập mã rủi ro / "flood" = có ít nhất một)
STEPS: list[tuple[str, str, str, str, str, tuple[str, ...], frozenset[str] | None]] = [
    ("xem_so", "Xem sổ gốc, so tên người bán với giấy tờ tuỳ thân", "See the original certificate; match the seller's name to their ID",
     "Mọi bước sau dựa trên sổ thật — bản chụp có thể bị sửa.", "Every later step relies on the real certificate — photos can be altered.",
     (), None),
    ("cho_so", "Chờ tới khi đất có sổ đứng tên người bán — chưa đặt cọc", "Wait until the land has a certificate in the seller's name — no deposit yet",
     "Tin nhắc vi bằng / giấy tay / chưa có sổ / góp vốn: chưa đủ điều kiện chuyển nhượng.",
     "The listing mentions a bailiff record / handwritten papers / no certificate / capital contribution: not yet transferable.",
     ("xem_so",), frozenset({"vi_bang", "giay_tay", "chua_so", "gop_von"})),
    ("tra_quy_hoach", "Tra quy hoạch ở cổng chính thức của tỉnh", "Check zoning on the province's official portal",
     "Đất trong quy hoạch, lộ giới, hành lang bị hạn chế xây và có thể bị thu hồi.",
     "Land in a zoning reservation, road reserve or corridor has building limits and can be taken back.",
     ("xem_so",), None),
    ("chuyen_muc_dich", "Hỏi có được chuyển lên đất ở không và ước tiền sử dụng đất", "Ask whether it can become residential and estimate the fee",
     "Tin nhắc đất nông nghiệp / chưa lên thổ cư: không được xây nhà nếu chưa chuyển mục đích.",
     "The listing mentions farmland / not yet residential: no house until the land use is converted.",
     ("tra_quy_hoach",), frozenset({"nong_nghiep"})),
    ("hoi_vpdk", "Hỏi văn phòng đăng ký đất đai: thế chấp, tranh chấp, kê biên", "Ask the land registration office about mortgages, disputes, seizures",
     "Tình trạng pháp lý mới nhất nằm ở văn phòng đăng ký, không nằm trong lời người bán.",
     "The latest legal status sits with the registration office, not in the seller's words.",
     ("xem_so",), None),
    ("tach_thua", "Có văn bản đồng ý của các đồng sở hữu, hoặc tách thửa trước", "Get the co-owners' written consent, or subdivide first",
     "Tin nhắc sổ chung / chưa tách sổ: bán phần của mình cần đồng ý của người cùng sổ.",
     "The listing mentions a shared / undivided certificate: selling a share needs the co-owners' consent.",
     ("hoi_vpdk",), frozenset({"so_chung"})),
    ("xem_tai_cho", "Xem tận nơi: ranh giới, mốc, lối đi, hỏi hàng xóm", "Visit the plot: boundaries, markers, access, ask neighbours",
     "Ranh giới và lối đi trên thực địa có thể khác sổ.", "Boundaries and access on the ground can differ from the certificate.",
     ("xem_so",), None),
    ("xem_mua_lu", "Hỏi hàng xóm về mùa lũ, xem lại lịch sử nước radar của thửa", "Ask neighbours about the flood season; review the plot's radar water history",
     "Câu 'không ngập / cao ráo' trong tin trái với số đo radar.", "The listing's 'never floods / high ground' claim contradicts the radar.",
     ("xem_tai_cho",), frozenset({"flood"})),
    # v1.29.0 (đợt G6): giá/m² trong tin thấp hơn ≥ 90% tin rao cùng cỡ cùng huyện (services/price_ref.py)
    ("hoi_vi_sao_re", "Hỏi rõ vì sao giá thấp hơn hẳn khu vực, kiểm từng lý do", "Ask why the price is far below the area, and check each reason",
     "Giá trong tin thấp hơn khoảng 90% tin rao đất cùng cỡ cùng huyện — đất rẻ bất thường thường có lý do (ngập, giấy tờ, quy "
     "hoạch, lối đi) hoặc là tin “mồi”.",
     "The listing's price is below about 90% of similar land listings in the district — unusually cheap land usually has a "
     "reason (flooding, papers, zoning, access) or is a bait listing.",
     ("xem_tai_cho",), frozenset({"gia_re"})),
    ("dat_coc", "Đặt cọc bằng giấy viết rõ điều kiện hoàn cọc", "Pay a deposit with written refund conditions",
     "Ghi rõ: hoàn cọc nếu tra quy hoạch, thế chấp, tranh chấp có vấn đề hoặc không công chứng được.",
     "Write down: refund if zoning, mortgage or dispute checks fail or notarisation is impossible.",
     ("tra_quy_hoach", "hoi_vpdk", "xem_tai_cho"), None),
    ("giai_chap", "Người bán giải chấp — ngân hàng xoá thế chấp trên sổ", "Seller releases the mortgage — the bank clears it on the certificate",
     "Tin nhắc đang thế chấp ngân hàng: chưa giải chấp thì không công chứng chuyển nhượng được.",
     "The listing mentions a bank mortgage: no notarised transfer until it is released.",
     ("dat_coc",), frozenset({"the_chap_ngan_hang"})),
    # rà mã PR #106: tranh chấp / kê biên không phải việc của ngân hàng — phải được giải quyết xong (có văn bản) TRƯỚC khi đặt cọc
    ("xong_tranh_chap", "Chờ tranh chấp / kê biên được giải quyết xong, có văn bản", "Wait until the dispute / seizure is resolved, in writing",
     "Tin nhắc tranh chấp hoặc kê biên: đất đang có tranh chấp, bị kê biên thì không chuyển nhượng được.",
     "The listing mentions a dispute or seizure: disputed or seized land cannot be transferred.",
     ("hoi_vpdk",), frozenset({"tranh_chap"})),
    ("cong_chung", "Ký hợp đồng chuyển nhượng tại văn phòng công chứng", "Sign the transfer contract at a notary office",
     "Chuyển nhượng quyền sử dụng đất phải có hợp đồng công chứng hoặc chứng thực.",
     "A land-use right transfer needs a notarised or certified contract.",
     ("dat_coc",), None),
    ("sang_ten", "Nộp thuế, phí và đăng ký sang tên", "Pay taxes and fees; register the transfer",
     "Chưa đăng ký sang tên thì quyền của người mua chưa được ghi nhận.", "Until the transfer is registered, the buyer's right is not recorded.",
     ("cong_chung",), None),
]
# bước sinh ra từ rủi ro phải xong trước khi ký công chứng / đặt cọc — thêm cạnh khi bước đó có mặt
EXTRA_EDGES = [("cho_so", "dat_coc"), ("chuyen_muc_dich", "dat_coc"), ("xem_mua_lu", "dat_coc"), ("hoi_vi_sao_re", "dat_coc"),
               ("tach_thua", "cong_chung"), ("giai_chap", "cong_chung"), ("xong_tranh_chap", "dat_coc")]
HIGH = {"vi_bang", "giay_tay", "chua_so", "gop_von", "tranh_chap"}
DISPUTE_PHRASES = {"tranh chap", "bi ke bien"}        # còn lại của nhóm the_chap là thế chấp ngân hàng


class CycleError(ValueError):
    pass


def topo_order(nodes: list[str], edges: list[tuple[str, str]], rank: dict[str, int]) -> list[str]:
    """Kahn: lấy dần nút không còn cạnh vào; giữa các nút sẵn sàng chọn `rank` nhỏ nhất (hàng đợi ưu tiên) → kết quả tất định.
    Còn nút chưa lấy được = đồ thị có vòng → CycleError."""
    indeg = {n: 0 for n in nodes}
    out: dict[str, list[str]] = {n: [] for n in nodes}
    for a, b in edges:
        if a in indeg and b in indeg:
            out[a].append(b)
            indeg[b] += 1
    ready = [(rank[n], n) for n in nodes if indeg[n] == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        _r, n = heapq.heappop(ready)
        order.append(n)
        for m in out[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                heapq.heappush(ready, (rank[m], m))
    if len(order) != len(nodes):
        raise CycleError(sorted(set(nodes) - set(order)))
    return order


def plan(risk_ids: set[str], flood_contradicted: bool = False, the_chap_phrases: set[str] | None = None,
         price_low: bool = False) -> dict:
    """Danh sách bước theo thứ tự phải làm cho kết quả kiểm tin này. Nhóm "the_chap" của listing_risk gộp cả thế chấp ngân hàng lẫn
    tranh chấp / kê biên — `the_chap_phrases` (cụm đã khớp) tách hai việc; không có thì coi là thế chấp ngân hàng.
    `price_low`: giá trong tin thấp bất thường so với khu vực (price_ref "very_low") → thêm bước hỏi vì sao rẻ."""
    flags = set(risk_ids) | ({"flood"} if flood_contradicted else set()) | ({"gia_re"} if price_low else set())
    if "the_chap" in flags:
        ph = set(the_chap_phrases or ())
        if not ph or ph - DISPUTE_PHRASES:
            flags.add("the_chap_ngan_hang")
        if ph & DISPUTE_PHRASES:
            flags.add("tranh_chap")
    chosen = [s for s in STEPS if s[6] is None or s[6] & flags]
    ids = [s[0] for s in chosen]
    edges = [(a, s[0]) for s in chosen for a in s[5]] + [(a, b) for a, b in EXTRA_EDGES]
    # bước do rủi ro mức cao sinh ra được ưu tiên khi cùng sẵn sàng; còn lại giữ thứ tự khai báo
    rank = {s[0]: (i - 100 if s[6] is not None and s[6] & (flags & (HIGH | {"flood", "gia_re"})) else i) for i, s in enumerate(chosen)}
    order = topo_order(ids, edges, rank)
    by = {s[0]: s for s in chosen}
    steps = []
    for k, sid in enumerate(order, 1):
        s = by[sid]
        why = tr(s[3], s[4])
        if sid == "dat_coc" and "ep_coc" in flags:
            why += tr(" Tin có lời giục cọc / bán gấp — đừng để bị giục bỏ qua các bước trên.",
                      " The listing pushes for a quick deposit — do not let it rush you past the steps above.")
        steps.append({"n": k, "id": sid, "text": tr(s[1], s[2]), "why": why, "added": s[6] is not None,
                      "after": [a for a in s[5] if a in by] + [a for a, b in EXTRA_EDGES if b == sid and a in by]})
    return {"steps": steps, "added": sum(1 for s in steps if s["added"]),
            "note": tr("Thứ tự theo quy trình chuyển nhượng phổ biến, mỗi bước đứng sau các bước nó cần (sắp xếp tô-pô). Không thay"
                       " luật sư hay công chứng viên.",
                       "Order follows the usual transfer process; each step comes after the steps it needs (topological sort). Not a"
                       " substitute for a lawyer or notary.")}
