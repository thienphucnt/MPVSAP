import os
import re
import sys
import time
import random
from pathlib import Path
from google import genai
from google.genai import types
from llm_config import (
    FREE_TIER_GEMINI_MODELS,
    OPENAI_COMPATIBLE_PROVIDERS,
    collect_gemini_api_keys,
    is_llm_billing_or_auth_error,
)

_TRACEBACK_FILE_PATTERN = re.compile(
    r'File "[^"]*?[/\\]((?:mpvsap[/\\][A-Za-z0-9_]+|main|logger|maintenance_sync|llm_config|safe_git_push|bot_agent)\.py)"'
)


def detect_target_source_file(log_text: str) -> Path:
    """Detect the failing repository Python module from a traceback, defaulting to main.py."""
    matches = _TRACEBACK_FILE_PATTERN.findall(log_text or "")
    for rel in reversed(matches):
        candidate = Path(rel.replace("\\", "/"))
        if candidate.exists():
            return candidate
    return Path("main.py")


def apply_unified_diff(original_lines, diff_text):
    """Apply a unified diff to a list of lines, returning the patched lines."""
    patched = list(original_lines)
    hunk_pattern = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
    diff_lines = diff_text.splitlines()

    if not list(hunk_pattern.finditer(diff_text)):
        return None

    changes = []
    i = 0
    while i < len(diff_lines):
        line = diff_lines[i]
        m = hunk_pattern.match(line)
        if m:
            src_start = int(m.group(1)) - 1
            src_len = int(m.group(2) if m.group(2) else "1")
            added = []
            i += 1
            while i < len(diff_lines):
                dl = diff_lines[i]
                if dl.startswith("@@") or dl.startswith("--- ") or dl.startswith("+++ "):
                    break
                if dl.startswith("+") or dl.startswith(" "):
                    added.append(dl[1:] + "\n")
                elif dl.startswith("-") or dl.startswith("\\ No newline"):
                    pass
                else:
                    added.append(dl + "\n")
                i += 1
            changes.append((src_start, src_len, added))
        else:
            i += 1

    for src_start, src_len, added in reversed(changes):
        patched[src_start:src_start + src_len] = added

    return patched


AUTHENTICATION_ERRORS = [
    r"invalid_grant",
    r"Token expired or revoked",
    r"YouTube OAuth Pre-flight Check FAILED",
    r"google\.auth\.exceptions\.RefreshError",
    r"AuthError",
    r"API_KEY_INVALID",
    r"API key not valid",
]

BILLING_ERRORS = [
    r"402 RESOURCE_EXHAUSTED",
    r"'code':\s*402",
    r'"code":\s*402',
    r"prepayment credits are depleted",
    r"ai\.google\.dev/gemini-api/docs/billing",
]

ENVIRONMENT_ERRORS = [
    r"429 RESOURCE_EXHAUSTED",
    r"All configured LLM providers exhausted",
    r"Quota exceeded",
    r"No space left on device",
    r"ENOSPC",
    r"503 UNAVAILABLE",
]


def classify_log_deterministically(log_text: str):
    """Pre-flight deterministic log classifier to detect non-code environment/billing/auth errors."""
    for pattern in BILLING_ERRORS:
        if re.search(pattern, log_text, re.IGNORECASE):
            return (
                "STATUS: ENVIRONMENT_BILLING_DEPLETED\n"
                "EXPLANATION: Google AI Studio prepaid credits on GEMINI_API_KEY are depleted (HTTP 402). "
                "Generate a free-tier API key in a new unbilled AI Studio project (https://aistudio.google.com/apikey) "
                "or top up billing at https://ai.studio/projects, then update GEMINI_API_KEY in GitHub Secrets. "
                "No code modification can resolve external API billing depletion."
            )
    for pattern in AUTHENTICATION_ERRORS:
        if re.search(pattern, log_text, re.IGNORECASE):
            return (
                "STATUS: ENVIRONMENT_AUTH_EXPIRED\n"
                "EXPLANATION: OAuth or API credential is expired, invalid, or revoked. "
                "Manual credential rotation is required. No code modification can fix expired credentials."
            )
    for pattern in ENVIRONMENT_ERRORS:
        if re.search(pattern, log_text, re.IGNORECASE):
            return (
                "STATUS: TRANSIENT_INFRASTRUCTURE\n"
                "EXPLANATION: Runner resource quota, upstream API rate limit, or disk space is exhausted. "
                "No code modification can resolve transient infrastructure or quota limits."
            )
    return None


