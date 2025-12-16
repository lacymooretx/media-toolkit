#!/bin/bash
# Deploy Media Toolkit to docker.aspendora.com
#
# Usage:
#   ./deploy.sh          # Deploy/update the application
#   ./deploy.sh logs     # View logs
#   ./deploy.sh status   # Check status
#   ./deploy.sh restart  # Restart services
#
# Prerequisites:
#   - SSH access to docker.aspendora.com
#   - .env file with production secrets
#   - Azure AD app registration configured

set -e

SERVER="root@149.28.251.164"
REMOTE_PATH="/opt/docker/media-toolkit"
COMPOSE_FILE="docker-compose.prod.yml"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[+]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }
error() { echo -e "${RED}[x]${NC} $1"; exit 1; }

case "${1:-deploy}" in
    logs)
        log "Viewing logs..."
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE logs -f"
        ;;

    status)
        log "Checking status..."
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE ps"
        echo ""
        log "Health check:"
        ssh "$SERVER" "curl -s http://localhost:8000/health | jq . 2>/dev/null || curl -s http://localhost:8000/health"
        ;;

    restart)
        log "Restarting services..."
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE restart"
        log "Done!"
        ;;

    deploy|*)
        # Check for .env file
        if [ ! -f ".env" ]; then
            error ".env file not found. Copy .env.example and configure it first."
        fi

        # Verify required env vars
        source .env
        if [ -z "$AZURE_CLIENT_ID" ] || [ "$AZURE_CLIENT_ID" = "your-client-id-from-azure" ]; then
            error "AZURE_CLIENT_ID not configured in .env"
        fi
        if [ -z "$AZURE_CLIENT_SECRET" ] || [ "$AZURE_CLIENT_SECRET" = "your-client-secret-from-azure" ]; then
            error "AZURE_CLIENT_SECRET not configured in .env"
        fi
        if [ -z "$SESSION_SECRET" ] || [ "$SESSION_SECRET" = "your-session-secret" ]; then
            error "SESSION_SECRET not configured in .env (generate with: openssl rand -hex 32)"
        fi

        log "Deploying Media Toolkit to docker.aspendora.com..."

        # Create remote directory
        log "Creating remote directory..."
        ssh "$SERVER" "mkdir -p $REMOTE_PATH"

        # Sync files (excluding unnecessary items)
        log "Syncing files..."
        rsync -avz --delete \
            --exclude '.git' \
            --exclude '__pycache__' \
            --exclude '*.pyc' \
            --exclude '.env' \
            --exclude 'venv' \
            --exclude '.venv' \
            --exclude 'node_modules' \
            --exclude '.DS_Store' \
            ./ "$SERVER:$REMOTE_PATH/"

        # Copy .env separately (more secure)
        log "Copying environment file..."
        scp .env "$SERVER:$REMOTE_PATH/.env"

        # Build and start containers
        log "Building and starting containers..."
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE build --no-cache"
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE up -d"

        # Wait for health check
        log "Waiting for services to be healthy..."
        sleep 10

        # Check status
        log "Checking deployment status..."
        ssh "$SERVER" "cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE ps"

        echo ""
        log "Deployment complete!"
        log "App URL: https://media-toolkit.aspendora.com"
        log "Health: https://media-toolkit.aspendora.com/health"
        log "Login: https://media-toolkit.aspendora.com/auth/login"
        ;;
esac
