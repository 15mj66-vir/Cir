#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/akhand/Cir}"
DATA_DIR="${DATA_DIR:-/var/lib/akhand}"
BRANCH="${BRANCH:-work/index-derivatives-hybrid-paper-mvp}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run with sudo: sudo bash deploy/oracle-cloud/install.sh"
  exit 1
fi

if ! id akhand >/dev/null 2>&1; then
  useradd --system --create-home --home-dir /opt/akhand --shell /usr/sbin/nologin akhand
fi
install -d -o akhand -g akhand "$APP_DIR" "$DATA_DIR/exchange"

if [[ ! -d "$APP_DIR/.git" ]]; then
  git clone --branch "$BRANCH" --depth 1 https://github.com/15mj66-vir/Cir.git "$APP_DIR"
else
  git -C "$APP_DIR" fetch origin "$BRANCH"
  git -C "$APP_DIR" checkout "$BRANCH"
  git -C "$APP_DIR" reset --hard "origin/$BRANCH"
fi

python3 -m venv /opt/akhand/venv
/opt/akhand/venv/bin/pip install --upgrade pip
/opt/akhand/venv/bin/pip install "$APP_DIR"

install -m 0644 "$APP_DIR/deploy/oracle-cloud/exchange-collector.service" /etc/systemd/system/exchange-collector.service
chown -R akhand:akhand "$APP_DIR" "$DATA_DIR"
systemctl daemon-reload
systemctl enable --now exchange-collector.service
systemctl --no-pager --full status exchange-collector.service
