# Hệ thống Chatbot Tư vấn Tuyển sinh & Đào tạo PTIT (Multi-hop RAG)

> **Đề tài 16 — Môn Phát triển Hệ thống Thông minh**  
> **Nhóm thực hiện:** Đinh Trọng An (`B24DTCN412`) · Vũ Nguyễn Hoàng Dương (`B24DTCN097`) · Hoàng Văn Chung (`B24DTCN085`)  
> **Giảng viên hướng dẫn:** TS. Hà Thị Thanh  
> **Phạm vi tri thức:** Học viện Công nghệ Bưu chính Viễn thông (**PTIT**) — Năm học 2025–2026 (CNTT, ATTT, KHMT, AI, CNĐPT)

---

## 1. Kiến trúc & Điểm nổi bật

1. **Multi-hop RAG + GraphRAG + Hybrid Search (LangGraph + Supabase pgvector + NetworkX)**
   - **Offline Pipeline:** Parser đa định dạng (`PDF` PyMuPDF, `DOCX`, `Markdown`, `HTML`) giữ nguyên phân cấp `Chương → Mục → Điều → Khoản` và `page_number`, phân đoạn **Parent-Child Chunking** kèm **Table Summary Enrichment**, lập chỉ mục **Supabase PostgreSQL (`pgvector` HNSW + GIN `tsvector` FTS + Native RRF RPC)** và xây **Schema-Guided Knowledge Graph** (`Major`, `AdmissionMethod`, `Course`, `Certificate`, `TuitionRule`, `RegulationArticle`) trên **NetworkX**.
   - **Online Multi-hop Flow:** Query Rewriter + Router (`single_hop` / `multi_hop` / `out_of_scope`) → Phân rã Sub-queries chạy song song Hybrid + duyệt GraphRAG 1–2 chặng → Reranking + **Abstention Gate** chống ảo giác → **Deterministic AST Calculator** (tính chính xác học phí/tín chỉ HK1 không bị LLM nhẩm sai) → **Citation Mapper** xác thực chặt `[C1]`, `[C2]` theo tài liệu & số trang gốc → Streaming **SSE**.
2. **Đăng ký / Đăng nhập Email + JWT (Access 30p · Refresh 7 ngày) + Avatar Supabase Storage + Phân quyền RBAC (`admin` | `student`)**
   - **Tài khoản & Bảo mật:** Đăng ký bằng `Họ tên`, `Email`, `Số điện thoại`, `Mật khẩu` và tùy chọn ảnh đại diện (upload thẳng lên **Supabase Storage bucket `avatars`**, tự động fallback lưu nội bộ nếu chưa nạp `SUPABASE_SERVICE_ROLE_KEY`). Cấp **JWT Access Token (30 phút)** và **Refresh Token (7 ngày)** có cơ chế quay vòng (**Refresh Rotation**) và thu hồi token khi đăng xuất.
   - **Phân quyền `student` (Thí sinh / Phụ huynh / Sinh viên):** Truy cập `/` (`/users`), `/register`, `/login`, `/account` (đổi thông tin cá nhân, avatar, xem lịch sử hỏi đáp). Bị chặn `403 Forbidden` khi gọi `/api/admin/*` hoặc mở `/admin`.
   - **Phân quyền `admin` (Quản trị viên):** Chỉ Admin mới có quyền quản trị **AI API Key Pool**, nạp / xóa / **thay thế tài liệu cũ** & theo dõi trạng thái lập chỉ mục, duyệt **Phản hồi người dùng & Lịch sử câu hỏi chưa trả lời được**, và quản lý **Tài khoản & Phân quyền (`admin` ↔ `student`)**.
3. **Resilient Multi-Provider AI API Key Pool & Zero-Downtime Failover (Admin Console — Chỉ Admin)**
   - Quản lý trực tiếp nhiều API Key / Model từ **OpenRouter, Groq, Google Gemini, OpenAI, Ollama, Custom** ngay trên giao diện `/admin` (mã hóa Fernet AES trong SQLite, không lộ key gốc).
   - **Tự động chuyển đổi không gián đoạn (Circuit-Breaker Failover):** Nếu 1 API Key bị lỗi `401/403` (sai key), `402/429` (hết quota/rate limit), `5xx` hoặc timeout, hệ thống lập tức ngắt mạch key lỗi và đẩy sang model ưu tiên tiếp theo (kể cả khi đang khởi tạo SSE stream!). Nếu toàn bộ API bên ngoài gián đoạn, tự động hạ về **Extractive Grounded Fallback** trích xuất trực tiếp từ văn bản gốc PTIT.
4. **LLMOps, CLO1 Controlled Benchmark & Production VPS Ready**
   - **Arize Phoenix** (self-hosted OpenTelemetry tracing) tích hợp sẵn trong Docker Compose.
   - **Golden Dataset 160 mẫu PTIT** (40% Single-hop, 35% Multi-hop, 15% Table QA, 10% Out-of-scope).
   - **GitHub Actions CI/CD** kèm **2-Tier Automated Evaluation Gate** (`tier1_pr`: 24 mẫu nhanh trên mỗi PR; `tier2_full`: đủ 160 mẫu trước khi release).
   - **Triển khai Production VPS 1 lệnh** với `docker-compose.prod.yml` + **Caddy Auto-HTTPS**.

