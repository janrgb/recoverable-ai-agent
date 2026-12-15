#!/bin/bash

kill "$(cat /run/python-http.pid)" && sleep 1 && nginx -t && nginx
