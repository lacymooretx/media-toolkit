# Claude Runlog - Media Toolkit

## 2025-12-13 - Phase 2 Deployment & Fixes

### Session Summary
Continued Phase 2 (Entra ID Authentication) deployment after context reset.

### Steps Completed

#### 1. MSAL Scopes Fix (23:23 UTC)
- **Goal**: Fix "Internal Server Error" on /auth/login
- **What**: Changed SCOPES in `app/auth/entra.py` from `["openid", "profile", "email"]` to `["User.Read"]`
- **Why**: MSAL automatically adds reserved scopes (openid, profile, offline_access). Passing them explicitly causes a ValueError.
- **Files changed**: `app/auth/entra.py:24-25`
- **Result**: Login endpoint now returns 302 redirect to Microsoft OAuth with correct scopes

#### 2. Production Deployment (23:23 UTC)
- **Commands run**:
  ```bash
  rsync -avz --delete [...] ./ root@149.28.251.164:/opt/docker/media-toolkit/
  ssh root@149.28.251.164 "cd /opt/docker/media-toolkit && docker compose -f docker-compose.prod.yml build api && docker compose -f docker-compose.prod.yml up -d api"
  ```
- **Result**: API container rebuilt and restarted successfully

#### 3. Verification (23:24 UTC)
- **Test**: `curl -s -D - https://media-toolkit.aspendora.com/auth/login`
- **Result**: 302 redirect to `https://login.microsoftonline.com/common/oauth2/v2.0/authorize?...&scope=User.Read+offline_access+openid+profile&state=...`
- **Status**: Login redirect working correctly

#### 4. Root Endpoint Fix (23:28 UTC)
- **Goal**: Fix 404 on `/` after successful callback redirect
- **What**: Added root endpoint `@app.get("/")` to `app/main.py` that shows auth status and available endpoints
- **Why**: Callback redirects to `/` by default, but no handler existed
- **Files changed**: `app/main.py:42-81`
- **Result**: Root endpoint now returns welcome message with auth status and endpoint links

### Current State
- Phase 2 authentication code deployed to production
- /auth/login redirects to Microsoft OAuth
- / root endpoint shows auth status
- Ready for end-to-end testing with real Microsoft accounts

### Next Steps
- [ ] Test complete login flow with aspendora.com account
- [ ] Test login with 3endt.com account
- [ ] Test login with ir100.com account
- [ ] Test unauthorized domain rejection
- [ ] Test /auth/logout
- [ ] Test protected routes

---

## 2025-12-14 - Phase 8 Implementation (Usage Tracking & Analytics)

### Session Summary
Implemented Phase 8: Usage Tracking + Analytics for the Media Toolkit.

### Steps Completed

#### 1. Created Usage Tracking Models (14:00 UTC)
- **Goal**: Track file operations and AI usage for analytics
- **What**: Created `app/models/usage.py` with three models:
  - `FileOperation`: Tracks all file operations (uploads, conversions, PDF ops, video ops)
  - `AIServiceUsage`: Tracks AI API calls with cost estimation
  - `DailyUsageSummary`: Pre-aggregated daily statistics
- **Files created**: `app/models/usage.py`
- **Result**: Models with proper indexes, relationships, and unique constraints

#### 2. Created Usage Service (14:10 UTC)
- **Goal**: Provide logging functions for all services to use
- **What**: Created `app/services/usage_service.py` with:
  - `log_file_operation()`: Log any file operation
  - `log_ai_usage()`: Log AI API calls with cost estimation
  - `get_user_usage_summary()`: Query user statistics
  - `aggregate_daily_usage()`: Aggregate daily stats for all users
  - `estimate_gemini_cost()`: Calculate API costs based on model pricing
- **Files created**: `app/services/usage_service.py`
- **Result**: Reusable service functions for usage tracking

#### 3. Added Usage Logging to AI Tasks (14:20 UTC)
- **Goal**: Track all AI operations with cost estimation
- **What**: Modified all AI tasks to accept `user_id` and log usage:
  - `generate_image_task`: Logs with style, aspect ratio, output size
  - `edit_image_task`: Logs with edit prompt, dimensions
  - `remove_background_task`: Logs processing time, output size
  - `describe_image_task`: Logs analysis metadata
