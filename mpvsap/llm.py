"""Multi-provider, circuit-breaking Free-Tier LLM router."""

import os
import random
import re
import time
from typing import List, Optional, Tuple

from google import genai
from google.genai import types

from llm_config import (
    FREE_TIER_GEMINI_MODELS,
    HIGH_VOLUME_GEMINI_MODEL,
    OPENAI_COMPATIBLE_PROVIDERS,
    PRIMARY_GEMINI_MODEL,
    build_model_chain,
    collect_gemini_api_keys,
    is_llm_billing_or_auth_error,
)
from mpvsap.config import HTTP_SESSION


class _LLMTextResponse:
    """Normalized LLM response wrapper exposing .text across Gemini and OpenAI-compatible providers."""

    def __init__(self, text: str, provider: str = "gemini", model: str = ""):
        self.text = text
        self.provider = provider
        self.model = model


class _FallbackLLMClient:
    """Truthy sentinel client used when primary GEMINI_API_KEY is absent but secondary LLM providers or continuity mode are active."""
    pass


_DEPLETED_GEMINI_CLIENT_IDS = set()
_SECONDARY_GEMINI_CLIENTS_CACHE = {}
_OVERLOADED_GEMINI_MODELS = {}
_RATE_LIMITED_GEMINI_MODELS = {}
_UNAVAILABLE_GEMINI_MODELS = set()
LAST_USED_LLM_MODEL = ""


def _get_secondary_gemini_clients() -> List[Tuple[str, genai.Client]]:
    """Build cached genai.Client instances for any secondary/free-tier Gemini keys configured in the environment."""
    all_keys = collect_gemini_api_keys()
    extra_keys = all_keys[1:] if all_keys and all_keys[0][0] == "primary" else all_keys

    clients: List[Tuple[str, genai.Client]] = []
    for label, key_val in extra_keys:
        if key_val not in _SECONDARY_GEMINI_CLIENTS_CACHE:
            _SECONDARY_GEMINI_CLIENTS_CACHE[key_val] = genai.Client(api_key=key_val)
        clients.append((label, _SECONDARY_GEMINI_CLIENTS_CACHE[key_val]))
    return clients


def _call_openai_compatible_fallbacks(prompt: str) -> Tuple[Optional[_LLMTextResponse], Optional[Exception]]:
    """Fail over to any configured OpenAI-compatible cloud provider (Groq, OpenRouter, OpenAI) via HTTP_SESSION."""
    last_err: Optional[Exception] = None
    for provider_name, env_var, endpoint, models in OPENAI_COMPATIBLE_PROVIDERS:
        api_key = os.environ.get(env_var, "").strip()
        if not api_key:
            continue
        for m_id in models:
            try:
                print(f"Trying fallback LLM provider {provider_name} ({m_id})...")
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": m_id,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 3500,
                }
                resp = HTTP_SESSION.post(endpoint, headers=headers, json=payload, timeout=35)
                if resp.status_code != 200:
                    raise RuntimeError(f"{provider_name} HTTP {resp.status_code}: {resp.text[:240]}")
                data = resp.json()
                choices = data.get("choices") if isinstance(data, dict) else None
                if not choices or not isinstance(choices, list):
                    raise RuntimeError(f"{provider_name} returned empty choices payload.")
                content = ((choices[0].get("message") or {}).get("content") or "").strip()
                if not content:
                    raise RuntimeError(f"{provider_name} returned empty message content.")
                return _LLMTextResponse(content, provider=provider_name.lower(), model=m_id), None
            except Exception as exc:
                last_err = exc
                print(f"Fallback provider {provider_name} ({m_id}) failed: {exc}")
                continue
    return None, last_err


