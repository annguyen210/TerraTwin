"""ĐỌC TIN RAO THÀNH THẺ THÔNG TIN bằng CRF (v1.32.0, 20/12/2026 — đợt G7 của file full upgrade).

Tin rao viết tự do: "Lô 5x20, đường 6m ô tô tránh, hướng Đông Nam, hạ giá 500tr còn 2tỷ950tr". Bộ đọc bằng luật
(services/price_ref.parse) lấy số TIỀN đầu tiên cạnh chữ "giá" → đọc nhầm "hạ giá 500tr" thành giá bán. Một mô hình CRF chuỗi
(python-crfsuite) gán mỗi từ một nhãn — DIỆN TÍCH, MẶT TIỀN, CHIỀU SÂU, ĐƯỜNG, GIÁ, HƯỚNG hoặc không — dựa vào chính từ đó và
các từ quanh nó, nên phân biệt được "hạ giá 500tr" với "còn 2tỷ950tr", "đường 6m" với "ngang 6m".

Huấn luyện: ops/listing_crf.py trên tin đất thật, NHÃN YẾU từ cột có cấu trúc của chính tin (không gán tay), giao thức đăng ký
trước backend/data/eval/listing_crf_protocol.json. Trường nào trượt ngưỡng thì KHÔNG hiện (đọc từ kết quả chấm).

Thẻ thông tin dùng để: (a) bắt tin TỰ MÂU THUẪN — ngang × sâu lệch xa diện tích ghi trong tin; (b) cho bộ so giá con số giá
đúng hơn. Không có tệp mô hình / thư viện thì trả None — sản phẩm vẫn chạy bằng luật.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache

from app.services.reqlang import tr

ML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "ml", "listing_crf.crfsuite")
RESULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "eval", "listing_crf_result.json")
MAX_TOKENS = 200                    # đủ cho phần đầu tin — nơi các con số chính nằm; cùng giới hạn khi học, chấm và chạy
FIELDS = ("AREA", "FRONT", "DEPTH", "ROAD", "PRICE", "DIR")
LABEL = {"AREA": ("Diện tích", "Area"), "FRONT": ("Mặt tiền (ngang)", "Frontage"), "DEPTH": ("Chiều sâu", "Depth"),
         "ROAD": ("Đường trước đất", "Road in front"), "PRICE": ("Giá", "Price"), "DIR": ("Hướng", "Facing")}

_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+|[^\s\w]", re.UNICODE)
_TY = {"ty", "ti"}
_TRIEU = {"trieu", "tr", "cu"}
_UNITS_LEN = {"m", "met"}
_DIRS = {"dong", "tay", "nam", "bac"}
_KEY = {"ngang": "k_front", "mt": "k_front", "tien": "k_front", "sau": "k_depth", "dai": "k_depth", "duong": "k_road",
        "hem": "k_road", "ngo": "k_road", "kiet": "k_road", "rong": "k_wide", "dt": "k_area", "tich": "k_area",
        "gia": "k_price", "ban": "k_sell", "con": "k_con", "ha": "k_ha", "huong": "k_dir", "tho": "k_tho", "cu": "k_cu"}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").replace("Đ", "D").replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def tokenize(text: str) -> list[str]:
    """Tách chữ / số / dấu; 'm2' → 'm²' để không bị tách thành 'm' + '2'. Chỉ lấy MAX_TOKENS đầu."""
    t = re.sub(r"(?i)(?<=[\d\s])m2(?!\d)", "m²", (text or "")[:5000])
    return _TOKEN.findall(t)[:MAX_TOKENS]


def num_values(tok: str) -> tuple[float, ...]:
    """Các cách hiểu một số kiểu Việt: '63,3' → 63.3; '1.200' → 1.2 hoặc 1200; '2.500.000' → 2500000."""
    if not tok[:1].isdigit():
        return ()
    seps = re.findall(r"[.,]", tok)
    if not seps:
        return (float(tok),)
    if len(seps) >= 2:
        return (float(re.sub(r"[.,]", "", tok)),)
    a, b = re.split(r"[.,]", tok)
    out = [float(f"{a}.{b}")]
    if len(b) == 3:
        out.append(float(a + b))
    return tuple(out)


def _shape(tok: str) -> str:
    if tok[:1].isdigit():
        return "num_sep" if re.search(r"[.,]", tok) else ("num1" if len(tok) == 1 else "num")
    return "punct" if not tok[:1].isalnum() else "word"


def features(tokens: list[str]) -> list[list[str]]:
    """Đặc trưng của từng từ: chính nó (bỏ dấu, chữ thường), hình dạng, độ lớn số, 2 từ trước + 2 từ sau, từ khoá gần đó."""
    f = [fold(t) for t in tokens]
    out = []
    for i, t in enumerate(tokens):
        w = f[i]
        x = [f"w={w}", f"shape={_shape(t)}"]
        vals = num_values(t)
        if vals:
            v = vals[0]
            x.append("mag=" + ("lt10" if v < 10 else "lt100" if v < 100 else "lt1k" if v < 1000 else "ge1k"))
        for d in (-2, -1, 1, 2):
            j = i + d
            x.append(f"w{d:+d}={f[j] if 0 <= j < len(f) else ('BOS' if j < 0 else 'EOS')}")
        x.append(f"w-1|w+1={f[i - 1] if i else 'BOS'}|{f[i + 1] if i + 1 < len(f) else 'EOS'}")
        for j in range(max(0, i - 4), i):                      # từ khoá trong 4 từ phía trước
            if f[j] in _KEY:
                x.append(f"kb={_KEY[f[j]]}")
        if i + 1 < len(f):
            nx = f[i + 1]
            x.append("unit=" + ("m2" if nx in ("m²", "m2") else "m" if nx in _UNITS_LEN else "ty" if nx in _TY
                                else "trieu" if nx in _TRIEU else "ha" if nx == "ha" else "x" if nx == "x" else "other"))
        out.append(x)
    return out


def _span_value(tokens: list[str], idx: list[int], field: str) -> float | str | None:
    """Giá trị của các từ mô hình gắn cùng một trường (lấy CỤM liền nhau đầu tiên)."""
    if not idx:
        return None
    run = [idx[0]]
    for k in idx[1:]:
        if k == run[-1] + 1:
            run.append(k)
        else:
            break
    toks = [tokens[k] for k in run]
    if field == "DIR":
        return " ".join(t.capitalize() for t in toks if fold(t) in _DIRS) or None
    if field == "PRICE":
        return price_of(toks)
    after = fold(tokens[run[-1] + 1]) if run[-1] + 1 < len(tokens) else ""
    for t in toks:
        vals = num_values(t)
        if vals:
            # rà mã PR #114: diện tích "2 ha" = 20 000 m²; "1.200 m²" = 1 200 (không phải 1,2) — cùng cách hiểu với nhãn yếu khi học
            if field == "AREA" and after == "ha":
                return vals[0] * 10_000
            if field == "AREA" and len(vals) > 1:
                return vals[-1]
            return vals[0]
    return None


def price_of(toks: list[str]) -> float | None:
    """'2 tỷ 950 tr' / '2 tỷ 5' / '850 triệu' → đồng."""
    f = [fold(t) for t in toks]
    for i, t in enumerate(toks):
        vals = num_values(t)
        if not vals or i + 1 >= len(toks):
            continue
        if f[i + 1] in _TY:
            v = vals[0] * 1e9
            if i + 2 < len(toks) and toks[i + 2].isdigit() and len(toks[i + 2]) <= 3:      # "2 tỷ 5", không phải "2 tỷ 1,5km"
                tail = toks[i + 2]
                has_unit = i + 3 < len(toks) and f[i + 3] in _TRIEU
                v += float(tail) * (1e8 if len(tail) == 1 and not has_unit else 1e6)
            return v
        if f[i + 1] in _TRIEU:
            return vals[-1] * 1e6
    return None


@lru_cache(maxsize=1)
def _tagger():
    try:
        import pycrfsuite
    except ImportError:
        return None
    if not os.path.exists(ML):
        return None
    t = pycrfsuite.Tagger()
    t.open(ML)
    return t


@lru_cache(maxsize=1)
def passed_fields() -> frozenset[str]:
    """Trường đã ĐẠT ngưỡng đăng ký trước (data/eval/listing_crf_result.json); chưa chấm thì rỗng → không hiện gì."""
    try:
        with open(RESULT, encoding="utf-8") as f:
            r = json.load(f)
        return frozenset(k for k, v in (r.get("gate") or {}).items() if v.get("passed"))
    except (OSError, ValueError):
        return frozenset()


def tag(text: str) -> tuple[list[str], list[str]] | None:
    t = _tagger()
    if t is None:
        return None
    toks = tokenize(text)
    if not toks:
        return toks, []
    return toks, t.tag(features(toks))


def read(text: str) -> dict | None:
    """Thẻ thông tin: {fields: {AREA: {value, said}, …}, checks: [...]} — chỉ các trường đã đạt ngưỡng. None nếu chưa có mô hình."""
    r = tag(text)
    if r is None:
        return None
    toks, labels = r
    ok = passed_fields()
    fields = {}
    for fld in FIELDS:
        if fld not in ok:
            continue
        idx = [i for i, lab in enumerate(labels) if lab == fld]
        v = _span_value(toks, idx, fld)
        if v is not None:
            said = " ".join(toks[max(0, idx[0] - 2): idx[0] + 3])
            fields[fld] = {"value": v, "label": tr(*LABEL[fld]), "said": said}
    # CRF ít đọc ra CHIỀU SÂU (tập học chỉ có 1 399 từ mang nhãn này) → luật phụ cho riêng kiểm tự mâu thuẫn: "A x B" và
    # "dài/sâu N m". Ghi rõ nguồn "luật" trên thẻ.
    if "DEPTH" in ok and "DEPTH" not in fields:
        t = (text or "")[:5000]
        m = re.search(r"(?<![\d.,])(\d{1,3}(?:[.,]\d+)?)\s*m?\s*[x×]\s*(\d{1,3}(?:[.,]\d+)?)\s*m?(?![\w²])", t)
        d = re.search(r"(?i)(?:dài|sâu|dai|sau)\s*:?\s*(\d{1,3}(?:[.,]\d+)?)\s*m(?![\w²])", t)
        if m:
            w, dd = num_values(m.group(1))[0], num_values(m.group(2))[0]
            fields.setdefault("FRONT", {"value": w, "label": tr(*LABEL["FRONT"]), "said": m.group(0).strip(), "by": "rule"})
            fields["DEPTH"] = {"value": dd, "label": tr(*LABEL["DEPTH"]), "said": m.group(0).strip(), "by": "rule"}
        elif d:
            fields["DEPTH"] = {"value": num_values(d.group(1))[0], "label": tr(*LABEL["DEPTH"]), "said": d.group(0).strip(), "by": "rule"}
    return {"fields": fields, "checks": consistency(fields)}


def consistency(fields: dict) -> list[dict]:
    """Tin tự mâu thuẫn: ngang × sâu lệch diện tích ghi trong tin quá 15% (và quá 5 m²)."""
    out = []
    a, w, d = (fields.get(k, {}).get("value") for k in ("AREA", "FRONT", "DEPTH"))
    if all(isinstance(x, (int, float)) and x > 0 for x in (a, w, d)):
        prod = w * d
        if abs(prod - a) > max(5.0, 0.15 * a):
            out.append({"level": "warn", "text": tr(
                f"Tin ghi ngang {w:g} m × sâu {d:g} m = {prod:g} m², nhưng diện tích ghi {a:g} m² — lệch {abs(prod - a):g} m². "
                "Hỏi người bán diện tích trên sổ là bao nhiêu, có phần nào nằm trong lộ giới / đất không công nhận không.",
                f"The listing says {w:g} m wide × {d:g} m deep = {prod:g} m², but states an area of {a:g} m² — {abs(prod - a):g} m² "
                "apart. Ask for the area on the certificate and whether part of it lies in a road reserve or is not recognised.")})
    return out
