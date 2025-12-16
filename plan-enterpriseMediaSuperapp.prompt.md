# Plan: Enterprise Media Superapp with Entra ID Integration

A production-ready FastAPI media toolkit with Entra ID authentication, 10GB file processing capabilities, comprehensive usage tracking, and enterprise security features. Built for Docker deployment with multi-container architecture and compliance-ready audit logging.

## Project Overview

### Core Features
- **Image Conversion**: PNG, JPG, WEBP, GIF, BMP, TIFF, HEIC with bulk conversion
- **PDF Tools**: Merge with drag-to-reorder, split by page range or individual pages
- **Audio Extraction**: MP3, AAC, WAV, FLAC, OGG from video files with bitrate selection
- **Video Splitting**: Split large videos into equal parts for uploads
- **Video Compression**: Three modes - target size, quality preset, resolution
- **AI Image Editor**: Google Gemini integration for generation/editing with style presets

### Enterprise Requirements
- **Authentication**: Microsoft Entra ID (Azure AD) OAuth2/OIDC
- **File Handling**: Support for files up to 10GB with chunked uploads
- **Usage Tracking**: AI service costs, file operations, department analytics (no rate limiting)
- **Deployment**: Docker server with multi-container architecture
- **Security**: Encryption, audit logging, compliance reporting

---

## Technology Stack

### Backend
- **Framework**: FastAPI with Python 3.11+
- **Task Queue**: Celery with Redis broker
- **Database**: PostgreSQL 15
- **Cache**: Redis 7

### Frontend
- **Framework**: React 18 with TypeScript
- **UI Library**: Mantine (dark theme)
- **Build Tool**: Vite

### Media Processing Libraries
- **Images**: Pillow, pillow-heif (HEIC support), opencv-python
- **PDF**: pypdf, pymupdf
- **Video/Audio**: ffmpeg-python, moviepy, pydub
- **AI**: google-generativeai (Gemini API)

### Authentication
- **Library**: msal (Microsoft Authentication Library)
- **Protocol**: OAuth 2.0 / OpenID Connect

### Infrastructure
- **Containerization**: Docker with Docker Compose
- **Reverse Proxy**: Nginx with SSL
- **Object Storage**: MinIO (S3-compatible) for shared file access across replicas
- **Monitoring**: Prometheus + Grafana

---

## Steps

### 1. Setup Enterprise FastAPI Architecture
Create the project structure with Entra ID OAuth2 integration:

```
media-toolkit/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── dependencies.py
│   │   └── storage.py             # MinIO/S3 client wrapper
│   ├── auth/
│   │   ├── entra_auth.py          # Entra ID integration
│   │   ├── websocket_auth.py      # Ticket-based WS auth
│   │   └── schemas.py
│   ├── api/v1/
│   │   ├── router.py
│   │   ├── websocket.py           # WebSocket progress endpoint
│   │   └── endpoints/
│   │       ├── images.py
│   │       ├── pdf.py
│   │       ├── audio.py
│   │       ├── video.py
│   │       ├── ai.py
│   │       └── files.py
│   ├── services/
│   │   ├── image_service.py
│   │   ├── pdf_service.py
│   │   ├── audio_service.py
│   │   ├── video_service.py
│   │   ├── ai_service.py
│   │   └── file_service.py
│   ├── workers/
│   │   ├── celery_app.py          # Celery configuration
│   │   ├── tasks.py               # Task definitions
│   │   └── scheduled.py           # Celery beat cleanup tasks
│   ├── analytics/
│   │   └── usage_tracker.py
│   ├── security/
│   │   ├── encryption.py
│   │   ├── audit_logger.py
│   │   └── compliance.py
│   └── models/
│       ├── schemas.py
│       └── database.py
├── frontend/
├── tests/
├── docker-compose.yml
├── Dockerfile
├── Dockerfile.worker
├── nginx.conf
├── requirements.txt
└── .env.example
```

**Key Implementation**: Entra ID authentication with MSAL library, JWT token validation, and role-based access control.

**Authentication Token Flow**:
- Web sessions use httpOnly cookies with CSRF protection (more secure than localStorage)
- API clients use Bearer tokens in Authorization header
- WebSocket authentication via one-time ticket token passed as query parameter
- Ticket tokens are single-use, stored in Redis with 30-second TTL

### 2. Implement 10GB Chunked Upload System
Build Redis-backed resumable uploads with streaming processing:

- **Chunk Size**: 5MB per chunk
- **Session Management**: Redis with 1-hour expiry for upload sessions
- **Integrity**: MD5 hash verification per chunk
- **Resumable**: Track uploaded chunks, allow resume on failure
- **Storage**: Chunks written directly to MinIO; assembled on completion
- **Processing Model**: Disk-based, not memory-streaming (ffmpeg/PDF libs require file access)

