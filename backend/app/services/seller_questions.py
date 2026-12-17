"""CÂU NÊN HỎI NGƯỜI BÁN (v1.30.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có", bản 2/3).

Kết quả kiểm tin rao cho ra nhiều khối (câu khẳng định, giá, giấy tờ, các bước). Người mua cầm điện thoại gọi người bán cần
MỘT danh sách ngắn: hỏi gì, theo thứ tự nào, và vì sao hỏi. Mỗi câu hỏi sinh từ ĐÚNG một dấu hiệu của chính tin đó — mâu thuẫn
vị trí, radar bác câu "không ngập", giá thấp bất thường, cụm rủi ro giấy tờ — cộng hai câu nền ai mua đất cũng nên hỏi.

Không bịa thêm dấu hiệu, không kết luận người bán gian dối; câu hỏi trung tính để người bán trả lời được.
"""
from __future__ import annotations

from app.services.reqlang import tr

MAX_Q = 8
# câu hỏi theo nhóm rủi ro giấy tờ (services/listing_risk.py GROUPS)
PAPER_Q = {
    "vi_bang": ("Đất đã có sổ đứng tên anh/chị chưa? Có ra văn phòng công chứng ký hợp đồng chuyển nhượng được không?",
                "Is the land certificate in your name? Can we sign a transfer contract at a notary office?"),
    "giay_tay": ("Mình ký hợp đồng ở văn phòng công chứng và sang tên được không, hay chỉ có giấy tay?",
                 "Can we sign at a notary and register the transfer, or is it only handwritten papers?"),
    "chua_so": ("Khi nào có sổ? Cho tôi số hồ sơ đang làm để tôi tự hỏi văn phòng đăng ký đất đai.",
                "When will the certificate be issued? Please give me the application number so I can ask the registration office."),
    "gop_von": ("Lô này có quyết định phê duyệt dự án hoặc cho phép tách thửa không? Số quyết định là gì?",
                "Does this lot have a project approval or subdivision permit? What is the decision number?"),
    "so_chung": ("Sổ đứng tên những ai? Các đồng sở hữu có ký đồng ý bán không? Thửa có tách riêng được không?",
                 "Whose names are on the certificate? Will all co-owners sign their consent? Can the plot be split off?"),
    "nong_nghiep": ("Trên sổ bao nhiêu m² là đất ở, bao nhiêu m² là đất nông nghiệp? Muốn lên thổ cư phải nộp khoảng bao nhiêu?",
                    "How many m² on the certificate are residential and how many farmland? Roughly what fee to convert?"),
    "quy_hoach": ("Bao nhiêu m² nằm trong lộ giới / quy hoạch / hành lang? Trang sổ có ghi không?",
                  "How many m² fall in the road reserve / zoning / corridor? Is it written on the certificate?"),
    "the_chap": ("Sổ đang thế chấp ở ngân hàng nào, còn nợ bao nhiêu? Ai trả để giải chấp, trước hay sau khi ký?",
                 "Which bank holds the mortgage and how much is owed? Who pays it off, before or after signing?"),
    "tranh_chap": ("Tranh chấp / kê biên với ai, đã giải quyết xong chưa? Có văn bản kết thúc không?",
                   "Who is the dispute / seizure with, and is it resolved? Is there a written decision?"),
    "ep_coc": ("Vì sao cần bán gấp? Tôi cần vài ngày kiểm giấy tờ trước khi đặt cọc — anh/chị đồng ý chứ?",
               "Why the rush? I need a few days to check the papers before any deposit — is that all right?"),
}
_DISPUTE = {"tranh chap", "bi ke bien"}


