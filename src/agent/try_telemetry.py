"""Test telemetry selection and functions without Harbor: no Harbor, Docker, or cloud calls.

Run from src/agent/ with the virtual environment activated:

    python try_telemetry.py select "Fix my Nginx webserver."
    python try_telemetry.py probe check_process --process nginx
    python try_telemetry.py probe check_port --port 80
    python try_telemetry.py combined "Fix my Nginx webserver."

Diagnostics inspect YOUR machine. Nothing starts, stops, or repairs services.
Nginx config validation may open/create configured log files:

    python try_telemetry.py probe check_nginx_config

This is a temporary manual runner, not an automated test suite.
Successful runs print only JSON to stdout. Errors and retry notices use stderr.
Add --verbose to select/combined to see raw SLM responses on stderr.
Valid selections may still be irrelevant or omit useful functions.
"""

import argparse
import asyncio
import json
import subprocess
import sys
from types import SimpleNamespace

from telemetry import (
    SELECTION_PROMPT,
    SUPPORTED_PROCESSES,
    check_nginx_config,
    check_port,
    check_process,
    collect_telemetry,
    parse_function_calls,
)


class LocalEnvironment:
    """Supply the exec() interface expected by the probes, using the local host."""

    async def exec(self, command, timeout_sec=10):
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


async def ask_slm(task, model, base_url, verbose=False):
    """Return parsed calls, retrying invalid responses twice without execution."""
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
            if verbose:
                print(f"SLM response (attempt {attempt}):\n{content}", file=sys.stderr)
            try:
                return parse_function_calls(content)
            except ValueError as error:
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
        command.add_argument("--verbose", action="store_true",
                             help="Show raw SLM responses on stderr (may contain task details)")

    probe = modes.add_parser("probe")
    probe.add_argument("function", choices=("check_process", "check_port", "check_nginx_config"))
    probe.add_argument("--process", "--name", dest="process", choices=SUPPORTED_PROCESSES,
                       help="Process to inspect (--name is a compatibility alias)")
    probe.add_argument("--port", type=int)
    args = parser.parse_args()

    if args.mode == "probe":
        # Direct calls need neither an SLM nor model-response parsing.
        environment = LocalEnvironment()
        if args.function == "check_process" and args.process and args.port is None:
            result = await check_process(environment, args.process)
        elif args.function == "check_port" and args.port is not None and args.process is None:
            result = await check_port(environment, args.port)
        elif args.function == "check_nginx_config" and args.process is None and args.port is None:
            result = await check_nginx_config(environment)
        else:
            parser.error("check_process needs --process; check_port needs --port; "
                         "check_nginx_config takes neither")
        print(json.dumps([{"function": args.function, **result}], indent=2))
        return

    function_calls = await ask_slm(args.task, args.model, args.base_url, args.verbose)
    if args.mode == "select":
        print(json.dumps({"function_calls": function_calls}, indent=2))
        return
    environment = LocalEnvironment()
    evidence = await collect_telemetry(environment, function_calls)
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        # Avoid dumping transport details that might include private values.
        print(f"Runner failed ({type(error).__name__}). "
              "Check Ollama, the model name, and your Python environment.", file=sys.stderr)
        sys.exit(1)
