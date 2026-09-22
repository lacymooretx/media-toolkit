# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Media Toolkit is a multi-tenant media processing application with:
- **Backend**: Python FastAPI with Celery workers for async processing
- **Frontend**: Blazor WebAssembly (.NET 9.0)
- **Auth**: Microsoft Entra ID (Azure AD) with domain-restricted access
- **Storage**: MinIO (S3-compatible)
- **Database**: PostgreSQL with async SQLAlchemy
- **Queue**: Redis + Celery for background jobs

## Commands

### Deployment
```bash
./deploy.sh          # Full deploy to production (docker.aspendora.com)
./deploy.sh status   # Check container status and health
./deploy.sh logs     # Stream container logs
./deploy.sh restart  # Restart all services
```

### Local Development
```bash
# Backend (from root)
docker compose up -d                    # Start all services locally
docker compose logs -f api worker       # Watch API and worker logs

# Frontend (from blazor-frontend/)
dotnet watch                            # Run with hot reload
dotnet build                            # Build only
dotnet publish -c Release               # Publish for production
```

### Container Rebuilds
```bash
# After Python code changes, must rebuild (restart won't pick up changes):
docker compose -f docker-compose.prod.yml build api worker
docker compose -f docker-compose.prod.yml up -d api worker
```

## Architecture

### Backend Structure (`app/`)
- `main.py` - FastAPI app with lifespan management (Redis, DB init, MinIO bucket)
- `api/v1/` - REST endpoints: uploads, images, pdfs, videos, ai, analytics, feedback, security
- `services/` - Celery tasks: `image_tasks.py`, `pdf_tasks.py`, `video_tasks.py`, `ai_tasks.py`
- `auth/` - Entra ID OAuth flow, session management, domain allowlist
- `models/` - SQLAlchemy models: User, UploadSession, StoredFile, usage tracking, audit logs

### Frontend Structure (`blazor-frontend/`)
- `Services/ApiService.cs` - HTTP client for all API endpoints
- `Services/AuthStateProvider.cs` - Cookie-based auth state
- `Pages/` - Razor pages: Home, Images, Pdfs, Videos, Ai, Usage
- `Layout/MainLayout.razor` - App shell with sidebar, user menu, feedback modal
- `wwwroot/css/app.css` - All styles (no external CSS libraries)

### Request Flow
1. nginx routes `/api/*` and `/auth/*` to FastAPI, `/` to Blazor WASM
2. FastAPI validates session cookie via Redis
3. Long-running operations create Celery jobs, return job_id immediately
4. Frontend polls `/jobs/{id}` until completion
5. Completed jobs have presigned MinIO download URLs

### Key Patterns
- All file operations use chunked uploads with SHA256 verification
- Jobs follow status progression: submitted → processing → completed/failed
- Usage tracking logs all operations to `file_operations` and `ai_service_usage` tables
- Presigned URLs generated via MinIO SDK (not boto3, due to signature compatibility)

## Configuration

Environment variables in `.env` (see `.env.example`):
- `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` - Entra ID app registration
- `ALLOWED_DOMAINS` - Comma-separated email domains allowed to login
- `GITHUB_TOKEN` - For feedback feature (creates GitHub issues)
- `GEMINI_API_KEY` - For AI image features

## Production

- **URL**: https://media-toolkit.aspendora.com
- **Server**: docker.aspendora.com (149.28.251.164)
- **Path**: /opt/docker/media-toolkit
- Uses external nginx-proxy with Let's Encrypt for SSL
