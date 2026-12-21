#!/bin/bash
# EC2 "user data": runs once, as root, on the first boot of a new server.
set -euxo pipefail

# 1. Security updates first
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get -y upgrade

# 2. Docker + Compose plugin + git, from Ubuntu's own repositories
DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 git unattended-upgrades
systemctl enable --now docker
usermod -aG docker ubuntu                      # let the ubuntu user run docker without sudo

# 3. AWS CLI (used to read secrets from SSM Parameter Store with the instance role)
snap install aws-cli --classic

# 4. 2 GB swap: a 1 GB server needs it to build the image
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

# 5. Automatic security updates
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "user-data finished" > /var/log/user-data-done
