#!/bin/bash
# Provisions the build instance of the Arras Energy AMI (ec2/arras.pkr.hcl, 16.32):
# Docker, the page server image pinned by digest, and arras.service.
# Runs as root; ARRAS_IMAGE names the image to pull.
set -euo pipefail

: "${ARRAS_IMAGE:?ARRAS_IMAGE is not set}"
export DEBIAN_FRONTEND=noninteractive

# cloud-init may still be running apt on first boot
cloud-init status --wait > /dev/null || true

apt-get update
apt-get -y upgrade
apt-get install -y --no-install-recommends docker.io ca-certificates curl python3
systemctl enable --now docker

# pin the image by digest, so every instance runs the same image without the registry
docker pull "$ARRAS_IMAGE"
digest=$(docker image inspect --format '{{index .RepoDigests 0}}' "$ARRAS_IMAGE")
install -d -m 0755 /etc/arras
echo "ARRAS_IMAGE=$digest" > /etc/arras/image
echo "image: $digest"

# projects folder, owned by the image's user (uid 1000)
install -d -m 0755 -o 1000 -g 1000 /var/lib/arras/projects

install -m 0755 /tmp/arras-start.sh /usr/local/sbin/arras-start
install -m 0644 /tmp/arras.service /etc/systemd/system/arras.service
rm -f /tmp/arras-start.sh /tmp/arras.service
systemctl daemon-reload
systemctl enable arras.service

cat > /etc/motd <<'MOTD'

Arras Energy page server (arras.service, ports 8070-8090)
  page URL with the session token:  sudo cat /etc/arras/url
  projects folder:                  /var/lib/arras/projects
  logs:                             journalctl -u arras

MOTD

# leave no token, URL, SSH host keys, or logs of the build instance in the AMI
rm -f /etc/arras/token.env /etc/arras/url
apt-get clean
rm -rf /var/lib/apt/lists/*
cloud-init clean --logs
rm -f /etc/ssh/ssh_host_*
truncate -s 0 /etc/machine-id