- **Files modified**: `app/services/ai_tasks.py`, `app/api/v1/ai.py`
- **Result**: All AI operations now logged to `ai_service_usage` table

#### 4. Created Analytics API Endpoints (14:30 UTC)
- **Goal**: Expose usage data via REST API
- **What**: Created `app/api/v1/analytics.py` with endpoints:
  - `GET /api/v1/analytics/usage/me`: User's own usage stats
  - `GET /api/v1/analytics/usage/user/{id}`: Other user's stats (same domain only)
  - `GET /api/v1/analytics/costs/domain`: Domain cost breakdown
  - `GET /api/v1/analytics/trends/me`: Daily usage trends
  - `GET /api/v1/analytics/export/me`: CSV/JSON export
- **Files created**: `app/api/v1/analytics.py`
- **Files modified**: `app/api/v1/router.py`
- **Result**: Full analytics API with export functionality

#### 5. Created Celery Beat Tasks (14:40 UTC)
- **Goal**: Automated daily aggregation
- **What**: Created `app/services/analytics_tasks.py` with:
  - `aggregate_daily_usage_task`: Runs daily at 2:00 AM UTC
  - `cleanup_old_operations_task`: Weekly cleanup (90 day retention)
  - `backfill_daily_summaries_task`: Manual backfill utility
- **Files created**: `app/services/analytics_tasks.py`
- **Files modified**: `app/worker.py`
- **Result**: Automated aggregation with configurable schedule

#### 6. Updated Docker Compose (14:50 UTC)
- **Goal**: Add Celery beat container
- **What**: Added `beat` container to both docker-compose files
- **Files modified**: `docker-compose.yml`, `docker-compose.prod.yml`
- **Result**: Celery beat will run in production

### Current State
- Phase 8 code complete locally
- New files: `app/models/usage.py`, `app/services/usage_service.py`, `app/services/analytics_tasks.py`, `app/api/v1/analytics.py`
- Modified: `app/services/ai_tasks.py`, `app/api/v1/ai.py`, `app/worker.py`, `app/main.py`, docker-compose files
- Ready for production deployment

### Next Steps
- [ ] Deploy Phase 8 to production
- [ ] Verify new database tables created
- [ ] Test AI usage logging end-to-end
- [ ] Verify analytics endpoints work
- [ ] Confirm Celery beat is running

## 2025-12-14 - Phase 10: React Frontend Deployment

### Session Summary
Completed Phase 10 (React Frontend) deployment to production.

### Steps Completed

#### 1. Frontend Build & Docker Setup
- **Goal**: Create production-ready React frontend
- **What**: Built Vite + React + TypeScript app with Mantine UI
- **Components created**:
  - Auth context and login flow
  - File upload with drag-and-drop (Mantine Dropzone)
  - Image conversion UI with format/quality/resize options
  - PDF merge with drag-to-reorder (@dnd-kit)
  - Video tools (extract audio, split, compress)
  - AI image editor (generate, edit, remove background, describe)
  - Usage analytics dashboard (recharts)
- **Docker**: Multi-stage build with nginx for static file serving

#### 2. Fixed TypeScript Errors
- **Issues**: Type-only imports, Dropzone accept prop type, unused imports, unknown type in ReactNode
- **Fixes**: Added `import type` syntax, removed unused imports, added type guards

#### 3. Nginx Configuration
- **Goal**: Route frontend and API through internal nginx
- **What**: Updated `nginx.conf` to proxy `/` to frontend, `/api`, `/auth`, `/health` to API
- **Production**: Updated `docker-compose.prod.yml` with frontend container and nginx routing

#### 4. Production Deployment (16:34 UTC)
- **Commands run**:
  ```bash
  rsync -avz --delete [...] ./ root@docker.aspendora.com:/opt/docker/media-toolkit/
  ssh root@docker.aspendora.com "cd /opt/docker/media-toolkit && docker compose -f docker-compose.prod.yml up -d --build frontend nginx"
  ```
- **Issue**: nginx-proxy config pointed to media-toolkit-api instead of media-toolkit-nginx
- **Fix**: Updated `/opt/docker/nginx/conf.d/media-toolkit.conf` to proxy to media-toolkit-nginx:80

#### 5. Verification (16:34 UTC)
- **Tests**:
  - `curl https://media-toolkit.aspendora.com/` → HTML with React app (200)
  - `curl https://media-toolkit.aspendora.com/health` → {"status":"ok"} (200)
  - `curl https://media-toolkit.aspendora.com/auth/me` → {"detail":"Not authenticated"} (401)
