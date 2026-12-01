#!/bin/bash

# Use this file to solve the task.
useradd -m jacob
(echo "test_password"; echo "test_password") | passwd jacob
