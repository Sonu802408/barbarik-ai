# BARBARIK AI — Live Cloud Deployment Guide

Recommended production stack: **GitHub + Neon PostgreSQL + Render (FastAPI Backend) + Vercel (React Frontend)**.

## 1. Push Code to GitHub
1. Create a new empty repository on GitHub (e.g., `barbarik-ai`).
2. Push this local repository:
   ```bash
   git remote add origin https://github.com/<your-username>/barbarik-ai.git
   git branch -M main
   git push -u origin main
   ```

## 2. Create Free Permanent PostgreSQL on Neon
1. Open [neon.tech](https://neon.tech) and create a project (`barbarik_ai`).
2. Copy the PostgreSQL connection string (`postgresql://...`).
   - BARBARIK AI automatically converts `postgres://` and `postgresql://` to `postgresql+psycopg://`.

## 3. Deploy Backend (`backend/`) on Render
1. Open [dashboard.render.com](https://dashboard.render.com) -> **New +** -> **Blueprint** (select your GitHub repo so `render.yaml` is picked up automatically), or create a **Web Service**:
   - **Build Command**: `pip install -r backend/requirements.txt`
   - **Start Command**: `cd backend && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/v1/health`
2. Set Environment Variables in Render:
   - `DATABASE_URL` = your Neon PostgreSQL URL
   - `GEMINI_API_KEY` = your Gemini API key
   - `CORS_ORIGINS` = your Vercel URL after Step 4 (e.g. `https://barbarik-ai.vercel.app`)
   - (`CORS_ORIGIN_REGEX` defaults to `https://.*\.vercel\.app` in `render.yaml`, and `SECRET_KEY` auto-generates.)
3. Copy your live Render backend URL (e.g. `https://barbarik-ai-backend.onrender.com`).

## 4. Deploy Frontend (`frontend/`) on Vercel
1. Open [vercel.com/new](https://vercel.com/new) and import the same GitHub repository.
2. Set **Root Directory** to `frontend` (Framework Preset: `Vite`, Build Command: `npm run build`, Output Directory: `dist`).
3. Add Environment Variable:
   - `VITE_API_BASE_URL` = `https://<your-render-backend>.onrender.com/api/v1`
4. Click **Deploy**.
5. Once Vercel gives your live URL (e.g. `https://barbarik-ai.vercel.app`), add it to `CORS_ORIGINS` on Render if not already covered.
