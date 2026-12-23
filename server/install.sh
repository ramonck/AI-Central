#!/usr/bin/env bash
# Installs Skynet on Debian or Ubuntu with systemd. Run with sudo from this folder.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9 or newer is required."; exit 1; }
ZONE="${SKYNET_TZ:-$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)}"
python3 -c 'import sys, zoneinfo; zoneinfo.ZoneInfo(sys.argv[1])' "$ZONE" || { echo "Unknown time zone: $ZONE"; exit 1; }
# Only the channels need these; everything else works without them
command -v ffmpeg >/dev/null || apt-get install -y ffmpeg fonts-dejavu-core || echo "Without ffmpeg, channels cannot make videos or drawings."
id skynet >/dev/null 2>&1 || useradd --system --home-dir /var/lib/skynet --shell /usr/sbin/nologin skynet
# Until version 1 this was called AI Central: keep its data
if [ -d /var/lib/ai-central ] && [ ! -e /var/lib/skynet ]; then
  systemctl disable --now ai-central 2>/dev/null || true
  mv /var/lib/ai-central /var/lib/skynet
  chown -R skynet:skynet /var/lib/skynet
  rm -rf /opt/ai-central /usr/local/bin/ai-central /etc/systemd/system/ai-central.service
fi
rm -rf /opt/skynet
install -d -m 755 /opt/skynet /opt/skynet/web
install -m 644 ./*.py ../computer/checks.py ../computer/edits.py ../computer/project.py ../computer/readiness.py ../computer/rules.py /opt/skynet/
install -m 644 web/* /opt/skynet/web/
install -d -m 700 -o skynet -g skynet /var/lib/skynet
# The key that encrypts the history stays outside the data folder, so a copy of the data alone cannot be read
install -d -m 700 /etc/skynet
NEW_KEY=
if [ ! -f /etc/skynet/history.key ]; then
  (umask 077; python3 -c 'import secrets; print(secrets.token_hex(32))' > /etc/skynet/history.key)
  NEW_KEY=1
fi
cat > /usr/local/bin/skynet <<'S'
#!/bin/sh
[ $# -gt 0 ] || { echo "Usage: skynet people | [as PERSON] password | token computer NAME | token connector NAME | revoke NAME | provider NAME [URL] | cap DOLLARS | decrypt NEW_FILE"; exit 1; }
WHAT="$1"
[ "$1" != as ] || WHAT="${3:-}"
# only this command needs the key, so only it runs as root
[ "$WHAT" != decrypt ] || exec env SKYNET_DB=/var/lib/skynet/central.db SKYNET_KEY=/etc/skynet/history.key python3 /opt/skynet/central.py "$@"
exec runuser -u skynet -- env SKYNET_DB=/var/lib/skynet/central.db python3 /opt/skynet/central.py "$@"
S
chmod 755 /usr/local/bin/skynet
cat > /etc/systemd/system/skynet.service <<S
[Unit]
Description=Skynet
After=network.target
[Service]
User=skynet
Environment=SKYNET_DB=/var/lib/skynet/central.db
Environment=SKYNET_TZ=$ZONE
# Temporary files on disk, because /tmp is memory on many systems. PrivateTmp keeps this folder private and erases it
Environment=TMPDIR=/var/tmp
# Give memory back to the system after a big task instead of keeping it
Environment=MALLOC_ARENA_MAX=2
Environment=MALLOC_TRIM_THRESHOLD_=131072
LoadCredential=history.key:/etc/skynet/history.key
ExecStart=/usr/bin/python3 /opt/skynet/central.py
Restart=on-failure
MemoryMax=800M
TasksMax=512
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ReadWritePaths=/var/lib/skynet
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
[Install]
WantedBy=multi-user.target
S
[ -f /var/lib/skynet/central.db ] || skynet password
systemctl daemon-reload
systemctl enable skynet
systemctl restart skynet
echo "Done. Time zone: $ZONE. Follow the README to set up Tailscale and the tokens."
[ -z "$NEW_KEY" ] || echo "Keep a copy of /etc/skynet/history.key in a safe place, such as a password manager. Without it, nobody can recover the project history."
