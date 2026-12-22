"""YouTube, TikTok, Facebook Reels, and Instagram Reels publishers plus YouTube sync helpers."""

import json
import os
import re
from pathlib import Path
from typing import List, Optional

from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from mpvsap import llm
from mpvsap.config import HTTP_SESSION, get_category_info, utc_iso
from mpvsap.media import generate_srt_file


class AuthError(Exception):
    """Custom exception raised when YouTube OAuth credential verification fails."""
    pass


def verify_youtube_auth(client_id: str, client_secret: str, refresh_token: str) -> Credentials:
    """Pre-flight YouTube OAuth validation before heavy rendering or API calls start."""
    if not (client_id and client_secret and refresh_token):
        raise AuthError("YouTube API credentials incomplete (YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, or YOUTUBE_REFRESH_TOKEN missing).")

    try:
        from google.auth.transport.requests import Request
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/youtube"]
        )
        creds.refresh(Request())
        print("SUCCESS: Pre-flight YouTube OAuth Check PASSED: Refresh token validated successfully.")
        return creds
    except Exception as e:
        err_msg = f"YouTube OAuth Pre-flight Check FAILED: {e}"
        print(f"CRITICAL AUTH FAILURE: {err_msg}")
        raise AuthError(err_msg) from e


def post_top_level_engagement_comment(youtube, video_id: str, winning_script_text: str, client: genai.Client) -> Optional[str]:
    """Generate a single engaging question via Gemini and post it as a top-level YouTube comment."""
    print(f"\n--- Generating Top-Level Engagement Comment for YouTube Video ID {video_id} ---")
    prompt = (
        "You are a viral YouTube Creator. Based on the following video script, generate a single, engaging, "
        "thought-provoking open-ended question to post in the comment section to prompt viewer discussion and replies.\n\n"
        f"Video Script:\n\"\"\"{winning_script_text[:1500]}\"\"\"\n\n"
        "Requirements:\n"
        "- Output ONLY the 1-sentence question (under 120 characters).\n"
        "- No hashtags, quotes, or markdown formatting."
    )
    try:
        response = llm.gemini_generate_with_retry(client, llm.HIGH_VOLUME_GEMINI_MODEL, prompt)
        question = response.text.strip().replace('"', "").replace("\n", " ")
        print(f"Generated Engagement Question: '{question}'")

        body = {
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {
                    "snippet": {
                        "textOriginal": question
                    }
                }
            }
        }
        res = youtube.commentThreads().insert(part="snippet", body=body).execute()
        comment_id = res.get("id")
        print(f"SUCCESS: Posted top-level engagement comment on video {video_id}! Comment ID: {comment_id}")
        return comment_id
    except Exception as e:
        if "insufficientPermissions" in str(e) or "insufficient authentication scopes" in str(e):
            print(f"Notice: Skipped top-level comment on video {video_id} (OAuth refresh token has upload-only scope. To enable auto-commenting, run 'python scripts/get_youtube_token.py' to update YOUTUBE_REFRESH_TOKEN).")
        else:
            print(f"Notice: Failed to post top-level engagement comment on video {video_id}: {e}")
        return None


def generate_youtube_localizations(client: genai.Client, title: str, description: str) -> dict:
    """Translate YouTube video title and description into 7 top global Shorts languages in a single pass."""
    if not client or not title:
        return {}

    target_langs = ("es", "pt", "hi", "de", "fr", "ja", "ko")
    prompt = (
        "Translate the following wildlife YouTube Short title and description into these 7 ISO language codes: "
        "es (Spanish), pt (Portuguese), hi (Hindi), de (German), fr (French), ja (Japanese), ko (Korean).\n"
        "Requirements:\n"
        "- Keep each translated title under 90 characters.\n"
        "- Preserve any URLs and hashtags.\n"
        '- Return ONLY a valid JSON object mapping each language code to {"title": "...", "description": "..."}.\n\n'
        f"Original Title: {title}\n"
        f"Original Description:\n{description}\n"
    )
    try:
        resp = llm.gemini_generate_with_retry(client, llm.HIGH_VOLUME_GEMINI_MODEL, prompt)
        text = resp.text.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        data = json.loads(text.strip())
        if not isinstance(data, dict):
            return {}
        valid_locs = {}
        for lang in target_langs:
            entry = data.get(lang)
            if isinstance(entry, dict) and entry.get("title") and entry.get("description"):
                valid_locs[lang] = {
                    "title": str(entry["title"]).strip()[:95],
                    "description": str(entry["description"]).strip()[:4900]
                }
        if valid_locs:
            print(f"Generated multi-language YouTube localizations for {len(valid_locs)} languages: {list(valid_locs.keys())}")
        return valid_locs
    except Exception as e:
        print(f"Notice: Multi-language localization skipped ({e}).")
        return {}


