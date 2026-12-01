#!/bin/bash

# Use this file to solve the task.
cat << 'EOF' > /workspace/nginx.conf 
server {
  listen 80;
  server_name localhost;
  location / {
    root /usr/share/nginx/html;
    index index.html;
  }
}
EOF
