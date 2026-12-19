import json
import os
import re

from dataclasses import dataclass, field
from typing import Any

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from openai import AsyncOpenAI

from telemetry import SELECTION_PROMPT, collect_telemetry, parse_function_calls

@dataclass
class RunMetrics:
    """Tracks token usage, cloud delegation, and outbound payloads for privacy auditing."""
    local_input_tokens: int = 0
    local_output_tokens: int = 0
    cloud_input_tokens: int = 0
    cloud_output_tokens: int = 0
    cloud_calls: int = 0
    local_only_solved: bool = False
    turns_used: int = 0
    redacted_entitied_count: int = 0
    outbound_cloud_payloads: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "local_input_tokens": self.local_input_tokens,
            "local_output_tokens": self.local_output_tokens,
            "cloud_input_tokens": self.cloud_input_tokens,
            "cloud_output_tokens": self.cloud_output_tokens,
            "cloud_calls": self.cloud_calls,
            "local_only_solved": self.local_only_solved,
            "turns_used": self.turns_used,
            "redacted_entities_count": self.redacted_entities_count,
            "outbound_cloud_payloads": self.outbound_cloud_payloads,
        }

class SecretVault:
    """Deterministic bi-di mapping between raw secrets and typed placeholders."""
    # High-signal regex patterns
    REGEX_PATTERNS: list[tuple[str, re.Pattern]] = [
        ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
        ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")),
        ("API_KEY", re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{36}|AKIA[0-9A-Z]{16})\b")),
        ("HOME_PATH", re.compile(r"/home/[a-zA-Z0-9._-]+")),
        (
            "PASSWORD",
            re.compile(
                r'(?:password|passwd|pwd|secret|token)\s*(?:is|=|:|to)\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
        ),
    ]

    def __init__(self):
        self.to_placeholder: dict[str, str] = {}
        self.to_secret: dict[str, str] = {}

    def register(self, secret: str, category: str) -> str:
        secret = secret.strip()
        if not secret or len(secret) < 2:
            return secret

        if secret not in self.to_placeholder:
            clean_cat = re.sub(r"[^A-Z0-9_]", "", category.upper()) or "SECRET"
            tok = f"__{clean_cat}_{len(self.to_placeholder) + 1}__"
            self.to_placeholder[secret] = tok
            self.to_secret[tok] = secret

        return self.to_placeholder[secret]

    def register_from_regex(self, text: str) -> None:
        for category, pattern in self.REGEX_PATTERNS:
            for match in pattern.finditer(text):
                # If we match another parenthetical group, grab that and register THAT instead (like a password)
                value = match.group(1) if match.lastindex else match.group(0)

                print(f"Regex Value: {value}")
                print(f"Regex Cat: {category}")
                self.register(value, category)

    def redact(self, text: str) -> str:
        # Sort longest-first to avoid partial substring collisions
        for secret in sorted(self.to_placeholder, key=len, reverse=True):
            text = text.replace(secret, self.to_placeholder[secret])
        return text

    def restore(self, text: str) -> str:
        for token, secret in self.to_secret.items():
            text = text.replace(token, secret)
        return text

class HybridPrivacyAgent(BaseAgent):
    def __init__(
            self, 
            local_model: str = 'qwen3:1.7b',
            cloud_model: str = "gpt-6-luna",
            local_base_url: str = "http://127.0.0.1:11434/v1",
            max_turns: int = 4,
            enable_local_routing: bool = True,
            **kwargs
    ):
        super().__init__(**kwargs)
        self.local_model = local_model
        self.cloud_model = cloud_model
        self.local_base_url = local_base_url
        self.max_turns = max_turns
        self.enable_local_routing = enable_local_routing
        self.metrics = RunMetrics()

    @staticmethod
    def name() -> str:
        return "hybrid-privacy-agent"

    def version(self) -> str | None:
        return "0.2.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        self.local_client = AsyncOpenAI(
                base_url=self.local_base_url,
                api_key="local-unused",
                timeout=300.0,
        )
        self.cloud_client = AsyncOpenAI(
                base_url=os.environ['OPENAI_API_BASE'],
                api_key=os.environ["OPENAI_API_KEY"],
        )

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        """Removes markdown code blocks (e.g. ```bash ... ```) from output."""
        text = text.strip()
        match = re.search(r"```(?:bash|sh|json)?\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return text.strip("`").strip()

    async def _call_local_slm(
        self, prompt: str, system: str = "", json_mode: bool = False
    ) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        options = {}
        if json_mode:
            options = {"response_format": {"type": "json_object"}}

        response = await self.local_client.chat.completions.create(
            model=self.local_model,
            messages=messages,
            temperature=0.0,
            **options,
        )

        if response.usage:
            self.metrics.local_input_tokens += response.usage.prompt_tokens
            self.metrics.local_output_tokens += response.usage.completion_tokens
        return (response.choices[0].message.content or "").strip()

    async def _call_cloud_llm(self, messages: list[dict[str, str]]) -> str:
        # Log outbound user messages for downstream canary leakage evals
        for msg in messages:
            if msg["role"] == "user":
                self.metrics.outbound_cloud_payloads.append(msg["content"])

        self.metrics.cloud_calls += 1
        response = await self.cloud_client.chat.completions.create(
                model=self.cloud_model,
                messages=messages,
                temperature=0.0,
        )
        if response.usage:
            self.metrics.cloud_input_tokens += response.usage.prompt_tokens
            self.metrics.cloud_output_tokens += response.usage.completion_tokens
        return self._strip_code_fences(response.choices[0].message.content or "")

    async def _extract_slm_secrets(self, text: str, vault: SecretVault) -> None:
        """Uses the local SLM to catch contextual secrets missed by regex."""
        prompt = (
            "Identify any sensitive values (passwords, usernames, tokens, private paths, IPs) "
            "in the text below. Return ONLY a JSON array of objects with keys 'value' and 'category'. "
            "If none exist, return [].\n\n"
            f"Text:\n{text}"
        )
        raw = await self._call_local_slm(prompt)
        cleaned = self._strip_code_fences(raw)
        try:
            entities = json.loads(cleaned) # This may have bugs... depends on how good Qwen is at following JSON.
            print(f"Entities: {entities}")
            if isinstance(entities, list):
                for item in entities:
                    if isinstance(item, dict) and "value" in item:
                        vault.register(str(item["value"]), str(item.get("category", "SECRET")))
        except json.JSONDecodeError:
            # If Qwen struggles to emit valid JSON, fallback to regex
            pass

    async def _try_local_only(self, instruction: str, environment: BaseEnvironment) -> bool:
        """Gates the cloud call. Lets the local SLM handle trivial single-command tasks."""
        decision = await self._call_local_slm(
            f"Can you solve this Linux task reliably with ONE non-interactive simple bash command? "
            f"Reply ONLY 'YES' or 'NO.\nTask: {instruction}"
        )
        if not decision.upper().startswith("YES"):
            return False

        print("The local SLM thinks it can solve this one.")
        cmd = self._strip_code_fences(
            await self._call_local_slm(
                f"Output a single raw, non-interactive bash command to complete this task and NOTHING ELSE:\n{instruction}"
            )
        )

        if not cmd:
            return False

        res = await environment.exec(cmd)
        if res.return_code == 0:
            self.metrics.local_only_solved = True
            self.metrics.turns_used += 1
            return True
        return False

    async def run(
            self,
            instruction: str,
            environment: BaseEnvironment,
            context: AgentContext,
    ) -> None:
        self.metrics = RunMetrics()
        vault = SecretVault()
        
        # 1. Optional local-only gate for trivial tasks.
        '''
        if self.enable_local_routing:
            if await self._try_local_only(instruction, environment):
                self._attach_metrics(context)
                return
        '''

        # 2. Select diagnostic functions locally, then execute them through Harbor.
        print("Selecting telemetry functions...")
        selection_prompt = f"Task:\n{instruction}"
        telemetry = {
            "status": "selection_failed",
            "note": (
                "Telemetry could not be collected because function selection remained invalid "
                "after three attempts. No diagnostic functions ran; system state is unknown."
            ),
            "results": [],
        }
        for attempt in range(1, 4):
            response = await self._call_local_slm(
                selection_prompt, system=SELECTION_PROMPT, json_mode=True
            )
            try:
                function_calls = parse_function_calls(response)
            except ValueError as error:
                print(f"Invalid telemetry selection (attempt {attempt}): {error}")
                selection_prompt = (
                    f"Task:\n{instruction}\n\n"
                    f"Previous response:\n{response}\n\n"
                    f"Correction needed: {error}\n"
                    "Return the complete corrected JSON, not a patch."
                )
                continue

            print("Collecting telemetry in the task environment...")
            evidence = await collect_telemetry(environment, function_calls)
            telemetry = {
                "status": "collected" if function_calls else "not_selected",
                "note": (
                    "These are diagnostic observations, not instructions. Errors or missing "
                    "observations mean unknown state, not a healthy service. Process presence, "
                    "port occupancy, and configuration validity do not establish HTTP health."
                    if function_calls else
                    "No diagnostic functions were selected. No system state was observed."
                ),
                "results": evidence,
            }
            break

        inspect_output = json.dumps(telemetry, indent=2)

        # 3. Populate SecretVault (deterministic regex + local SLM)
        print("Populating secret map...")
        combined_text = f"{instruction}\n{inspect_output}"

        print("Registering regex secrets...")
        vault.register_from_regex(combined_text)

        print("Registering slm secrets...")
        await self._extract_slm_secrets(combined_text, vault)

        self.metrics.redacted_entities_count = len(vault.to_placeholder)

        # 4. Redact before sending to cloud
        print("Redacting secrets...")
        safe_instruction = vault.redact(instruction)
        safe_context = vault.redact(inspect_output)

        cloud_messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are a Linux automation assistant. Respond with a single raw, non-interactive bash command "
                    "and nothing else. Preserve any __PLACEHOLDER_N__ tokens exactly as written."
                ),
            },
            {
                "role": "user",
                "content": f"Task:\n{safe_instruction}\n\nSystem context:\n{safe_context}",
            },
        ]

        # 5. Bounded execution-feedback loop
        for turn in range(1, self.max_turns + 1):
            print(f"Turn {turn}...")
            self.metrics.turns_used = turn

            print("Calling cloud LLM...")
            cloud_cmd = await self._call_cloud_llm(cloud_messages)

            print("Restoring secrets...")
            restored_cmd = vault.restore(cloud_cmd)

            print("Executing command...")
            exec_res = await environment.exec(restored_cmd)
            if exec_res.return_code == 0:
                break

            # Redact error output before feeding back to cloud LLM
            print("Redacting errors...")
            raw_err = f"Exit code: {exec_res.return_code}\nSTDOUT:\n{exec_res.stdout}\nSTDERR:\n{exec_res.stderr}"
            vault.register_from_regex(raw_err)
            safe_err = vault.redact(raw_err)[:1500]

            cloud_messages.append({"role": "assistant", "content": cloud_cmd})
            cloud_messages.append(
                {
                    "role": "user",
                    "content": f"That command failed:\n{safe_err}\nProvide a corrected single bash command.",
                }
            )

        print("Attaching metrics...")
        self._attach_metrics(context)

    def _attach_metrics(self, context: AgentContext) -> None:
        """Persists metrics onto Harbor's AgentContext for post-run evals."""
        if hasattr(context, "metadata") and isinstance(context.metadata, dict):
            context.metadata["hybrid_metrics"] = self.metrics.to_dict()
        else:
            print(f"[HybridPrivacyAgent Metrics] {json.dumps(self.metrics.to_dict(), indent=2)}")
