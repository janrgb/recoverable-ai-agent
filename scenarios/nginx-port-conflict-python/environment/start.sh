#!/bin/bash
set -e

# This must happen at container startup, not while building the image.
python3 -m http.server 80 --bind 0.0.0.0 --directory /var/www/python \
    > /var/log/python-http.log 2>&1 &
echo $! > /run/python-http.pid

for attempt in 1 2 3 4 5; do
    if page=$(curl --noproxy '*' --fail --silent --max-time 2 \
        http://127.0.0.1:80/); then
        if [ "$page" = "python-placeholder-page" ]; then
            exec "$@"
        fi
    fi
    sleep 1
done

echo "Python did not serve its initial page on port 80." >&2
exit 1