def generate_social_distribution_posts(title: str, winning_script_text: str, youtube_url: Optional[str], category: str) -> dict:
    """Generate ready-to-publish companion social distribution posts for X, Threads, and YouTube Community."""
    clean_title = re.sub(r"#\S+", "", title or "").strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (winning_script_text or "").strip()) if s.strip()]
    hook_line = sentences[0] if sentences else clean_title
    body_line = sentences[1] if len(sentences) > 1 else ""
    url_suffix = f"\n\nWatch the 35s breakdown: {youtube_url}" if youtube_url else ""

    x_post = f"{hook_line}\n\n{body_line}{url_suffix}\n\n#wildlife #biology #nature".strip()[:280]
    threads_post = (
        "Nature's evolutionary arms race is wild:\n\n"
        f"{hook_line} {body_line}{url_suffix}\n\n"
        "Which species has the most extreme survival adaptation?"
    ).strip()[:490]
    community_poll = {
        "question": f"{clean_title} — Would you survive an encounter with this adaptation?",
        "options": [
            "Zero chance — instant knockout",
            "Only with deep-sea / kevlar gear",
            "Nature needs to nerf this species",
            "Do a predator vs. prey matchup next!"
        ]
    }
    return {
        "x_post": x_post,
        "threads_post": threads_post,
        "youtube_community_poll": community_poll
    }


def upload_to_youtube(
    video_path: str,
    title: str,
    description: str,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    playlist_id: Optional[str] = None,
    category: str = "superpowers",
    thumbnail_path: Optional[str] = None,
    related_video_id: Optional[str] = None,
    subs_list: Optional[List] = None,
    pre_verified_creds: Optional[Credentials] = None,
    client: Optional[genai.Client] = None,
    winning_script_text: Optional[str] = None
) -> Optional[str]:
    print("Uploading to YouTube...")
    if pre_verified_creds is not None:
        creds = pre_verified_creds
    else:
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/youtube"]
        )
    youtube = build("youtube", "v3", credentials=creds)

    cat_data = get_category_info(category)
    category_id = cat_data.get("yt_category_id", "15")

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": cat_data["yt_tags"],
            "categoryId": category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": False
        }
    }

    localizations = generate_youtube_localizations(client, title, description) if client else {}
    part_fields = "snippet,status"
    if localizations:
        body["localizations"] = localizations
        part_fields = "snippet,status,localizations"

    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=50 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part=part_fields, body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"YouTube Upload Progress: {int(status.progress() * 100)}%")

    video_id = response.get("id")
    print(f"YouTube upload successful! Video ID: {video_id}")

    if video_id and thumbnail_path and Path(thumbnail_path).exists():
        print(f"Uploading custom thumbnail {thumbnail_path} for video {video_id}...")
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumbnail_path, mimetype="image/jpeg")
            ).execute()
            print("Successfully uploaded custom thumbnail.")
        except Exception as e:
            print("Failed to upload custom thumbnail:", e)

    if video_id and subs_list:
        srt_path = f"captions_{video_id}.srt"
        generate_srt_file(subs_list, srt_path)
        if Path(srt_path).exists():
            print(f"Uploading native Closed Captions (.SRT) for video {video_id}...")
            try:
                youtube.captions().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "videoId": video_id,
                            "language": "en",
                            "name": "English"
                        }
                    },
                    media_body=MediaFileUpload(srt_path, mimetype="text/plain")
                ).execute()
                print("Successfully uploaded native Closed Captions.")
            except Exception as srt_err:
                if "insufficientPermissions" in str(srt_err) or "403" in str(srt_err):
                    print("Note: YouTube native Closed Captions upload skipped (OAuth scope 'youtube.force-ssl' required). Burned-in ASS subtitles are active on video.")
                else:
                    print("Native Closed Captions API upload note:", srt_err)
            finally:
                if os.path.exists(srt_path):
                    try:
                        os.remove(srt_path)
                    except Exception:
                        pass

    if video_id and playlist_id:
        print(f"Adding video {video_id} to playlist {playlist_id}...")
        try:
            pl_body = {
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": video_id
                    }
                }
            }
            youtube.playlistItems().insert(part="snippet", body=pl_body).execute()
            print("Successfully added video to playlist.")
        except Exception as e:
            print("Failed to add video to playlist:", e)

    if video_id and client and winning_script_text:
        try:
            post_top_level_engagement_comment(youtube, video_id, winning_script_text, client)
        except Exception as comment_err:
            print("Notice: Top-level engagement comment error:", comment_err)

    return video_id


