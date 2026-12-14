#!/bin/bash
# Rotate the hub passphrase and apply the IP allowlist - against the env file
# the service ACTUALLY loads.
#
# The first attempt edited /home/pi/.openhome/auth.env, which looks like the
# obvious place and is not: the systemd unit has
# EnvironmentFile=/home/pi/.openhome/hub-runtime.env, and that file carries its
# own OPEN_HOME_PASSWORD and OPEN_HOME_ALLOW_IPS. The edit changed nothing and
# the allowlist stayed empty, which `ipBlocked` treats as "allow everyone".
# Lesson: confirm which file feeds the process, not which file looks right.
set -euo pipefail

ENV=/home/pi/.openhome/hub-runtime.env
BAK="${ENV}.bak-$(date +%Y%m%d-%H%M%S)"
ALLOW="$1"

cp -p "$ENV" "$BAK"
NEWPW=$(head -c 18 /dev/urandom | od -An -tx1 | tr -d ' \n')

python3 - "$ENV" "$NEWPW" "$ALLOW" <<'PY'
import sys
path, pw, allow = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(path).read().splitlines()
out, seen = [], {"pw": False, "ips": False}
for line in lines:
    if line.startswith("OPEN_HOME_PASSWORD="):
        out.append("OPEN_HOME_PASSWORD=" + pw); seen["pw"] = True
    elif line.startswith("OPEN_HOME_ALLOW_IPS="):
        out.append("OPEN_HOME_ALLOW_IPS=" + allow); seen["ips"] = True
    else:
        out.append(line)
if not seen["pw"]:
    out.append("OPEN_HOME_PASSWORD=" + pw)
if not seen["ips"]:
    out.append("OPEN_HOME_ALLOW_IPS=" + allow)
open(path, "w").write("\n".join(out) + "\n")
PY
chmod 600 "$ENV"

systemctl --user restart openhome-hub.service
ok=0
for i in $(seq 1 25); do
  sleep 2
  c=$(curl -s -o /dev/null -w '%{http_code}' -m 6 http://127.0.0.1:4700/health || true)
  if [ "$c" = "200" ] || [ "$c" = "401" ] || [ "$c" = "403" ]; then ok=1; break; fi
done
if [ "$ok" != "1" ]; then
  echo "HUB DID NOT COME BACK - restoring"
  cp -p "$BAK" "$ENV"; systemctl --user restart openhome-hub.service; exit 1
fi

# Prove the allowlist is live in the process, not just on disk.
PID=$(systemctl --user show openhome-hub.service -p MainPID --value)
LIVE=$(tr '\0' '\n' < /proc/$PID/environ | grep '^OPEN_HOME_ALLOW_IPS=' | cut -d= -f2-)
echo "LIVE_ALLOW=$LIVE"

# Re-mint a session cookie with the new passphrase so verification can continue.
C=$(curl -s -i -m 15 -X POST http://127.0.0.1:4700/login \
      -H 'Content-Type: application/x-www-form-urlencoded' \
      --data-urlencode "password=$NEWPW" \
    | tr -d '\r' | grep -i '^set-cookie: oh_auth=' | head -1 | sed 's/.*oh_auth=//; s/;.*//')
if [ -n "$C" ]; then umask 077; printf '%s' "$C" > /tmp/.t; echo "COOKIE=ok"; else echo "COOKIE=FAILED"; fi

echo "NEWPW=$NEWPW"
echo "BACKUP=$BAK"