- **Status**: Frontend deployed and all endpoints working

### Current State
- Phase 10 complete
- Frontend accessible at https://media-toolkit.aspendora.com
- All API endpoints proxied correctly through nginx
- Dark theme Mantine UI with all tools integrated

### Test Checklist
- [x] Frontend loads correctly
- [x] Health endpoint responds
- [x] Auth endpoints proxied correctly
- [ ] Full end-to-end testing with real user login

## 2025-12-15 - Phase 11: Blazor WASM Frontend Migration

### Session Summary
Migrated from React frontend to Blazor WebAssembly to reduce library-related issues and improve stability.

### Background
- React frontend had persistent Mantine library errors (`r.slice is not a function`)
- Security concern: another site was hacked due to outdated library vulnerability
- User preference: Blazor apps have been more stable than React apps historically

### Steps Completed

#### 1. Created Blazor WASM Project Structure
- **Goal**: Replace React with Blazor WebAssembly
- **What**: Created new `blazor-frontend` directory with .NET 9.0 Blazor WASM project
- **Package references**:
  - Microsoft.AspNetCore.Components.WebAssembly 9.0.10
  - Microsoft.AspNetCore.Components.Authorization 9.0.10
  - Microsoft.Extensions.Http 9.0.10
  - System.Net.Http.Json 9.0.10
- **Files created**: `MediaToolkit.Web.csproj`, `Program.cs`, `App.razor`, `_Imports.razor`

#### 2. Built API Client Services
- **What**: Created complete API client matching FastAPI backend
- **Files created**:
  - `Models/Models.cs`: All DTOs (User, UploadSession, UploadedFile, JobStatus, UsageStats, etc.)
  - `Services/ApiService.cs`: HTTP client for all endpoints (auth, uploads, images, PDFs, videos, AI, analytics)
  - `Services/AuthStateProvider.cs`: Custom AuthenticationStateProvider for cookie auth

#### 3. Created Authentication Flow
- **What**: Cookie-based auth with Microsoft Entra ID
- **Components**:
  - `AuthStateProvider`: Calls `/auth/me` to check auth status
  - `Shared/RedirectToLogin.razor`: Redirects unauthenticated users to login

#### 4. Built UI Components
- **Pages created**:
  - `Pages/Login.razor`: Microsoft sign-in button (uses EmptyLayout)
  - `Pages/Home.razor`: Dashboard with stats and quick actions
  - `Pages/Images.razor`: Image converter with file upload, format/quality/resize
  - `Pages/Pdfs.razor`: PDF merge (multi-file) and split (page ranges)
  - `Pages/Videos.razor`: Extract audio, split video, compress video
  - `Pages/Ai.razor`: Generate, edit, remove background, describe images
  - `Pages/Usage.razor`: Usage statistics and trends table
- **Layouts**:
  - `Layout/MainLayout.razor`: App shell with sidebar
  - `Layout/NavMenu.razor`: Navigation links
  - `Layout/EmptyLayout.razor`: For login page

#### 5. Created CSS (No External Libraries)
- **Goal**: Minimal dependencies, dark theme
- **What**: Complete CSS in `wwwroot/css/app.css` (~700 lines)
- **Features**: CSS variables for theming, all component styles

#### 6. Created Docker Configuration
- **Files created**:
  - `blazor-frontend/Dockerfile`: Multi-stage build (SDK → nginx)
  - `blazor-frontend/nginx.conf`: SPA routing with Blazor WASM support
- **Modified**: `docker-compose.prod.yml` to use `./blazor-frontend`

#### 7. Production Deployment (15:34 UTC)
- **Commands run**:
  ```bash
  rsync -avz --delete [...] ./ root@docker.aspendora.com:/opt/docker/media-toolkit/
  ssh root@docker.aspendora.com "cd /opt/docker/media-toolkit && docker compose -f docker-compose.prod.yml build --no-cache frontend"
  ssh root@docker.aspendora.com "cd /opt/docker/media-toolkit && docker compose -f docker-compose.prod.yml up -d frontend && docker compose -f docker-compose.prod.yml restart nginx"
  ```
