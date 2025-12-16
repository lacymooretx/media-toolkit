# Secrets Required for Media Toolkit

This document lists all secrets required to run Media Toolkit. **Do not store actual secret values in this repository.**

Store all secrets in `~/.secrets` and source them into your environment.

---

## Required Secrets

### Database

| Variable | Purpose | How to Obtain |
|----------|---------|---------------|
| `POSTGRES_PASSWORD` | PostgreSQL database password | Generate: `openssl rand -base64 32` |

### Authentication (Entra ID)

| Variable | Purpose | How to Obtain |
|----------|---------|---------------|
| `AZURE_CLIENT_ID` | Azure AD App Registration Client ID | Azure Portal → App Registrations → Media Toolkit → Overview → Application (client) ID |
| `AZURE_CLIENT_SECRET` | Azure AD App Registration Secret | Azure Portal → App Registrations → Media Toolkit → Certificates & secrets → New client secret |
| `SESSION_SECRET` | Signs session cookies | Generate: `openssl rand -hex 32` |

### Allowed Domains (Not Secret)

| Variable | Purpose | How to Obtain |
|----------|---------|---------------|
| `ALLOWED_DOMAINS` | Comma-separated list of allowed email domains | Configure as needed (e.g., `aspendora.com,3endt.com,ir100.com`) |

### AI Image Generation (Gemini)

| Variable | Purpose | How to Obtain |
|----------|---------|---------------|
| `GEMINI_API_KEY` | Google Gemini API key for AI image features | [Google AI Studio](https://aistudio.google.com/app/apikey) → Create API key |

---

## Future Secrets

| Variable | Purpose | Phase |
|----------|---------|-------|
| `ENCRYPTION_KEY` | Fernet key for field encryption | Phase 9 |

---

## Azure AD App Registration Setup

### Step 1: Create App Registration

1. Go to [Azure Portal](https://portal.azure.com) → **Microsoft Entra ID** → **App registrations**
2. Click **New registration**
3. Configure:
   - **Name**: `Media Toolkit`
   - **Supported account types**: **Accounts in any organizational directory (Any Microsoft Entra ID tenant - Multitenant)**
   - **Redirect URI**: Web → `https://media-toolkit.aspendora.com/auth/callback`
4. Click **Register**

### Step 2: Note the Client ID

After registration, copy the **Application (client) ID** from the Overview page.
This is your `AZURE_CLIENT_ID`.

### Step 3: Create Client Secret

1. Go to **Certificates & secrets** → **Client secrets**
2. Click **New client secret**
3. Set description: `Media Toolkit Production`
4. Set expiration: 24 months (recommended) or custom
5. Click **Add**
6. **Copy the secret value immediately** (it won't be shown again)
   This is your `AZURE_CLIENT_SECRET`.

### Step 4: Configure API Permissions

1. Go to **API permissions**
2. Verify these are present (should be by default):
   - Microsoft Graph → `openid` (delegated)
   - Microsoft Graph → `profile` (delegated)
   - Microsoft Graph → `email` (delegated)
3. If missing, click **Add a permission** → **Microsoft Graph** → **Delegated permissions** → search and add each

### Step 5: Save to ~/.secrets

Add to your `~/.secrets` file:

```bash
# Media Toolkit - Entra ID
export AZURE_CLIENT_ID="<your-client-id>"
export AZURE_CLIENT_SECRET="<your-secret-value>"
export SESSION_SECRET="$(openssl rand -hex 32)"
export ALLOWED_DOMAINS="aspendora.com,3endt.com,ir100.com"
```

---

## Rotation Schedule

| Secret | Recommended Rotation | Notes |
|--------|---------------------|-------|
| `POSTGRES_PASSWORD` | Annually | Requires DB migration |
| `AZURE_CLIENT_SECRET` | Before expiration (check Azure) | Can add new secret before removing old |
| `SESSION_SECRET` | Annually | Will invalidate active sessions |
| `GEMINI_API_KEY` | As needed | Rotate if compromised |

---

## Validation

Test that secrets are configured:

```bash
# Source secrets
source ~/.secrets

# Verify all required vars are set
echo "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:+set}"
echo "AZURE_CLIENT_ID: ${AZURE_CLIENT_ID:+set}"
echo "AZURE_CLIENT_SECRET: ${AZURE_CLIENT_SECRET:+set}"
echo "SESSION_SECRET: ${SESSION_SECRET:+set}"
echo "ALLOWED_DOMAINS: $ALLOWED_DOMAINS"
```

---

**Last Updated**: 2025-12-13
