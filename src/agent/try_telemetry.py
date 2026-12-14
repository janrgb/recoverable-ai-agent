"""Manual telemetry playground: no Harbor, Docker, or cloud calls.

Run from src/agent/ with the virtual environment activated:

    python try_telemetry.py select "Fix my Nginx webserver."
    python try_telemetry.py probe check_process --name nginx
    python try_telemetry.py probe check_port --port 80
    python try_telemetry.py combined "Fix my Nginx webserver."

Diagnostics inspect YOUR machine. Nothing starts, stops, or repairs services.
Nginx config validation may create log files, so it requires explicit opt-in:

    python try_telemetry.py probe check_nginx_config --allow-nginx-config

This is a temporary manual runner, not an automated test suite.
Successful runs print only JSON to stdout. Errors and retry notices use stderr.
"""

import argparse
import asyncio
import json
import subprocess
import sys
from types import SimpleNamespace

from telemetry import MAX_CHECKS, SELECTION_PROMPT, SUPPORTED_PROCESSES, collect_telemetry


class LocalEnvironment:
    """Supply the exec() interface expected by the probes, using the local host."""

    def __init__(self, allow_nginx_config=False):
        self.allow_nginx_config = allow_nginx_config

    async def exec(self, command, timeout_sec=10):
        if command == "LC_ALL=C nginx -t" and not self.allow_nginx_config:
            print("Nginx config check blocked; use --allow-nginx-config to permit it.",
                  file=sys.stderr)
            raise RuntimeError("Nginx config check requires --allow-nginx-config")

        # Only telemetry.py's validated, fixed commands reach this method.
        try:
            result = await asyncio.to_thread(
                subprocess.run,
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            raise TimeoutError from None
        return SimpleNamespace(
            return_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )


def selection_error(response):
    """Check a response without executing diagnostics; explain what needs fixing."""
    try:
        selection = json.loads(response)
    except json.JSONDecodeError:
        return 'Invalid JSON. Return one JSON object with a "checks" list.'
    if not isinstance(selection, dict) or set(selection) != {"checks"}:
        return 'The top-level object must contain only "checks".'
    checks = selection["checks"]
    if not isinstance(checks, list) or len(checks) > MAX_CHECKS:
        return f'"checks" must be a list of zero to {MAX_CHECKS} objects.'
    for check in checks:
        if not isinstance(check, dict):
            return 'Each check must be an object with a "type" field.'
        kind = check.get("type")
        if kind == "process":
            if set(check) != {"type", "process"} or check["process"] not in SUPPORTED_PROCESSES:
                return 'process needs only "type" and "process": "nginx", "apache2", or "httpd".'
        elif kind == "port":
            if (set(check) != {"type", "port"} or type(check["port"]) is not int
                    or not 1 <= check["port"] <= 65535):
                return 'port needs only "type" and an integer "port" from 1 to 65535.'
        elif kind == "nginx_config":
            if set(check) != {"type"}:
                return 'nginx_config needs only "type": "nginx_config".'
        else:
            return "Unknown check type. Use only process, port, or nginx_config."
    return None


async def ask_slm(task, model, base_url):
    """Use JSON mode and retry invalid selections twice, without running probes."""
    # Probe-only mode needs no OpenAI dependency or running Ollama server.
    from openai import AsyncOpenAI

    messages = [
        {"role": "system", "content": SELECTION_PROMPT},
        {"role": "user", "content": task},
    ]
    async with AsyncOpenAI(
        base_url=base_url, api_key="local-unused", timeout=300
    ) as client:
        for attempt in range(1, 4):
            response = await client.chat.completions.create(
                model=model,
                temperature=0,
                seed=42,
                response_format={"type": "json_object"},
                messages=messages,
            )
            content = response.choices[0].message.content or ""
            error = selection_error(content)
            if error is None:
                return content
            print(f"Invalid selection (attempt {attempt}): {error}", file=sys.stderr)
            if attempt < 3:
                messages.append({"role": "assistant", "content": content})
                messages.append({
                    "role": "user",
                    "content": f"{error}\nReturn the complete corrected JSON, not a patch.",
                })
    raise RuntimeError("SLM returned an invalid selection after three attempts; nothing executed.")


async def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("select", "combined"):
        command = modes.add_parser(mode)
        command.add_argument("task")
        command.add_argument("--model", default="qwen3:1.7b")
        command.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
        if mode == "combined":
            command.add_argument("--allow-nginx-config", action="store_true")

    probe = modes.add_parser("probe")
    probe.add_argument("tool", choices=("check_process", "check_port", "check_nginx_config"))
    probe.add_argument("--name", choices=SUPPORTED_PROCESSES)
    probe.add_argument("--port", type=int)
    probe.add_argument("--allow-nginx-config", action="store_true")
    args = parser.parse_args()

    if args.mode == "probe":
        # Reject unrelated/missing arguments rather than silently ignoring them.
        if args.tool == "check_process" and args.name and args.port is None:
            check = {"type": "process", "process": args.name}
        elif args.tool == "check_port" and args.port is not None and args.name is None:
            check = {"type": "port", "port": args.port}
        elif args.tool == "check_nginx_config" and args.name is None and args.port is None:
            check = {"type": "nginx_config"}
        else:
            parser.error("check_process needs --name; check_port needs --port; "
                         "check_nginx_config takes neither")
        if args.tool == "check_nginx_config" and not args.allow_nginx_config:
            parser.error("nginx -t may create log files; add --allow-nginx-config to opt in")
        selection = json.dumps({"checks": [check]})
    else:
        selection = await ask_slm(args.task, args.model, args.base_url)
        if args.mode == "select":
            print(json.dumps(json.loads(selection), indent=2))
            return

    environment = LocalEnvironment(args.allow_nginx_config)
    evidence = await collect_telemetry(environment, selection)
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        # Avoid dumping transport details that might include private values.
        print(f"Runner failed ({type(error).__name__}). "
              "Check Ollama, the model name, and your Python environment.", file=sys.stderr)
        sys.exit(1)