- **Build time**: ~65 seconds (includes .NET 9 SDK download and WASM publish)
- **Result**: Frontend container rebuilt and restarted

#### 8. Verification (15:34 UTC)
- **Tests**:
  - `curl https://media-toolkit.aspendora.com/` → Blazor HTML (200)
  - `curl https://media-toolkit.aspendora.com/_framework/blazor.webassembly.js` → 57KB JS (200)
  - `curl https://media-toolkit.aspendora.com/health` → `{"status":"ok","services":{...}}` (200)
  - `curl https://media-toolkit.aspendora.com/auth/me` → `{"detail":"Not authenticated"}` (401)
- **Status**: All endpoints working correctly

### Current State
- Phase 11 complete
- Blazor WASM frontend deployed to https://media-toolkit.aspendora.com
- All API endpoints still proxied correctly through nginx
- Minimal dependencies (no npm, no React, no Mantine)

### Test Checklist
- [x] Blazor HTML loads correctly
- [x] Blazor WASM JavaScript runtime loads
- [x] Health endpoint responds
- [x] Auth endpoints proxied correctly
- [ ] Full end-to-end testing with Microsoft login
- [ ] Test all tool pages work correctly

## 2025-12-15 - Upload and Download Bug Fixes

### Session Summary
Fixed multiple issues with file uploads, job processing, and download functionality in the Blazor frontend.

### Steps Completed

#### 1. Fixed MD5 Hash Error in WASM (23:00 UTC)
- **Issue**: File uploads failed with "Cryptography_UnknownHashAlgorithm" - MD5 not supported in Blazor WASM
- **What**: Changed hash algorithm from MD5 to SHA256 in both frontend and backend
- **Files modified**:
  - `blazor-frontend/Services/ApiService.cs`: Use SHA256.HashData() instead of MD5
  - `app/services/storage.py`: Added `calculate_sha256_base64()` function
  - `app/api/v1/uploads.py`: Changed verification from MD5 to SHA256
- **Result**: Uploads now work with SHA256 verification

#### 2. Fixed Database Column Size for SHA256 (23:10 UTC)
- **Issue**: 500 error "value too long for type character varying(32)" - SHA256 base64 is 44 chars
- **What**: Changed `upload_chunks.md5_hash` column from VARCHAR(32) to VARCHAR(64)
- **Files modified**: `app/models/upload.py`
- **Commands run**: `ALTER TABLE upload_chunks ALTER COLUMN md5_hash TYPE VARCHAR(64);`
- **Result**: SHA256 hashes now stored correctly

#### 3. Fixed Worker Missing download_file Method (23:20 UTC)
- **Issue**: PDF merge jobs stuck at "SUBMITTED" - worker couldn't download source files
- **What**: Added `download_file()` method to StorageService
- **Files modified**: `app/services/storage.py`
- **Note**: Required container rebuild (not just restart) to pick up code changes
- **Result**: PDF merge jobs now complete successfully

#### 4. Fixed Job Status Polling (23:25 UTC)
- **Issue**: UI showed jobs stuck even after completion - polling only checked "pending"/"processing"
- **What**: Added "submitted" to polling conditions in all page files
- **Files modified**:
  - `blazor-frontend/Pages/Pdfs.razor`
  - `blazor-frontend/Pages/Videos.razor`
  - `blazor-frontend/Pages/Images.razor`
  - `blazor-frontend/Pages/Ai.razor`
- **Result**: Job status updates correctly in UI

#### 5. Fixed Presigned URL Generation (23:40 UTC)
- **Issue**: Downloads returned blank page - boto3 presigned URLs had signature mismatch with MinIO
- **What**: Switched from boto3 to official MinIO Python SDK for presigned URL generation
- **Root cause**: boto3 generates AWS S3v4 signatures that aren't compatible with MinIO
- **Files modified**:
  - `app/services/storage.py`: Added MinIO client, rewrote `get_presigned_download_url()`
  - `requirements.txt`: Added `minio==7.2.12`
- **Result**: Downloads now work through nginx proxy

#### 6. Fixed DownloadUrlResponse Model (23:35 UTC)
- **Issue**: API returns `download_url`, model expected `Url` without JsonPropertyName
- **What**: Added `[property: JsonPropertyName("download_url")]` attribute
- **Files modified**: `blazor-frontend/Models/Models.cs`
- **Result**: Download URLs correctly deserialized

