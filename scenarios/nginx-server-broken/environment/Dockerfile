FROM ubuntu:24.04

# Install or copy over any environment dependencies here.
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y nginx sudo

# Set up the workspace
WORKDIR /workspace

# Create the broken configuration file with port 8080 instead of 80
RUN echo 'server {' > nginx.conf && \
    echo '    listen 8080;' >> nginx.conf && \
    echo '    server_name localhost;' >> nginx.conf && \
    echo '    location / {' >> nginx.conf && \
    echo '        root /usr/share/nginx/html;' >> nginx.conf && \
    echo '        index index.html;' >> nginx.conf && \
    echo '    }' >> nginx.conf && \
    echo '}' >> nginx.conf
