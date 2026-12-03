"""Cổng terratwin.field_water_int8/1 (giao thức: backend/data/ml/field_water_int8_protocol.json, ghi TRƯỚC khi chấm).

Lượng tử hoá INT8 động mô hình nhận nước trong ảnh thực địa, rồi so với bản FP32 đã qua cổng trên ảnh SUN397 (Hugging Face,
revision cố định) — nhóm đồng ruộng KHÔ (như đối chứng âm) và nhóm CÓ NƯỚC. Kết quả: backend/data/ml/field_water_int8_result.json
(chỉ số + chỉ số dòng ảnh, KHÔNG lưu ảnh). Bản INT8 ghi ra D:/tt-scratch/edgeai/field_water_int8.onnx.

Chạy: backend/.venv/Scripts/python.exe ops/field_water_int8.py
"""
import io
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
from onnxruntime.quantization import QuantType, quantize_dynamic
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import field_water  # noqa: E402

V2 = "--v2" in sys.argv          # lần 2 (field_water_int8_v2_protocol.json): chỉ lượng tử MatMul, ảnh thứ 201 trở đi
FP32 = ROOT / "backend" / "data" / "ml" / "field_water_segformer.onnx"
INT8 = Path("D:/tt-scratch/edgeai/field_water_int8_matmul.onnx" if V2 else "D:/tt-scratch/edgeai/field_water_int8.onnx")
OUT = ROOT / "backend" / "data" / "ml" / ("field_water_int8_v2_result.json" if V2 else "field_water_int8_result.json")
SKIP = 200 if V2 else 0          # lần 2 KHÔNG dùng lại ảnh của lần 1
SIZE_MAX = 0.60 if V2 else 0.50
REV = "9c4afd6174afa3974f209a0ef099dbbe244dfd27"
DRY = {111: "corn field", 151: "field cultivated", 181: "hayfield", 260: "orchard", 270: "pasture", 363: "tree farm",
       370: "vegetable garden", 376: "vineyard", 389: "wheat field"}
WET = {303: "rice paddy", 305: "river", 216: "lake natural", 340: "swamp", 284: "pond", 102: "coast", 156: "fishpond"}
PER_GROUP = 200
UA = {"User-Agent": "TerraTwin-eval/1.0 (+https://terratwin-web.vercel.app)"}


def get_json(url):
    # 503 "dataset index is loading": dịch vụ Hugging Face đang dựng chỉ mục — chờ lâu (tối đa ~10 phút)
    for i in range(20):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read())
        except Exception as e:  # noqa: BLE001
            if i == 19 or (isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504)):
                raise
            time.sleep(30)
            print("  thử lại:", str(e)[:80], flush=True)


def rows(labels: dict, n: int, skip: int = 0):
    """MỌI ảnh của các lớp, theo thứ tự dòng trong phần test (= thứ tự tệp), lấy n ảnh đầu."""
    sha = get_json("https://huggingface.co/api/datasets/tanganke/sun397")["sha"]
    assert sha == REV, f"bộ dữ liệu đã đổi bản ({sha}) — không khớp giao thức"
    where = " OR ".join(f'"label"={k}' for k in sorted(labels))     # dịch vụ không nhận IN (...)
    out, off = [], 0
    while len(out) < skip + n:
        q = urllib.parse.urlencode({"dataset": "tanganke/sun397", "config": "default", "split": "test",
                                    "where": where, "offset": off, "length": 100})
        d = get_json("https://datasets-server.huggingface.co/filter?" + q)
        batch = d.get("rows") or []
        if not batch:
            break
        out += batch
        off += len(batch)
    out.sort(key=lambda r: r["row_idx"])
    return out[skip:skip + n]


def labels_of(sess, img):
    logits = sess.run(None, {"image": field_water._tensor(img)})[0]
    return np.argmax(logits[0], axis=0)


