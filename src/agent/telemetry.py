"""Simple diagnostic tools for a local model to select.

Read the three probes first, then collect_telemetry() below.
Commands run in the Harbor task environment, not on the agent's host.

Future integration:
    # Give SELECTION_PROMPT as the system prompt and the task as the user message.
    # Pass the local model's response text directly to collect_telemetry():
    response = '{"checks": [{"type": "port", "port": 80}]}'
    evidence = await collect_telemetry(environment, response)
    # Serialize and redact evidence before sending it to the cloud model.

Results are flat dictionaries. An "error" means unknown state, not an absent
process or a free port. Process presence and port occupancy do not prove health.
Raw command output is parsed locally and is never returned as evidence.
Harbor may still retain raw output in its local execution records.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from harbor.environments.base import BaseEnvironment

TIMEOUT_SEC = 10
MAX_OUTPUT_CHARS = 16_384
MAX_CHECKS = 4
SUPPORTED_PROCESSES = ("nginx", "apache2", "httpd")

SELECTION_PROMPT = """Select only checks directly relevant to diagnosing the task.
If none of the available checks apply, return {"checks": []}.

Available check types and their fields:
- process: "type": "process", "process": a name from nginx, apache2, httpd.
  Checks process presence, not service health.
- port: "type": "port", "port": an integer from 1 to 65535.
  Checks TCP listeners and owning process names when visible, not HTTP health.
- nginx_config: "type": "nginx_config", with no other fields.
  Validates Nginx's default configuration, not port availability.
  May open/create configured log files.

Return only a JSON object with a "checks" list of zero to four objects.
Use only the fields listed above. No shell commands, Markdown, or explanations.
"""


# Probes ---------------------------------------------------------------------
# Direct callers receive ValueError for invalid arguments and RuntimeError for
# execution failures. collect_telemetry() converts those into model-facing errors.

async def check_process(environment: BaseEnvironment, name: str) -> dict[str, Any]:
    """Check an exact, supported process name without returning PIDs."""
    if not isinstance(name, str) or name not in SUPPORTED_PROCESSES:
        raise ValueError("unsupported_process")

    code, output = await _execute(environment, f"LC_ALL=C pgrep -x {name}")
    if code == 127:
        return {"error": "pgrep_unavailable"}
    if code == 1 and not output.strip():
        return {"process": name, "running": False}
    if code == 0 and re.fullmatch(r"\s*\d+(?:\s+\d+)*\s*", output):
        return {"process": name, "running": True}
    return {"error": "process_check_failed"}


async def check_port(environment: BaseEnvironment, port: int) -> dict[str, Any]:
    """Check TCP listeners and process names, without returning PIDs or addresses.

    Ownership often requires root privileges. Missing process information is
    reported as unknown, never inferred from a separate process-presence check.
    Process names may be sensitive; redact evidence before cloud transmission.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid_port")

    code, output = await _execute(environment, f"LC_ALL=C ss -H -ltnp 'sport = :{port}'")
    if code == 127:
        return {"error": "ss_unavailable"}
    if code != 0:
        return {"error": "port_check_failed"}

    listeners = [line for line in output.splitlines() if line.strip()]
    owners = set()
    for line in listeners:
        if line.split()[0] != "LISTEN":
            return {"error": "unrecognized_listener_output"}
        process_names = re.findall(r'\("([^"\n]+)",pid=\d+', line)
        if not process_names:
            owners.add("unknown")
        owners.update(process_names)

    result = {"port": port, "listening": bool(listeners), "owners": sorted(owners)}
    if "unknown" in owners:
        result["note"] = "Process ownership is not visible; elevated permissions may be needed."
    return result


async def check_nginx_config(environment: BaseEnvironment) -> dict[str, Any]:
    """Check Nginx's default config, not port availability or HTTP health.

    This does not start/reload Nginx or edit configuration, but nginx -t may
    open/create configured log files. Intended for disposable task environments.
    """
    code, output = await _execute(environment, "LC_ALL=C nginx -t")
    if code == 127:
        return {"error": "nginx_unavailable"}
    if code == 0 and "test is successful" in output.lower():
        return {"valid": True}
    if code != 0 and "test failed" in output.lower():
        return {"valid": False}
    return {"error": "config_check_inconclusive"}


# Execution ------------------------------------------------------------------

async def _execute(environment: BaseEnvironment, command: str) -> tuple[int, str]:
    """Run a fixed command with a timeout and return bounded combined output."""
    try:
        result = await asyncio.wait_for(
            environment.exec(command, timeout_sec=TIMEOUT_SEC),
            timeout=TIMEOUT_SEC + 1,
        )
    except TimeoutError:
        raise RuntimeError("timeout") from None
    except Exception:
        # Exception text may contain private values, so do not forward it.
        raise RuntimeError("execution_failed") from None

    output = (result.stdout or "") + "\n" + (result.stderr or "")
    # Checked after execution, not a streaming memory limit. Reject rather than
    # truncate: incomplete output could incorrectly suggest absence or success.
    if len(output) > MAX_OUTPUT_CHARS:
        raise RuntimeError("output_limit_exceeded")
    return result.return_code, output


# Selection and execution ----------------------------------------------------

async def collect_telemetry(
    environment: BaseEnvironment, response: str
) -> list[dict[str, Any]]:
    """Parse the SLM's JSON, validate all selections, then execute them.

    Returns [] when no checks were selected. Invalid selections execute nothing.
    Results can be serialized directly into cloud context after redaction;
    no extra model call is needed to summarize them.
    """
    try:
        selection = json.loads(response)
    except (json.JSONDecodeError, TypeError):
        return [{"type": "selection", "error": "invalid_json"}]
    if not isinstance(selection, dict) or set(selection) != {"checks"}:
        return [{"type": "selection", "error": "expected_checks_list"}]
    checks = selection["checks"]
    if not isinstance(checks, list) or len(checks) > MAX_CHECKS:
        return [{"type": "selection", "error": "invalid_batch_size"}]

    # Check the whole batch before running any commands.
    for check in checks:
        if not isinstance(check, dict):
            return [{"type": "selection", "error": "invalid_check"}]
        kind = check.get("type")
        if kind == "process":
            valid = set(check) == {"type", "process"} and check["process"] in SUPPORTED_PROCESSES
        elif kind == "port":
            valid = (
                set(check) == {"type", "port"}
                and type(check["port"]) is int
                and 1 <= check["port"] <= 65535
            )
        elif kind == "nginx_config":
            valid = set(check) == {"type"}
        else:
            valid = False
        if not valid:
            return [{"type": "selection", "error": "invalid_check"}]

    results = []
    for check in checks:
        kind = check["type"]
        try:
            if kind == "process":
                result = await check_process(environment, check["process"])
            elif kind == "port":
                result = await check_port(environment, check["port"])
            else:
                result = await check_nginx_config(environment)
        except (ValueError, RuntimeError) as error:
            # Only fixed reason codes from the probes/execution helper.
            result = {"error": str(error)}
        results.append({"type": kind, **result})
    return results
