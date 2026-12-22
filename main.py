"""
MPVSAP WildApex Shorts — Thin Pipeline Orchestrator & Backward-Compatible Facade.

All heavy domain logic lives inside the modular `mpvsap/` package:
  - mpvsap.config     : Constants, categories, UTC helpers, metadata & deduplication
  - mpvsap.llm        : Multi-provider Free-Tier LLM router & circuit breakers
  - mpvsap.research   : Playwright, Wikipedia API & Europe PMC source ingestion
  - mpvsap.content    : Multi-variant tournament, Auto-QA judges & continuity engine
  - mpvsap.audio      : Kokoro-82M ONNX TTS, acoustic alignment & mastering
  - mpvsap.media      : Pexels/Wikimedia fetchers, ASS/SRT subtitles, MoviePy & thumbnails
  - mpvsap.publishers : YouTube, TikTok, Facebook & Instagram publishers + sync
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from google import genai
from google.oauth2.credentials import Credentials

from mpvsap import audio as _audio_mod
from mpvsap import content as _content_mod
from mpvsap import llm as _llm_mod
from mpvsap import media as _media_mod
from mpvsap.audio import (
    align_clause_words_to_acoustic_valleys,
    calculate_kokoro_native_phoneme_timestamps,
    ensure_kokoro_model_files,
    generate_audio_and_subtitles,
    get_syllable_count,
    master_tts_audio,
    sanitize_script_for_tts,
    synthesize_kokoro_audio_and_timestamps,
    synthesize_speech_and_get_timestamps,
    trim_trailing_silence,
)
from mpvsap.config import (
    CATEGORIES,
    CATEGORY_ANGLE_POOLS,
    HTTP_SESSION,
    LEGACY_CATEGORY_ALIASES,
    WATERMARK_HANDLE,
    WEBHOOK_URL,
    WIKIMEDIA_HEADERS,
    VideoFormatConfig,
    fetch_trending_category_keywords,
    get_category_info,
    get_ffmpeg_binary,
    get_rotating_category,
    get_theme_colors,
    is_duplicate_topic,
    is_power_word,
    is_similar_entry,
    normalize_topic_text,
    resolve_category_name,
    sanitize_metadata,
    send_webhook_notification,
    utc_iso,
    utc_now,
)
from mpvsap.content import (
    _build_extractive_species_segment,
    evaluate_script_quality,
    evaluate_tournament_variants,
    generate_content,
    get_run_score,
    sanitize_script_opening,
    synthesize_extractive_wildlife_content,
)
from mpvsap.llm import (
    FREE_TIER_GEMINI_MODELS,
    HIGH_VOLUME_GEMINI_MODEL,
    PRIMARY_GEMINI_MODEL,
    _DEPLETED_GEMINI_CLIENT_IDS,
    _FallbackLLMClient,
    _LLMTextResponse,
    _OVERLOADED_GEMINI_MODELS,
    _RATE_LIMITED_GEMINI_MODELS,
    _SECONDARY_GEMINI_CLIENTS_CACHE,
    _UNAVAILABLE_GEMINI_MODELS,
    _call_openai_compatible_fallbacks,
    _get_secondary_gemini_clients,
    gemini_generate_with_retry,
    is_llm_billing_or_auth_error,
)
from mpvsap.media import (
    assemble_video,
    create_progress_bar_clip,
    download_font,
    download_pexels_image,
    download_pexels_videos,
    download_single_pexels_video,
    download_wikimedia_image,
    find_image_salience_center,
    find_video_salience_center,
    format_ass_time,
    generate_ass_file,
    generate_srt_file,
    generate_thumbnail,
    get_or_create_cta_asset,
    make_image_video_clip,
    prepare_aspect_cropped_clip,
    register_font_linux,
    render_long_form_segments_and_concat,
    safe_moviepy_resize,
    safe_moviepy_resizer,
    sanitize_search_query,
    search_wikimedia_image,
    select_mood_matched_music,
    verify_rendered_video_visuals,
)
from mpvsap.publishers import (
    AuthError,
    generate_social_distribution_posts,
    generate_youtube_localizations,
    post_top_level_engagement_comment,
    sync_topics_from_youtube,
    upload_to_facebook,
    upload_to_instagram,
    upload_to_tiktok,
    upload_to_youtube,
    verify_youtube_auth,
)
from mpvsap.research import (
    fetch_europepmc_scientific_facts,
    fetch_playwright_scraped_source_text,
    fetch_wikipedia_source_text,
    prioritize_biological_extract_sections,
)

ACTIVE_PIPELINE_CATEGORY = "Bizarre Biological Superpowers"


def run_daily_upload_pipeline_once() -> None:
    global ACTIVE_PIPELINE_CATEGORY
    pipeline_start_ts = time.monotonic()
    print("Starting automated video generation pipeline...")

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()

    if not pexels_key:
        print("CRITICAL: PEXELS_API_KEY is required.")
        sys.exit(1)

    primary_gemini_key = gemini_key.split(",")[0].strip() if gemini_key else ""
    if primary_gemini_key:
        client = genai.Client(api_key=primary_gemini_key)
    else:
        print("Notice: Primary GEMINI_API_KEY not set; using secondary LLM pool / Encyclopedia Continuity Engine.")
        client = _FallbackLLMClient()

    parser = argparse.ArgumentParser(description="Automated video generation pipeline")
    parser.add_argument(
        "--category",
        choices=["superpowers", "predators", "parasites", "deep_sea", "space", "history", "tech"],
        help="Force script category selection"
    )
    parser.add_argument("--format", choices=["short", "long"], default="short", help="Format of video to generate")
    parser.add_argument("--voice-mode", choices=["solo", "duo"], default="solo", help="TTS voice mode: solo (am_fenrir) or duo (af_heart hook + am_fenrir breakdown)")
    parser.add_argument("--dry-run", action="store_true", help="Perform content generation and TTS without video rendering")
    parser.add_argument("--no-upload", action="store_true", help="Render video to project folder without uploading to social platforms")
    parser.add_argument("--output", type=str, default="generated_short.mp4", help="Output filename for rendered video")
    args = parser.parse_args()

    if args.category:
        category = resolve_category_name(args.category)
        print(f"CLI Override: selected category '{category}'")
    else:
        category = get_rotating_category()
    ACTIVE_PIPELINE_CATEGORY = category

    past_topics_path = Path("past_topics.json")
    past_topics = []
    if past_topics_path.exists():
        try:
            with open(past_topics_path, "r", encoding="utf-8") as f:
                past_topics = json.load(f)
        except Exception as e:
            print("Failed to load past topics:", e)

    youtube_client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    youtube_client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    youtube_refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN")

    verified_youtube_creds = None
    if not args.dry_run and not args.no_upload:
        try:
            print("\n--- STAGE 0: YOUTUBE OAUTH PRE-FLIGHT AUTH CHECK ---")
            verified_youtube_creds = verify_youtube_auth(
                youtube_client_id, youtube_client_secret, youtube_refresh_token
            )
        except AuthError as auth_err:
            print(f"\nCRITICAL PRE-FLIGHT AUTH FAILURE: {auth_err}")
            print("Aborting pipeline execution to save Gemini API quota and compute resources.")
            sys.exit(1)

    if youtube_client_id and youtube_client_secret and youtube_refresh_token:
        past_topics = sync_topics_from_youtube(
            youtube_client_id,
            youtube_client_secret,
            youtube_refresh_token,
            past_topics
        )

    cat_info = get_category_info(category)
    db_category = cat_info["db_key"]
    print(f"Loaded {len(past_topics)} past topic entries for exclusion checks.")

    config = VideoFormatConfig(args.format)
    print(f"Selected Video Format: {config.format_type} (is_short={config.is_short})")

    source_data = fetch_playwright_scraped_source_text(category, past_topics)
    rising_trends = fetch_trending_category_keywords(category)
    if rising_trends:
        source_data["text"] += "\n\nREAL-TIME 7-DAY RISING SEARCH TRENDS TO WEAVE IN:\n- " + "\n- ".join(rising_trends)

    title, description, segments, all_variants, winning_variant = generate_content(
        client, category, past_topics, source_data, config
    )
    if not segments:
        raise RuntimeError("Content generation returned zero segments.")

    related_long_video_id = None
    for item in reversed(past_topics):
        if item.get("category") == db_category and item.get("is_long") is True and item.get("youtube_video_id"):
            related_long_video_id = item["youtube_video_id"]
            break

    title, description = sanitize_metadata(title, description, config.is_short, category)

    if config.is_short and related_long_video_id:
        description = f"Explore more stories: https://youtu.be/{related_long_video_id}\n\n{description}"
        print(f"Funnel link added to description pointing to: {related_long_video_id}")

    if args.dry_run:
        print("\n[DRY RUN] Dry-run enabled. Simulating speech synthesis (mocked)...")
        for idx, seg in enumerate(segments):
            print(f"Dry-run: Simulating speech for segment {idx+1}/{len(segments)}...")
            words_in_script = seg["script"].split()
            print(f"Dry-run Segment {idx+1}: Generated {len(words_in_script)} mock word timestamps.")
        print("Dry run validation completed successfully!")
        sys.exit(0)

    output_path = args.output if (args.no_upload or args.output != "generated_short.mp4") else "final_output.mp4"
    thumbnail_path = None
    subs_list = []
    actual_voice_used = _audio_mod.LAST_USED_VOICE_ACTOR

    if config.is_short:
        lead_seg = segments[0]
        audio_path, subs_list, actual_voice_used = generate_audio_and_subtitles(
            lead_seg["script"], category, lead_seg["topic"], voice_mode=args.voice_mode
        )
        video_paths = download_pexels_videos(
            pexels_key, lead_seg["visual_keywords"], category, orientation="portrait", limit=config.clip_count
        )
        assemble_video(video_paths, audio_path, subs_list, output_path, category, config, mix_music=True)
    else:
        output_path, segment_durations = render_long_form_segments_and_concat(
            segments, category, pexels_key, config, output_path
        )
        actual_voice_used = _audio_mod.LAST_USED_VOICE_ACTOR

        timestamps = []
        chap_time = 0.0
        for idx, seg in enumerate(segments):
            minutes = int(chap_time // 60)
            seconds = int(chap_time % 60)
            timestamps.append(f"{minutes}:{seconds:02d} - {seg['topic']}")
            chap_time += segment_durations[idx]
        description = f"{description}\n\nChapters:\n" + "\n".join(timestamps)
        print("Updated description with dynamic chapters:\n", description)

        try:
            thumbnail_path = f"thumbnail_{os.getpid()}.jpg"
            lead_species_kw = segments[0].get("topic") or title
            generate_thumbnail(title, category, pexels_key, thumbnail_path, species_query=lead_species_kw)
        except Exception as e:
            print("Failed to generate custom thumbnail:", e)
            thumbnail_path = None

    try:
        tiktok_client_key = os.environ.get("TIKTOK_CLIENT_KEY")
        tiktok_client_secret = os.environ.get("TIKTOK_CLIENT_SECRET")
        tiktok_refresh_token = os.environ.get("TIKTOK_REFRESH_TOKEN")
        meta_access_token = os.environ.get("META_PAGE_ACCESS_TOKEN")
        ig_account_id = os.environ.get("IG_ACCOUNT_ID")
        fb_page_id = os.environ.get("FB_PAGE_ID")

        playlist_id = os.environ.get(get_category_info(category)["playlist_env"])
        uploaded_video_id = None
        current_subs = subs_list if config.is_short else []
        lead_topic = segments[0].get("topic", title)
        lead_script = segments[0].get("script", "")

        if args.no_upload:
            print("\n============================================================")
            print(" SUCCESS: Full Short video rendered and preserved at:")
            print(f" {os.path.abspath(output_path)}")
            print("============================================================\n")
        elif youtube_client_id and youtube_client_secret and youtube_refresh_token:
            try:
                winning_script_text = (winning_variant.get("script") or winning_variant.get("text")) if config.is_short else lead_script
                uploaded_video_id = upload_to_youtube(
                    output_path, title, description,
                    youtube_client_id, youtube_client_secret, youtube_refresh_token,
                    playlist_id, category, thumbnail_path, related_long_video_id,
                    subs_list=current_subs,
                    pre_verified_creds=verified_youtube_creds,
                    client=client,
                    winning_script_text=winning_script_text
                )

                if uploaded_video_id:
                    topic_entry = {
                        "category": db_category,
                        "title": title,
                        "topic": lead_topic,
                        "timestamp": utc_iso(),
                        "youtube_video_id": uploaded_video_id,
                        "is_long": not config.is_short
                    }
                    if not config.is_short:
                        topic_entry["sub_topics"] = [s.get("topic", "") for s in segments if s.get("topic")]
                    past_topics.append(topic_entry)
                    try:
                        with open(past_topics_path, "w", encoding="utf-8") as f:
                            json.dump(past_topics, f, indent=2)
                        print(f"Successfully recorded uploaded video ID {uploaded_video_id} and topic '{lead_topic}' in past_topics.json.")
                    except Exception as hist_err:
                        print("Failed to update past_topics.json with video ID:", hist_err)

                    yt_url = f"https://www.youtube.com/shorts/{uploaded_video_id}" if config.is_short else f"https://www.youtube.com/watch?v={uploaded_video_id}"
                    send_webhook_notification(
                        title=title,
                        message=f"Successfully published new video for category **{category}**!",
                        status="success",
                        video_url=yt_url
                    )
            except Exception as e:
                if "quotaExceeded" in str(e):
                    print("WARNING: YouTube quota exceeded — upload skipped.")
                else:
                    print("ERROR uploading to YouTube:", e)
        else:
            print("YouTube credentials missing, skipping.")

        if config.is_short and not args.no_upload:
            if tiktok_client_key and tiktok_client_secret and tiktok_refresh_token:
                try:
                    upload_to_tiktok(output_path, title, tiktok_client_key, tiktok_client_secret, tiktok_refresh_token)
                except Exception as e:
                    print("ERROR uploading to TikTok:", e)
            else:
                print("TikTok credentials missing, skipping.")

            if fb_page_id and meta_access_token:
                try:
                    upload_to_facebook(output_path, description, fb_page_id, meta_access_token)
                except Exception as e:
                    print("ERROR uploading to Facebook Reels:", e)
            else:
                print("Facebook credentials missing, skipping.")

            if ig_account_id and meta_access_token:
                try:
                    upload_to_instagram(output_path, description, ig_account_id, meta_access_token)
                except Exception as e:
                    print("ERROR uploading to Instagram Reels:", e)
            else:
                print("Instagram credentials missing, skipping.")

        try:
            from logger import log_pipeline_run
            yt_short_url = (
                f"https://www.youtube.com/shorts/{uploaded_video_id}"
                if (uploaded_video_id and config.is_short)
                else (f"https://www.youtube.com/watch?v={uploaded_video_id}" if uploaded_video_id else None)
            )
            win_script_obj = winning_variant if config.is_short else {"title": title, "text": lead_script}
            social_bundle = generate_social_distribution_posts(
                title=title,
                winning_script_text=win_script_obj.get("text") or win_script_obj.get("script") or "",
                youtube_url=yt_short_url,
                category=category
            )

            if config.is_short:
                logged_keywords = list(segments[0].get("visual_keywords") or [])
            else:
                dedup_kws = []
                for s in segments:
                    for kw in (s.get("visual_keywords") or []):
                        if kw and kw not in dedup_kws:
                            dedup_kws.append(kw)
                logged_keywords = dedup_kws[:16]

            log_pipeline_run(
                category=category,
                status="SUCCESS" if uploaded_video_id else "FAILED",
                render_time_seconds=round(time.monotonic() - pipeline_start_ts, 2),
                lufs_target="-14.0 LUFS (-1.0 dBTP)" if config.is_short else "Broadcast LUFS (-14 LUFS)",
                script_variants=all_variants if config.is_short else [],
                winning_script=win_script_obj,
                youtube_url=yt_short_url,
                error_traceback=None,
                source_url=source_data.get("url"),
                music_track=_media_mod.LAST_SELECTED_MUSIC_TRACK,
                search_keywords=logged_keywords,
                voice_actor=actual_voice_used,
                visual_asset_types="Salience-Zoomed 4K Clips",
                ass_subtitle_engine=f"FFmpeg ASS Engine ({category} Theme)",
                generation_mode=_content_mod.ACTIVE_GENERATION_MODE_OVERRIDE or ("5_VARIANT_TOURNAMENT" if config.is_short else "LONGFORM_COMPILATION"),
                social_posts=social_bundle,
                llm_model=_llm_mod.LAST_USED_LLM_MODEL or PRIMARY_GEMINI_MODEL
            )
        except Exception as log_err:
            print("Failed to log pipeline telemetry:", log_err)

        try:
            from safe_git_push import safe_git_push
            safe_git_push(
                "Persist telemetry logs and pipeline state [skip ci]",
                ["past_topics.json", "dashboard/app/data/run_history.json", "dashboard/app/data/viewer_signals.json"],
            )
        except Exception as push_err:
            print("Notice: Automated git state push skipped/encountered error:", push_err)

    finally:
        if not args.no_upload:
            try:
                op = Path(output_path)
                if op.exists():
                    op.unlink()
            except Exception as e:
                print(f"Could not remove {output_path}:", e)
        if thumbnail_path and os.path.exists(thumbnail_path):
            try:
                os.remove(thumbnail_path)
            except Exception as e:
                print(f"Could not remove thumbnail {thumbnail_path}:", e)
        if not config.is_short and os.path.exists("segments.txt"):
            try:
                os.remove("segments.txt")
            except Exception as e:
                print("Could not remove segments.txt:", e)

    print("Pipeline execution complete.")


if __name__ == "__main__":
    import traceback

    _run_start = time.monotonic()
    try:
        run_daily_upload_pipeline_once()
    except Exception as exc:
        error_trace = traceback.format_exc()
        print(f"\nCRITICAL PIPELINE FAILURE:\n{error_trace}")
        try:
            from logger import log_pipeline_run
            log_pipeline_run(
                category=ACTIVE_PIPELINE_CATEGORY,
                status="FAILED",
                render_time_seconds=round(time.monotonic() - _run_start, 2),
                lufs_target="-14.0 LUFS (-1.0 dBTP)",
                script_variants=[],
                winning_script={"title": "Pipeline Execution Error", "text": "Pipeline failed during execution."},
                youtube_url=None,
                error_traceback=error_trace,
                generation_mode=_content_mod.ACTIVE_GENERATION_MODE_OVERRIDE or "5_VARIANT_TOURNAMENT"
            )
        except Exception:
            pass
        send_webhook_notification(
            title="Pipeline Execution Error",
            message=f"```\n{str(exc)[:1500]}\n```",
            status="failure"
        )
        sys.exit(1)
