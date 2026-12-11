# Triển khai TerraTwin tại chỗ

Cho ngân hàng, công ty bảo hiểm, cơ quan quản lý đất đai muốn chạy TerraTwin trong hạ tầng của mình. Bản công khai
(terratwin-web.vercel.app) chạy trên Render + Neon; gói này là cùng mã nguồn, đóng gói để tự vận hành.

**Đã kiểm trong CI** (job "Triển khai tại chỗ — Helm + Compose"): `helm lint --strict`, `helm template` với 3 bộ giá trị,
`kubeconform -strict` theo lược đồ Kubernetes 1.30, `docker compose config` cho cấu hình mặc định và tệp phủ LLM nội bộ. **Chưa** chạy thử trên cụm
Kubernetes thật của khách hàng nào — lần cài đầu nên làm cùng đội vận hành của bạn.

## 1. Một máy — Docker Compose

```bash
docker compose up --build                      # SQLite trong volume, backend :8000, frontend :1825
# + LLM nội bộ Ollama (dữ liệu không rời máy) — tệp phủ đặt sẵn biến TERRATWIN_LLM_* cho backend:
docker compose -f docker-compose.yml -f docker-compose.llm-local.yml up --build
docker compose -f docker-compose.yml -f docker-compose.llm-local.yml exec ollama ollama pull qwen2.5:7b-instruct
```

## 2. Nhiều bản sao — Kubernetes + Helm

1. Dựng ảnh và đẩy lên kho ảnh nội bộ:
   ```bash
   docker build -t registry.example.internal/terratwin-backend:1.13.0 backend
   docker build --build-arg NEXT_PUBLIC_API=https://terratwin.example.internal \
     -t registry.example.internal/terratwin-frontend:1.13.0 frontend
   ```
2. Tạo Secret: PostgreSQL chung (bắt buộc khi > 1 bản sao) và khoá ký token:
   ```bash
   kubectl create secret generic terratwin-db --from-literal=url='postgresql+psycopg://user:pass@pg:5432/terratwin'
   kubectl create secret generic terratwin-app --from-literal=secret="$(openssl rand -hex 32)"
   ```
3. Cài: `helm install tt deploy/helm/terratwin -f my-values.yaml`

Chart gồm: Deployment backend + frontend (chạy bằng người dùng thường, bỏ mọi capability), Service, HPA tự giãn backend theo
CPU (2–6 bản sao, cần metrics-server), PodDisruptionBudget, Ingress tuỳ chọn, Ollama tuỳ chọn (`llmLocal.enabled=true`,
kèm Job kéo mô hình).

**Nhiều bản sao an toàn:** việc định kỳ (rà soát radar, thử lại) chỉ chạy ở bản sao giữ khoá tư vấn PostgreSQL
(`backend/app/services/leader_lock.py`) — không quét trùng; hàng đợi việc dài dùng `SELECT … FOR UPDATE SKIP LOCKED`.

## 3. LLM nội bộ

Backend gọi mọi LLM qua giao diện OpenAI-compatible (`TERRATWIN_LLM_PROVIDER`, `TERRATWIN_LLM_BASE_URL`,
`TERRATWIN_LLM_MODEL`). Với Ollama, trợ lý hỏi đáp chạy hoàn toàn trong mạng của bạn. Chất lượng câu trả lời phụ thuộc mô
hình chọn — bộ chấm trợ lý (`ops/copilot_eval.py`) chạy lại được trên mô hình nội bộ trước khi bật cho người dùng.
