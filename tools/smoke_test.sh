#!/usr/bin/env bash
# Starts the finished image the way it runs in production and asks it for a first session.
# Expects PostgreSQL on 127.0.0.1:5432 with user, password and database "test".
set -euo pipefail
image=${1:?usage: smoke_test.sh IMAGE}
secret=test-smoke-secret
base=http://127.0.0.1:8000

docker run --detach --name lalab-smoke --network host \
    --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
    --env LALAB_DATABASE_URL=postgresql://test:test@127.0.0.1:5432/test \
    --env LALAB_PROXY_SECRET="$secret" "$image" >/dev/null
trap 'docker logs lalab-smoke 2>&1 | tail -n 30; docker rm --force lalab-smoke >/dev/null' EXIT

for _ in $(seq 30); do
    curl --silent --fail "$base/health" >/dev/null && break
    sleep 1
done

check() { # name, expected text, curl arguments
    local name=$1 expected=$2 reply
    shift 2
    reply=$(curl --silent --max-time 10 "$@")
    [[ $reply == *"$expected"* ]] || { echo "FAILED: $name: ${reply:0:300}"; exit 1; }
    echo "ok: $name"
}

signed_in=(--header "X-authentik-username: smoke" --header "X-LaLab-Proxy-Secret: $secret")
check "database is reachable" '"db":true' "$base/health"
check "page is served" '<title>LaLab</title>' "$base/"
check "strangers are refused" '401' --output /dev/null --write-out '%{http_code}' "$base/api/me"
check "language pack is loaded" 'sv-SE' "${signed_in[@]}" "$base/api/me"
check "first session has new words" '"type":"intro"' "${signed_in[@]}" \
    --header 'content-type: application/json' --data '{}' "$base/api/session"
[[ $(docker exec lalab-smoke id -u) == 10001 ]] || { echo "FAILED: runs as root"; exit 1; }
echo "ok: runs without root rights"
docker exec --interactive lalab-smoke /app/server/.venv/bin/python - <<'PYTHON'
import subprocess
from lalab.speech.audio import is_silent, seconds, to_wav16k

tone = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1"]
as_safari = [*tone, "-c:a", "aac", "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1"]
wav = to_wav16k(subprocess.run(as_safari, capture_output=True, check=True).stdout)
assert 0.9 < seconds(wav) < 1.1 and not is_silent(wav)
print("ok: recordings are converted")
PYTHON
