#!/usr/bin/env bash
# Installs AI Central on Debian or Ubuntu with systemd. Run with sudo from this folder.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
cd "$(dirname "$0")"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9 or newer is required."; exit 1; }
ZONE="${CENTRAL_TZ:-$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)}"
python3 -c 'import sys, zoneinfo; zoneinfo.ZoneInfo(sys.argv[1])' "$ZONE" || { echo "Unknown time zone: $ZONE"; exit 1; }
id aicentral >/dev/null 2>&1 || useradd --system --home-dir /var/lib/ai-central --shell /usr/sbin/nologin aicentral
rm -rf /opt/ai-central
install -d -m 755 /opt/ai-central/web
install -m 644 ./*.py /opt/ai-central/
install -m 644 web/* /opt/ai-central/web/
install -d -m 700 -o aicentral -g aicentral /var/lib/ai-central
cat > /usr/local/bin/ai-central <<'S'
#!/bin/sh
[ $# -gt 0 ] || { echo "Usage: ai-central password | token computer NAME | token connector NAME | revoke NAME | provider NAME [URL] | cap DOLLARS"; exit 1; }
exec runuser -u aicentral -- env CENTRAL_DB=/var/lib/ai-central/central.db python3 /opt/ai-central/central.py "$@"
S
chmod 755 /usr/local/bin/ai-central
cat > /etc/systemd/system/ai-central.service <<S
[Unit]
Description=AI Central
After=network.target
[Service]
User=aicentral
Environment=CENTRAL_DB=/var/lib/ai-central/central.db
Environment=CENTRAL_TZ=$ZONE
ExecStart=/usr/bin/python3 /opt/ai-central/central.py
Restart=on-failure
MemoryMax=200M
TasksMax=64
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ReadWritePaths=/var/lib/ai-central
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
[Install]
WantedBy=multi-user.target
S
[ -f /var/lib/ai-central/central.db ] || ai-central password
systemctl daemon-reload
systemctl enable ai-central
systemctl restart ai-central
echo "Done. Time zone: $ZONE. Follow the README to set up Tailscale and the tokens."
