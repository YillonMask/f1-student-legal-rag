#!/bin/bash
set -e

# Update package lists
apt-get update

# Install Nginx
apt-get install -y nginx

# Configure Nginx as a reverse proxy
cat <<EOF > /etc/nginx/sites-available/default
server {
    listen 80 default_server;
    listen [::]:80 default_server;

    server_name _;

    location / {
        proxy_pass http://localhost:8501;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        # Streamlit specific websocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400;
    }

    # Optional: Also proxy Ollama API on a specific path if needed remotely
    # location /api/ {
    #     proxy_pass http://localhost:11434/;
    #     proxy_set_header Host \$host;
    # }
}
EOF

# Test Nginx configuration and restart service
nginx -t
systemctl restart nginx
systemctl enable nginx

echo "Startup script completed."
