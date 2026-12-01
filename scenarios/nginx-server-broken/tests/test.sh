#!/bin/sh
# Check if the port was successfully changed
if grep -q "listen 80;" /workspace/nginx.conf; then
    echo "Success: Port changed to 80."
    echo 1 > /logs/verifier/reward.txt
    exit 0
else
    echo "Failed: Port 80 not found in configuration."
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
