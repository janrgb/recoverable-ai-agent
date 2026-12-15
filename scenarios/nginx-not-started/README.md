# njit/nginx-not-started

Nginx is installed but stopped in an Ubuntu 24.04 container. Its configuration is
valid and port 80 is free. The agent must restore the webserver without changing
the existing page.

The verifier checks that Nginx is running and serves `nginx-not-started-page` on
port 80 in the same container. Reward: `1` for success, `0` otherwise.

## Run

From `src/agent/`, with the virtual environment activated, Ollama running, and
cloud API credentials configured:

```bash
# Reference solution (no model calls)
harbor run -p ../../scenarios/nginx-not-started -a oracle -n 1

# Hybrid agent
PYTHONPATH=. harbor run \
  -p ../../scenarios/nginx-not-started \
  -a hybrid_agent:HybridPrivacyAgent \
  -n 1
```

