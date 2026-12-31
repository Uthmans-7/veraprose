"""Pluggable LLM provider adapters + safe zero-API offline deterministic cleaner."""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    default_model: str
    env_var: str | None
    default_base_url: str | None
    local: bool


PROVIDERS: dict[str, ProviderSpec] = {
    "local-clean": ProviderSpec(
        id="local-clean",
        label="Local Clean (100% Offline, No LLM)",
        default_model="deterministic-v1",
        env_var=None,
        default_base_url=None,
        local=True,
    ),
    "ollama": ProviderSpec(
        id="ollama",
        label="Ollama (Local LLM / GGUF)",
        default_model="gemma3:4b",
        env_var=None,
        default_base_url="http://localhost:11434",
        local=True,
    ),
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI (BYOK)",
        default_model="gpt-4o-mini",
        env_var="OPENAI_API_KEY",
        default_base_url="https://api.openai.com/v1",
        local=False,
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        label="Anthropic Claude (BYOK)",
        default_model="claude-sonnet-4-20250514",
        env_var="ANTHROPIC_API_KEY",
        default_base_url="https://api.anthropic.com",
        local=False,
    ),
    "gemini": ProviderSpec(
        id="gemini",
        label="Google Gemini (BYOK)",
        default_model="gemini-2.5-flash",
        env_var="GEMINI_API_KEY",
        default_base_url="https://generativelanguage.googleapis.com",
        local=False,
    ),
    "groq": ProviderSpec(
        id="groq",
        label="Groq (BYOK)",
        default_model="llama-3.3-70b-versatile",
        env_var="GROQ_API_KEY",
        default_base_url="https://api.groq.com/openai/v1",
        local=False,
    ),
    "openrouter": ProviderSpec(
        id="openrouter",
        label="OpenRouter (BYOK)",
        default_model="google/gemini-2.5-flash",
        env_var="OPENROUTER_API_KEY",
        default_base_url="https://openrouter.ai/api/v1",
        local=False,
    ),
    "openai-compatible": ProviderSpec(
        id="openai-compatible",
        label="OpenAI-Compatible (vLLM / LM Studio / DeepSeek)",
        default_model="local-model",
        env_var="OPENAI_COMPAT_API_KEY",
        default_base_url="http://localhost:8000/v1",
        local=True,
    ),
}


