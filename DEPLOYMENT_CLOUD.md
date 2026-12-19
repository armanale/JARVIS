# JARVIS 24/7 Cloud Deployment Guide

JARVIS is containerized via [`docker-compose.yml`](file:///c:/Users/Mg/Desktop/jarvis/docker-compose.yml) so all services (FastAPI backend, Gemini/LangGraph agents, APScheduler, Gmail monitor, Notification worker, Baileys WhatsApp bridge, and React PWA) can run 24/7 when your laptop is turned off.

> **Important:** JARVIS has **not** yet been deployed to an external cloud server—it is currently running locally on your machine. Deploying it requires provisioning a cloud VM or container host.

## Recommended Infrastructure & Estimated Monthly Costs
1. **Option A — Single Always-On Linux VPS (Recommended for Baileys + SQLite)**
   - **Providers**: Hetzner CX22 (~€3.79/mo / ~$4.50/mo), DigitalOcean Droplet (2 vCPU / 2 GB RAM, ~$12/mo), or AWS Lightsail ($10–$12/mo).
   - **Why VPS**: Baileys requires a persistent WebSocket + local `auth_info_baileys` volume (`wa_auth`), and SQLite (`jarvis_local.db`, `jarvis_workforce.db`, `jarvis_scheduler.db`) persists directly on SSD with zero extra managed-DB cost.
   - **Domain + HTTPS**: Free via Cloudflare or Caddy/Nginx + Let's Encrypt (required for mobile PWA install & Google OAuth callback URL).
2. **Option B — Managed PostgreSQL Add-On (Optional)**
   - Neon / Supabase free tier ($0/mo) or managed Postgres (~$15/mo) if you later want multi-user cloud scaling.

## Deployment Steps
1. Provision an Ubuntu 24.04 VPS with Docker & Docker Compose installed.
2. Copy the project and `.env` (updating `GOOGLE_OAUTH_REDIRECT_URI=https://your-domain.com/api/email/oauth/callback` and `FRONTEND_URL=https://your-domain.com`).
3. Run:
   ```bash
   docker compose up -d --build
   ```
4. Configure daily automated backups of `/var/lib/docker/volumes/jarvis_data` and `wa_auth`.
