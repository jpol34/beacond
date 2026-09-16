#!/bin/sh
set -e

# strongbox get's project-scope auto-detection walks up from cwd to the nearest .git and derives
# the slug from origin's URL - must run from inside this checkout for that to resolve to
# jpol34/beacond, matching how these secrets were registered and pulled.
cd "$(dirname "$0")/../.."

STRONGBOX_CLI="$HOME/strongbox/bin/strongbox.ps1"
if [ ! -f "$STRONGBOX_CLI" ]; then
    echo "deploy.sh: strongbox CLI not found at $STRONGBOX_CLI - is Strongbox installed for this user?" >&2
    exit 1
fi

# The strongbox CLI is a PowerShell $PROFILE function, not a real PATH-resolvable command, so it
# isn't reachable from a plain shell script - invoke bin/strongbox.ps1 directly via pwsh instead.
strongbox() {
    pwsh -NoProfile -File "$STRONGBOX_CLI" "$@"
}

# get_required fails loudly on an empty value instead of letting docker compose start the stack
# with a blank credential - `set -e` alone won't catch this, since a `strongbox get` that prints
# nothing but still exits 0 doesn't fail the $(...) capture itself.
get_required() {
    value=$(strongbox get "$1" --real)
    if [ -z "$value" ]; then
        echo "deploy.sh: strongbox returned an empty value for '$1' - refusing to start the stack with a blank credential." >&2
        exit 1
    fi
    echo "$value"
}

export POSTGRES_USER=$(get_required POSTGRES_USER)
export POSTGRES_PASSWORD=$(get_required POSTGRES_PASSWORD)
export INGEST_API_KEY=$(get_required INGEST_API_KEY)
export INGEST_COLLECTOR_KEY=$(get_required INGEST_COLLECTOR_KEY)
export UI_PASSWORD=$(get_required UI_PASSWORD)
export UI_SESSION_SECRET=$(get_required UI_SESSION_SECRET)

docker compose -f deploy/pi/docker-compose.yml up -d
