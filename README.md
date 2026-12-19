# BARBARIK AI

**Tagline:** *From Imagination to Engineering Reality.*

BARBARIK AI is an AI-powered universal gadget engineering platform designed to support any hardware product category—smartphones, wearables, IoT devices, computers/peripherals, audio/drones, gaming hardware, health devices, robotics, and original inventions.

This repository implements **Step 1 of 10: Complete Technical Foundation**.

---

## Architecture Overview

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React, Three.js / React Three Fiber (`@react-three/fiber`, `@react-three/drei`).
- **Backend (`backend/`)**: Python 3, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic migrations, Argon2id (`argon2-cffi`), JWT (`PyJWT`), `httpx`, structured JSON logging.
- **Database**: PostgreSQL 16 primary target (`postgresql+psycopg`, `JSONB` columns via SQLAlchemy dialect-aware `JSONType`), plus SQLite fallback support for local workstations without PostgreSQL installed.
- **Modular AI Provider Layer (`backend/app/integrations/ai/`)**: Supports OpenAI, Anthropic, Gemini, and Ollama strictly via environment variables (zero hardcoded keys; returns explicit `503 AI_PROVIDER_NOT_CONFIGURED` when unconfigured—never fabricates AI responses).
- **Modular File Storage (`backend/app/integrations/storage/`)**: Safe per-project artifact storage supporting CAD, PCB, 3D models, code, images, PDFs, and technical documents with SHA-256 checksums and traversal protection.
- **Future Module Interfaces (`backend/app/modules/`)**: Clean independent packages and contracts prepared for all 10 future engineering modules (AI Brain, Universal Gadget Engine, 3D CAD Engineering, Electronics & Circuit Design, PCB Engineering, Simulation & Testing, Firmware & Embedded Systems, Manufacturing & Cost Estimation, AI Engineering Agents, Documentation & Reporting).

---

## Windows Local Setup Instructions

### Prerequisites

- **Python 3.11+** (tested on Python 3.14.3)
- **Node.js 20+** and **npm** (tested on Node v24.21.0)
- **PostgreSQL 16** (recommended via Docker Desktop `docker compose up -d postgres` or local PostgreSQL installer)

### 1. Configure Environment Variables

Copy the example environment files (never commit real secrets):

```powershell
copy .env.example .env
copy backend\.env.example backend\.env
copy frontend\.env.example frontend\.env
```

Edit `backend\.env`:
- Set a strong random `SECRET_KEY` (32+ characters).
- Configure `DATABASE_URL` for your PostgreSQL instance:
  ```
  DATABASE_URL=postgresql+psycopg://barbarik:barbarik_dev_password@localhost:5432/barbarik_ai
  ```
  *(If PostgreSQL is not yet installed locally, you can temporarily use `DATABASE_URL=sqlite:///./data/barbarik_dev.db` for local evaluation while keeping the identical Alembic schema.)*
- Optionally set `AI_PROVIDER` (`openai` | `anthropic` | `gemini` | `ollama`) and the corresponding API key.

### 2. Start PostgreSQL (Optional via Docker)

```powershell
docker compose up -d postgres
```

### 3. Install Backend Dependencies & Run Migrations

```powershell
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
```

### 4. Start the Backend API Server

```powershell
cd backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`

### 5. Install Frontend Dependencies & Start Dev Server

In a second PowerShell terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser.

### 6. Configuring the AI Brain Provider (Step 2)

BARBARIK AI keeps all API keys strictly in `backend/.env` (never exposed to the frontend). By default, `AI_PROVIDER=none` and the AI Brain will display setup instructions without generating fake responses.

To enable live AI reasoning, streaming, and 12-stage concept analysis, set **one** of the following in `backend\.env` and restart the backend:

- **OpenAI**:
  ```env
  AI_PROVIDER=openai
  AI_MODEL=gpt-4o-mini
  AI_TIMEOUT_SECONDS=60
  OPENAI_API_KEY=sk-...
  ```
- **Anthropic**:
  ```env
  AI_PROVIDER=anthropic
  AI_MODEL=claude-3-5-sonnet-latest
  AI_TIMEOUT_SECONDS=60
  ANTHROPIC_API_KEY=sk-ant-...
  ```
- **Google Gemini**:
  ```env
  AI_PROVIDER=gemini
  AI_MODEL=gemini-2.5-flash
  AI_TIMEOUT_SECONDS=60
  GEMINI_API_KEY=AIza...
  ```
- **Ollama (Local LLM)**:
  ```env
  AI_PROVIDER=ollama
  AI_MODEL=llama3.1
  AI_TIMEOUT_SECONDS=120
  OLLAMA_BASE_URL=http://localhost:11434
  ```

---

## Running Tests & Verification

```powershell
# Backend integration & API tests
python -m pytest backend\tests -v

# Frontend TypeScript & production build check
npm --prefix frontend run build
```


---

## Release Documentation (Steps 1–10 Complete)

All 10 engineering modules, the 12-stage gadget workflow, project checkpoints & bundle export/import, security headers, system monitoring, and user backups are integrated.

- See [BARBARIK_AI_RELEASE_DOCUMENTATION.md](docs/BARBARIK_AI_RELEASE_DOCUMENTATION.md) for the complete technical architecture, Mermaid diagram, 25-table database schema reference, 142-route API documentation, Windows local & Docker deployment guide, security audit report, automated test report, known limitations, roadmap, and honest feature implementation matrix.
