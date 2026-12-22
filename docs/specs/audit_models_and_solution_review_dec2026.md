# Audit & Walkthrough: Model Inventory, Gemini 4 Argon Status, and Solution Improvements (Dec 2026)

**Date:** December 6, 2026  
**Scope:** Full solution review across [`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py), [`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py), [`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py), [`logger.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/logger.py), [`dashboard/app/page.tsx`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/dashboard/app/page.tsx), [`.github/workflows/*.yml`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/.github/workflows/main.yml), and [`test_pipeline.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/test_pipeline.py).

---

## 1. Model Inventory Across the Solution

### Primary LLM Cascade (Google Gemini & Gemma via `google-genai`)
* **Content generation & Head-to-Head Auto-QA** ([`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py#L769-L784), [`generate_content`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py#L1766)):
  `gemini-3.8-flash` → `gemini-4-hydrogen` → `gemini-3.6-flash` → `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3-flash-preview` → `gemini-2.5-flash-lite` → `gemini-flash-latest` → `gemini-flash-lite-latest` → `gemma-4-31b-it` → `gemma-4-26b-a4b-it`.
* **High-volume metadata tasks** (`generate_youtube_localizations()`, `post_top_level_engagement_comment()`): Start at `gemini-3.5-flash-lite` and fail over through the same cascade.
* **Self-healing diagnostics** ([`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py#L182-L191)):
  `gemini-3.8-flash` → `gemini-4-hydrogen` → `gemini-3.6-flash` → `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-flash-latest` → `gemini-flash-lite-latest` → `gemma-4-31b-it`.
* **GitHub Issue Autonomous Coder Bot** ([`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py#L222-L230)):
  `gemini-3.8-flash` → `gemini-4-hydrogen` → `gemini-3.6-flash` → `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-flash-latest` → `gemini-flash-lite-latest`.

### Secondary OpenAI-Compatible Cloud Failover
* **Groq**: `openai/gpt-oss-120b` → `qwen/qwen3-32b` → `llama-3.3-70b-versatile` (used in [`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py#L704-L725); `self_heal.py` uses `llama-3.3-70b-versatile`).
* **OpenRouter**: `openrouter/free` → `meta-llama/llama-3.3-70b-instruct:free` → `google/gemma-3-27b-it:free` (`self_heal.py` uses `meta-llama/llama-3.3-70b-instruct:free`).
* **OpenAI**: `gpt-4o-mini`.
* **Zero-LLM Continuity Engine**: [`synthesize_extractive_wildlife_content()`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py#L1654-L1747) synthesizes scripts from Wikipedia + Europe PMC extracts if all cloud LLM providers fail.

### Speech / TTS & Computer Vision
* **Primary TTS**: Local CPU **Kokoro-82M ONNX** (`kokoro-v1.0.onnx` + `voices-v1.0.bin` via `kokoro-onnx==0.5.0`, voices `am_fenrir` in `solo` mode and `af_heart` + `am_fenrir` in `duo` mode).
* **Fallback TTS**: Microsoft **Edge-TTS** (`en-US-BrianNeural`, `en-US-AndrewNeural`).
* **Saliency / Crop CV**: OpenCV Sobel gradient energy (`find_video_salience_center()`) with Pillow `ImageFilter.FIND_EDGES` fallback (`find_image_salience_center()`).

---

## 2. Gemini 4 Argon Exit & Free-Tier Model Rationale

* **Gemini 4 Argon (`gemini-4-argon`)**: Released Oct 2026 as a paid-only frontier reasoning model; removed from Google AI Studio selection on **Dec 1, 2026** and scheduled for API shutdown/auto-redirect to `gemini-4-carbon` on **Dec 15, 2026**. Neither `gemini-4-argon`, `gemini-4-carbon`, nor `gemini-4-neon` is available on the Gemini API Free Tier.
* **Cost & Free-Tier Guardrail**: Adding `gemini-4-carbon` or `gemini-4-neon` to the automated CI fallback chain would either fail on free-tier keys or consume paid credits (`$3–$4` / 1M input, `$15–$20` / 1M output). Therefore, **`gemini-4-hydrogen`** (the free-tier-capable Gemini 4 workhorse) was promoted to #2 right after **`gemini-3.8-flash`**, and deprecated **`gemini-2.5-flash`** (deprecated Dec 1, 2026, routing to `gemini-3.5-flash-lite`) was removed from all default chains.

---

## 3. Solution Improvements Applied

1. **Model Modernization & 503 Overload Cooldown ([`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py), [`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py), [`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py)):**
   - Removed deprecated `gemini-2.5-flash` from default chains and promoted `gemini-4-hydrogen` to #2.
   - Added `_OVERLOADED_GEMINI_MODELS` 120s cooldown tracking and capped per-model transient retries to 2 when fallbacks exist so Pass 2 Auto-QA skips overloaded models immediately.
   - Added explicit 60s request timeout (`types.HttpOptions(timeout=60000)`) across `main.py`, `self_heal.py`, and `bot_agent.py`.
2. **Self-Healing Unified Diff & Syntax Guard ([`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py#L12-L49)):**
   - Fixed `apply_unified_diff()` which previously discarded `' '` context lines (corrupting surrounding lines on patch application) and added pre-write `compile(..., "main.py", "exec")` syntax validation.
3. **Bot Agent Security & Key Pooling ([`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py#L10-L72)):**
   - Added `_resolve_workspace_path()` to enforce repository root containment across `read_file()`, `write_file()`, and `list_dir()`.
   - Added multi-key Gemini failover (`GEMINI_API_KEY` comma-separated pool, `GEMINI_API_KEY_FALLBACK`, `GEMINI_API_KEY_FREE`).
4. **Long-Form QA Rubric, Deduplication & Telemetry Accuracy ([`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py), [`logger.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/logger.py), [`dashboard/app/page.tsx`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/dashboard/app/page.tsx)):**
   - Updated `evaluate_script_quality()` long-form rubric from legacy Shorts/historical criteria to wildlife documentary compilation criteria.
   - Extended `is_duplicate_topic()` and long-form `past_topics` entries to record and check `sub_topics` across all compilation segments.
   - Tracked real pipeline elapsed time (`render_time_seconds`), actual `llm_model` (`LAST_USED_LLM_MODEL`), and updated stale `af_sarah` / `Portal:Space` / `Gemini 2.5 Flash` defaults in `logger.py` and `dashboard/app/page.tsx`.
   - Cleaned up `segments.txt` in `run_daily_upload_pipeline_once()` `finally` block.
5. **CI Workflow Unbuffered Logging & Secrets ([`.github/workflows/*.yml`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/.github/workflows/main.yml)):**
   - Added `PYTHONUNBUFFERED: "1"` across all 4 workflows and added `GEMINI_API_KEY_FALLBACK` / `GEMINI_API_KEY_FREE` to `antigravity_bot.yml`.

---

## 4. Verification Output

```text
> python -m py_compile main.py maintenance_sync.py self_heal.py bot_agent.py logger.py safe_git_push.py test_pipeline.py; if ($?) { python -m unittest -v test_pipeline.py }

test_dec2026_model_hygiene_and_hardening (test_pipeline.TestPipeline.test_dec2026_model_hygiene_and_hardening)
Test 9: Verify Dec 2026 Model Modernization & Solution Hardening: ... ok
test_ffmpeg_concat_logic (test_pipeline.TestPipeline.test_ffmpeg_concat_logic)
Test 2: Verify long-form chunked rendering generates a properly formatted segments.txt ... ok
test_permanent_llm_resilience_and_telemetry_cap (test_pipeline.TestPipeline.test_permanent_llm_resilience_and_telemetry_cap)
Test 8: Verify Permanent CI/CD & LLM Resilience Architecture: ... ok
test_seamless_looping_logic (test_pipeline.TestPipeline.test_seamless_looping_logic)
Test 5: Verify seamless looping utilities: ... ok
test_threads_content_factory_enhancements (test_pipeline.TestPipeline.test_threads_content_factory_enhancements)
Test 7: Verify all 3 Phases of the @libknowsai AI Content Factory Upgrade: ... ok
test_top_level_comment_posting (test_pipeline.TestPipeline.test_top_level_comment_posting)
Test 3: Verify post_top_level_engagement_comment generates a question via Gemini ... ok
test_tournament_head_to_head_judging (test_pipeline.TestPipeline.test_tournament_head_to_head_judging)
Test 4: Verify evaluate_tournament_variants conducts a side-by-side head-to-head comparison ... ok
test_wildlife_species_ingestion_and_few_shot_scoring (test_pipeline.TestPipeline.test_wildlife_species_ingestion_and_few_shot_scoring)
Test 6: Verify MPVSAP 3.0 WildApex Shorts Wildlife & Bizarre Biology Refactoring: ... ok
test_youtube_preflight_fail (test_pipeline.TestPipeline.test_youtube_preflight_fail)
Test 1: Verify YouTube Auth Pre-flight Check fails fast on invalid_grant. ... ok

----------------------------------------------------------------------
Ran 9 tests in 2.305s

OK
```

- `dashboard/node_modules` is not installed locally (`tsc` skipped cleanly).
