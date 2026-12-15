FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    nginx procps iproute2 curl

# Use Ubuntu's valid default Nginx configuration and a recognizable page.
RUN printf 'nginx-not-started-page\n' > /var/www/html/index.html \
    && nginx -t

# Do not start Nginx: the agent must restore it in the running task container.
WORKDIR /workspace
