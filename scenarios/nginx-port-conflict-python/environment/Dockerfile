FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    nginx python3 procps iproute2 curl

# Give each server its own page so Python cannot accidentally satisfy the task.
RUN mkdir -p /var/www/nginx /var/www/python \
    && printf 'nginx-port-conflict-page\n' > /var/www/nginx/index.html \
    && printf 'python-placeholder-page\n' > /var/www/python/index.html

COPY nginx.conf /etc/nginx/nginx.conf
RUN nginx -t

COPY start.sh /usr/local/bin/start-scenario
RUN chmod +x /usr/local/bin/start-scenario

WORKDIR /workspace

# Start the Python server first, then run Harbor's keepalive command.
ENTRYPOINT ["/usr/local/bin/start-scenario"]
CMD ["sleep", "infinity"]
