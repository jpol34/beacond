#!/bin/sh
set -e

# strongbox get's project-scope auto-detection walks up from cwd to the nearest .git and derives
# the slug from origin's URL - must run from inside this checkout for that to resolve to
# jpol34/beacond, matching how these secrets were registered and pulled.
cd "$(dirname "$0")/../.."

# The strongbox CLI is a PowerShell $PROFILE function, not a real PATH-resolvable command, so it
# isn't reachable from a plain shell script - invoke bin/strongbox.ps1 directly via pwsh instead.
strongbox() {
    pwsh -NoProfile -File "$HOME/strongbox/bin/strongbox.ps1" "$@"
}

# --real is required deliberately: strongbox get/reveal refuse to output anything but the
# sandbox test secret in a non-interactive session unless told this is genuinely wanted.
export POSTGRES_USER=$(strongbox get POSTGRES_USER --real)
export POSTGRES_PASSWORD=$(strongbox get POSTGRES_PASSWORD --real)
export INGEST_API_KEY=$(strongbox get INGEST_API_KEY --real)
export INGEST_COLLECTOR_KEY=$(strongbox get INGEST_COLLECTOR_KEY --real)
export UI_PASSWORD=$(strongbox get UI_PASSWORD --real)
export UI_SESSION_SECRET=$(strongbox get UI_SESSION_SECRET --real)

docker compose -f deploy/pi/docker-compose.yml up -d
