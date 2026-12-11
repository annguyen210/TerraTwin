"use client";

/**
 * TRIỂN KHAI TẠI CHỖ — /tai-cho (11/12/2026). Cho ngân hàng, bảo hiểm, cơ quan quản lý muốn chạy TerraTwin trong hạ tầng của
 * mình: Docker Compose một máy, Kubernetes + Helm nhiều bản sao (tự giãn HPA, PDB, khoá phân tán cho việc định kỳ), LLM nội bộ
 * Ollama. Nói đúng mức: gói được kiểm trong CI (helm lint, kubeconform, docker compose config), CHƯA chạy thử trên cụm thật của
 * khách hàng nào. Nguồn: deploy/README.md, deploy/helm/terratwin.
 */
import Link from "next/link";
import { Boxes, Cpu, Server, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import { useLang } from "@/lib/i18n";

const REPO = "https://github.com/annguyen210/TerraTwin/tree/main/deploy";

export default function OnPremPage() {
  const { t } = useLang();
  return (
    <AppShell>
      <main className="pd-page dev-page">
        <header className="pd-head">
          <p className="eu-eyebrow">{t("Cho ngân hàng, bảo hiểm, cơ quan quản lý", "For banks, insurers, regulators")}</p>
          <h1><Server size={26} aria-hidden="true" className="ui-ic" /> {t("Triển khai tại chỗ", "On-premises deployment")}</h1>
          <p className="ws-hint">{t("Cùng mã nguồn với bản công khai, đóng gói để chạy trong hạ tầng của tổ chức bạn — dữ liệu thửa, danh mục và hồ sơ ký số nằm trong mạng của bạn; trợ lý hỏi đáp có thể dùng LLM chạy nội bộ.",
                                    "The same code as the public service, packaged to run in your own infrastructure — plot data, portfolios and signed dossiers stay in your network; the assistant can use an in-house LLM.")}</p>
        </header>

        <div className="tc-grid">
          <section className="bat-card">
            <h2><Boxes size={20} aria-hidden="true" className="ui-ic" /> {t("Một máy — Docker Compose", "Single host — Docker Compose")}</h2>
            <p>{t("Backend + frontend + SQLite trong volume. Hợp cho thí điểm, phòng ban nhỏ.", "Backend + frontend + SQLite in a volume. Fits pilots and small teams.")}</p>
            <pre className="dev-code" tabIndex={0}><code>{"docker compose up --build"}</code></pre>
          </section>
          <section className="bat-card">
            <h2><Server size={20} aria-hidden="true" className="ui-ic" /> {t("Nhiều bản sao — Kubernetes + Helm", "Multiple replicas — Kubernetes + Helm")}</h2>
            <ul className="tc-list">
              <li>{t("Tự giãn backend 2–6 bản sao theo CPU (HorizontalPodAutoscaler), PodDisruptionBudget giữ ít nhất 1 bản khi bảo trì.", "Backend autoscales 2–6 replicas on CPU (HorizontalPodAutoscaler); a PodDisruptionBudget keeps ≥ 1 during maintenance.")}</li>
              <li>{t("Việc định kỳ (rà soát radar) chỉ chạy ở bản sao giữ khoá tư vấn PostgreSQL — không quét trùng; hàng đợi việc dài dùng SKIP LOCKED.", "Scheduled jobs (radar sweeps) run only on the replica holding a PostgreSQL advisory lock — no duplicate sweeps; the job queue uses SKIP LOCKED.")}</li>
              <li>{t("Chạy bằng người dùng thường, bỏ mọi đặc quyền Linux; Ingress tuỳ chọn.", "Runs as a non-root user with all Linux capabilities dropped; optional Ingress.")}</li>
            </ul>
            <pre className="dev-code" tabIndex={0}><code>{"helm install tt deploy/helm/terratwin -f my-values.yaml"}</code></pre>
          </section>
          <section className="bat-card">
            <h2><Cpu size={20} aria-hidden="true" className="ui-ic" /> {t("LLM chạy nội bộ — Ollama", "In-house LLM — Ollama")}</h2>
            <p>{t("Trợ lý hỏi đáp gọi mọi LLM qua giao diện OpenAI-compatible; bật Ollama là câu hỏi về thửa không gửi ra nhà cung cấp ngoài. Mô hình 7 tỉ tham số lượng tử 4 bit cần khoảng 6 GB RAM.",
                   "The assistant calls any LLM through an OpenAI-compatible interface; with Ollama, plot questions never leave your network. A 4-bit 7B model needs about 6 GB RAM.")}</p>
            <pre className="dev-code" tabIndex={0}><code>{"docker compose -f docker-compose.yml -f docker-compose.llm-local.yml up --build\nhelm install tt deploy/helm/terratwin --set llmLocal.enabled=true"}</code></pre>
          </section>
        </div>

        <section className="bat-card">
          <h2><ShieldCheck size={20} aria-hidden="true" className="ui-ic" /> {t("Đã kiểm gì — và chưa kiểm gì", "What is checked — and what is not")}</h2>
          <ul className="tc-list">
            <li>{t("Mỗi lần cập nhật, CI chạy helm lint --strict, dựng manifest với 3 bộ giá trị và đối chiếu lược đồ Kubernetes 1.30 (kubeconform), kiểm docker compose cho cấu hình mặc định và tệp phủ LLM nội bộ.",
                   "On every update CI runs helm lint --strict, renders manifests with 3 value sets and validates them against the Kubernetes 1.30 schema (kubeconform), and checks docker compose for the default setup and the in-house LLM overlay.")}</li>
            <li>{t("Khoá phân tán có bài kiểm trên PostgreSQL thật trong CI (hai kết nối tranh một khoá; khoá tự nhả khi phiên đóng).", "The distributed lock is tested against real PostgreSQL in CI (two connections contend; the lock is released when the session closes).")}</li>
            <li>{t("CHƯA chạy thử trên cụm Kubernetes thật của khách hàng nào — lần cài đầu nên làm cùng đội vận hành của bạn. TerraTwin chưa phát hành ảnh container công khai: dựng từ kho mã rồi đẩy lên kho ảnh nội bộ.",
                   "NOT yet run on any customer's real Kubernetes cluster — do the first install with your operations team. TerraTwin publishes no container images yet: build from the repository and push to your internal registry.")}</li>
          </ul>
          <p className="pd-actions"><a className="bat-btn ghost" href={REPO} target="_blank" rel="noopener noreferrer">{t("Hướng dẫn đầy đủ và Helm chart →", "Full guide and Helm chart →")}</a>
            <Link className="bat-btn ghost" href="/nha-phat-trien">{t("Cổng nhà phát triển (API) →", "Developer portal (API) →")}</Link></p>
        </section>
      </main>
    </AppShell>
  );
}
