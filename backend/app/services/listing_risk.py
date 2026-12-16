"""DẤU HIỆU RỦI RO GIẤY TỜ TRONG TIN RAO (v1.25.0, 15/12/2026 — đợt G2).

Vệ tinh không đọc được sổ đỏ — nhưng CHỮ trong tin rao thường tự nói ra rủi ro pháp lý: "vi bằng", "giấy tay", "sổ chung",
"đang làm sổ", "góp vốn", "lộ giới", "đang thế chấp", "bán gấp, cọc giữ chỗ"… Mô-đun này dò một lượt mọi cụm từ đó bằng
Aho-Corasick (services/textsearch.py) trên chữ đã bỏ dấu, rồi với MỖI nhóm ghi: vì sao đáng để ý và tự kiểm thế nào.

  · Câu PHỦ ĐỊNH ("không tranh chấp", "không dính quy hoạch") và câu "sổ riêng, pháp lý sạch" là LỜI CAM KẾT của người bán,
    không phải bằng chứng — tách riêng thành "Tin nói giấy tờ sạch — hãy tự kiểm".
  · Không kết luận người bán gian dối; không thay luật sư/công chứng viên. Lời giải thích viết chung, không trích điều khoản
    (luật đất đai đổi theo thời gian và theo tỉnh) — luôn chỉ người dùng tới nơi kiểm chính thức.
  · Chữ tin rao không lưu (giống services/listing_check.py).
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from app.services.reqlang import tr
from app.services.textsearch import AhoCorasick

# (mã, mức, nhãn VI, nhãn EN, vì sao VI, vì sao EN, tự kiểm VI, tự kiểm EN, cụm từ — KHÔNG DẤU, chữ thường)
GROUPS: list[tuple[str, str, str, str, str, str, str, str, list[str]]] = [
    ("vi_bang", "high", "Mua bán bằng vi bằng", "Sale by bailiff record (vi bằng)",
     "Vi bằng của thừa phát lại chỉ ghi nhận một sự việc (giao tiền, giao giấy) — không thay hợp đồng chuyển nhượng có công chứng"
     " hoặc chứng thực, không dùng để sang tên được.",
     "A bailiff's record only witnesses an event (money or papers handed over) — it does not replace a notarised transfer"
     " contract and cannot be used to register the transfer.",
     "Hỏi thẳng: đất đã có sổ đứng tên người bán chưa, có ra văn phòng công chứng ký hợp đồng chuyển nhượng được không.",
     "Ask directly whether the land has a certificate in the seller's name and whether a notarised transfer contract is possible.",
     ["vi bang"]),
    ("giay_tay", "high", "Giấy tờ tay", "Handwritten papers",
     "Mua bán bằng giấy viết tay, không công chứng/chứng thực — không đăng ký sang tên được, dễ tranh chấp.",
     "A handwritten sale without notarisation cannot be registered and is easily disputed.",
     "Chỉ giao tiền khi ký hợp đồng chuyển nhượng tại công chứng và nộp hồ sơ sang tên.",
     "Only pay when a transfer contract is signed at a notary and the registration file is lodged.",
     ["giay tay", "giay viet tay", "giay to tay", "hop dong tay", "mua ban tay"]),
    ("chua_so", "high", "Chưa có sổ / đang làm sổ", "No certificate yet / certificate pending",
     "Đất chưa có giấy chứng nhận quyền sử dụng đất (sổ) thì chưa đủ điều kiện chuyển nhượng — tiền đặt cọc ở thế yếu.",
     "Land without a land-use certificate cannot yet be transferred — any deposit is exposed.",
     "Đề nghị xem sổ gốc trước khi đặt cọc; nếu 'đang làm sổ', xin số hồ sơ và tự hỏi văn phòng đăng ký đất đai.",
     "Ask to see the original certificate before any deposit; if it is 'in progress', get the file number and ask the land"
     " registration office yourself.",
     ["chua co so", "chua ra so", "chua cap so", "dang lam so", "dang cho so", "cho ra so", "cho cap so", "so dang lam",
      "sap co so", "sap ra so", "khong co so", "dat chua so"]),
    ("gop_von", "high", "Góp vốn / phân lô tự phát", "Capital-contribution deal / informal subdivision",
     "Mua nền qua hợp đồng góp vốn, hợp tác, hoặc đất phân lô tự phát — nhiều nơi chưa được phép phân lô, người mua có thể"
     " không nhận được sổ riêng.",
     "Buying a lot through a capital-contribution or cooperation contract, or an informal subdivision — many are not"
     " authorised, and the buyer may never receive an individual certificate.",
     "Xin xem quyết định phê duyệt dự án / cho phép tách thửa; tra quy hoạch ở cổng chính thức của tỉnh.",
     "Ask for the project approval / subdivision permit; check zoning on the province's official portal.",
     ["gop von", "hop dong hop tac", "phan lo ban nen", "phan lo tu phat", "chia lo tu phat"]),
    ("so_chung", "medium", "Sổ chung / chưa tách sổ", "Shared certificate / not yet subdivided",
     "Nhiều người hoặc cả lô lớn chung một sổ — bán phần của mình cần các đồng sở hữu đồng ý hoặc phải tách thửa, mà tách"
     " thửa phải đủ diện tích tối thiểu tỉnh quy định.",
     "Several owners or a whole large lot on one certificate — selling one share needs the co-owners' consent or a"
     " subdivision, which must meet the province's minimum plot size.",
     "Hỏi sổ đứng tên những ai; hỏi thửa có tách được theo diện tích tối thiểu của tỉnh không.",
     "Ask whose names are on the certificate and whether the plot can be split under the province's minimum size.",
     ["so chung", "chung so", "so hong chung", "so do chung", "dong so huu", "dong su dung", "so tong", "chua tach so",
      "cho tach so", "chua tach thua"]),
    ("nong_nghiep", "medium", "Đất nông nghiệp / chưa lên thổ cư", "Farmland / not yet residential",
     "Đất nông nghiệp không được xây nhà ở; lên đất ở cần đúng quy hoạch sử dụng đất và quyết định của cơ quan có thẩm"
     " quyền, kèm tiền sử dụng đất — lời hứa 'lên thổ được' không phải bảo đảm.",
     "Farmland cannot hold a house; converting to residential needs the land-use plan to allow it, an official decision"
     " and a land-use fee — a promise that it 'can be converted' is not a guarantee.",
     "Xem mục đích sử dụng ghi trên sổ; tra quy hoạch sử dụng đất xem có được chuyển lên đất ở không; hỏi ước tiền sử"
     " dụng đất phải nộp.",
     "Read the land-use purpose on the certificate; check the land-use plan allows residential; ask for an estimate of"
     " the conversion fee.",
     ["dat nong nghiep", "dat lua", "dat trong lua", "chua len tho", "chua tho cu", "chua chuyen muc dich", "len tho duoc",
      "co the len tho", "ho tro len tho", "cln", "hnk"]),
    ("quy_hoach", "medium", "Quy hoạch / lộ giới / hành lang", "Zoning / road reserve / safety corridor",
     "Phần đất nằm trong quy hoạch, lộ giới hoặc hành lang an toàn (đường, sông, lưới điện) bị hạn chế xây dựng và có thể"
     " bị thu hồi khi làm đường.",
     "Land inside a zoning reservation, road reserve or safety corridor (road, river, power line) has building limits"
     " and can be taken back for road works.",
     "Hỏi diện tích nằm trong lộ giới/hành lang (ghi ở trang sổ); tra quy hoạch ở cổng chính thức.",
     "Ask how much area lies in the road reserve/corridor (stated on the certificate); check the official zoning portal.",
     ["dinh quy hoach", "vuong quy hoach", "nam trong quy hoach", "quy hoach treo", "trong lo gioi", "dinh lo gioi",
      "vuong lo gioi", "lui lo gioi", "hanh lang an toan",
      "hanh lang song", "hanh lang duong", "hanh lang luoi dien", "giai toa", "thu hoi dat"]),
    ("the_chap", "medium", "Đang thế chấp / tranh chấp", "Mortgaged / disputed",
     "Sổ đang thế chấp ngân hàng, đang tranh chấp hoặc bị kê biên — chưa giải chấp/giải quyết xong thì chưa chuyển"
     " nhượng được.",
     "A certificate that is mortgaged, disputed or seized cannot be transferred until released or resolved.",
     "Giải chấp trước rồi mới ký chuyển nhượng; tự hỏi văn phòng đăng ký đất đai về thế chấp, tranh chấp.",
     "Release the mortgage before signing; ask the land registration office about mortgages and disputes yourself.",
     ["dang the chap", "so dang the chap", "dang vay ngan hang", "ngan hang dang giu so", "so dang o ngan hang", "bi ke bien",
      "tranh chap", "chua giai chap", "ho tro giai chap", "can giai chap", "cho giai chap"]),
    ("ep_coc", "low", "Giục đặt cọc / bán gấp", "Pressure to deposit / urgent sale",
     "Lời giục ('bán gấp', 'cọc giữ chỗ', 'chỉ còn 1 lô') làm người mua bỏ qua bước kiểm giấy tờ.",
     "Urgency ('urgent sale', 'deposit to hold', 'only 1 lot left') pushes buyers to skip the paperwork checks.",
     "Chỉ đặt cọc sau khi tự xem sổ gốc và tra quy hoạch; ghi rõ điều kiện hoàn cọc vào giấy đặt cọc.",
     "Deposit only after seeing the original certificate and checking zoning; write refund conditions into the deposit note.",
     ["ban gap", "can ban gap", "can tien ban gap", "chot nhanh", "coc ngay", "coc giu cho", "dat coc giu cho",
      "chi con 1 lo", "chi con mot lo", "chi con vai lo"]),
]
# Không dùng "ke bien" trơn: "kế biển" (sát biển) bỏ dấu trùng "kê biên"; không dùng "lo gioi" trơn: "lộ giới 13m" chỉ là
# bề rộng đường quy hoạch — chỉ nhận khi đất NẰM TRONG / DÍNH / VƯỚNG / phải LÙI lộ giới.
# Lời CAM KẾT giấy tờ sạch của người bán — không phải bằng chứng
CLAIMS_CLEAN = ["phap ly sach", "phap ly chuan", "phap ly ro rang", "so rieng", "so hong rieng", "so do rieng",
                "cong chung ngay", "cong chung trong ngay", "so san", "so hong san", "so do san", "da giai chap", "da xoa the chap"]
# Rà mã PR #104: "giải chấp" trơn không dùng — "ĐÃ giải chấp" là lời cam kết, "CHƯA / hỗ trợ / cần / chờ giải chấp" là đang thế
# chấp. Chữ "chưa" đứng trước cụm rủi ro thường nghĩa "chưa xong" chứ không phải "không có": khi một chỗ khớp bị coi là phủ định
# lại nằm chồng lên chỗ khớp KHÔNG phủ định cùng nhóm ("chưa lên thổ được" = "chua len tho" + "len tho duoc"), bỏ chỗ phủ định.

# v1.28.0 (đợt G5, 16/12/2026): cụm MÁY GỢI Ý từ 60 000 tin rao thật — vectơ từ PPMI + SVD (ops/risk_lexicon.py, láng giềng
# cosin quanh cụm hạt giống, kết quả backend/data/eval/risk_lexicon_candidates.json) — rồi DUYỆT TAY (Claude, chưa có chuyên gia
# pháp lý duyệt): chỉ giữ cụm tự nó mang nghĩa rủi ro; bỏ nhiễu như tên phố ("Cầu Giấy", "Tây Hồ" đi theo "giấy tay") và từ trung
# tính ("mua bán", "chuyển nhượng", "phân lô"). Viết khác / viết tắt của cụm đã có ("qui hoạch", "qh"), cách nói gần nghĩa
# ("chỉ giới", "đền bù", "đất rừng", "cây lâu năm"), tiếng lóng giục bán ("kẹt tiền", "chủ ngộp").
LEARNED: dict[str, list[str]] = {
    "quy_hoach": ["dinh qui hoach", "vuong qui hoach", "nam trong qui hoach", "qui hoach treo", "dinh qh", "vuong qh",
                  "nam trong qh", "dinh chi gioi", "lui chi gioi", "trong chi gioi", "dang den bu", "dien den bu"],
    "nong_nghiep": ["dat trong cay lau nam", "dat cay lau nam", "dat rung"],
    "ep_coc": ["ket tien", "chu ngop", "can tien gap"],
}

# rà mã PR #107: thêm "thuoc" — "không thuộc diện đền bù / quy hoạch" là phủ định, không phải rủi ro
_NEG = re.compile(r"(?:\b(?:khong|ko|k|kg|chua|chang|hong)\b)(?: (?:he|bi|co|phai|dinh|vuong|nam|trong|lo|gi|thuoc))*\s+$")

_PATTERNS: list[tuple[str, str]] = [(g[0], p) for g in GROUPS for p in g[8]] + \
    [(g, p) for g, ps in LEARNED.items() for p in ps] + [("clean", p) for p in CLAIMS_CLEAN]
_AC = AhoCorasick([p for _g, p in _PATTERNS])
_BY = {g[0]: g for g in GROUPS}


def fold_aligned(text: str) -> tuple[str, str]:
    """(chữ NFC gốc, chữ đã bỏ dấu cùng độ dài) — mỗi ký tự gốc ứng đúng một ký tự bỏ dấu, nên vị trí khớp trên chữ bỏ dấu
    trỏ thẳng về đoạn gốc để trích."""
    src = unicodedata.normalize("NFC", text)
    out = []
    for ch in src:
        f = "".join(c for c in unicodedata.normalize("NFD", ch.lower()) if unicodedata.category(c) != "Mn").replace("đ", "d")
        out.append(f[:1] if f else " ")
    return src, "".join(out)


def _word(c: str) -> bool:
    return c.isalnum()


def _quote(src: str, start: int, end: int) -> str:
    """Vế chứa chỗ khớp: mở tới dấu ngắt gần nhất (. , ; ! ? xuống dòng), tối đa ~90 ký tự mỗi bên."""
    a = start
    while a > 0 and start - a < 90 and src[a - 1] not in ".,;!?\n•":
        a -= 1
    b = end
    while b < len(src) and b - end < 90 and src[b] not in ".,;!?\n•":
        b += 1
    return src[a:b].strip(" -–—*:()")


def hits(text: str) -> list[dict]:
    """Mọi chỗ khớp có ranh giới từ: [{group, phrase, start, end, negated}]. Dùng cho bảng đo và bài kiểm."""
    _src, f = fold_aligned(text[:5000])
    out = []
    for start, i in _AC.find_all(f):
        group, phrase = _PATTERNS[i]
        end = start + len(phrase)
        if (start > 0 and _word(f[start - 1])) or (end < len(f) and _word(f[end])):
            continue                                   # "so tong" trong "so tong cong", "cln" trong "cl nhanh"…
        out.append({"group": group, "phrase": phrase, "start": start, "end": end,
                    "negated": bool(_NEG.search(f[max(0, start - 24):start]))})
    live = [h for h in out if not h["negated"]]
    return [h for h in out if not h["negated"] or not any(
        x["group"] == h["group"] and x["start"] < h["end"] and h["start"] < x["end"] for x in live)]


_ARENA = Path(__file__).resolve().parents[2] / "data" / "eval" / "string_arena.json"


@lru_cache(maxsize=1)
def _prevalence() -> tuple[int | None, dict]:
    """Tỉ lệ tin rao đất công khai nhắc tới từng nhóm (ops/string_arena.py) — để người dùng biết cụm từ hiếm hay thường gặp."""
    try:
        d = json.loads(_ARENA.read_text(encoding="utf-8"))
        return int(d["n_listings"]), {g: float(v["pct"]) for g, v in d["prevalence"].items()}
    except (OSError, ValueError, KeyError):
        return None, {}


def scan(text: str) -> dict:
    """Kết quả cho người dùng: nhóm rủi ro (cao → thấp) kèm đoạn trích; lời cam kết sạch tách riêng."""
    src, _f = fold_aligned(text[:5000])
    found: dict[str, dict] = {}
    clean: list[str] = []
    denied: list[str] = []          # lời cam kết sạch bị PHỦ ĐỊNH ("không công chứng ngay", "chưa sổ riêng") — rà mã PR #104
    for h in hits(text):
        q = _quote(src, h["start"], h["end"])
        if h["group"] == "clean" and h["negated"]:
            if q and q not in denied:
                denied.append(q)
            continue
        if h["group"] == "clean" or h["negated"]:
            if q and q not in clean:
                clean.append(q)
            continue
        g = found.setdefault(h["group"], {"quotes": [], "phrases": []})
        if q and q not in g["quotes"]:
            g["quotes"].append(q)
        if h["phrase"] not in g["phrases"]:
            g["phrases"].append(h["phrase"])
    rank = {"high": 0, "medium": 1, "low": 2}
    corpus_n, prev = _prevalence()
    items = []
    for gid, v in found.items():
        _id, sev, lvi, len_, wvi, wen, cvi, cen, _p = _BY[gid]
        items.append({"id": gid, "severity": sev, "label": tr(lvi, len_), "why": tr(wvi, wen), "check": tr(cvi, cen),
                      "quotes": v["quotes"][:3], "phrases": v["phrases"], "prevalence_pct": prev.get(gid)})
    items.sort(key=lambda x: (rank[x["severity"]], [g[0] for g in GROUPS].index(x["id"])))
    return {"items": items, "clean_claims": clean[:4], "denied_clean": denied[:4], "n_patterns": len(_PATTERNS),
            "algorithm": "Aho-Corasick",
            "corpus_n": corpus_n, "n_learned": sum(len(v) for v in LEARNED.values()),
            "note": tr("Dò chữ trong tin, không đọc được sổ thật — không kết luận người bán gian dối. Trước khi đặt cọc: xem sổ gốc,"
                       " tra quy hoạch ở cổng chính thức, hỏi văn phòng đăng ký đất đai.",
                       "Scans the listing's words; it cannot read the real certificate and does not accuse the seller. Before any"
                       " deposit: see the original certificate, check the official zoning portal, ask the land registration office.")}
