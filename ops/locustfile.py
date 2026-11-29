"""KIỂM TẢI bằng Locust (29/11/2026) — người dùng ảo đọc các trang của TerraTwin. Giao thức: backend/data/eval/load_test_protocol.json.

Chỉ các endpoint do MÁY CHỦ TerraTwin tự trả lời: /api/scan, /api/assess/*, trợ lý gọi Open-Meteo/Copernicus/Groq — dội tải
vào đó là đo nguồn ngoài và đốt hạn mức miễn phí của cả hệ thống. Chạy qua ops/load_test.py (dựng API cục bộ, giới hạn CPU,
lọc câu tìm địa danh đã nhớ đệm). Chạy tay:

    locust -f ops/locustfile.py --headless -u 25 -r 25 -t 60s --host http://127.0.0.1:8012

Biến môi trường TT_PLACE_QUERIES = các câu tìm địa danh đã nhớ đệm, cách nhau bằng "|".
"""
from __future__ import annotations

import os
import random

from locust import HttpUser, between, task

PLACES = [q for q in os.environ.get("TT_PLACE_QUERIES", "").split("|") if q]


class NguoiDoc(HttpUser):
    wait_time = between(1, 3)

    @task(5)
    def mo_app(self) -> None:
        self.client.get("/api/live", name="/api/live")
        self.client.get("/api/modules", name="/api/modules")
        self.client.get("/api/scorecard", name="/api/scorecard")

    @task(3)
    def tim_dia_danh(self) -> None:
        if PLACES:
            self.client.get("/api/place", params={"q": random.choice(PLACES)}, name="/api/place")

    @task(2)
    def the_mo_hinh(self) -> None:
        self.client.get("/api/models", name="/api/models")

    @task(1)
    def cong_nghe(self) -> None:
        self.client.get("/api/tech-map", name="/api/tech-map")

    @task(1)
    def backtest(self) -> None:
        self.client.get("/api/backtest", name="/api/backtest")

    @task(1)
    def suc_khoe(self) -> None:
        self.client.get("/api/health", name="/api/health")
