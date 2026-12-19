# JARVIS — Cloud Deployment Guide

> **Note:** JARVIS is currently configured for local execution (`START_JARVIS.bat`). It is **not** deployed to a live cloud URL yet. Below is the exact configuration prepared for cloud deployment.

---

## 1. Recommended Cloud Architecture

| Component | Platform | Configuration File | Notes |
|---|---|---|---|
| **React Frontend** | **Vercel** | `frontend/vercel.json` | Set `VITE_API_URL=https://<your-backend>.onrender.com` |
| **FastAPI Backend** | **Render** (Persistent Web Service + Disk) | `render.yaml` | Requires persistent disk for SQLite (`jarvis_local.db`, `jarvis_scheduler.db`) or `DATABASE_URL` (PostgreSQL) |
| **WhatsApp Bridge** | **Render** (Persistent Node Web Service + Disk) or **Linux VPS** | `render.yaml` / `docker-compose.yml` | **Cannot be serverless** — Baileys requires a persistent WebSocket and disk (`auth_info_baileys`) |

---

## 2. Step-by-Step Deployment

### Step A: Push Code to GitHub
1. Create a new repository named `JARVIS` on GitHub.
2. Push from `C:\Users\Mg\Desktop\jarvis`:
   ```powershell
   git remote add origin https://github.com/<your-username>/JARVIS.git
   git branch -M main
   git push -u origin main
   ```

### Step B: Deploy Backend & WhatsApp Bridge on Render
1. In Render, click **New + -> Blueprint** and connect your `JARVIS` GitHub repository (`render.yaml` is at the repo root).
2. Set the secret environment variables in Render:
   - `GEMINI_API_KEY`: your Google AI Studio key
   - `FRONTEND_URL`: your Vercel URL (e.g. `https://jarvis-ui.vercel.app`)
   - `WHATSAPP_SERVICE_URL`: internal/public URL of `jarvis-whatsapp-bridge`
   - `BACKEND_URL` (on `jarvis-whatsapp-bridge`): URL of `jarvis-backend`
   - *(Optional)* `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`

### Step C: Deploy Frontend on Vercel
1. In Vercel, import the `JARVIS` GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variable: `VITE_API_URL` = `https://<your-render-backend>.onrender.com`.
4. Deploy. `frontend/vercel.json` handles Vite build and SPA routing.

---

## 3. Alternative: Single Linux VPS (Docker Compose)
If you prefer a single always-on VPS (e.g., Hetzner, DigitalOcean, AWS Lightsail):
```bash
docker compose up -d --build
```
See [`DEPLOYMENT_CLOUD.md`](DEPLOYMENT_CLOUD.md) and [`docker-compose.yml`](docker-compose.yml).
