#!/bin/sh
set -eu
# Runtime-only workspace credential. It never enters the static web bundle.
if [ -z "${STUDIO_API_KEY:-}" ]; then
  STUDIO_API_KEY=$(printf '%s' "${API_KEYS:-}" | jq -er '[to_entries[] | select(.value.role == "admin")] | if length == 1 then .[0].key else error("Configure one workspace admin or STUDIO_API_KEY") end')
fi
case "$STUDIO_API_KEY" in
  ''|*[!a-zA-Z0-9._~-]*) echo 'Invalid server workspace credential format' >&2; exit 1 ;;
esac
export STUDIO_API_KEY
envsubst '${STUDIO_API_KEY}' < /etc/bharat/studio.conf.template > /etc/nginx/conf.d/default.conf
chmod 600 /etc/nginx/conf.d/default.conf