def main():
    print("Starting AI Self-Healing Diagnostic script...")
    candidate_keys = collect_gemini_api_keys()
    if not candidate_keys:
        print("Error: GEMINI_API_KEY environment variable is not set.")
        sys.exit(1)

    log_path = Path("failed_logs.txt")
    if not log_path.exists():
        print(f"Error: Log file '{log_path}' not found. Nothing to diagnose.")
        sys.exit(1)

    log_content = log_path.read_text(encoding="utf-8", errors="ignore")

    deterministic_result = classify_log_deterministically(log_content)
    if deterministic_result:
        print("\n--- DETERMINISTIC PRE-FLIGHT DIAGNOSIS ---")
        print(deterministic_result)
        print("\nSkipping LLM code modification loop as error is non-code environmental/auth.")
        sys.exit(0)

    target_path = detect_target_source_file(log_content)
    if not target_path.exists():
        print(f"Error: Target source file '{target_path}' not found.")
        sys.exit(1)

    target_rel = target_path.as_posix()
    code_content = target_path.read_text(encoding="utf-8", errors="ignore")
    original_line_count = len(code_content.splitlines())
    MIN_ACCEPTABLE_LINES = max(20, int(original_line_count * 0.85))
    print(f"Target file: {target_rel} ({original_line_count} lines). Min acceptable after fix: {MIN_ACCEPTABLE_LINES} lines.")

    log_lines = log_content.splitlines()
    if len(log_lines) > 200:
        log_content = "\n".join(log_lines[-200:])
        print("Trimmed log content to last 200 lines.")

    prompt = (
        "You are an expert self-healing software engineer fixing a failing automated video pipeline.\n\n"
        f"Target source file detected from traceback: `{target_rel}`\n\n"
        "Here is the FAILED run log (last 200 lines):\n"
        "==================================================\n"
        f"{log_content}\n"
        "==================================================\n\n"
        "Instructions:\n"
        "1. Analyze the logs to determine the EXACT cause of the failure.\n"
        "2. Classify the error into one of two statuses:\n"
        "   - 'STATUS: TRANSIENT' - The failure was caused by a temporary network timeout, a 503 "
        "Service Unavailable, a 429 Rate Limit, a temporary third-party API outage, or any issue "
        "that does not require code changes to fix. In this case, do NOT provide any code.\n"
        "   - 'STATUS: FIXED' - The failure was caused by a code bug. You MUST output ONLY a "
        "minimal unified diff patch targeting the specific lines that need changing. Do NOT output "
        "the entire file. Outputting the full file causes catastrophic truncation.\n"
        "3. The diff must be in standard unified diff format:\n"
        f"   --- a/{target_rel}\n"
        f"   +++ b/{target_rel}\n"
        "   @@ -LINE,COUNT +LINE,COUNT @@\n"
        "   -removed lines\n"
        "   +added lines\n"
        "4. Output format:\n\n"
        "STATUS: <TRANSIENT or FIXED>\n"
        "EXPLANATION: <Short explanation of what went wrong and how you solved it>\n"
        "DIFF:\n"
        "```diff\n"
        "# Include ONLY if STATUS is FIXED. Minimal targeted diff only.\n"
        "```"
    )

    print("Sending diagnosis request to LLM...")

    model_fallback_chain = list(FREE_TIER_GEMINI_MODELS)
    max_retries = 3
    response = None
    last_error = None

    for key_idx, (key_label, active_key) in enumerate(candidate_keys):
        active_client = genai.Client(api_key=active_key)
        key_depleted = False
        for current_model in model_fallback_chain:
            success = False
            for attempt in range(max_retries):
                try:
                    print(f"Attempting diagnosis using model: {current_model} (key #{key_idx + 1}: {key_label})...")
                    gen_config = types.GenerateContentConfig(
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                        http_options=types.HttpOptions(timeout=60000),
                    )
                    response = active_client.models.generate_content(
                        model=current_model,
                        contents=prompt,
                        config=gen_config
                    )
                    success = True
                    break
                except Exception as e:
                    last_error = e
                    err_s = str(e)
                    err_u = err_s.upper()
                    if is_llm_billing_or_auth_error(e):
                        print(f"Gemini key #{key_idx + 1} ({key_label}) billing depleted or invalid (402/Auth). Skipping remaining models on this key...")
                        key_depleted = True
                        break
                    if "404" in err_s or "NOT_FOUND" in err_u:
                        print(f"Model {current_model} unavailable (404). Trying next model...")
                        break

                    is_quota_or_rate_limit = any(err in err_u for err in ["429", "RESOURCE_EXHAUSTED", "QUOTA"])
                    is_transient = any(err in err_u for err in ["503", "UNAVAILABLE", "HIGH DEMAND"])

                    if is_quota_or_rate_limit:
                        print(f"Model {current_model} quota exceeded. Trying next fallback...")
                        break

                    if is_transient and attempt < max_retries - 1:
                        wait_time = (2 ** attempt) + random.uniform(0, 1)
                        print(f"Gemini API busy on {current_model} (attempt {attempt + 1}/{max_retries}). Retrying in {wait_time:.2f}s: {e}")
                        time.sleep(wait_time)
                    else:
                        break
            if success or key_depleted:
                break
        if response is not None:
            break

    if response is None:
        import json as _json
        import urllib.request as _urlreq
        for prov_name, env_var, endpoint, models in OPENAI_COMPATIBLE_PROVIDERS:
            pkey = os.environ.get(env_var, "").strip()
            if not pkey:
                continue
            for m_id in models:
                try:
                    req_body = _json.dumps({
                        "model": m_id,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    }).encode("utf-8")
                    req = _urlreq.Request(
                        endpoint,
                        data=req_body,
                        headers={"Authorization": f"Bearer {pkey}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with _urlreq.urlopen(req, timeout=30) as r:
                        payload_resp = _json.loads(r.read().decode("utf-8"))
                        txt = payload_resp["choices"][0]["message"]["content"]
                        response = type("_Resp", (), {"text": txt})()
                        print(f"Diagnosis completed via {prov_name} ({m_id}).")
                        break
                except Exception as fb_e:
                    last_error = fb_e
            if response is not None:
                break

    if response is None:
        print(
            f"Notice: AI Self-Healing skipped LLM code patching because all configured LLM APIs are currently unavailable "
            f"(Last error: {last_error}). Exiting cleanly to avoid cascading false-failure alerts."
        )
        sys.exit(0)

    analysis = response.text.strip()
    print("Received diagnosis from LLM.")

    status_match = re.search(r"^STATUS:\s*(TRANSIENT|FIXED)", analysis, re.MULTILINE | re.IGNORECASE)
    explanation_match = re.search(r"^EXPLANATION:\s*(.+)$", analysis, re.MULTILINE | re.IGNORECASE)

    if not status_match:
        print("Error: Could not parse STATUS from LLM response.")
        print("LLM response was:\n", analysis)
        sys.exit(1)

    status = status_match.group(1).upper()
    explanation = explanation_match.group(1) if explanation_match else "No explanation provided."

    print(f"Parsed Status: {status}")
    print(f"Explanation: {explanation}")

    if status == "FIXED":
        diff_block_match = re.search(r"```diff\s*(.*?)\s*```", analysis, re.DOTALL | re.IGNORECASE)
        python_block_match = re.search(r"```python\s*(.*?)\s*```", analysis, re.DOTALL | re.IGNORECASE)

        if diff_block_match:
            diff_text = diff_block_match.group(1).strip()
            original_lines = code_content.splitlines(keepends=True)
            patched = apply_unified_diff(original_lines, diff_text)

            if patched is None:
                print("SAFETY ABORT: Diff parsing failed (no valid @@ hunks found). No changes applied.")
                sys.exit(0)

            patched_line_count = len(patched)
            if patched_line_count < MIN_ACCEPTABLE_LINES:
                print(
                    f"SAFETY ABORT: Diff application resulted in only {patched_line_count} lines "
                    f"(minimum required: {MIN_ACCEPTABLE_LINES}). Refusing to apply patch."
                )
                sys.exit(0)

            patched_source = "".join(patched)
            try:
                compile(patched_source, target_rel, "exec")
            except SyntaxError as syn_err:
                print(
                    f"SAFETY ABORT: Patched {target_rel} failed Python syntax check ({syn_err}). "
                    "Refusing to apply patch."
                )
                sys.exit(0)

            target_path.write_text(patched_source, encoding="utf-8")
            print(f"Applied diff patch to {target_rel}. New line count: {patched_line_count}")
            sys.exit(0)

        elif python_block_match:
            fixed_code = python_block_match.group(1).strip()
            fixed_line_count = len(fixed_code.splitlines())
            print(f"WARNING: LLM returned a full python code block ({fixed_line_count} lines).")

            if fixed_line_count < MIN_ACCEPTABLE_LINES:
                print(
                    f"SAFETY ABORT: Generated code has only {fixed_line_count} lines "
                    f"(minimum required: {MIN_ACCEPTABLE_LINES}). Refusing to overwrite {target_rel}."
                )
                sys.exit(0)

            try:
                compile(fixed_code, target_rel, "exec")
            except SyntaxError as syn_err:
                print(
                    f"SAFETY ABORT: Full-file {target_rel} failed Python syntax check ({syn_err}). "
                    f"Refusing to overwrite {target_rel}."
                )
                sys.exit(0)

            target_path.write_text(fixed_code, encoding="utf-8")
            print(f"Overwrote {target_rel} with LLM-provided full code ({fixed_line_count} lines).")
            sys.exit(0)

        else:
            print("Error: STATUS was FIXED but no ```diff or ```python code block found in LLM response.")
            sys.exit(1)

    elif status == "TRANSIENT":
        print("No code changes needed. Transient error handled successfully.")
        sys.exit(0)

    else:
        print(f"Error: Unknown status '{status}' returned by LLM.")
        sys.exit(1)


if __name__ == "__main__":
    main()