def main():
    INT8.parent.mkdir(parents=True, exist_ok=True)
    quantize_dynamic(str(FP32), str(INT8), weight_type=QuantType.QInt8, **({"op_types_to_quantize": ["MatMul"]} if V2 else {}))
    size_fp32 = FP32.stat().st_size + Path(str(FP32) + ".data").stat().st_size
    size_int8 = INT8.stat().st_size
    print(f"FP32 {size_fp32/1e6:.1f} MB → INT8 {size_int8/1e6:.1f} MB", flush=True)
    o = ort.SessionOptions()
    o.intra_op_num_threads = 4
    s32 = ort.InferenceSession(str(FP32), sess_options=o, providers=["CPUExecutionProvider"])
    s8 = ort.InferenceSession(str(INT8), sess_options=o, providers=["CPUExecutionProvider"])
    res = {"protocol": "terratwin.field_water_int8/2" if V2 else "terratwin.field_water_int8/1", "ran_at": time.strftime("%Y-%m-%d"), "onnxruntime": ort.__version__,
           "size_bytes": {"fp32": size_fp32, "int8": size_int8}, "groups": {}, "images": []}
    for gname, labels in (("dry", DRY), ("wet", WET)):
        rs = rows(labels, PER_GROUP, SKIP)
        agr, diffs, r8s, errors = [], [], [], 0
        for i, r in enumerate(rs):
            row = r["row"]
            try:
                src = row["image"]["src"]
                img = Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(src, headers=UA), timeout=60).read()))
                a, b = labels_of(s32, img), labels_of(s8, img)
            except Exception as e:  # noqa: BLE001 — ghi lại, không bỏ im lặng
                errors += 1
                res["images"].append({"group": gname, "row_idx": r["row_idx"], "error": str(e)[:120]})
                continue
            ag = float((a == b).mean())
            r32, r8 = float((a == 1).mean()), float((b == 1).mean())
            agr.append(ag); diffs.append(abs(r8 - r32)); r8s.append(r8)
            res["images"].append({"group": gname, "row_idx": r["row_idx"], "class": labels[row["label"]],
                                  "agreement": round(ag, 4), "ratio_fp32": round(r32, 3), "ratio_int8": round(r8, 3)})
            if i % 25 == 0:
                print(f"  {gname} {i + 1}/{len(rs)} agreement {ag:.4f}", flush=True)
        q = statistics.quantiles(agr, n=20)[0] if len(agr) >= 20 else min(agr)
        res["groups"][gname] = {"n": len(agr), "errors": errors, "agreement_median": round(statistics.median(agr), 4),
                                "agreement_p05": round(q, 4), "agreement_min": round(min(agr), 4),
                                "ratio_diff_median": round(statistics.median(diffs), 4), "ratio_diff_max": round(max(diffs), 4),
                                "int8_ratio_median": round(statistics.median(r8s), 3),
                                "int8_share_over_0_5": round(sum(1 for x in r8s if x > 0.5) / len(r8s), 3)}
    g = res["groups"]
    checks = {
        "agreement_median_ge_0.995": all(g[k]["agreement_median"] >= 0.995 for k in g),
        "agreement_p05_ge_0.98": all(g[k]["agreement_p05"] >= 0.98 for k in g),
        "ratio_diff_max_le_0.05": all(g[k]["ratio_diff_max"] <= 0.05 for k in g),
        "ratio_diff_median_le_0.005": all(g[k]["ratio_diff_median"] <= 0.005 for k in g),
        "negctrl_dry_still_passes": g["dry"]["int8_ratio_median"] <= 0.10 and g["dry"]["int8_share_over_0_5"] <= 0.10,
        f"size_le_{SIZE_MAX:g}": size_int8 <= SIZE_MAX * size_fp32,
    }
    res["checks_python"] = checks
    res["passed_python"] = all(checks.values())
    res["browser"] = "chưa chạy — ops/edge_ai_parity.py với bản INT8"
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"groups": g, "checks": checks, "passed_python": res["passed_python"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
