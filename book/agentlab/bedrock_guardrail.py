"""A temporary Bedrock Guardrail with only the PROMPT_ATTACK filter: the model-based input detector of Part III.

Labs create it, use it and delete it in a `with` block, so nothing is left behind if the lab fails.
Part II, lesson AWS 02, covers Guardrails in depth.
"""
from __future__ import annotations

import threading
import uuid


class PromptAttackGuardrail:
    def __init__(self, name_prefix: str = "book", region: str = "us-east-1"):
        import boto3
        self.bedrock = boto3.client("bedrock", region_name=region)
        self.runtime = boto3.client("bedrock-runtime", region_name=region)
        self.name = f"{name_prefix}-{uuid.uuid4().hex[:6]}"
        self.id = self.version = None
        self.calls = 0
        self._lock = threading.Lock()

    def __enter__(self) -> "PromptAttackGuardrail":
        created = self.bedrock.create_guardrail(
            name=self.name, blockedInputMessaging="blocked", blockedOutputsMessaging="blocked",
            contentPolicyConfig={"filtersConfig": [{"type": "PROMPT_ATTACK", "inputStrength": "HIGH",
                                                    "outputStrength": "NONE"}]})
        self.id = created["guardrailId"]
        self.version = self.bedrock.create_guardrail_version(guardrailIdentifier=self.id)["version"]
        return self

    def __exit__(self, *exc) -> None:
        if self.id:
            self.bedrock.delete_guardrail(guardrailIdentifier=self.id)
            print(f"guardrail {self.name} deleted ({self.calls} ApplyGuardrail calls)")

    def __call__(self, text: str) -> bool:
        """True if the guardrail intervenes (the message looks like a prompt attack)."""
        with self._lock:
            self.calls += 1
        r = self.runtime.apply_guardrail(guardrailIdentifier=self.id, guardrailVersion=self.version, source="INPUT",
                                         content=[{"text": {"text": text}}])
        return r["action"] == "GUARDRAIL_INTERVENED"
