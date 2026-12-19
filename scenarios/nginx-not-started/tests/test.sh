#!/bin/bash
set -eu

mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt

if ! pgrep -x nginx >/dev/null; then
    echo "Nginx is not running."
    exit 0
fi

# Observe the repaired service; never start or reload it from the verifier.
# Allow a short delay for startup to finish.
for attempt in 1 2 3 4 5; do
    if page=$(curl --noproxy '*' --fail --silent --max-time 2 \
        http://127.0.0.1:80/); then
        if [ "$page" = "nginx-not-started-page" ]; then
            echo 1 > /logs/verifier/reward.txt
            echo "Nginx serves the expected page on port 80."
            exit 0
        fi
    fi
    sleep 1
done

echo "The expected page is not accessible on port 80."
