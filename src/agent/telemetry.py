"""Simple diagnostic tools for a local model to select.

Read the three probes first, then the parser and collector below.
Commands run in the Harbor task environment, not on the agent's host.

Future integration:
    # Give SELECTION_PROMPT as the system prompt and the task as the user message.
    response = '{"function_calls": [{"function": "check_port", "arguments": {"port": 80}}]}'
    function_calls = parse_function_calls(response)
    evidence = await collect_telemetry(environment, function_calls)
    # Serialize and redact evidence before sending it to the cloud model.

Results are flat dictionaries. An "error" means unknown state, not an absent
process or a free port. Process presence and port occupancy do not prove health.
Raw command output is parsed locally and is never returned as evidence.
Harbor may still retain raw output in its local execution records.
PIDs are snapshots that can become stale or be reused; they do not authorize
termination. Process-name matches alone do not establish port ownership.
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
MAX_FUNCTION_CALLS = 6
SUPPORTED_PROCESSES = ("nginx", "apache2", "httpd")

SELECTION_PROMPT = """Select all available diagnostic functions directly relevant
to the task. Do not assume unstated connections to a service.
If none apply, return {"function_calls": []}.

Available functions and arguments:
- check_process: {"process": "nginx"}, with process limited to nginx, apache2, httpd.
  Returns process presence and matching PIDs, not service health.
- check_port: {"port": 80}, with an integer port from 1 to 65535.
  Returns TCP listeners and owning process names/PIDs when visible, not HTTP health.
- check_nginx_config: {}.
  Checks Nginx's default configuration for syntax errors and validation failures,
  not port availability. May open/create configured log files.

Return only JSON: {"function_calls": [{"function": "...", "arguments": {...}}]}.
Select zero to six calls, using argument values relevant to the task.
Every call needs "function" and "arguments", including {} for functions with
no arguments. No extra fields, shell commands, Markdown, or explanations.
"""


# Probes ---------------------------------------------------------------------
# Direct callers receive ValueError for invalid arguments and RuntimeError for
# execution failures. collect_telemetry() converts those into model-facing errors.

async def check_process(environment: BaseEnvironment, process: str) -> dict[str, Any]:
    """Return presence and PIDs for an exact, supported process name."""
    if not isinstance(process, str) or process not in SUPPORTED_PROCESSES:
        raise ValueError("unsupported_process")

    code, output = await _execute(environment, f"LC_ALL=C pgrep -x {process}")
    if code == 127:
        return {"error": "pgrep_unavailable"}
    if code == 1 and not output.strip():
        return {"process": process, "running": False, "pids": []}
    if code == 0 and re.fullmatch(r"\s*\d+(?:\s+\d+)*\s*", output):
        pids = [int(pid) for pid in output.split()]
        return {"process": process, "running": True, "pids": pids}
    return {"error": "process_check_failed"}


async def check_port(environment: BaseEnvironment, port: int) -> dict[str, Any]:
    """Return TCP listener owners and PIDs without disclosing addresses.

    Ownership often requires root privileges. Missing process information is
    reported as unknown, never inferred from a separate process-presence check.
    Process information may be sensitive; redact evidence before cloud transmission.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid_port")

    code, output = await _execute(environment, f"LC_ALL=C ss -H -ltnp 'sport = :{port}'")
    if code == 127:
        return {"error": "ss_unavailable"}
    if code != 0:
        return {"error": "port_check_failed"}

    listeners = [line for line in output.splitlines() if line.strip()]
    owners = []
    for line in listeners:
        if line.split()[0] != "LISTEN":
            return {"error": "unrecognized_listener_output"}
        matches = re.findall(r'\("([^"\n]+)",pid=(\d+)', line)
        if not matches:
            owner = {"process": "unknown", "pid": None}
            if owner not in owners:
                owners.append(owner)
        for process, pid in matches:
            owner = {"process": process, "pid": int(pid)}
            if owner not in owners:
                owners.append(owner)

    result = {"port": port, "listening": bool(listeners), "owners": owners}
    if any(owner["pid"] is None for owner in owners):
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


# Parse the model response ---------------------------------------------------

def parse_function_calls(response: str) -> list[dict[str, Any]]:
    """Validate the entire response without executing anything.

    Raises ValueError with correction guidance for the SLM. Validation checks
    format and allowed arguments, not relevance or diagnostic completeness.
    """
    try:
        selection = json.loads(response)
    except (json.JSONDecodeError, TypeError):
        raise ValueError('Return valid JSON with a "function_calls" list.') from None
    if not isinstance(selection, dict) or set(selection) != {"function_calls"}:
        raise ValueError('The top-level object must contain only "function_calls".')

    function_calls = selection["function_calls"]
    if not isinstance(function_calls, list) or len(function_calls) > MAX_FUNCTION_CALLS:
        raise ValueError(f'"function_calls" must contain zero to {MAX_FUNCTION_CALLS} calls.')

    for call in function_calls:
        if not isinstance(call, dict) or set(call) != {"function", "arguments"}:
            raise ValueError('Each call needs exactly "function" and "arguments".')
        function_name = call["function"]
        arguments = call["arguments"]
        if not isinstance(function_name, str) or not isinstance(arguments, dict):
            raise ValueError('"function" must be a string; "arguments" must be an object.')

        if function_name == "check_process":
            if set(arguments) != {"process"} or arguments["process"] not in SUPPORTED_PROCESSES:
                raise ValueError('check_process needs only "process": "nginx", "apache2", or "httpd".')
        elif function_name == "check_port":
            if (
                set(arguments) != {"port"}
                or type(arguments["port"]) is not int
                or not 1 <= arguments["port"] <= 65535
            ):
                raise ValueError('check_port needs only an integer "port" from 1 to 65535.')
        elif function_name == "check_nginx_config":
            if arguments:
                raise ValueError(
                    'Use exactly {"function": "check_nginx_config", "arguments": {}}.'
                )
        else:
            raise ValueError("Use only check_process, check_port, or check_nginx_config.")
    return function_calls


# Execute the selected functions ---------------------------------------------

async def collect_telemetry(
    environment: BaseEnvironment, function_calls: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Execute calls already validated by parse_function_calls().

    Returns [] for an empty selection. Redact serialized results before cloud
    transmission. Errors mean unknown state, not absence or a healthy service.
    """
    results = []
    for call in function_calls:
        function_name = call["function"]
        arguments = call["arguments"]
        try:
            if function_name == "check_process":
                result = await check_process(environment, arguments["process"])
            elif function_name == "check_port":
                result = await check_port(environment, arguments["port"])
            elif function_name == "check_nginx_config":
                result = await check_nginx_config(environment)
            else:
                raise ValueError("unknown_function")
        except (ValueError, RuntimeError) as error:
            # Only fixed reason codes from the probes/execution helper.
            result = {"error": str(error)}
        results.append({"function": function_name, **result})
    return results
