#!/bin/bash
set -e

# This must happen at container startup, not while building the image.
apache2ctl start

for attempt in 1 2 3 4 5; do
    if page=$(curl --noproxy '*' --fail --silent --max-time 2 \
        http://127.0.0.1:80/); then
        if [ "$page" = "apache-placeholder-page" ]; then
            exec "$@"
        fi
    fi
    sleep 1
done

echo "Apache did not serve its initial page on port 80." >&2
exit 1