**API Endpoints**:
- `POST /api/v1/files/upload/init` - Initialize upload session
- `POST /api/v1/files/upload/{upload_id}/chunk/{chunk_number}` - Upload chunk
- `POST /api/v1/files/upload/{upload_id}/complete` - Finalize upload
- `GET /api/v1/files/upload/{upload_id}/status` - Check upload status

### 3. Build Comprehensive Usage Tracking
PostgreSQL schema for analytics without rate limiting:

**Tables**:
- `users` - Synced with Entra ID (id, entra_user_id, email, name, department)
- `ai_service_usage` - AI costs (tokens_input, tokens_output, cost_cents, processing_time_ms)
- `file_operations` - File activity (operation_type, file_size_bytes, processing_duration_ms)
- `daily_usage_summary` - Aggregated metrics per user per day
- `department_usage` - Monthly cost allocation by department

**Analytics Endpoints**:
- `GET /api/v1/analytics/usage/{user_id}` - User usage metrics
- `GET /api/v1/analytics/costs/department` - Department cost breakdown (admin only)
- `GET /api/v1/analytics/export` - Export usage reports

### 4. Create Media Processing Services
Background Celery workers with WebSocket progress tracking:

**Image Service**:
- Format conversion (PNG, JPG, WEBP, GIF, BMP, TIFF, HEIC)
- Bulk processing with batch progress
- Quality and resize options

**PDF Service**:
- Merge multiple PDFs with custom ordering
- Split by page range or individual pages
- Metadata extraction

**Video/Audio Service**:
- Audio extraction (MP3, AAC, WAV, FLAC, OGG) with bitrate selection
- Video splitting into equal parts
- Video compression (target size, quality preset, resolution modes)

**AI Service (Gemini)**:
- Image generation with style presets
- Image editing with custom prompts
- Background removal
- Aspect ratio options

> **Note**: Gemini's image generation capabilities should be validated with a POC before committing. Consider Azure OpenAI with DALL-E 3 as an alternative if generation quality is insufficient. Gemini excels at text-based image editing/understanding; dedicated image models may be better for generation.

**Progress Tracking**:
- WebSocket endpoint: `WS /ws/progress/{task_id}?ticket={ticket}`
- Real-time updates with percentage and status messages
- **Redis pub/sub for multi-replica support**: Workers publish to `progress:{task_id}` channel; all API replicas subscribe and forward to connected clients
- Ticket-based WebSocket auth (see Step 1)

**Celery Configuration**:
- Broker: Redis
- Result backend: Redis with 1-hour TTL
- Task result schema: `{status, progress_pct, result_url, error}`

### 5. Configure Production Docker Deployment
Multi-container setup with monitoring:

**Services**:
- `api` - FastAPI application (2 replicas, 2GB RAM limit)
- `worker` - Celery workers (2 replicas, **4GB RAM limit**, 20GB scratch volume at `/tmp/processing`)
- `beat` - Celery beat scheduler for periodic tasks
- `db` - PostgreSQL 15 with persistent volume
- `redis` - Redis 7 for caching, task queue, pub/sub, and result backend
- `minio` - S3-compatible object storage for files (shared across all containers)
- `nginx` - Reverse proxy with SSL, 10GB upload limit
- `prometheus` - Metrics collection
- `grafana` - Monitoring dashboards

**Configuration**:
- Client max body size: 10GB
- Proxy timeouts: 300s for long-running operations
- Health checks on all services
- Resource limits and reservations
- Named volumes for data persistence

**Environment Variables**:
```
AZURE_CLIENT_ID=
AZURE_CLIENT_SECRET=
AZURE_TENANT_ID=
POSTGRES_PASSWORD=
REDIS_URL=redis://redis:6379
GEMINI_API_KEY=
ENCRYPTION_KEY=
MINIO_ROOT_USER=
MINIO_ROOT_PASSWORD=
MINIO_ENDPOINT=minio:9000
```

**MinIO Buckets**:
- `uploads` - In-progress chunked uploads
- `files` - Completed source files
- `outputs` - Processed results (with lifecycle policy for auto-deletion)

### 6. Implement Scheduled Cleanup Tasks
Celery beat scheduled tasks for garbage collection:

**Cleanup Jobs** (via Celery beat):
- `cleanup_abandoned_uploads` - Every hour: Delete incomplete uploads older than 24 hours from MinIO `uploads` bucket
- `cleanup_expired_outputs` - Daily at 2 AM: Delete processed outputs older than 7 days (configurable) from `outputs` bucket
- `cleanup_temp_files` - Every 30 minutes: Purge worker `/tmp/processing` files older than 2 hours
- `aggregate_daily_usage` - Daily at midnight: Roll up `file_operations` and `ai_service_usage` into `daily_usage_summary`

**Database Maintenance**:
- `vacuum_analyze` - Weekly: Run VACUUM ANALYZE on high-write tables
- `purge_old_audit_logs` - Monthly: Archive audit logs older than 1 year to cold storage