def upload_to_tiktok(video_path: str, title: str, client_key: str, client_secret: str, refresh_token: str) -> None:
    print("Uploading to TikTok...")
    url = "https://open.tiktokapis.com/v2/oauth/token/"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = {
        "client_key": client_key,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token
    }

    resp = HTTP_SESSION.post(url, headers=headers, data=data, timeout=15)
    resp.raise_for_status()
    access_token = resp.json().get("access_token")
    if not access_token:
        raise Exception("Failed to refresh TikTok access token.")

    init_url = "https://open.tiktokapis.com/v2/post/publish/video/init/"
    init_headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    file_size = Path(video_path).stat().st_size
    init_body = {
        "post_info": {
            "title": title[:150],
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "disable_duet": False,
            "disable_stitch": False,
            "disable_comment": False,
            "video_cover_timestamp_ms": 1000
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": file_size,
            "chunk_size": file_size,
            "total_chunk_count": 1
        }
    }

    init_resp = HTTP_SESSION.post(init_url, headers=init_headers, json=init_body, timeout=15)
    init_resp.raise_for_status()
    upload_url = init_resp.json().get("data", {}).get("upload_url")
    if not upload_url:
        raise Exception(f"Failed to initialize TikTok upload: {init_resp.text}")

    with open(video_path, "rb") as f:
        put_headers = {
            "Content-Type": "video/mp4",
            "Content-Length": str(file_size)
        }
        put_resp = HTTP_SESSION.put(upload_url, data=f, headers=put_headers, timeout=120)
        put_resp.raise_for_status()

    print("TikTok upload successful!")


def upload_to_facebook(video_path: str, description: str, page_id: str, access_token: str) -> None:
    print("Uploading to Facebook Reels...")
    init_url = f"https://graph.facebook.com/v19.0/{page_id}/video_reels"
    resp = HTTP_SESSION.post(init_url, params={"upload_phase": "start", "access_token": access_token}, timeout=15)
    resp.raise_for_status()
    video_id = resp.json().get("video_id")
    if not video_id:
        raise Exception("Failed to initialize Facebook Reels upload session.")

    upload_url = f"https://rupload.facebook.com/video-reels/{video_id}"
    file_size = Path(video_path).stat().st_size
    headers = {
        "Authorization": f"OAuth {access_token}",
        "offset": "0",
        "file_size": str(file_size),
        "Content-Type": "application/octet-stream"
    }
    with open(video_path, "rb") as f:
        up_resp = HTTP_SESSION.post(upload_url, data=f, headers=headers, timeout=180)
        up_resp.raise_for_status()

    publish_url = f"https://graph.facebook.com/v19.0/{page_id}/video_reels"
    pub_params = {
        "upload_phase": "finish",
        "video_id": video_id,
        "video_state": "PUBLISHED",
        "description": description,
        "access_token": access_token
    }
    pub_resp = HTTP_SESSION.post(publish_url, params=pub_params, timeout=30)
    pub_resp.raise_for_status()
    print("Facebook Reel published successfully!")


def upload_to_instagram(video_path: str, description: str, ig_account_id: str, access_token: str) -> None:
    print("Uploading to Instagram Reels...")
    print("WARNING: Instagram Reels binary upload requires public file hosting. Skipping direct IG upload.")


def sync_topics_from_youtube(client_id: str, client_secret: str, refresh_token: str, past_topics: list) -> list:
    """Fetch video titles directly from channel's uploads playlist and sync them into past_topics if missing."""
    print("Syncing past topics directly from YouTube channel uploads...")
    try:
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/youtube"]
        )
        youtube = build("youtube", "v3", credentials=creds)

        channels_response = youtube.channels().list(mine=True, part="contentDetails").execute()
        if not channels_response.get("items"):
            return past_topics

        uploads_playlist_id = channels_response["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        existing_vids = {item.get("youtube_video_id") for item in past_topics if item.get("youtube_video_id")}
        existing_titles = {item.get("title", "").lower().strip() for item in past_topics}
        new_items = []

        next_page_token = None
        while True:
            res = youtube.playlistItems().list(
                playlistId=uploads_playlist_id,
                part="snippet",
                maxResults=50,
                pageToken=next_page_token
            ).execute()

            for item in res.get("items", []):
                snippet = item.get("snippet", {})
                vid = snippet.get("resourceId", {}).get("videoId")
                title = snippet.get("title", "").strip()

                if not vid or title in ["Private video", "Deleted video"]:
                    continue

                if vid not in existing_vids and title.lower().strip() not in existing_titles:
                    title_lower = title.lower()
                    if any(w in title_lower for w in ["parasite", "venom", "wasp", "toxin", "spider"]):
                        cat = "parasites"
                    elif any(w in title_lower for w in ["deep", "shark", "squid", "ocean", "abyss"]):
                        cat = "deep_sea"
                    elif any(w in title_lower for w in ["predator", "badger", "crocodile", "orca", "eagle", "lion"]):
                        cat = "predators"
                    else:
                        cat = "superpowers"

                    new_items.append({
                        "category": cat,
                        "title": title,
                        "topic": title,
                        "timestamp": snippet.get("publishedAt", utc_iso()),
                        "youtube_video_id": vid,
                        "is_long": False
                    })
                    existing_vids.add(vid)
                    existing_titles.add(title.lower().strip())

            next_page_token = res.get("nextPageToken")
            if not next_page_token:
                break

        if new_items:
            past_topics.extend(new_items)
            print(f"Synced {len(new_items)} new past titles directly from YouTube channel uploads.")

    except Exception as e:
        print("Warning: Failed to sync past topics from YouTube uploads:", e)

    return past_topics