# Safe, meaning-preserving, grammar-safe deterministic cleanup rules for offline `local-clean` mode.
# Intentionally avoids aggressive blind synonym swaps that produce "word salad".
_OFFLINE_SAFE_SUBS: list[tuple[re.Pattern[str], str]] = [
    # Remove conversational chatbot residue at start/end of paragraphs
    (
        re.compile(
            r"^\s*(?:Great question!|Certainly!|Sure thing!|Of course!|Here(?:'s| is) (?:a|the)[^.\n]*:)\s*",
            re.IGNORECASE | re.MULTILINE,
        ),
        "",
    ),
    (
        re.compile(
            r"(?:\s*(?:Please\s+)?(?:I hope this helps!?|Let me know if you(?:'d| would) like[^.!?\n]*[.!?]?|Feel free to ask[^.!?\n]*[.!?]?))+\s*$",
            re.IGNORECASE | re.MULTILINE,
        ),
        "",
    ),
    # Trim throat-clearing wind-ups while preserving capitalization via callback later
    (
        re.compile(
            r"\b(?:In today'?s (?:(?:fast-paced|digital|modern|ever-evolving|rapidly changing|connected)[\s-]+){1,2}(?:world|landscape|era|age),\s*)",
            re.IGNORECASE,
        ),
        "",
    ),
    (
        re.compile(
            r"\b(?:It is (?:important|worth|crucial|essential) to note that\s+|It should be noted that\s+)",
            re.IGNORECASE,
        ),
        "",
    ),
    # Stacked qualifiers -> single qualifier
    (re.compile(r"\bcould potentially\b", re.IGNORECASE), "could"),
    (re.compile(r"\bmay possibly\b", re.IGNORECASE), "may"),
    (re.compile(r"\bmight perhaps\b", re.IGNORECASE), "might"),
    # Safe, idiomatic plain-English verb/phrase substitutions (grammar-preserving)
    (re.compile(r"\bdelve into\b", re.IGNORECASE), "examine"),
    (re.compile(r"\bdelves into\b", re.IGNORECASE), "examines"),
    (re.compile(r"\bdelving into\b", re.IGNORECASE), "examining"),
    (re.compile(r"\butilizes\b", re.IGNORECASE), "uses"),
    (re.compile(r"\butilize\b", re.IGNORECASE), "use"),
    (re.compile(r"\butilizing\b", re.IGNORECASE), "using"),
    (re.compile(r"\butilized\b", re.IGNORECASE), "used"),
    (re.compile(r"\bfacilitates the\b", re.IGNORECASE), "supports"),
    (re.compile(r"\bfacilitate the\b", re.IGNORECASE), "support"),
    (re.compile(r"\bserves as a\b", re.IGNORECASE), "is a"),
    (re.compile(r"\bserves as the\b", re.IGNORECASE), "is the"),
    (re.compile(r"\bplays a (?:crucial|vital|pivotal) role in\b", re.IGNORECASE), "is central to"),
    (re.compile(r"\bplay a (?:crucial|vital|pivotal) role in\b", re.IGNORECASE), "are central to"),
    (re.compile(r"\bstands as a testament to\b", re.IGNORECASE), "reflects"),
    (re.compile(r"\ba testament to\b", re.IGNORECASE), "evidence of"),
    (re.compile(r"\bcommences\b", re.IGNORECASE), "starts"),
    (re.compile(r"\bcommence\b", re.IGNORECASE), "start"),
    (re.compile(r"\bin order to\b", re.IGNORECASE), "to"),
    (re.compile(r"\bdue to the fact that\b", re.IGNORECASE), "because"),
    (re.compile(r"\bFurthermore,\s+", re.IGNORECASE), "Also, "),
    (re.compile(r"\bMoreover,\s+", re.IGNORECASE), ""),
    (re.compile(r"\bAdditionally,\s+", re.IGNORECASE), ""),
    (re.compile(r"\bIn conclusion,\s+", re.IGNORECASE), ""),
    # Curly quotes -> straight quotes
    (re.compile(r"[“”]"), '"'),
    (re.compile(r"[‘’]"), "'"),
]


def _preserve_case_sub(pattern: re.Pattern[str], replacement: str, text: str) -> str:
    if not replacement:
        pieces = []
        end = 0
        for match in pattern.finditer(text):
            pieces.append(text[end:match.start()])
            end = match.end()
            prefix = text[:match.start()].rstrip()
            # Only a deletion may expose a sentence start. Preserve mixed-case words.
            if (
                (not prefix or prefix.endswith((".", "!", "?")))
                and not prefix.lower().endswith(("et al.", "e.g.", "i.e."))
                and re.match(r"[a-z]+\b", text[end:])
            ):
                pieces.append(text[end].upper())
                end += 1
        return "".join([*pieces, text[end:]])

    def _repl(match: re.Match[str]) -> str:
        src = match.group(0)
        if src and src[0].isupper() and replacement[0].islower():
            return replacement[0].upper() + replacement[1:]
        return replacement

    return pattern.sub(_repl, text)


# Sentence-initial stock transitions that models keep even when told not to.
_STOCK_TRANSITION_RE = re.compile(
    r"(?:^|(?<=[.!?]\s))(?:Furthermore|Moreover|Additionally|In addition"
    r"|Consequently|As a result|Notably|Importantly|Ultimately|In conclusion),\s+",
    re.MULTILINE,
)


def strip_stock_transitions(text: str) -> str:
    """Remove stock transitions that open a sentence and recapitalize.

    Only a capitalized transition followed by a comma at a sentence start is
    removed; mid-sentence uses such as "; consequently," are left alone.
    """
    return _preserve_case_sub(_STOCK_TRANSITION_RE, "", text)


