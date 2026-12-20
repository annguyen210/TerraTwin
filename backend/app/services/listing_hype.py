"""ĐỘ "NỔ" CỦA LỜI RAO (v1.32.0, 20/12/2026 — đợt G7 của file full upgrade: Sentiment Analysis theo từ điển).

Phân tích cảm xúc kiểu từ điển (như VADER): đếm lời quảng cáo cường điệu ("siêu phẩm", "cực hiếm", "giá sốc", "x2 lợi nhuận"),
lời giục ("chốt nhanh", "số lượng có hạn"), dấu chấm than, chữ IN HOA, biểu tượng cảm xúc — chia cho độ dài tin — rồi đặt cạnh
phân bố của chính đại lượng đó trên tin đất thật (data/eval/hype_lexicon.json, ops/hype_lexicon.py, 60 000 tin). Ra: "lời rao
này 'nổ' hơn khoảng X% tin đất".

KHÔNG phải bằng chứng gian dối, không có nhãn người để gọi là "đúng/sai" — chỉ đo cường độ lời quảng cáo để người mua biết đọc
chậm lại, tách lời hứa khỏi số đo. Lời văn ra người dùng giữ trung tính.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache

from app.services.reqlang import tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "eval", "hype_lexicon.json")
# cụm cường điệu / giục — KHÔNG DẤU, chữ thường; so theo ranh giới từ
HYPE = ["sieu pham", "cuc hiem", "cuc ky hiem", "hiem co", "duy nhat", "re nhat", "gia soc", "gia tot nhat", "gia hoi",
        "khong the bo lo", "co hoi vang", "vi tri vang", "dat vang", "hang hot", "sieu hot", "sieu re", "sieu dep",
        "sinh loi", "loi nhuan cao", "lai ngay", "x2", "x3", "tang gia", "len gia", "an tam dau tu", "dau tu sinh loi",
        "chac chan", "dam bao", "cam ket", "tuyet dep", "dep nhat", "dinh cao", "dang cap", "vip", "sieu vip"]
# không dùng "100%": "thổ cư 100%" là thông tin về loại đất, không phải lời cường điệu
URGE = ["chot nhanh", "chot ngay", "nhanh tay", "so luong co han", "chi con", "ban gap", "can ban gap", "ngop", "cat lo",
        "ha gia", "giam soc", "coc ngay", "lien he ngay", "goi ngay", "khong lien he se tiec"]
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⭕]")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").replace("Đ", "D").replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


@lru_cache(maxsize=1)
def _rx():
    def rx(words):
        return re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![a-z0-9])")
    return rx(HYPE), rx(URGE)


def measure(text: str) -> dict:
    """Số đo thô của MỘT tin: số cụm cường điệu, số cụm giục, '!', từ IN HOA, biểu tượng; điểm = tổng có trọng số / 100 từ."""
    t = (text or "")[:5000]
    f = _fold(t)
    hx, ux = _rx()
    hype = hx.findall(f)
    urge = ux.findall(f)
    words = _WORD.findall(t)
    n = max(len(words), 1)
    caps = sum(1 for w in words if len(w) >= 3 and w.isupper())
    bang = min(t.count("!"), 20)
    emoji = min(len(_EMOJI.findall(t)), 20)
    score = 100.0 * (len(hype) + len(urge) + 0.5 * bang + 0.5 * caps + 0.5 * emoji) / n
    return {"score": round(score, 3), "hype": sorted(set(hype)), "urge": sorted(set(urge)), "bang": bang, "caps": caps,
            "emoji": emoji, "words": len(words)}


@lru_cache(maxsize=1)
def table() -> dict:
    try:
        with open(DATA, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def percentile(score: float) -> float | None:
    q = table().get("quantiles")          # [[phân vị, điểm], …] tăng dần
    if not q:
        return None
    if score <= q[0][1]:
        return float(q[0][0]) if score == q[0][1] else 0.0
    for (p0, s0), (p1, s1) in zip(q, q[1:]):
        if s0 <= score <= s1:
            return p0 + (p1 - p0) * ((score - s0) / (s1 - s0) if s1 > s0 else 1.0)
    return 100.0


def assess(text: str) -> dict | None:
    m = measure(text)
    if m["words"] < 15:
        return None
    pct = percentile(m["score"])
    if pct is None:
        return None
    level = "high" if pct >= 90 else "mid" if pct >= 60 else "low"
    phrases = (m["hype"] + m["urge"])[:6]
    shown = min(round(pct), 99)                     # "hơn khoảng 100% tin" vô nghĩa
    msg = {
        "high": tr(f"Lời rao “nổ” hơn khoảng {shown}% tin đất thật — nhiều lời cường điệu / giục giã. Đọc chậm lại: tách lời hứa "
                   "khỏi số đo, đừng để bị giục mà bỏ bước kiểm giấy tờ.",
                   f"This ad is more hyped than about {shown}% of real land listings — lots of superlatives / urgency. Slow "
                   "down: separate promises from measurements, and don't be rushed past the paperwork checks."),
        "mid": tr(f"Lời rao có phần quảng cáo (nhiều hơn khoảng {shown}% tin đất thật).",
                  f"The ad is somewhat promotional (more than about {shown}% of real land listings)."),
        "low": tr(f"Lời rao khá trung tính (ít lời quảng cáo hơn phần lớn tin đất thật).",
                  "The ad is fairly neutral (less promotional than most real land listings)."),
    }[level]
    return {"level": level, "percentile": round(pct, 1), "phrases": phrases, "bang": m["bang"], "caps": m["caps"], "emoji": m["emoji"],
            "message": msg, "n_corpus": table().get("n"),
            "note": tr("Đo cường độ lời quảng cáo bằng từ điển (cụm cường điệu, cụm giục, dấu chấm than, chữ in hoa, biểu tượng) so với "
                       "tin đất thật — không phải bằng chứng người bán gian dối.",
                       "Measures promotional intensity with a lexicon (superlatives, urgency phrases, exclamation marks, capitals, "
                       "emoji) against real land listings — not evidence that the seller is dishonest.")}
