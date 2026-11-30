# Kế hoạch huấn luyện trên Kaggle / Colab (30/11/2026)

**Kaggle dùng để làm gì:** huấn luyện mô hình lớn hơn bằng GPU miễn phí, khoảng 30 giờ/tuần. TerraTwin đã từng train mô hình trên Kaggle (xem các thẻ trên `/mo-hinh`).

**Kaggle không dùng để làm gì:** phục vụ người dùng. Notebook tự tắt sau 9–12 giờ, và điều khoản cấm chạy dịch vụ 24/7.

Vì vậy mọi mô hình train trên Kaggle đều đi chung một đường:

```
Kaggle (train) → xuất ONNX ≤ 20 MB → chạy NGAY TRÊN ĐIỆN THOẠI (onnxruntime-web, như field_water.onnx)
                                   hoặc trên Render nếu ≤ 50 MB RAM khi chạy
```

Quy tắc giữ nguyên như mọi mô hình trước:
- Ghi giao thức và ngưỡng đạt **trước** khi chạy, rồi commit.
- Chấm **một lần** trên tập giữ lại (tỉnh khác, năm khác).
- Trượt thì vẫn công bố trên `/mo-hinh` và **không bật**.

## Thứ tự đề xuất

| # | Mô hình | Giúp người dùng việc gì | Dữ liệu và nhãn (nguồn thật) | Ngưỡng đạt đề xuất | Rủi ro |
|---|---------|--------------------------|------------------------------|--------------------|--------|
| 1 | **Nước trên ảnh radar, bản nhỏ cho điện thoại**: chưng cất U-Net radar v3 (đã ĐẠT) thành mô hình ≤ 5 MB | Xem ngập ngay trên máy, không cần chờ máy chủ 0,1 CPU | Ảnh Sentinel-1 RTC (Planetary Computer). Nhãn: dự đoán của U-Net v3 đã đạt cổng, cộng tập chấm cũ | Tỉ lệ đồng ý với v3 ≥ 0,95 trên tập giữ lại; F1 trên nhãn người cũ không thấp hơn v3 quá 0,03 | Thấp: có sẵn thầy (v3) và tập chấm |
| 2 | **Loại cây trồng theo mùa** (lúa, cây ăn quả, cà phê/cao su, ao nuôi) từ chuỗi Sentinel-2 | Hồ sơ thửa ghi đúng đất đang trồng gì; EUDR phân biệt vườn với rừng tốt hơn | Sentinel-2 L2A (trừ lệch DN theo baseline 04.00). Nhãn yếu: ESA WorldCereal 2021 + Dynamic World. Nhãn chấm: **người gán** trên `/gan-nhan` (đã có công cụ) | F1 macro ≥ 0,80 trên ≥ 200 điểm người gán ở tỉnh không dùng để train | Trung bình: nhãn yếu có sai lệch, bắt buộc có nhãn người để chấm |
| 3 | **Đọc tin rao bằng mô hình ngôn ngữ**: PhoBERT-base tinh chỉnh, chưng cất xuống ONNX | Bắt cả cách nói vòng ("chưa thấy nước bao giờ", "nền cao hơn đường") mà bộ luật hiện tại (F1 0,88) còn sót | Tin rao thật thu thập công khai (không tương tác Facebook). Nhãn người, **độc lập** với người viết luật | F1 ≥ 0,90 **và** không thấp hơn bộ luật hiện tại trên cùng tập; ≥ 300 tin có nhãn | Cao: cần ≥ 300 tin có nhãn người, hiện mới có 42 |
| 4 | Tách ranh thửa tự động | Chạm một lần là có ranh ruộng | AI4Boundaries (châu Âu) + tinh chỉnh | — | **Không làm bây giờ.** Ruộng Việt Nam nhỏ hơn độ phân giải 10 m; các lần thử trước đều TRƯỢT (`/mo-hinh`). Chỉ quay lại khi có ảnh ≤ 3 m |

## Việc cần bạn làm (tôi không tự làm thay)

1. **Mở Kaggle ở hồ sơ Chrome có tiện ích Claude**, hoặc kết nối tiện ích vào hồ sơ ann953201 (nơi có tài khoản Kaggle). Sau đó tôi tạo notebook, chạy và tải kết quả về.
2. **Đồng ý điều khoản dữ liệu** khi Kaggle/ESA hỏi. Đây là việc chủ tài khoản phải tự bấm.
3. Với mục 2 và 3: **mời người gán nhãn độc lập** (bạn bè, nông dân, sinh viên) qua `/gan-nhan`. Không có nhãn người thì không có cách chấm trung thực, và mô hình không được bật.

## Thứ tự gợi ý

Mục 1 trước: rủi ro thấp, có sẵn mọi thứ, người dùng thấy ngay (xem ngập trên điện thoại khi máy chủ đang ngủ). Trong lúc đó gom nhãn người cho mục 2. Mục 3 chờ đủ 300 tin.
