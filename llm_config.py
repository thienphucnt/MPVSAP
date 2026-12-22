"""
Centralized, zero-dependency AI Studio Free-Tier LLM configuration & helpers.

Constraint: Only Python standard library imports are permitted here because
`.github/workflows/self_healing.yml` installs only `google-genai`.

Model snapshot verified live against Google AI Studio (`MPVSAP` Free Tier)
on December 22, 2026.
"""

import os
import re
from typing import List, Optional, Sequence, Tuple

# Primary text-out models for WildApex Shorts & automated workflows
PRIMARY_GEMINI_MODEL = "gemini-helium"            # New (Dec 18, 2026): 5 RPM / 250K TPM / 20 RPD
HIGH_VOLUME_GEMINI_MODEL = "gemini-3.5-flash-lite"  # Stable high-RPD: 15 RPM / 250K TPM / 500 RPD

# Full Free-Tier Gemini + Gemma 4 cascade (~29,920 combined RPD on MPVSAP Free Tier)
FREE_TIER_GEMINI_MODELS: Tuple[str, ...] = (
    "gemini-helium",             # Dec 18, 2026 | 5 RPM / 250K TPM / 20 RPD
    "gemini-4-hydrogen",         # Nov 12, 2026 | 5 RPM / 250K TPM / 20 RPD
    "gemini-3.8-flash",          # Stable       | 5 RPM / 250K TPM / 20 RPD
    "gemini-3.6-flash",          # Stable       | 5 RPM / 250K TPM / 20 RPD
    "gemini-3.5-flash-lite",     # Stable       | 15 RPM / 250K TPM / 500 RPD
    "gemini-3.1-flash-lite",     # Scheduled shutdown May 7, 2027 | 15 RPM / 250K TPM / 500 RPD
    "gemini-3-flash-preview",    # Preview (rec: gemini-3.6-flash) | 5 RPM / 250K TPM / 20 RPD
    "gemini-2.5-flash-lite",     # Active for prior 2.5 users | 10 RPM / 250K TPM / 20 RPD
    "gemini-flash-latest",       # Rolling alias -> gemini-3.8-flash
    "gemini-flash-lite-latest",  # Rolling alias -> gemini-3.5-flash-lite
    "gemma-4-31b-it",            # Free Tier only | 30 RPM / 16K TPM / 14.4K RPD
    "gemma-4-26b-a4b-it",        # Free Tier only | 30 RPM / 16K TPM / 14.4K RPD
)

# Tool-calling agent cascade (excludes 16K-TPM Gemma 4 models for multi-turn function calling)
AGENT_GEMINI_MODELS: Tuple[str, ...] = (
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash-preview",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
)

# Models strictly excluded from automated Free-Tier cascades (paid-only 0/0/0 or shut down)
EXCLUDED_PAID_OR_RETIRED_MODELS: Tuple[str, ...] = (
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemini-4-argon",
    "gemini-3.1-pro-preview",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
)

# Secondary OpenAI-compatible cloud failover providers: (name, env_var, endpoint, models)
OPENAI_COMPATIBLE_PROVIDERS: Tuple[Tuple[str, str, str, Tuple[str, ...]], ...] = (
    (
        "Groq",
        "GROQ_API_KEY",
        "https://api.groq.com/openai/v1/chat/completions",
        ("openai/gpt-oss-120b", "qwen/qwen3-32b", "llama-3.3-70b-versatile"),
    ),
    (
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1/chat/completions",
        ("openrouter/free", "meta-llama/llama-3.3-70b-instruct:free", "google/gemma-3-27b-it:free"),
    ),
    (
        "OpenAI",
        "OPENAI_API_KEY",
        "https://api.openai.com/v1/chat/completions",
        ("gpt-4o-mini",),
    ),
)

GEMINI_KEY_ENV_VARS: Tuple[str, ...] = (
    "GEMINI_API_KEY_FALLBACK",
    "GEMINI_API_KEY_FREE",
    "GEMINI_API_KEY_2",
)


def collect_gemini_api_keys(primary_raw: Optional[str] = None) -> List[Tuple[str, str]]:
    """
    Collect and deduplicate configured Gemini API keys as (label, api_key) tuples.
    Supports comma-separated pooling inside GEMINI_API_KEY plus GEMINI_KEY_ENV_VARS.
    """
    raw_primary = os.environ.get("GEMINI_API_KEY", "") if primary_raw is None else primary_raw
    keys: List[Tuple[str, str]] = []
    seen = set()

    primary_parts = [part.strip() for part in (raw_primary or "").split(",") if part.strip()]
    for idx, part in enumerate(primary_parts, start=1):
        if part in seen:
            continue
        seen.add(part)
        label = "primary" if idx == 1 else f"gemini-pool-{idx}"
        keys.append((label, part))

    for env_name in GEMINI_KEY_ENV_VARS:
        val = os.environ.get(env_name, "").strip()
        if val and val not in seen:
            seen.add(val)
            keys.append((env_name.lower(), val))

    return keys


def is_llm_billing_or_auth_error(err: Exception) -> bool:
    """Detect fatal project-wide billing/credit depletion (HTTP 402) or invalid API keys that cannot be resolved by retrying models."""
    msg = str(err)
    msg_upper = msg.upper()
    if re.search(r"\b402\b", msg) or "'CODE': 402" in msg_upper or '"CODE": 402' in msg_upper:
        return True
    fatal_phrases = (
        "PREPAYMENT CREDITS ARE DEPLETED",
        "CREDITS ARE DEPLETED",
        "AI.GOOGLE.DEV/GEMINI-API/DOCS/BILLING",
        "BILLING ACCOUNT",
        "API_KEY_INVALID",
        "API KEY NOT VALID",
        "PERMISSION_DENIED",
    )
    return any(p in msg_upper for p in fatal_phrases)


def build_model_chain(
    requested_model: Optional[str],
    base_chain: Sequence[str] = FREE_TIER_GEMINI_MODELS,
) -> List[str]:
    """Build an ordered fallback chain honoring the requested starting model."""
    chain = list(base_chain)
    if requested_model and "pro" in requested_model.lower():
        return [requested_model] + [m for m in chain if m != requested_model]
    if requested_model in chain:
        start_idx = chain.index(requested_model)
        return chain[start_idx:] + chain[:start_idx]
    if requested_model:
        return [requested_model] + chain
    return chain