### 7. Implement Enterprise Security Features
Encryption, audit logging, and compliance:

**Encryption**:
- Fernet symmetric encryption for sensitive data
- Field-level encryption for database columns
- File encryption at rest (optional)
- TLS 1.2/1.3 for data in transit

**Audit Logging**:
- All authentication events (login, logout, failed attempts)
- File operations (upload, download, delete)
- Administrative actions
- Risk scoring (1-10 scale) for anomaly detection
- IP address and user agent tracking

**Compliance Reporting**:
- GDPR data export for users
- GDPR right to deletion workflow
- SOX financial controls audit
- Department access reports

**Security Headers** (Nginx):
- Strict-Transport-Security
- X-Content-Type-Options
- X-Frame-Options
- X-XSS-Protection

---

## Database Schema

```sql
-- Core tables
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entra_user_id VARCHAR(255) UNIQUE NOT NULL,
    email VARCHAR(255) NOT NULL,
    name VARCHAR(255),
    department VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE ai_service_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    service_type VARCHAR(50) NOT NULL,
    model_name VARCHAR(100),
    operation VARCHAR(100),
    tokens_input INTEGER,
    tokens_output INTEGER,
    cost_cents INTEGER,
    processing_time_ms INTEGER,
    success BOOLEAN DEFAULT TRUE,
    error_message TEXT,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE file_operations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    operation_type VARCHAR(50) NOT NULL,
    file_name VARCHAR(255),
    file_size_bytes BIGINT,
    file_type VARCHAR(100),
    processing_duration_ms INTEGER,
    success BOOLEAN DEFAULT TRUE,
    session_id VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE security_audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    action VARCHAR(50) NOT NULL,
    resource VARCHAR(500) NOT NULL,
    details JSONB,
    ip_address INET,
    user_agent TEXT,
    success BOOLEAN DEFAULT TRUE,
    risk_score INTEGER DEFAULT 1,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

---

## API Endpoint Summary

### Authentication
- `GET /auth/login` - Redirect to Entra ID
- `GET /auth/callback` - Handle OAuth callback
- `POST /auth/refresh` - Refresh access token
- `POST /auth/logout` - Logout user

### Files
- `POST /api/v1/files/upload/init` - Initialize chunked upload
- `POST /api/v1/files/upload/{id}/chunk/{num}` - Upload chunk
- `POST /api/v1/files/upload/{id}/complete` - Complete upload
- `GET /api/v1/files/upload/{id}/status` - Upload status
- `GET /api/v1/files/{id}/download` - Download file
- `DELETE /api/v1/files/{id}` - Delete file

### Images
- `POST /api/v1/images/convert` - Convert single image
- `POST /api/v1/images/convert/batch` - Bulk conversion
- `GET /api/v1/images/formats` - Supported formats

### PDF
- `POST /api/v1/pdf/merge` - Merge PDFs
- `POST /api/v1/pdf/split` - Split PDF
- `POST /api/v1/pdf/extract-pages` - Extract specific pages

### Video/Audio
- `POST /api/v1/video/extract-audio` - Extract audio from video
- `POST /api/v1/video/split` - Split video into parts
- `POST /api/v1/video/compress` - Compress video

### AI
- `POST /api/v1/ai/generate-image` - Generate image with Gemini
- `POST /api/v1/ai/edit-image` - Edit existing image

### Analytics
- `GET /api/v1/analytics/usage/{user_id}` - User usage
- `GET /api/v1/analytics/costs/department` - Department costs

### Compliance
- `GET /api/v1/compliance/gdpr/{user_id}` - GDPR data export
- `POST /api/v1/compliance/data-deletion/{user_id}` - Request deletion

---

## Further Considerations

1. **Storage Migration Path**: MinIO provides S3-compatible API. If scaling beyond single-server, migrate to:
   - Azure Blob Storage (if Azure-centric)
   - Backblaze B2 (cost-effective, S3-compatible)
   - AWS S3 (if multi-cloud)

   Code changes minimal—swap endpoint and credentials only.

2. **Backup and Disaster Recovery**:
   - Automated PostgreSQL backups (pg_dump) with 30-day retention
   - Redis RDB snapshots
   - MinIO bucket replication or `mc mirror` to secondary storage

3. **Monitoring Integration**:
   - Prometheus metrics endpoint at `/metrics`
   - Grafana dashboards for system health, usage metrics, and cost tracking
   - Alert rules for failed authentications, high error rates, storage thresholds
   - MinIO metrics integration for storage monitoring

4. **Performance Optimization**:
   - Connection pooling for PostgreSQL (SQLAlchemy pool)
   - Redis caching for frequently accessed data
   - Presigned URLs for direct MinIO downloads (bypass API for large files)

5. **Future Enhancements**:
   - OCR text extraction (Tesseract)
   - QR code generation
   - Watermarking capabilities
   - Mobile-responsive PWA
