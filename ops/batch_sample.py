"""Kết quả thẩm định MẪU cho trang /batch (khách chưa đăng nhập) — 6/12/2026.

Chủ dự án thấy /batch "sơ sài": khách (ngân hàng, bảo hiểm) chưa đăng nhập chỉ thấy 3 bước giới thiệu, không biết bảng rủi
ro danh mục trông ra sao. Script chạy ĐÚNG bộ thẩm định của sản phẩm (backend/app/services/batch.run) trên 8 thửa mẫu có
thật (plot_journal.SAMPLE_PLOTS — các thửa trang Hôm nay canh mỗi ngày), bằng dữ liệu thật, rồi ghi
frontend/data/batch_sample.json kèm ngày tính. Không bịa số: không có diện tích thật nên để trống diện tích.

Chạy lại:  cd backend && python ../ops/batch_sample.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.services import reqlang  # noqa: E402
from app.services import batch, plot_journal  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "frontend", "data", "batch_sample.json")


def main() -> None:
    rows = [{"ref": name, "lat": lat, "lon": lon, "area_ha": None} for name, lat, lon in plot_journal.SAMPLE_PLOTS]
    out = {"computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "backend/app/services/batch.run",
           "plots": len(rows)}
    for lang in ("vi", "en"):
        reqlang.set_lang(lang)
        res = batch.run([dict(r) for r in rows], on_progress=lambda i, n, ref: print(f"[{lang}] {i}/{n} {ref}", flush=True))
        out[lang] = res
    bad = [r["ref"] for r in out["vi"]["rows"] if r.get("error")]
    if bad:
        print("CẢNH BÁO — thửa lỗi (vẫn ghi, trang hiện đúng là lỗi):", bad)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("ghi", OUT, "·", out["vi"]["summary"]["headline"])


if __name__ == "__main__":
    main()
