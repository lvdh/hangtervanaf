#!/bin/bash
# =====================================================================
# bastion.sh -- user data for the bastion host
# ami: Amazon Linux 2023 (kernel-6.18)
# =====================================================================
# the bastion also runs the web app (until Tier 4), so you see a web page
# from Tier 1 on. its database settings stay placeholders for now: you edit
# them in Tier 3 on the bastion itself in /etc/studentapp.env
DB_HOST='<RDS-endpoint>'
DB_NAME='studentdb'
DB_USER='postgres'
DB_PASSWORD='<your-RDS-password>'
# point this to the public base URL of the repo, for example a _tagged_ version on github.com
REPO_URL='https://raw.githubusercontent.com/lvdh/hangtervanaf/v1'

# ------------------- no changes needed below this line -------------------
# be verbose and fail fast/early; fail all errors and unset vars
set -euxo pipefail
# installs psql (PostgreSQL client)
dnf install -y postgresql17
# installs ab (ApacheBench, for load tests)
dnf install -y httpd-tools

# install the PostgreSQL driver for Python
# install through Amazon Linux repo, fall back to PyPI if needed
dnf install -y python3-psycopg2 || {
  dnf install -y python3-pip
  pip3 install "psycopg2-binary<2.10"
}
# install the small, free and friendly editor -- for editing /etc/studentapp.env
dnf install -y nano || true

# download the sample student records (Tier 3) to the home folder of ec2-user
curl -fsSL --retry 5 --retry-delay 3 "${REPO_URL}/sql/students.sql" -o /home/ec2-user/students.sql
chown ec2-user:ec2-user /home/ec2-user/students.sql

# write the app configuration
cat > /etc/studentapp.env <<ENVEOF
DB_HOST=${DB_HOST}
DB_PORT=5432
DB_NAME=${DB_NAME}
DB_USER=${DB_USER}
DB_PASSWORD=${DB_PASSWORD}
ENVEOF
chmod 600 /etc/studentapp.env

# download app.py
mkdir -p /opt/studentapp
curl -fsSL --retry 5 --retry-delay 3 "${REPO_URL}/app/app.py" -o /opt/studentapp/app.py

# create a system service for app.py
cat > /etc/systemd/system/studentapp.service <<'SVCEOF'
[Unit]
Description=Hangtervanaf University web tier demo app
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/bin/python3 /opt/studentapp/app.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF

# start and enable the service
systemctl daemon-reload
systemctl enable --now studentapp

exit 0
