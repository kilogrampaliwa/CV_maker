"""
LLM client with OpenRouter cascade.

Per using_llm_rules.md:
 1. List 4 models cheapest → most expensive.
 2. Pass prompt. If model fails or output is bad → escalate.
 3. All calls logged in logs/llm.log.
 4. Anonymous by default — no PII in prompts unless HITL approves.
"""

import json
import logging
import time
from pathlib import Path
from typing import Optional

import requests

from config import LLM_CASCADE, LOG_LLM, OPENROUTER_API_KEY, OPENROUTER_BASE_URL, PROMPTS_DIR, ROOT_DIR

# ── Load model list from llm/list.json (per using_llm_rules.md) ───────────────
_LIST_PATH = ROOT_DIR / "llm" / "list.json"
_MODEL_DEFAULTS: dict = {}
try:
    _list_data = json.loads(_LIST_PATH.read_text(encoding="utf-8"))
    _MODEL_DEFAULTS = _list_data.get("task_defaults", {})
    _CASCADE_FROM_LIST = [m["id"] for m in _list_data.get("models", [])]
except Exception:
    _CASCADE_FROM_LIST = []

# ── Logger ─────────────────────────────────────────────────────────────────────
logger = logging.getLogger("llm")
logger.setLevel(logging.DEBUG)
_fh = logging.FileHandler(LOG_LLM, encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_fh)


class LLMError(Exception):
    pass


class LLMClient:
    """
    OpenRouter client that implements the cascade from using_llm_rules.md:
    tries models from cheapest to most expensive until one succeeds.
    """

    def __init__(
        self,
        api_key: str = OPENROUTER_API_KEY,
        cascade: list[str] = None,
        max_retries: int = 2,
    ):
        self.api_key = api_key
        self.cascade = cascade or _CASCADE_FROM_LIST or LLM_CASCADE
        self.max_retries = max_retries
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/kilogrampaliwa/cv-maker",
            "X-Title": "CV Maker",
        })

    # ── Core call ──────────────────────────────────────────────────────────────

    def _call_model(
        self,
        model: str,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> str:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        logger.debug("Calling model=%s tokens_limit=%d", model, max_tokens)
        resp = self._session.post(OPENROUTER_BASE_URL, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()

        if "error" in data:
            raise LLMError(f"API error: {data['error']}")

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        logger.info(
            "model=%s prompt_tokens=%s completion_tokens=%s",
            model,
            usage.get("prompt_tokens", "?"),
            usage.get("completion_tokens", "?"),
        )
        return content

    def complete(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        start_from_model: int = 0,
    ) -> tuple[str, str]:
        """
        Attempt cascade of models.
        Returns (response_text, model_used).
        Raises LLMError if all models fail.
        """
        # Try preferred start and all models above it first, then wrap around to cheaper models
        indices = list(range(start_from_model, len(self.cascade))) + list(range(0, start_from_model))
        for i in indices:
            model = self.cascade[i]
            for attempt in range(self.max_retries):
                try:
                    result = self._call_model(model, messages, temperature, max_tokens)
                    logger.info("Success: model=%s cascade_index=%d", model, i)
                    return result, model
                except (requests.HTTPError, LLMError, KeyError) as exc:
                    logger.warning(
                        "model=%s attempt=%d/%d failed: %s",
                        model, attempt + 1, self.max_retries, exc,
                    )
                    if attempt < self.max_retries - 1:
                        time.sleep(2)

        raise LLMError("All cascade models failed.")

    def complete_for_task(
        self,
        task: str,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> tuple[str, str]:
        """
        Like complete(), but starts from the recommended model for a task type.
        task: key from llm/list.json task_defaults, e.g. 'offer_scoring', 'universal_cv'.
        Falls back to model index 0 if task not found.
        """
        preferred_model = _MODEL_DEFAULTS.get(task, "")
        start_idx = 0
        if preferred_model:
            try:
                start_idx = self.cascade.index(preferred_model)
            except ValueError:
                pass
        logger.debug("Task=%s → starting at cascade[%d]=%s", task, start_idx,
                     self.cascade[start_idx] if start_idx < len(self.cascade) else "?")
        return self.complete(messages, temperature=temperature, max_tokens=max_tokens,
                             start_from_model=start_idx)

    # ── Convenience: prompt from file ─────────────────────────────────────────

    def complete_with_prompt(
        self,
        prompt_file: str,
        user_content: str,
        variables: dict = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        task: str = None,
    ) -> tuple[str, str]:
        """
        Load system prompt from llm/prompts/<prompt_file>,
        optionally substitute {variables},
        append user_content as the user message.
        task: if provided, routes to the recommended model for this task type.
        Returns (response_text, model_used).
        """
        path = PROMPTS_DIR / prompt_file
        system_text = path.read_text(encoding="utf-8")
        if variables:
            for k, v in variables.items():
                system_text = system_text.replace(f"{{{k}}}", str(v))

        messages = [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_content},
        ]
        if task:
            return self.complete_for_task(task, messages, temperature=temperature, max_tokens=max_tokens)
        return self.complete(messages, temperature=temperature, max_tokens=max_tokens)

    # ── JSON output helper ─────────────────────────────────────────────────────

    def complete_json(
        self,
        messages: list[dict],
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> tuple[dict | list, str]:
        """
        Like complete(), but parses the response as JSON.
        Tries to strip markdown fences if present.
        Returns (parsed_object, model_used).
        """
        raw, model = self.complete(messages, temperature=temperature, max_tokens=max_tokens)
        text = raw.strip()
        # Strip markdown code fences
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        try:
            return json.loads(text), model
        except json.JSONDecodeError as exc:
            logger.error("JSON parse failed (model=%s): %s\nRaw: %s", model, exc, raw[:500])
            raise LLMError(f"JSON parse error: {exc}") from exc