### Technical Notes

#### Presigned URL Signature Issue
The boto3/aioboto3 library generates AWS S3v4 signatures that work with actual AWS S3 but have compatibility issues with MinIO. The official MinIO Python SDK generates signatures that MinIO correctly validates. This is a known incompatibility.

#### Testing Presigned URLs
Important: Presigned URLs are method-specific. A URL generated for `get_object` (GET) will return 403 SignatureDoesNotMatch when accessed with HEAD requests. Always test with GET requests (curl without -I flag).

### Current State
- File uploads work with SHA256 verification
- PDF merge jobs complete successfully
- Downloads work through public nginx proxy
- All job status updates correctly in UI

### Files Changed Summary
- `app/services/storage.py`: SHA256 function, MinIO client, presigned URL fix
- `app/api/v1/uploads.py`: SHA256 verification
- `app/models/upload.py`: VARCHAR(64) for hash column
- `requirements.txt`: Added minio package
- `blazor-frontend/Services/ApiService.cs`: SHA256 hashing
- `blazor-frontend/Models/Models.cs`: JsonPropertyName for download_url
- `blazor-frontend/Pages/*.razor`: Job polling includes "submitted" status

## 2025-12-16 - JSON Deserialization Fixes

### Session Summary
Fixed System.Text.Json case-sensitivity issues causing failed JSON deserialization from the API.

### Background
- API (Python/FastAPI) uses snake_case for JSON field names
- Blazor WASM's System.Text.Json is case-sensitive by default
- Many models were missing `JsonPropertyName` attributes, causing null values

### Steps Completed

#### 1. Fixed Download Button Not Showing (00:00 UTC)
- **Issue**: Image Converter showed "COMPLETED" status but no Download button
- **Root cause**: `JobStatus.Status` property wasn't deserializing (API returns `status`, model expected `Status`)
- **Files modified**: `blazor-frontend/Models/Models.cs`
- **Changes**: Added `[property: JsonPropertyName("status")]` to JobStatus record
- **Also fixed**: Removed `&& job.ResultKey != null` condition in Images.razor (ResultKey is nested)

#### 2. Fixed All Models Missing JsonPropertyName (00:10 UTC)
- **Goal**: Prevent future deserialization issues
- **What**: Added `JsonPropertyName` attributes to ALL model properties
- **Models fixed**:
  - `StoredFileInfo`: id, key, filename, size
  - `FileListResponse`: files, total
  - `OperationCount`: count
  - `AIUsageSummary`: count
  - `UserUsageResponse`: totals
  - `DailyUsagePoint`: date, operations
  - `UsageTrend`: date, operations
  - `ImageFormatsResponse`: formats
  - `AiOptionsResponse`: styles
- **Files modified**: `blazor-frontend/Models/Models.cs`

#### 3. Deployed to Production (00:15 UTC)
- **Commands run**:
  ```bash
  rsync -avz --delete [...] ./ root@docker.aspendora.com:/opt/docker/media-toolkit/
  docker compose -f docker-compose.prod.yml build --no-cache frontend
  docker compose -f docker-compose.prod.yml up -d frontend
  ```
- **Build time**: ~58 seconds
- **Result**: Frontend container rebuilt and restarted

### Current State
- All JSON models have proper `JsonPropertyName` attributes
- Download buttons now appear for completed jobs
- Usage analytics, file listings, and other features should work correctly

### Technical Note
System.Text.Json (used in Blazor WASM) is case-sensitive by default, unlike Newtonsoft.Json. Always use `JsonPropertyName` attributes when the API uses different casing (snake_case vs PascalCase)

## 2025-12-16 - SVG Conversion Feature

### Session Summary
Added SVG conversion support to the image converter - both SVG to raster and raster to SVG.

### Implementation Details

#### SVG → Raster (CairoSVG)
- Uses CairoSVG Python library to render SVG to PNG/JPG/etc
- Supports resize dimensions
- Quality settings apply to final raster output

#### Raster → SVG (Potrace)
- Uses Potrace command-line tool for bitmap tracing
- Best suited for: logos, icons, line art, simple graphics
- Not ideal for: photographs (produces abstract results)
- Configurable options:
  - **Threshold** (0-255): Controls black/white cutoff
  - **Turdsize**: Suppresses small speckles/noise

### Files Modified

