---
name: docker-production-deployment
description: >-
  Production deployment guide and containerization blueprints for VoiceDine. Includes Dockerfiles
  for FastAPI backend and Next.js frontend, docker-compose orchestration with PostgreSQL and Redis,
  and Caddy reverse proxy with automatic Let's Encrypt SSL certificates for Twilio Webhook and WSS compliance.
---

# Docker Production Deployment Skill

This skill provides containerization blueprints and automated deployment instructions for hosting VoiceDine in cloud environments (DigitalOcean, AWS, GCP, Hetzner).

## 1. Multi-Container Orchestration (`docker-compose.prod.yml`)

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:16-alpine
    restart: always
    environment:
      POSTGRES_DB: voicedine_db
      POSTGRES_USER: voicedine_admin
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U voicedine_admin -d voicedine_db"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    restart: always
    volumes:
      - redis_data:/data

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    restart: always
    env_file: ./backend/.env
    depends_on:
      postgres:
        condition: service_healthy
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    restart: always
    ports:
      - "3000:3000"

  caddy:
    image: caddy:2.7-alpine
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      - backend
      - frontend

volumes:
  postgres_data:
  redis_data:
  caddy_data:
  caddy_config:
```

## 2. Caddyfile Configuration (Zero-Config SSL & WSS)

Twilio requires valid SSL for webhooks (`https://`) and WebSocket media streams (`wss://`). Caddy automatically handles Let's Encrypt certificates:

```caddyfile
api.voicedine.com {
    # Reverse proxy backend API and WebSockets
    reverse_proxy backend:8000
}

app.voicedine.com {
    # Reverse proxy Next.js frontend
    reverse_proxy frontend:3000
}
```

## 3. Pre-Flight Deployment Checklist
1. Verify `backend/.env` has no default passwords and has real Twilio/OpenAI credentials.
2. Ensure ports 80 and 443 are open in your cloud firewall / security groups.
3. Point your DNS `A` records for `app.yourdomain.com` and `api.yourdomain.com` to the server IP.
4. Run: `docker compose -f docker-compose.prod.yml up -d --build`.