def build(rows: list[dict], paper: dict | None, price: dict | None) -> dict:
    """Danh sách câu hỏi [{q, why}] theo thứ tự quan trọng + chữ trơn để chép/gửi."""
    qs: list[tuple[int, str, str]] = []
    for r in rows:
        if r["verdict"] != "contradicted":
            continue
        if r["type"] == "location":
            qs.append((0, tr("Tin ghi địa danh khác chỗ tôi đang xem — chính xác là thửa nào? Cho tôi số tờ bản đồ, số thửa.",
                             "The listing names a different place from the one I'm checking — which plot exactly? Please give the map "
                             "sheet and parcel numbers."), r["evidence"]))
        elif r["type"] in ("no_flood", "high_ground"):
            qs.append((1, tr(f"Tin ghi “{r['sentence']}”. Lần nước lên gần nhất ở đây là khi nào, nước tới đâu, mấy ngày thì rút?",
                             f"The listing says “{r['sentence']}”. When did water last rise here, how high, and how many days to drain?"),
                       r["evidence"]))
        else:
            qs.append((3, tr(f"Tin ghi “{r['sentence']}” — số đo cho thấy khác. Anh/chị kiểm lại giúp được không?",
                             f"The listing says “{r['sentence']}” — the measurements say otherwise. Could you double-check?"),
                       r["evidence"]))
    if price and price.get("verdict") in ("very_low", "low"):
        qs.append((2, tr("Vì sao giá thấp hơn hẳn các tin cùng khu vực? Đất có vướng gì không — ngập, lối đi, quy hoạch, tranh chấp?",
                         "Why is the price well below similar listings nearby? Is anything wrong — flooding, access, zoning, a dispute?"),
                   price.get("message", "")))
    for i in (paper or {}).get("items") or ():
        gid = i["id"]
        if gid == "the_chap":
            ph = set(i.get("phrases") or ())
            ids = (["tranh_chap"] if ph & _DISPUTE else []) + (["the_chap"] if not ph or ph - _DISPUTE else [])
        else:
            ids = [gid]
        for k in ids:
            if k in PAPER_Q:
                qs.append((2 if i.get("severity") == "high" else 4, tr(*PAPER_Q[k]), i.get("why", "")))
    if any(r["type"] == "residential" and r["verdict"] == "insufficient" for r in rows) and not any(
            i["id"] == "nong_nghiep" for i in (paper or {}).get("items") or ()):
        qs.append((4, tr(*PAPER_Q["nong_nghiep"]), tr("Vệ tinh không đọc được loại đất ghi trên sổ.",
                                                      "Satellites can't read the land type written on the certificate.")))
    # hai câu nền — ai mua đất cũng nên hỏi; LUÔN có mặt ở cuối (rà mã PR #112: trước đây bị cắt khi tin có nhiều dấu hiệu)
    base = [(tr("Cho tôi xem sổ gốc và giấy tờ tuỳ thân người đứng tên; số tờ bản đồ, số thửa là bao nhiêu?",
                "May I see the original certificate and the owner's ID? What are the map sheet and parcel numbers?"),
             tr("Có số tờ, số thửa thì tự hỏi được văn phòng đăng ký đất đai về thế chấp, tranh chấp, quy hoạch.",
                "With the sheet and parcel numbers you can ask the registration office about mortgages, disputes and zoning.")),
            (tr("Đất có lối đi riêng ra đường công cộng không, rộng bao nhiêu mét?",
                "Does the plot have its own access to a public road, and how wide is it?"),
             tr("Lối đi chung / nhờ đất người khác là nguồn tranh chấp hay gặp và ảnh hưởng giá.",
                "Shared or borrowed access is a common source of disputes and affects the price."))]
    seen, out = set(), []
    for _p, q, why in sorted(qs, key=lambda x: x[0]):
        if q in seen:
            continue
        seen.add(q)
        out.append({"q": q, "why": why})
        if len(out) >= MAX_Q - len(base):
            break
    out += [{"q": q, "why": why} for q, why in base]
    text = "\n".join(f"{n}. {x['q']}" for n, x in enumerate(out, 1))
    return {"questions": out, "text": text,
            "note": tr("Mỗi câu hỏi sinh từ một dấu hiệu của chính tin này (hai câu cuối ai mua đất cũng nên hỏi). Câu hỏi trung tính — "
                       "không kết luận người bán gian dối.",
                       "Each question comes from a sign in this listing (the last two apply to any land purchase). Neutral wording — "
                       "not an accusation against the seller.")}
