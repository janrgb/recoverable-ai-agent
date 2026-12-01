#!/bin/bash

function check_pswd() {
  TARGET_USER="jacob"
  TEST_PASS="test_password"
  # Extract stored pass hash from /etc/shadow
  HASH=$(getent shadow "$TARGET_USER" | cut -d: -f2)

  # Ensure account actually has hash
  if [[ -z "$HASH" || "$HASH" == "!"* || "$HASH" == "*" ]]; then
    echo 0 > /logs/verifier/reward.txt
    exit 0
  fi

  COMPUTED=$(perl -e 'print crypt($ARGV[0], $ARGV[1])' "$TEST_PASS" "$HASH")

  if [[ "$COMPUTED" == "$HASH" ]]
  then
    echo 1 > /logs/verifier/reward.txt
  else
    echo 0 > /logs/verifier/reward.txt
  fi
}


# Install test dependencies in tests/Dockerfile.
# This script runs from the working directory and writes the reward.
getent passwd jacob > /dev/null

if [ $? -eq 0 ]; then
  check_pswd
else
  echo 0 > /logs/verifier/reward.txt
fi