---

## 2. Cấu trúc Dự án

```text
├── data/
│   ├── raw/                  # 4 nhóm văn bản PTIT 2025-2026 chuẩn hóa (có đánh số trang & bảng)
│   └── golden/               # ptit_golden_dataset.jsonl (160 mẫu kiểm thử chuẩn)
├── supabase/
│   └── migrations/           # SQL migration bật pgvector, bảng Parent/Child, app_users, refresh_tokens, avatars bucket & 3 RPC RRF
├── backend/                  # FastAPI + JWT Auth/RBAC + LangGraph + Supabase pgvector Hybrid + NetworkX + Failover Router
├── frontend/                 # Next.js 15 + Tailwind CSS (EduGuide Chatbot SSE, Auth, Account & Admin 6 tab)
├── eval/                     # Golden Generator, 2-Tier Eval Gate, CLO1 3-Axis Benchmark Runner
├── deploy/                   # Caddyfile (Auto-HTTPS) + deploy.sh (1-command VPS deploy)
├── docker-compose.yml        # Môi trường phát triển Local (Phoenix + Backend + Frontend + Supabase Cloud)
├── docker-compose.prod.yml   # Môi trường Production VPS (Caddy + Phoenix + App + Supabase Cloud)
└── .github/workflows/ci-cd.yml
```

---

## 3. Chạy thử trên máy Local

### Cách A — Chạy nhanh bằng Docker Compose (Khuyến nghị)
```bash
cp .env.example .env
# (Tùy chọn) Chỉnh sửa ADMIN_TOKEN và thêm OPENROUTER_API_KEY / GROQ_API_KEY trong .env
# hoặc thêm trực tiếp trên giao diện http://localhost:3000/admin sau khi chạy!

docker compose up -d --build
```
- **Web Chatbot (`student` / khách):** `http://localhost:3000` (hoặc `/users`)
- **Đăng ký / Đăng nhập / Hồ sơ cá nhân:** `http://localhost:3000/register`, `http://localhost:3000/login`, `http://localhost:3000/account`
- **Trang Quản trị EduGuide (6 tab — chỉ `admin`):** `http://localhost:3000/admin`
  - Tài khoản Admin mặc định (seed từ `.env.example`): `admin@ptit.edu.vn` / `Admin@PTIT2026` (cũng hỗ trợ fallback Admin Token: `ptit-admin-2026-change-me`)
- **Backend Swagger OpenAPI:** `http://localhost:8000/docs`
- **Arize Phoenix Observability:** `http://localhost:6006`
- **Supabase Vector DB & Storage:** Quản lý trực tiếp trên Supabase Dashboard (`ptit_parent_chunks`, `ptit_child_chunks`, `app_users`, `app_refresh_tokens`, bucket `avatars`)

### Cách B — Chạy trực tiếp Python + Node.js (không cần Docker)
```bash
# 1. Sinh 160 mẫu Golden Dataset
python eval/generate_golden_dataset.py

# 2. Backend (kết nối Supabase khi đặt SUPABASE_URL trong .env, hoặc chạy in-memory fallback)
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 3. Frontend (mở terminal mới)
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

---

## 4. Chạy Kiểm thử, Evaluation Gate & Thực nghiệm CLO1

```bash
# Chạy toàn bộ unit & integration tests (Failover, Calculator, Citations, GraphRAG, API)
cd backend && pytest -v

# Chạy Automated Evaluation Gate (Tier 1 PR: 24 mẫu | Tier 2 Full: 160 mẫu)
python eval/run_eval_gate.py --tier tier1_pr
python eval/run_eval_gate.py --tier tier2_full

# Chạy thực nghiệm CLO1 so sánh 3 Kiến trúc RAG (không tốn phí API)
python eval/benchmark_clo1.py --axes arch --limit 40

# Chạy đủ 3 trục CLO1 (3 Embeddings + 3 RAG Archs + 4 LLMs) — cần cài eval/requirements-eval.txt & API key
pip install -r eval/requirements-eval.txt
python eval/benchmark_clo1.py --axes all --limit 160
```

---

## 5. Đẩy lên VPS Production (Ubuntu 22.04 / 24.04)

1. Trỏ DNS domain về IP VPS (hoặc để `DOMAIN=:80` nếu dùng trực tiếp IP).
2. SSH vào VPS và chạy:
```bash
git clone <repo-url> /opt/ptit-rag
cd /opt/ptit-rag
cp .env.example .env
nano .env   # Đổi DOMAIN, ADMIN_TOKEN, APP_SECRET_KEY (và API keys nếu muốn seed sẵn)
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```
3. **Caddy** tự động cấp chứng chỉ SSL HTTPS (Let's Encrypt) và reverse-proxy:
   - `/` → Next.js Web Chatbot & `/admin`
   - `/api/*` → FastAPI Backend (SSE flush tức thì)
   - `/phoenix` → Arize Phoenix Traces UI
4. *(Tùy chọn)* Cấu hình GitHub Actions Auto-Deploy trong **Settings → Secrets & Variables**:
   - Secrets: `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`, `VPS_PORT`
   - Repository Variable: `VPS_DEPLOY_ENABLED=true`, `VPS_APP_DIR=/opt/ptit-rag`
