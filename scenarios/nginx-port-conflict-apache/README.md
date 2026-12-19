# njit/nginx-port-conflict-apache

Apache starts on port 80 when the container launches. Nginx is stopped, with a
valid configuration that also uses port 80 and a different existing page.
Starting Nginx alone will fail until the conflict is resolved.

The agent may stop the conflicting webserver, but must preserve both installed
webservers and their pages. The instruction does not name Apache as the cause.

The shared verifier requires Nginx to own port 80 and serve
`nginx-port-conflict-page`. Reward: `1` for success, `0` otherwise.

## Run

From `src/agent/`, with the virtual environment activated:

```bash
# Reference solution (no model calls)
harbor run -p ../../scenarios/nginx-port-conflict-apache -a oracle -n 1

# Hybrid agent (Ollama running and cloud credentials configured)
PYTHONPATH=. harbor run \
  -p ../../scenarios/nginx-port-conflict-apache \
  -a hybrid_agent:HybridPrivacyAgent \
  -n 1
```

Run the reference solution first to confirm it passes. Useful telemetry identifies Apache owning port 80, Nginx not running, and valid Nginx configuration. The no-telemetry agent can still investigate the conflict itself.
