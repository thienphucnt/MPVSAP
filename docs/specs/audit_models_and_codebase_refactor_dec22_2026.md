# Audit & Refactor Roadmap: AI Studio Free-Tier Models & Whole-Codebase Review (Dec 22, 2026)

**Date:** December 22, 2026  
**Source:** Live audit of signed-in Google AI Studio (`MPVSAP` Free Tier / `gen-lang-client-0492971623`), Playground catalog, and `aistudio.google.com/docs/*` (`models`, `deprecations`, `rate-limits`, `pricing`), plus full read-only review of the MPVSAP codebase.  
**Scope:** Centralized LLM config ([`llm_config.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/llm_config.py)), [`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py), [`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py), [`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py), [`maintenance_sync.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/maintenance_sync.py), [`safe_git_push.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/safe_git_push.py), [`logger.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/logger.py), [`dashboard/app/page.tsx`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/dashboard/app/page.tsx), [`.github/workflows/*.yml`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/.github/workflows/main.yml), and [`test_pipeline.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/test_pipeline.py).

---

## 1. Verified Google AI Studio Free-Tier Model Inventory (`MPVSAP`, Dec 22, 2026)

### Active Free-Tier Text-Out Models (~29,920 combined RPD)

| Priority | Display Name | Exact API Model ID | RPM | TPM | RPD | Notes / Status |
|---:|---|---|---:|---:|---:|---|
| 1 | Gemini Helium | `gemini-helium` | 5 | 250K | 20 | **NEW (Dec 18, 2026).** Free of charge on Free Tier. Promoted to primary. |
| 2 | Gemini 4 Hydrogen | `gemini-4-hydrogen` | 5 | 250K | 20 | Active (Nov 12, 2026). Free-tier Gemini 4 workhorse. |
| 3 | Gemini 3.8 Flash | `gemini-3.8-flash` | 5 | 250K | 20 | Stable (`gemini-flash-latest` alias points here). |
| 4 | Gemini 3.6 Flash | `gemini-3.6-flash` | 5 | 250K | 20 | Stable (Jul 21, 2026). |
| 5 | Gemini 3.5 Flash-Lite | `gemini-3.5-flash-lite` | 15 | 250K | 500 | Stable (`gemini-flash-lite-latest` alias points here). High-volume tier. |
| 6 | Gemini 3.1 Flash-Lite | `gemini-3.1-flash-lite` | 15 | 250K | 500 | **Scheduled shutdown: May 7, 2027** -> `gemini-3.5-flash-lite`. |
| 7 | Gemini 3 Flash | `gemini-3-flash-preview` | 5 | 250K | 20 | Preview (no GA ID). Recommended replacement: `gemini-3.6-flash`. |
| 8 | Gemini 2.5 Flash-Lite | `gemini-2.5-flash-lite` | 10 | 250K | 20 | Not deprecated; restricted to accounts with prior 2.5 usage (active on `MPVSAP`). |
| 9 | Rolling Flash Alias | `gemini-flash-latest` | — | — | — | Future-proof rolling alias -> `gemini-3.8-flash`. |
| 10 | Rolling Flash-Lite Alias | `gemini-flash-lite-latest` | — | — | — | Future-proof rolling alias -> `gemini-3.5-flash-lite`. |
| 11 | Gemma 4 31B IT | `gemma-4-31b-it` | 30 | 16K | 14.4K | Free Tier only (excluded from `AGENT_GEMINI_MODELS` due to 16K TPM). |
| 12 | Gemma 4 26B A4B IT | `gemma-4-26b-a4b-it` | 30 | 16K | 14.4K | Free Tier only (excluded from `AGENT_GEMINI_MODELS` due to 16K TPM). |

### Excluded Models (Paid-Only `0/0/0` or Shut Down)

- **Paid-only (`0/0/0` on Free Tier):** `gemini-4-neon`, `gemini-4-carbon`, `gemini-3.1-pro-preview`, all Nano Banana image models, `genie-4`, `gemini-omni-1.2-flash`, Lyria 4 / 3.5 / 3, Deep Research Pro Preview, Computer Use Preview.
- **Shut down / auto-rerouted:**
  - `gemini-4-argon` — shut down **Dec 15, 2026** (auto-routes to `gemini-4-carbon`).
  - `lyria-realtime-exp` — shut down **Dec 15, 2026** (no automatic rerouting; still shown in Rate Limit table as stale `15 RPM / 1.5K RPD`).
  - `gemini-2.5-flash` & `gemini-2.5-pro` — shut down **Dec 1, 2026** (auto-route to `gemini-3.5-flash-lite` and `gemini-3.8-flash`).
  - `gemini-2.0-flash`, `gemini-2.0-flash-001`, `gemini-2.0-flash-lite`, `gemini-2.0-flash-lite-001` — shut down **June 1, 2026**.
  - `gemini-3-pro-preview` — shut down **March 9, 2026** -> `gemini-3.1-pro-preview`.
  - `gemini-3.1-flash-lite-preview` — shut down **May 25, 2026** -> `gemini-3.1-flash-lite`.
  - `gemini-embedding-2-preview` — shut down **Nov 6, 2026** -> `gemini-embedding-2`.

### Other Notable Free-Tier Models (Reference Only — Not Wired Into Text Cascades)

| Category | Display Name | Exact API Model ID | RPM | TPM | RPD | Notes / Deprecation |
|---|---|---|---:|---:|---:|---|
| TTS | Gemini 3.8 Flash TTS | `gemini-3.8-flash-tts` | 3 | 10K | 10 | Active (Sep 22/23, 2026). |
| TTS | Gemini 3.8 Flash-Lite TTS | `gemini-3.8-flash-lite-tts` | 3 | 10K | 10 | Active; replacement for 3.1/2.5 Flash TTS. |
| TTS | Gemini 3.1 Flash TTS | `gemini-3.1-flash-tts-preview` | 3 | 10K | 10 | **Shutdown Jan 30, 2027** -> 3.8 TTS. |
| TTS | Gemini 2.5 Flash TTS | `gemini-2.5-flash-preview-tts` | 3 | 10K | 10 | **Shutdown Jan 30, 2027** -> 3.8 TTS. |
| Decisions | Gemini Decision 2 | `gemini-decision-2` | 200 | 50K | 10K | Active (Dec 15, 2026). |
| Decisions | Gemini Decision 1 | `gemini-decision-1` | 200 | 50K | 10K | Active (Nov 11, 2026). |
| Embeddings | Gemini Embedding 2 | `gemini-embedding-2` | 100 | 30K | 1K | Multimodal embeddings. |
| Embeddings | Gemini Embedding 1 | `gemini-embedding-001` | 100 | 30K | 1K | **Shutdown May 14, 2028** -> `gemini-embedding-2`. |
| Transcribe | Gemini Transcribe 1 | `gemini-transcribe-1` | 30 | 100K | 300 | Pre-recorded STT (Dec 10, 2026). |
| Transcribe | Gemini 3.5 Transcribe | `gemini-3.5-transcribe` | 3 | 10K | 25 | Previous-gen STT -> `gemini-transcribe-1`. |
| Live API | Gemini Live 1 | `gemini-live-1` | 5 | 65K | 20 | 5 concurrent sessions on Free Tier. |
| Live API | Gemini Live Duplex 1 | `gemini-live-duplex-1` | 5 | 65K | 5 | `v1beta`; 1 concurrent session. |
| Live API | Gemini 2.5 Flash Native Audio Dialog | `gemini-2.5-flash-native-audio-preview-12-2025` | Unlimited | 1M | Unlimited | **Shutdown Mar 31, 2027** -> `gemini-live-1`. |

*(Grounding with Google Search: `1.5K RPD` on Default / Gemini 2 / Gemini 2.5; `0 RPD` on Gemini 3 and newer.)*

---

## 2. Model & Failover Changes Applied in This Pass

1. **Created zero-dependency [`llm_config.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/llm_config.py)** (stdlib only, so `self_healing.yml`'s `pip install google-genai` works cleanly):
   - Single source of truth for `PRIMARY_GEMINI_MODEL` (`"gemini-helium"`), `HIGH_VOLUME_GEMINI_MODEL` (`"gemini-3.5-flash-lite"`), `FREE_TIER_GEMINI_MODELS` (12 models), `AGENT_GEMINI_MODELS` (9 tool-calling models excluding 16K-TPM Gemma 4), `EXCLUDED_PAID_OR_RETIRED_MODELS`, `OPENAI_COMPATIBLE_PROVIDERS`, and `GEMINI_KEY_ENV_VARS`.
   - Shared helpers: `collect_gemini_api_keys()`, `is_llm_billing_or_auth_error()`, and `build_model_chain()`.
2. **Updated [`main.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/main.py):**
   - Replaced duplicated hardcoded model/provider lists and billing detection with imports from `llm_config`. (Preserved `main.is_llm_billing_or_auth_error` export for tests.)
   - Added `_RATE_LIMITED_GEMINI_MODELS` (60s–300s cooldown on fast-switched 429s; 300s when `PERDAY`/`DAILY`) and `_UNAVAILABLE_GEMINI_MODELS` (404 / `NOT_FOUND` process skip cache) alongside `_OVERLOADED_GEMINI_MODELS` (120s 503 cooldown).
   - Promoted `generate_content()` and telemetry fallback to `PRIMARY_GEMINI_MODEL` (`"gemini-helium"`); routed comments & localizations through `HIGH_VOLUME_GEMINI_MODEL` (`"gemini-3.5-flash-lite"`).
3. **Updated [`self_heal.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/self_heal.py):**
   - Fixed the comma-separated `GEMINI_API_KEY` bug (previously passed raw comma-separated string to `genai.Client(api_key=api_key)`) by using `collect_gemini_api_keys()` and creating one clean client per `(key_label, active_key)`.
   - Uses `FREE_TIER_GEMINI_MODELS`, `is_llm_billing_or_auth_error()`, and iterates all models across every provider in `OPENAI_COMPATIBLE_PROVIDERS`.
   - Added `compile(fixed_code, "main.py", "exec")` syntax validation to the legacy full-file overwrite branch to match the unified diff branch.
4. **Updated [`bot_agent.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/bot_agent.py):**
   - Uses `AGENT_GEMINI_MODELS`, `collect_gemini_api_keys()`, and `is_llm_billing_or_auth_error()`.
   - Fast-skips immediately on `404` and on `429` windows `> 5.0s` (instead of sleeping 15–45s on one exhausted model while 8 other free-tier models are available); caps `503` retries to 1 short retry (`max_retries = 2`).
   - Updated the local pipeline fallback category parser to recognize `"superpowers"`, `"predators"`, `"parasites"`, and `"deep_sea"` alongside legacy `"space"`, `"history"`, and `"tech"`.
5. **Updated [`dashboard/app/page.tsx`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/dashboard/app/page.tsx#L380):**
   - Updated fallback diagnostic model label to `"Gemini Helium / 4 Hydrogen Cascade"`.
6. **Updated [`test_pipeline.py`](file:///C:/Users/Admin/Documents/antigravity/vibrant-hawking/test_pipeline.py):**
   - Test 8 now verifies 429 fast-switch cooldown (`gemini-helium` -> `gemini-4-hydrogen` cached skip) and resets all 3 cooldown caches.
   - Test 9 now validates `llm_config` constants, excluded paid/retired models, Gemma 4 exclusion from `AGENT_GEMINI_MODELS`, `collect_gemini_api_keys()` deduplication, 503 overload cooldown starting from `gemini-helium`, and 404 `_UNAVAILABLE_GEMINI_MODELS` caching.

---

## 3. Whole-Codebase Refactor Audit & Phased Roadmap (Proposed — Not Yet Executed)

Per `.agyrules` Rule 1 (**Audit First**), structural refactors beyond the centralized `llm_config.py` and failover fixes are **proposed below for approval** before modifying `main.py`'s module layout or cleaning tracked repository files.

### P0 — High-Impact Bug Fixes (Quick Wins, Low Risk)

| Area | File & Location | Issue | Proposed Fix |
|---|---|---|---|
| Edge-TTS & log encoding | `main.py:2597`, `main.py:4893` | Mojibake regex `r'[^\w\s\-\'\???]'` in `synthesize_speech_and_get_timestamps` and `???` in quota log line. | Replace with proper UTF-8 punctuation regex (e.g. `r"[^\w\s\-'’]"` ) and ASCII dash/em-dash. |
| Landscape B-roll scoring | `main.py:2927` | `download_single_pexels_video()` hardcodes `abs(w - 1080) + abs(h - 1920)` even when `orientation="landscape"`. | Target `(1920, 1080)` when `orientation == "landscape"` and `(1080, 1920)` for `"portrait"`. |
| Temp audio file leak | `main.py:2632-2633` | Raw `{clean_topic}.wav` is left behind after `master_tts_audio()` creates `{clean_topic}_mastered.wav`. | Unlink raw `{clean_topic}.wav` when `mastered_audio_path` succeeds. |
| Long-form empty guard & telemetry | `main.py:4852`, `4929`, `4948-4949` | `segments[0]` can raise `IndexError` if `segments == []`; long-form logs empty `search_keywords` and default `voice_actor`. | Guard `segments[0]` access and return/log actual `voice_actor` + combined `search_keywords` from long-form segments. |
| Legacy niche residue | `main.py:1945-1951`, `2655-2677` | WWI/WWII/Maginot Line/corporate prompt & `sanitize_search_query()` mappings left over from pre-WildApex niche. | Trim dead military/historical rewrite rules (or isolate legacy aliases cleanly). |
| Telemetry double-write & early exit | `maintenance_sync.py:368-370`, `396-401`, `434` | Early return when `video_entries` is empty skips persisting `added_runs_count`; `LOGS_FILE` is written twice (same path as `dash_data`); line 434 has a Python operator-precedence bug (`a and b if cond else True`). | Persist `added_runs_count` / `stats_updated_count` before early return, remove redundant second write, and fix line 434 conditional. |
| Silent merge overwrite risk | `safe_git_push.py:119` | `git merge origin/main --no-edit -X ours` silently drops remote JSON entries instead of invoking `resolve_git_conflicts()` / `merge_json_lists()`. | Drop `-X ours` on JSON state conflicts so union merge runs cleanly. |
| Dashboard status filter & oEmbed storm | `dashboard/app/page.tsx:622-651`, `687-691` | `statusFilter` ignores `CANCELLED`/`SKIPPED`; `useEffect` fires up to 100 client-side `HEAD` requests to YouTube oEmbed (CORS-blocked in browsers). | Add `CANCELLED`/`SKIPPED` filter branches; remove broken client-side oEmbed loop (rely on `maintenance_sync.py`). |
| Workflow patch & injection gaps | `.github/workflows/self_healing.yml`, `antigravity_bot.yml` | `self_healing.yml` never compiles/commits/PRs `self_heal.py`'s patch to `main.py`; `antigravity_bot.yml` interpolates `${{ github.event.comment.body }}` directly in shell (script injection risk) and lacks a commit/PR step. | Move event payload into `env:` vars in `antigravity_bot.yml`; add `py_compile` + PR/commit steps for both automation workflows. |

### P1 — Modularize the 5,019-Line `main.py` Monolith + Decouple `self_heal.py`

- **Prerequisite:** Refactor `self_heal.py` to detect the failing Python file from the traceback instead of hardcoding `main.py` and `MIN_ACCEPTABLE_LINES = 2800`.
- Split `main.py` into an `mpvsap/` package while keeping `main.py` as a thin CLI entrypoint + backward-compatible re-export facade:
  - `mpvsap/config.py` — `CATEGORIES`, `VideoFormatConfig`, theme colors, env vars
  - `mpvsap/llm.py` — circuit breaker, cooldown caches, OpenAI-compatible HTTP failover
  - `mpvsap/research.py` — Playwright scraper, Wikipedia API, Europe PMC synthesis
  - `mpvsap/content.py` — tournament prompts, Auto-QA judges, deduplication, extractive continuity
  - `mpvsap/audio.py` — Kokoro-82M ONNX, acoustic-valley alignment, Edge-TTS fallback, mastering
  - `mpvsap/media.py` — Pexels/Wikimedia fetchers, OpenCV salience crop, ASS generator, MoviePy/FFmpeg assembly, thumbnailer
  - `mpvsap/publishers.py` — YouTube/TikTok/FB/IG uploaders, localizations, engagement comments
- Deduplicate `ensure_kokoro_model_files()` (`main.py:2230`) vs `scripts/validate_kokoro.py` and `is_duplicate_topic()` (`main.py:1514`) vs `maintenance_sync.is_similar_entry()` (`maintenance_sync.py:10`).

### P2 — CI/CD & Dashboard Modularization

- Extract shared GitHub composite action `.github/actions/setup-pipeline/action.yml` to remove ~90 lines of duplicated setup steps between `main.yml` and `long_form.yml`.
- Split 1,322-line `dashboard/app/page.tsx` into `dashboard/app/types.ts` and `dashboard/app/components/*` (`TournamentSection`, `SelfHealingSection`, `BotMaintenanceSection`, `LegacyClipCard`, `AnalyticsCharts`, `HealthHeatmap`).
- Migrate deprecated `datetime.datetime.utcnow()` calls to timezone-aware `datetime.datetime.now(datetime.timezone.utc)`.

### P3 — Repository Hygiene & Git Sync

- Untrack `.gitignore`-covered scratch files accidentally committed (`failed_logs.txt`, `final_comment.md`, `bot_comment.md`, `match_block.txt`, `subtitles_5078.ass`).
- Move legacy root audit docs (`mpvsap_audit_report.md`, `mpvsap_day2_audit.md`, `mpvsap_rocket_audit.md`, `mpvsap_tournament_audit.md`, `WALKTHROUGH.md`) into `docs/specs/` per `.agyrules` Rule 2.
- Archive legacy pre-WildApex root PNGs (`nichefacts_*`, `cosmic_shorts_profile.png`, `youtube_space_banner.png`, `app_logo.png`).
- Remove duplicate `auth_provider_b.py` (keep `scripts/get_youtube_token.py`).
- Delete untracked local test `.wav`/`.mp4`/`.ass` artifacts in the repository root.
- **Git sync note:** Local edits from Dec 6 + Dec 22 remain uncommitted in the working tree, and local `dashboard/app/data/run_history.json` ends at Run #320 (`2026-11-27`). Run `git fetch` and reconcile remote telemetry before committing/pushing.

---

## 4. Verification Output

```text
> python -m py_compile llm_config.py main.py maintenance_sync.py self_heal.py bot_agent.py logger.py safe_git_push.py test_pipeline.py; if ($?) { python -m unittest -v test_pipeline.py }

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
Ran 9 tests in 2.076s

OK
```
