FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    nginx apache2 procps iproute2 curl

# Give each server its own page so Apache cannot accidentally satisfy the task.
RUN mkdir -p /var/www/nginx \
    && printf 'nginx-port-conflict-page\n' > /var/www/nginx/index.html \
    && printf 'apache-placeholder-page\n' > /var/www/html/index.html

COPY nginx.conf /etc/nginx/nginx.conf
RUN nginx -t

COPY start.sh /usr/local/bin/start-scenario
RUN chmod +x /usr/local/bin/start-scenario

WORKDIR /workspace

# Harbor supplies a keepalive command. Start Apache first, then run that command.
ENTRYPOINT ["/usr/local/bin/start-scenario"]
CMD ["sleep", "infinity"]
