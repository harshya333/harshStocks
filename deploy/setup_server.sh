#!/usr/bin/env bash
# One-time setup of an Oracle Cloud Ubuntu server for the NIFTY app (safe to re-run).
# Run from the laptop with deploy/oracle_first_setup.ps1 — not by hand.
set -euo pipefail
APP="$HOME/nifty"
REPO="$HOME/nifty.git"
NODE_VER="v20.18.0"          # same Node version as the laptop

echo "== India time zone (the app assumes the machine clock is IST)"
sudo timedatectl set-timezone Asia/Kolkata

echo "== system packages"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip git build-essential curl xz-utils sqlite3

echo "== Node.js $NODE_VER (official build)"
case "$(uname -m)" in
  aarch64) NA=linux-arm64 ;;
  x86_64)  NA=linux-x64 ;;
  *) echo "unsupported CPU $(uname -m)"; exit 1 ;;
esac
if ! /opt/node/bin/node --version 2>/dev/null | grep -q "$NODE_VER"; then
  curl -fsSL "https://nodejs.org/dist/$NODE_VER/node-$NODE_VER-$NA.tar.xz" -o /tmp/node.tar.xz
  sudo rm -rf /opt/node && sudo mkdir -p /opt/node
  sudo tar -xJf /tmp/node.tar.xz -C /opt/node --strip-components=1
  rm -f /tmp/node.tar.xz
fi

echo "== 4 GB swap (headroom for the dashboard build)"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

echo "== push-to-deploy git repository"
mkdir -p "$APP"
[ -d "$REPO" ] || git init -q --bare -b main "$REPO"
cat > "$REPO/hooks/post-receive" <<HOOK
#!/usr/bin/env bash
set -e
while read old new ref; do
  [ "\$ref" = "refs/heads/main" ] || continue
  git --git-dir="$REPO" --work-tree="$APP" checkout -q -f main
  cd "$APP" && OLD="\$old" NEW="\$new" bash deploy/post_deploy.sh
done
HOOK
chmod +x "$REPO/hooks/post-receive"

echo "== journald: keep at most 500 MB of service logs"
sudo mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nSystemMaxUse=500M\n' | sudo tee /etc/systemd/journald.conf.d/nifty.conf >/dev/null
sudo systemctl restart systemd-journald

echo "Server ready. Only SSH (port 22) is open to the internet; the dashboard is reached through an SSH tunnel."