def gemini_generate_with_retry(client: genai.Client, model: str, prompt: str, max_retries: int = 3):
    """
    Multi-provider, cost-guarded LLM router:
    1. Protects against accidental Pro-tier credit drain by using Free-Tier Gemini + Gemma 4 models from llm_config.py.
    2. Trips an instant process-wide circuit breaker on HTTP 402 (depleted prepay credits) or invalid API keys (0s wasted sleep).
    3. Tracks per-process cooldowns for 404 (unavailable), 429 (rate-limited/daily-exhausted), and 503 (overloaded) models.
    4. Fails over across secondary/free-tier Gemini keys (GEMINI_API_KEY_FALLBACK / GEMINI_API_KEY_FREE) and OpenAI-compatible providers (Groq, OpenRouter, OpenAI).
    """
    model_fallback_chain = build_model_chain(model, FREE_TIER_GEMINI_MODELS)

    now_mono = time.monotonic()
    non_unavailable_chain = [m for m in model_fallback_chain if m not in _UNAVAILABLE_GEMINI_MODELS]
    active_chain = [
        m for m in non_unavailable_chain
        if _OVERLOADED_GEMINI_MODELS.get(m, 0.0) <= now_mono
        and _RATE_LIMITED_GEMINI_MODELS.get(m, 0.0) <= now_mono
    ]
    if not active_chain:
        active_chain = non_unavailable_chain if non_unavailable_chain else list(model_fallback_chain)

    gemini_clients: List[Tuple[str, genai.Client]] = []
    if client is not None and not isinstance(client, _FallbackLLMClient):
        gemini_clients.append(("primary", client))
    gemini_clients.extend(_get_secondary_gemini_clients())

    has_external_fallback = any(
        bool(os.environ.get(env_var, "").strip())
        for _, env_var, _, _ in OPENAI_COMPATIBLE_PROVIDERS
    )

    last_error: Optional[Exception] = None
    global LAST_USED_LLM_MODEL
    effective_retries = min(max_retries, 2) if len(active_chain) > 1 else max_retries

    for idx_client, (client_label, g_client) in enumerate(gemini_clients):
        if id(g_client) in _DEPLETED_GEMINI_CLIENT_IDS:
            continue

        has_more_providers = (idx_client < len(gemini_clients) - 1) or has_external_fallback
        outer_passes = 1 if has_more_providers else 2
        max_rpm_wait = 60.0
        client_aborted = False

        for outer_pass in range(outer_passes):
            for current_model in active_chain:
                for attempt in range(effective_retries):
                    try:
                        print(f"Trying Gemini [{client_label}] model: {current_model} (pass {outer_pass + 1}/{outer_passes})...")
                        gen_config = types.GenerateContentConfig(
                            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                            http_options=types.HttpOptions(timeout=60000),
                        )
                        response = g_client.models.generate_content(
                            model=current_model, contents=prompt, config=gen_config
                        )
                        LAST_USED_LLM_MODEL = current_model
                        return response
                    except Exception as e:
                        last_error = e
                        err_str = str(e)
                        err_upper = err_str.upper()

                        # 1. Immediate Circuit Breaker on HTTP 402 (depleted prepay credits) or invalid key
                        if is_llm_billing_or_auth_error(e):
                            print(
                                f"⚠️ Gemini [{client_label}] key billing/credits depleted or unauthorized "
                                f"(HTTP 402 / Auth). Tripping circuit breaker and failing over immediately..."
                            )
                            _DEPLETED_GEMINI_CLIENT_IDS.add(id(g_client))
                            client_aborted = True
                            break

                        # 2. Fast-skip retired or unavailable model IDs
                        if "404" in err_str or "NOT_FOUND" in err_upper or "NOT SUPPORTED" in err_upper:
                            _UNAVAILABLE_GEMINI_MODELS.add(current_model)
                            print(f"Model {current_model} unavailable (404). Switching to next model...")
                            break

                        is_quota_or_rate_limit = any(tok in err_upper for tok in ("429", "RESOURCE_EXHAUSTED", "QUOTA"))
                        is_transient = any(tok in err_upper for tok in ("503", "UNAVAILABLE", "HIGH DEMAND", "DEADLINE_EXCEEDED", "TIMEOUT"))

                        if is_quota_or_rate_limit:
                            match = re.search(r"retry in ([0-9\.]+)s", err_str, re.IGNORECASE)
                            wait_time = float(match.group(1)) if match else 25.0
                            if wait_time > max_rpm_wait:
                                max_rpm_wait = wait_time

                            if wait_time > 5.0:
                                cooldown_sec = 300.0 if ("PERDAY" in err_upper or "DAILY" in err_upper) else min(max(wait_time, 60.0), 300.0)
                                _RATE_LIMITED_GEMINI_MODELS[current_model] = time.monotonic() + cooldown_sec
                                print(f"Model {current_model} rate limited ({wait_time:.1f}s window, cooldown {cooldown_sec:.0f}s). Fast-switching to next model...")
                                break
                            else:
                                print(f"Gemini API short rate-limit wait ({wait_time:.1f}s). Retrying...")
                                time.sleep(wait_time + 0.5)
                        elif is_transient and attempt < effective_retries - 1:
                            wait_time = (2 ** attempt) + random.uniform(0, 1)
                            print(f"Gemini transient error on {current_model} (attempt {attempt + 1}/{effective_retries}). Retrying in {wait_time:.2f}s...")
                            time.sleep(wait_time)
                        else:
                            if is_transient:
                                _OVERLOADED_GEMINI_MODELS[current_model] = time.monotonic() + 120.0
                            print(f"Model {current_model} failed ({err_str[:140]}). Trying next fallback model...")
                            break

                if client_aborted:
                    break
            if client_aborted:
                break

            if outer_pass < outer_passes - 1:
                sleep_duration = min(max(max_rpm_wait + 2.0, 60.0), 75.0)
                print(f"⚠️ All Gemini models rate-limited (429 RPM cap). Waiting {sleep_duration:.1f}s for 1-minute window reset...")
                time.sleep(sleep_duration)

    # Secondary Cloud Inference Pool (Groq / OpenRouter / OpenAI)
    fb_resp, fb_err = _call_openai_compatible_fallbacks(prompt)
    if fb_resp is not None:
        LAST_USED_LLM_MODEL = f"{fb_resp.provider}:{fb_resp.model}"
        return fb_resp
    if fb_err is not None:
        last_error = fb_err

    raise RuntimeError(f"All configured LLM providers exhausted. Last error: {last_error}")


__all__ = [
    "FREE_TIER_GEMINI_MODELS",
    "HIGH_VOLUME_GEMINI_MODEL",
    "LAST_USED_LLM_MODEL",
    "PRIMARY_GEMINI_MODEL",
    "_DEPLETED_GEMINI_CLIENT_IDS",
    "_FallbackLLMClient",
    "_LLMTextResponse",
    "_OVERLOADED_GEMINI_MODELS",
    "_RATE_LIMITED_GEMINI_MODELS",
    "_SECONDARY_GEMINI_CLIENTS_CACHE",
    "_UNAVAILABLE_GEMINI_MODELS",
    "_call_openai_compatible_fallbacks",
    "_get_secondary_gemini_clients",
    "gemini_generate_with_retry",
    "is_llm_billing_or_auth_error",
]