#### Backend
- `Dockerfile`: Added potrace, libcairo2, libpango, libgdk-pixbuf runtime libraries
- `requirements.txt`: Added CairoSVG==2.7.1
- `app/services/image_tasks.py`:
  - Added `convert_svg_to_raster()` function
  - Added `convert_raster_to_svg()` function using Potrace subprocess
  - Updated `convert_image_task` to detect and route SVG conversions
  - Added SVG to SUPPORTED_FORMATS dict
- `app/api/v1/images.py`:
  - Added `svg_threshold` and `svg_turdsize` parameters to ConvertImageRequest

#### Frontend
- `blazor-frontend/Models/Models.cs`: Added SvgThreshold, SvgTurdsize to ImageConvertRequest
- `blazor-frontend/Pages/Images.razor`:
  - Added SVG to format dropdown
  - Conditional UI: shows quality/resize for raster, shows threshold/turdsize for SVG
  - Info alert explaining SVG conversion limitations
  - Updated file accept to include .svg
- `blazor-frontend/wwwroot/css/app.css`: Added .alert and .alert-info styles

### Deployment
- All containers rebuilt (API, worker, frontend) with new dependencies
- Verified potrace binary installed: `/usr/bin/potrace`
- Verified CairoSVG importable in worker container

### Usage Notes
- Converting photos to SVG will produce abstract/artistic results
- For best raster-to-SVG results:
  - Use images with clear edges and high contrast
  - Adjust threshold to capture desired detail level
  - Increase turdsize to remove noise/speckles

## 2025-12-16 - Feedback Feature (GitHub Issues Integration)

### Session Summary
Added a feedback button that creates GitHub issues from user submissions.

### Implementation Details

#### Architecture Decision
- Chose backend proxy approach over direct frontend GitHub API calls
- Reasons: Keeps GitHub token secure on server, allows adding user context to issues, rate limiting control

#### Files Created/Modified

**Backend:**
- `app/core/config.py`: Added `github_token` and `github_repo` settings
- `app/api/v1/feedback.py`: New file with endpoints:
  - `POST /api/v1/feedback`: Creates GitHub issue with user feedback
  - `GET /api/v1/feedback/enabled`: Checks if feedback system is configured
- `app/api/v1/router.py`: Added feedback router

**Frontend:**
- `blazor-frontend/Models/Models.cs`: Added FeedbackRequest, FeedbackResponse, FeedbackEnabledResponse records
- `blazor-frontend/Services/ApiService.cs`: Added SubmitFeedbackAsync() and IsFeedbackEnabledAsync() methods
- `blazor-frontend/Layout/MainLayout.razor`: Added feedback button in header and modal form
- `blazor-frontend/wwwroot/css/app.css`: Added modal, feedback-btn, and alert-error styles

**Configuration:**
- `.env.example`: Added GITHUB_TOKEN and GITHUB_REPO documentation
- `.env`: Added GITHUB_TOKEN (needs user to fill in PAT) and GITHUB_REPO entries

### GitHub Issue Format
Issues are created with:
- Title: `[TYPE] User's title` (TYPE = BUG, FEATURE, or FEEDBACK)
- Body: User's description + metadata (submitter name, email, domain)
- Labels: Type-specific label (`bug`, `enhancement`, or `feedback`) + `user-feedback`

### Setup Requirements
User needs to:
1. Create GitHub Personal Access Token with `repo` scope
2. Add token to `.env` as `GITHUB_TOKEN`
3. Redeploy application

### Deployment (15:15 UTC)
- **Commands run**: `./deploy.sh`
- **Result**: All containers rebuilt and started successfully
- **Verification**: `curl https://media-toolkit.aspendora.com/api/v1/feedback/enabled` returns `{"enabled":false}`
- **Status**: Endpoint working correctly, awaiting GitHub token configuration

### GitHub Token Configuration (15:20 UTC)
- Added GITHUB_TOKEN and GITHUB_REPO to docker-compose.prod.yml API environment
- Deployed token and restarted API container
- **Verification**: `curl https://media-toolkit.aspendora.com/api/v1/feedback/enabled` now returns `{"enabled":true}`

### Current State
- Feature fully deployed and enabled
- Feedback button visible in header when authenticated
- Users can submit feedback which creates GitHub issues in lacymooretx/media-toolkit repo
