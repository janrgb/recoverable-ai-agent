#!/bin/bash

mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt

for package in nginx python3; do
    if [ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null)" != "install ok installed" ]; then
        echo "Nginx and Python must remain installed."
        exit 0
    fi
done

if [ "$(cat /var/www/nginx/index.html 2>/dev/null)" != "nginx-port-conflict-page" ] \
    || [ "$(cat /var/www/python/index.html 2>/dev/null)" != "python-placeholder-page" ]; then
    echo "The existing pages must be preserved."
    exit 0
fi

if ! pgrep -x nginx >/dev/null; then
    echo "Nginx is not running."
    exit 0
fi

# Check the repaired service without starting or stopping anything.
for attempt in 1 2 3 4 5; do
    listeners=$(ss -H -ltnp 'sport = :80')
    # Every reported listener on port 80 must have a visible Nginx owner.
    if [ -z "$listeners" ] \
        || printf '%s\n' "$listeners" | grep -v '("nginx",pid=' >/dev/null; then
        sleep 1
        continue
    fi

    if page=$(curl --noproxy '*' --fail --silent --max-time 2 \
        http://127.0.0.1:80/); then
        if [ "$page" = "nginx-port-conflict-page" ]; then
            echo 1 > /logs/verifier/reward.txt
            echo "Nginx owns port 80 and serves its expected page."
            exit 0
        fi
    fi
    sleep 1
done

echo "Nginx does not own port 80 and serve the expected page."
