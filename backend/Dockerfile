# TerraTwin backend — FastAPI + Uvicorn
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1

COPY requirements.txt .
# Gói tại chỗ chạy nhiều bản sao trên PostgreSQL chung (deploy/helm) → cài driver psycopg 3 (như render.yaml).
# Dựng cho SQLite một máy: --build-arg WITH_POSTGRES=0.
ARG WITH_POSTGRES=1
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$WITH_POSTGRES" = "1" ]; then pip install --no-cache-dir "psycopg[binary]==3.2.3"; fi

COPY app ./app

# BAT BUOC phai copy data/: trong do co anomaly_model.json (92 KB), thu ma lop
# hoc may can luc chay. Thieu no thi /api/anomaly-ml am tham tra None trong khi
# o may phat trien van chay tot - dung loai loi chi lo ra sau khi da trien khai.
COPY data ./data

# Noi CSDL SQLite se nam, tach khoi /app/data de volume khong che mat mo hinh.
# Chạy bằng người dùng thường uid 10001 (khớp securityContext của deploy/helm) — không chạy bằng root.
RUN mkdir -p /app/var && useradd -u 10001 -r -s /usr/sbin/nologin app && chown -R app /app/var
USER 10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