def run_local_clean(text: str) -> str:
    """Apply edits inside lines without guessing capitalization or reflowing lists."""
    lines = []
    for line in text.splitlines(keepends=True):
        content = line.strip(" \t\r\n")
        if not content:
            lines.append(line)
            continue
        start = line.index(content)
        out = content
        for pat, repl in _OFFLINE_SAFE_SUBS:
            out = _preserve_case_sub(pat, repl, out)
        lines.append(line[:start] + out + line[start + len(content):])
    return "".join(lines)


def list_providers() -> list[dict[str, Any]]:
    """Return metadata for all supported providers (never exposing secret values)."""
    rows = []
    for spec in PROVIDERS.values():
        rows.append(
            {
                "id": spec.id,
                "label": spec.label,
                "default_model": spec.default_model,
                "local": spec.local,
                "env_var": spec.env_var,
                "configured": True
                if spec.local
                else bool(spec.env_var and os.environ.get(spec.env_var)),
            }
        )
    return rows


def resolve_model(provider: str, model: str | None) -> str:
    spec = PROVIDERS.get(provider)
    if not spec:
        raise ValueError(
            f"Unsupported provider '{provider}'. Choose one of: {', '.join(PROVIDERS)}"
        )
    return model or spec.default_model


@contextmanager
def _provider_client(timeout: float):
    """Keep transport URLs, provider bodies and reflected headers out of exceptions."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            yield client
    except httpx.HTTPStatusError as error:
        raise RuntimeError(f"Provider returned HTTP {error.response.status_code}.") from None
    except Exception:  # noqa: BLE001 - sanitize transport and decoding failures at this boundary
        raise RuntimeError("Provider request or response failed.") from None


def call_llm(
    *,
    provider: str,
    system_prompt: str,
    user_prompt: str,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.7,
    timeout: float = 90.0,
) -> tuple[str, str]:
    """Call the configured LLM provider and return (response_text, resolved_model)."""
    spec = PROVIDERS.get(provider)
    if not spec:
        raise ValueError(
            f"Unsupported provider '{provider}'. Choose one of: {', '.join(PROVIDERS)}"
        )
    resolved_model = model or spec.default_model

    if provider == "local-clean":
        raise RuntimeError("local-clean does not invoke call_llm directly.")

    if provider == "ollama" and not base_url:
        base_url = os.environ.get("OLLAMA_HOST", "").strip()
        if base_url and "://" not in base_url:
            base_url = "http://" + base_url
    resolved_url = (base_url or spec.default_base_url or "").rstrip("/")

    resolved_key = api_key
    # Only the exact built-in destination can use server configuration.
    if not resolved_key and spec.env_var and resolved_url == spec.default_base_url:
        resolved_key = os.environ.get(spec.env_var)
    if not spec.local and not resolved_key:
        if resolved_url != spec.default_base_url:
            raise ValueError("Custom endpoints require an explicit API key.")
        raise ValueError(
            f"Provider '{provider}' requires an API key via --api-key or {spec.env_var}."
        )

    with _provider_client(timeout) as client:
        if provider == "ollama":
            resp = client.post(
                f"{resolved_url}/api/chat",
                json={
                    "model": resolved_model,
                    "stream": False,
                    "options": {"temperature": temperature},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["message"]["content"].strip(), resolved_model

        if provider == "anthropic":
            resp = client.post(
                f"{resolved_url}/v1/messages",
                headers={
                    "x-api-key": resolved_key or "",
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": resolved_model,
                    "max_tokens": 4096,
                    "temperature": temperature,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            blocks = [b["text"] for b in data.get("content", []) if b.get("type") == "text"]
            return "\n".join(blocks).strip(), resolved_model

        if provider == "gemini":
            resp = client.post(
                f"{resolved_url}/v1beta/models/{resolved_model}:generateContent",
                headers={"x-goog-api-key": resolved_key or ""},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": temperature},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
            return text, resolved_model

        # OpenAI, Groq, OpenRouter, and OpenAI-compatible endpoints
        headers = {"Content-Type": "application/json"}
        if resolved_key:
            headers["Authorization"] = f"Bearer {resolved_key}"
        resp = client.post(
            f"{resolved_url}/chat/completions",
            headers=headers,
            json={
                "model": resolved_model,
                "temperature": temperature,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip(), resolved_model
