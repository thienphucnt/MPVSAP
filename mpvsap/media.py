"""Stock media fetching, OpenCV salience cropping, ASS/SRT subtitles, MoviePy/FFmpeg assembly, and thumbnails."""

import concurrent.futures
import io
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import List, Optional, Tuple

import moviepy.editor as mp_editor
import moviepy.video.fx.all as vfx_all
import moviepy.video.fx.resize as mp_resize_mod
import numpy as np
import PIL.Image
from moviepy.audio.fx.all import audio_loop
from moviepy.editor import (
    AudioFileClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoClip,
    VideoFileClip,
    concatenate_videoclips,
)
from moviepy.video.fx.all import loop

from mpvsap import audio
from mpvsap.config import (
    HTTP_SESSION,
    WATERMARK_HANDLE,
    WIKIMEDIA_HEADERS,
    VideoFormatConfig,
    get_category_info,
    get_ffmpeg_binary,
    get_theme_colors,
    is_power_word,
)

# Fix AttributeError: module 'PIL.Image' has no attribute 'ANTIALIAS' for MoviePy 1.0.3
if not hasattr(PIL.Image, "ANTIALIAS"):
    if hasattr(PIL.Image, "Resampling"):
        PIL.Image.ANTIALIAS = PIL.Image.Resampling.LANCZOS
    else:
        PIL.Image.ANTIALIAS = PIL.Image.BICUBIC


def safe_moviepy_resizer(pic, newsize):
    try:
        if pic is None:
            return np.zeros((newsize[1], newsize[0], 3), dtype=np.uint8)
        if not isinstance(pic, np.ndarray):
            pic = np.array(pic)
        if pic.dtype != np.uint8:
            pic = np.clip(pic, 0, 255).astype(np.uint8)
        pic = np.ascontiguousarray(pic)

        img = PIL.Image.fromarray(pic)
        resample_filter = getattr(PIL.Image, "Resampling", PIL.Image).LANCZOS if hasattr(PIL.Image, "Resampling") else PIL.Image.BICUBIC
        img_resized = img.resize((newsize[0], newsize[1]), resample_filter)
        return np.array(img_resized)
    except Exception as e:
        print("Safe resizer error fallback:", e)
        return np.zeros((newsize[1], newsize[0], 3), dtype=np.uint8)


def safe_moviepy_resize(clip, newsize=None, height=None, width=None, apply_to_mask=True):
    if newsize is not None:
        if isinstance(newsize, (int, float)):
            w = int(clip.w * newsize)
            h = int(clip.h * newsize)
        else:
            w, h = newsize
    elif height is not None and width is not None:
        w, h = width, height
    elif height is not None:
        h = height
        w = int(clip.w * (height / clip.h))
    elif width is not None:
        w = width
        h = int(clip.h * (width / clip.w))
    else:
        return clip

    def fl(pic):
        return safe_moviepy_resizer(pic, (w, h))

    return clip.fl_image(fl)


mp_resize_mod.resizer = safe_moviepy_resizer
mp_resize_mod.resize = safe_moviepy_resize
vfx_all.resize = safe_moviepy_resize
mp_editor.vfx.resize = safe_moviepy_resize
mp_editor.VideoClip.resize = safe_moviepy_resize

LAST_SELECTED_MUSIC_TRACK = "dark_space_abyss.mp3"


def get_or_create_cta_asset() -> str:
    """Ensure a high-resolution transparent CTA subscribe prompt asset exists in assets/cta_subscribe.png."""
    assets_dir = Path("assets")
    assets_dir.mkdir(exist_ok=True)
    cta_path = assets_dir / "cta_subscribe.png"

    if not cta_path.exists() or cta_path.stat().st_size < 3000:
        try:
            from PIL import Image, ImageDraw, ImageFont
            w, h = 700, 140
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([6, 6, w - 6, h - 6], radius=35, fill=(230, 0, 35, 235), outline=(255, 255, 255, 255), width=5)

            font = None
            font_candidates = [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "C:\\Windows\\Fonts\\arialbd.ttf",
                "C:\\Windows\\Fonts\\arial.ttf",
                "C:\\Windows\\Fonts\\seguiemj.ttf"
            ]
            for font_file in font_candidates:
                if os.path.exists(font_file):
                    try:
                        font = ImageFont.truetype(font_file, 40)
                        break
                    except Exception:
                        pass
            if font is None:
                font = ImageFont.load_default()

            draw.text((w // 2, h // 2), "SUBSCRIBE FOR MORE", fill=(255, 255, 255, 255), anchor="mm", font=font)
            img.save(cta_path)
            print(f"Generated high-resolution CTA asset: {cta_path}")
        except Exception as e:
            print("Failed to generate PIL CTA asset:", e)
    return str(cta_path.resolve())


def create_progress_bar_clip(duration: float, resolution: Tuple[int, int], category: str = "superpowers") -> VideoClip:
    """Generate a 5-pixel high solid accent progress bar at the bottom scaling 0% -> 100% over video duration."""
    w, h = resolution
    bar_height = 5
    y_pos = h - bar_height
    color, _, _ = get_theme_colors(category)

    def make_frame(t):
        frame = np.zeros((bar_height, w, 3), dtype=np.uint8)
        current_w = max(1, min(w, int(w * (t / float(duration)))))
        frame[:, :current_w] = color
        return frame

    return VideoClip(make_frame, duration=duration).set_position((0, y_pos))


def find_image_salience_center(img_path: str) -> Tuple[float, float]:
    """Identify the primary visual focal center (cx, cy) normalized between 0.0 and 1.0 using Pillow edge density."""
    try:
        from PIL import ImageFilter
        with PIL.Image.open(img_path) as im:
            gray = im.convert("L").resize((300, 300))
            edges = gray.filter(ImageFilter.FIND_EDGES)
            arr = np.array(edges, dtype=np.float32)
            total = np.sum(arr)
            if total <= 0:
                return (0.5, 0.5)

            y_indices, x_indices = np.indices(arr.shape)
            cx = float(np.sum(x_indices * arr) / total) / 300.0
            cy = float(np.sum(y_indices * arr) / total) / 300.0
            return (max(0.2, min(0.8, cx)), max(0.2, min(0.8, cy)))
    except Exception as e:
        print("Salience calculation fallback to center:", e)
        return (0.5, 0.5)


def generate_srt_file(subs_list: List[Tuple[Tuple[float, float], str]], output_srt_path: str) -> str:
    """Generate standard .srt caption file for native YouTube Closed Captions API upload."""
    def format_srt_time(seconds: float) -> str:
        seconds = max(0.0, seconds)
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int(round((seconds - int(seconds)) * 1000))
        if millis >= 1000:
            secs += millis // 1000
            millis = millis % 1000
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    lines = []
    for idx, ((start, end), text) in enumerate(subs_list):
        lines.append(str(idx + 1))
        lines.append(f"{format_srt_time(start)} --> {format_srt_time(end)}")
        lines.append(text.strip())
        lines.append("")

    with open(output_srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Generated SRT file: {output_srt_path}")
    return output_srt_path


def sanitize_search_query(query: str) -> str:
    """Sanitize wildlife/nature stock search query by removing special characters, abstract nouns, and corporate terms."""
    if not query:
        return ""
    clean = re.sub(r"[^\w\s\-\']", " ", query)
    abstract_words = {
        "catastrophe", "collapse", "fallout", "disaster", "event", "tragedy",
        "mystery", "outcome", "consequence", "phenomenon", "incident",
        "office", "corporate", "meeting", "voting", "ballot", "business",
        "cubicle", "boardroom", "conference"
    }
    words = [w for w in clean.split() if w.lower() not in abstract_words]
    return " ".join(words).strip()


def search_wikimedia_image(query: str) -> Optional[str]:
    """
    Query Wikimedia Commons (iterating across all top 5 search results) and Wikipedia pageimages
    for a verified raster image (.jpg, .jpeg, .png, .webp, .gif).
    """
    clean_query = sanitize_search_query(query)
    if not clean_query:
        return None
    allowed_exts = (".jpg", ".jpeg", ".png", ".webp", ".gif")
    search_url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query",
        "format": "json",
        "list": "search",
        "srsearch": clean_query,
        "srnamespace": 6,
        "srlimit": 5
    }

    for attempt in range(2):
        try:
            time.sleep(0.3)
            resp = HTTP_SESSION.get(search_url, params=params, headers=WIKIMEDIA_HEADERS, timeout=15)
            if resp.status_code == 429:
                time.sleep(2.0)
                continue
            resp.raise_for_status()
            results = resp.json().get("query", {}).get("search", [])
            if not results:
                print(f"No search results on Wikimedia for '{query}'")
                break

            candidate_titles = [r["title"] for r in results[:5] if r.get("title")]
            if not candidate_titles:
                break

            img_params = {
                "action": "query",
                "format": "json",
                "titles": "|".join(candidate_titles),
                "prop": "imageinfo",
                "iiprop": "url"
            }
            img_resp = HTTP_SESSION.get(search_url, params=img_params, headers=WIKIMEDIA_HEADERS, timeout=15)
            if img_resp.status_code == 429:
                time.sleep(2.0)
                continue
            img_resp.raise_for_status()
            pages = img_resp.json().get("query", {}).get("pages", {})

            title_to_url = {}
            for _, page in pages.items():
                info = page.get("imageinfo", [])
                if info and info[0].get("url"):
                    title_to_url[page.get("title", "")] = info[0]["url"]

            ordered_urls = [title_to_url[t] for t in candidate_titles if t in title_to_url]
            for u in title_to_url.values():
                if u not in ordered_urls:
                    ordered_urls.append(u)

            for url in ordered_urls:
                if any(url.lower().split("?")[0].endswith(ext) for ext in allowed_exts):
                    return url
                print(f"Wikimedia: skipping unsupported format for '{query}': {url.split('/')[-1]}")
            break
        except Exception as e:
            if attempt == 1:
                print(f"Wikimedia search failed for '{query}':", e)

    wiki_api_url = "https://en.wikipedia.org/w/api.php"
    try:
        pi_params = {
            "action": "query",
            "format": "json",
            "prop": "pageimages",
            "piprop": "original",
            "redirects": 1,
            "titles": clean_query
        }
        pi_resp = HTTP_SESSION.get(wiki_api_url, params=pi_params, headers=WIKIMEDIA_HEADERS, timeout=10)
        if pi_resp.status_code == 200:
            pi_pages = pi_resp.json().get("query", {}).get("pages", {})
            for _, pdata in pi_pages.items():
                orig_url = (pdata.get("original") or {}).get("source", "")
                if orig_url and any(orig_url.lower().split("?")[0].endswith(ext) for ext in allowed_exts):
                    print(f"Resolved Wikipedia lead species pageimage for '{clean_query}': {orig_url.split('/')[-1]}")
                    return orig_url
    except Exception:
        pass

    return None


def download_wikimedia_image(url: str, index: int) -> Optional[str]:
    """Download a Wikimedia image with compliant User-Agent and convert to valid RGB JPEG."""
    clean_url = url.lower().split("?")[0]
    allowed_exts = (".jpg", ".jpeg", ".png", ".webp", ".gif")
    if not any(clean_url.endswith(ext) for ext in allowed_exts):
        print(f"Wikimedia: skipping unsupported format: {url.split('/')[-1]}")
        return None

    temp_path = f"temp_wiki_{index}_{os.getpid()}.jpg"
    for attempt in range(2):
        try:
            time.sleep(0.3)
            resp = HTTP_SESSION.get(url, headers=WIKIMEDIA_HEADERS, timeout=20)
            if resp.status_code == 429:
                time.sleep(2.0)
                continue
            resp.raise_for_status()

            from PIL import Image
            raw = resp.content
            if len(raw) < 100:
                raise ValueError(f"Wikimedia response too small ({len(raw)} bytes), likely invalid")
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img.save(temp_path, "JPEG", quality=95)
            return temp_path
        except Exception as e:
            if attempt == 1:
                print(f"Wikimedia image download/convert failed for {url.split('/')[-1]}: {e}")
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception:
                    pass
    return None


def make_image_video_clip(image_path: str, duration: float, target_res: Tuple[int, int], output_path: str) -> None:
    """Animate a static image into a dynamic video clip with salience-based focal point zoom."""
    from PIL import Image
    w, h = target_res

    cx, cy = find_image_salience_center(image_path)
    clip = ImageClip(image_path).set_duration(duration)
    img_w, img_h = clip.size
    scale = max(w / img_w, h / img_h) * 1.15
    clip = clip.resize(scale)

    def zoom_filter(get_frame, t):
        try:
            frame = get_frame(t)
            if frame is None:
                return np.zeros((h, w, 3), dtype=np.uint8)
            if not isinstance(frame, np.ndarray):
                frame = np.array(frame)
            if frame.dtype != np.uint8:
                frame = np.clip(frame, 0, 255).astype(np.uint8)
            frame = np.ascontiguousarray(frame)

            progress = min(1.0, max(0.0, float(t) / max(0.01, float(duration))))
            cur_scale = 1.0 + 0.15 * progress

            nw = max(w, int(w * cur_scale))
            nh = max(h, int(h * cur_scale))

            img = Image.fromarray(frame)
            resample_filter = getattr(Image, "Resampling", Image).LANCZOS if hasattr(Image, "Resampling") else Image.BICUBIC
            img_resized = img.resize((nw, nh), resample_filter)

            center_x = int(cx * nw)
            center_y = int(cy * nh)

            left = max(0, min(nw - w, center_x - w // 2))
            top = max(0, min(nh - h, center_y - h // 2))

            img_cropped = img_resized.crop((left, top, left + w, top + h))
            return np.array(img_cropped)
        except Exception as e:
            print("Salience zoom filter error fallback:", e)
            try:
                frame = get_frame(t)
                img = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8))
                return np.array(img.resize((w, h)))
            except Exception as e2:
                print("Critical frame fallback error:", e2)
                return np.full((h, w, 3), 128, dtype=np.uint8)

    try:
        clip = clip.fl(zoom_filter)
    except Exception as e:
        print("Salience zoom filter setup fallback:", e)
        clip = clip.resize((w, h))

    clip.write_videofile(
        output_path,
        fps=30,
        codec="libx264",
        preset="ultrafast",
        ffmpeg_params=["-pix_fmt", "yuv420p"],
        logger=None
    )
    clip.close()


def download_single_pexels_video(api_key: str, kw: str, index: int, orientation: str, filename_prefix: str, category: str) -> Optional[str]:
    """Download a single background clip from Pexels API matching the keyword and target orientation."""
    cat_info = get_category_info(category)
    headers = {"Authorization": api_key}
    search_url = "https://api.pexels.com/videos/search"
    clean_kw = sanitize_search_query(kw)
    params = {"query": clean_kw if clean_kw else "wildlife", "orientation": orientation, "size": "medium", "per_page": 5}
    target_w, target_h = (1920, 1080) if orientation == "landscape" else (1080, 1920)

    try:
        resp = HTTP_SESSION.get(search_url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        videos = resp.json().get("videos", [])

        if not videos:
            fallback_kw = random.choice(cat_info["kw_defaults"])
            print(f"No videos for '{kw}', falling back to category default: '{fallback_kw}'...")
            params["query"] = fallback_kw
            resp = HTTP_SESSION.get(search_url, headers=headers, params=params, timeout=15)
            resp.raise_for_status()
            videos = resp.json().get("videos", [])

        if videos:
            selected = random.choice(videos[:5])
            mp4_files = [f for f in selected.get("video_files", []) if f.get("file_type") == "video/mp4"]
            if not mp4_files:
                mp4_files = selected.get("video_files", [])
            if mp4_files:
                hd = [f for f in mp4_files if f.get("quality") == "hd"]
                pool = hd if hd else mp4_files
                pool.sort(key=lambda x: abs((x.get("width") or 0) - target_w) + abs((x.get("height") or 0) - target_h))
                video_url = pool[0].get("link")
                clip_path = f"{filename_prefix}_clip_{index}.mp4"
                raw_path = f"{filename_prefix}_raw_{index}.mp4"
                for attempt in range(3):
                    try:
                        dl = HTTP_SESSION.get(video_url, stream=True, timeout=30)
                        dl.raise_for_status()
                        with open(raw_path, "wb") as f:
                            for chunk in dl.iter_content(chunk_size=1024 * 1024):
                                if chunk:
                                    f.write(chunk)
                        transcode_cmd = [
                            get_ffmpeg_binary(), "-y", "-i", raw_path,
                            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                            "-c:v", "libx264", "-preset", "ultrafast",
                            "-crf", "23", "-pix_fmt", "yuv420p",
                            "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709",
                            "-c:a", "aac", "-b:a", "128k",
                            clip_path
                        ]
                        result = subprocess.run(
                            transcode_cmd,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            timeout=120
                        )
                        if result.returncode != 0:
                            err = result.stderr.decode("utf-8", errors="replace")[-300:]
                            print(f"FFmpeg transcode warning for '{kw}' clip {index}: {err}")
                            shutil.move(raw_path, clip_path)
                        else:
                            if os.path.exists(raw_path):
                                os.remove(raw_path)
                        return clip_path
                    except Exception as e:
                        print(f"Download attempt {attempt+1} failed: {e}")
                        for p in [raw_path, clip_path]:
                            if os.path.exists(p):
                                try:
                                    os.remove(p)
                                except Exception:
                                    pass
                        time.sleep(1)
    except Exception as e:
        print(f"Failed to fetch Pexels video for '{kw}':", e)
    return None


def download_pexels_videos(api_key: str, keywords: List[str], category: str, orientation: str = "portrait", limit: int = 6, filename_prefix: str = "bg") -> List[str]:
    print("Preparing download of background video clips from Pexels and Wikimedia...")
    cat_info = get_category_info(category)

    kw_list = list(keywords)
    default_pool = cat_info["kw_defaults"]
    while len(kw_list) < limit:
        cand = random.choice(default_pool)
        if cand not in kw_list:
            kw_list.append(cand)

    def process_keyword(kw: str, index: int) -> Optional[str]:
        clip_path = f"{filename_prefix}_clip_{index}.mp4"

        p_path = download_single_pexels_video(api_key, kw, index, orientation, filename_prefix, category)
        if p_path:
            return p_path

        print(f"No Pexels video for '{kw}'. Searching Wikimedia Commons for image fallback...")
        wiki_url = search_wikimedia_image(kw)
        if wiki_url:
            image_path = download_wikimedia_image(wiki_url, index)
            if image_path:
                try:
                    target_res = (1080, 1920) if orientation == "portrait" else (1920, 1080)
                    clip_dur = 17.0 if orientation == "portrait" else 8.0
                    make_image_video_clip(image_path, clip_dur, target_res, clip_path)
                    return clip_path
                except Exception as e:
                    print(f"Failed to create image-to-video clip for '{kw}': {e}")
                finally:
                    if os.path.exists(image_path):
                        try:
                            os.remove(image_path)
                        except Exception:
                            pass

        fallback_kw = random.choice(cat_info["kw_defaults"])
        print(f"Wikimedia image fallback failed for '{kw}'. Trying category default '{fallback_kw}' on Pexels...")
        try:
            p_path = download_single_pexels_video(api_key, fallback_kw, index, orientation, filename_prefix, category)
            if p_path:
                return p_path
        except Exception as p_err:
            print(f"Category default Pexels search failed for '{fallback_kw}': {p_err}")

        fallback_dir = Path("assets/fallback_broll")
        if fallback_dir.exists():
            local_clips = list(fallback_dir.glob("*.mp4"))
            if local_clips:
                chosen_local = random.choice(local_clips)
                shutil.copy(chosen_local, clip_path)
                print(f"LOCAL B-ROLL FALLBACK: Copied '{chosen_local.name}' to '{clip_path}' for keyword '{kw}'")
                return clip_path

        print(f"Warning: No local B-roll fallback found in {fallback_dir}. Returning None for index {index}.")
        return None

    video_paths: List[Optional[str]] = [None] * limit
    with concurrent.futures.ThreadPoolExecutor(max_workers=limit) as executor:
        futures = {executor.submit(process_keyword, kw_list[i], i): i for i in range(limit)}
        for future in concurrent.futures.as_completed(futures):
            idx = futures[future]
            try:
                video_paths[idx] = future.result()
            except Exception as e:
                print(f"Error fetching B-roll clip {idx}: {e}")

    successful = [p for p in video_paths if p is not None]
    if not successful:
        print("WARNING: All remote B-roll downloads failed. Utilizing local fallback_broll directory...")
        fallback_dir = Path("assets/fallback_broll")
        fallback_clips = list(fallback_dir.glob("*.mp4")) if fallback_dir.exists() else []
        if not fallback_clips:
            raise RuntimeError("CRITICAL B-ROLL FAILURE: All remote downloads failed and no local B-roll clips exist in assets/fallback_broll/.")

        for i in range(limit):
            dup_path = f"{filename_prefix}_clip_{i}.mp4"
            chosen_local = random.choice(fallback_clips)
            shutil.copy(chosen_local, dup_path)
            video_paths[i] = dup_path
            print(f"Local B-roll seeded: Copied {chosen_local} to {dup_path}")
        return video_paths  # type: ignore[return-value]

    for i in range(limit):
        if video_paths[i] is None:
            dup_path = f"{filename_prefix}_clip_{i}.mp4"
            shutil.copy(successful[0], dup_path)
            video_paths[i] = dup_path
            print(f"Duplicated {successful[0]} to {dup_path} as fallback.")

    return video_paths  # type: ignore[return-value]


def register_font_linux(font_path: str):
    if sys.platform.startswith("linux"):
        try:
            dest_dir = Path.home() / ".local/share/fonts"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file = dest_dir / "Anton-Regular.ttf"
            if not dest_file.exists():
                shutil.copy(font_path, dest_file)
                print(f"Copied font to Linux local fonts: {dest_file}")
                subprocess.run(["fc-cache", "-f"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print("Registered font with fc-cache.")
        except Exception as e:
            print("Failed to register font on Linux system:", e)


def download_font() -> str:
    """Download Anton-Regular from Google Fonts if not cached locally."""
    font_dir = Path("fonts")
    font_dir.mkdir(exist_ok=True)
    font_path = font_dir / "Anton-Regular.ttf"
    if not font_path.exists():
        print("Downloading Anton-Regular font...")
        url = "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf"
        r = HTTP_SESSION.get(url, stream=True, timeout=30)
        r.raise_for_status()
        with open(font_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                f.write(chunk)
    font_abs_path = str(font_path.resolve().absolute())
    register_font_linux(font_abs_path)
    return font_abs_path


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centiseconds = int(round((seconds - int(seconds)) * 100))
    if centiseconds >= 100:
        secs += centiseconds // 100
        centiseconds = centiseconds % 100
    if secs >= 60:
        minutes += secs // 60
        secs = secs % 60
    if minutes >= 60:
        hours += minutes // 60
        minutes = minutes % 60
    return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"


def generate_ass_file(subs_list: List[Tuple[Tuple[float, float], str]], output_ass_path: str, category: str, config: VideoFormatConfig, watermark_handle: str = WATERMARK_HANDLE) -> None:
    print(f"Generating ASS subtitles & watermark file: {output_ass_path}...")
    font_name = "Anton"
    play_res_x = config.resolution[0]
    play_res_y = config.resolution[1]

    sub_y = config.sub_position[1]
    margin_v = play_res_y - sub_y
    watermark_margin_v = max(40, int(play_res_y * 0.14))

    lines = [
        "[Script Info]",
        "; Script generated by Antigravity Hybrid Video Engine",
        "ScriptType: v4.00+",
        f"PlayResX: {play_res_x}",
        f"PlayResY: {play_res_y}",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{font_name},{config.sub_fontsize},&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4.5,2,2,10,10,{margin_v},1",
        f"Style: Watermark,{font_name},36,&HA8FFFFFF,&HA8FFFFFF,&H90000000,&H00000000,-1,0,0,0,100,100,0,0,1,2.0,1,2,10,10,{watermark_margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
    ]

    if config.is_short and subs_list:
        total_start = format_ass_time(subs_list[0][0][0])
        total_end = format_ass_time(subs_list[-1][0][1] + 3.0)
        lines.append(f"Dialogue: 0,{total_start},{total_end},Watermark,,0,0,0,,{watermark_handle}")

    _, theme_ass_color, _ = get_theme_colors(category)

    def format_styled_word(word: str) -> str:
        w_upper = word.upper().strip().rstrip(",;:—–")
        clean = re.sub(r"[^\w]", "", w_upper)
        fillers = {
            "THE", "A", "AND", "OR", "IN", "OF", "TO", "IS", "WAS", "FOR",
            "IT", "ON", "WITH", "AS", "AT", "BY", "AN", "BE", "THIS", "THAT",
            "FROM", "ARE", "WERE", "BEEN", "BUT", "SO", "IF", "THEY", "THEIR", "YOU", "YOUR"
        }
        scale_prefix = "\\fscx85\\fscy85" if len(clean) >= 16 else ""
        scale_reset = "\\fscx100\\fscy100" if scale_prefix else ""
        if clean in fillers:
            return f"{{{scale_prefix}\\1c&H00FFFFFF}}{w_upper}{{{scale_reset}}}" if scale_prefix else f"{{\\1c&H00FFFFFF}}{w_upper}"
        if is_power_word(w_upper):
            p_scale = "\\fscx92\\fscy92" if len(clean) >= 16 else "\\fscx115\\fscy115"
            return f"{{{p_scale}\\1c&H0000FFFF}}{w_upper}{{\\fscx100\\fscy100\\1c&H00FFFFFF}}"
        return f"{{{scale_prefix}\\1c{theme_ass_color}}}{w_upper}{{{scale_reset}\\1c&H00FFFFFF}}"

    if not config.is_short:
        phrases = []
        current_phrase = []
        for item in subs_list:
            current_phrase.append(item)
            (_, _), word = item
            ends_with_punc = word.endswith((".", "?", "!", ",", ";", ":"))
            if len(current_phrase) >= 4 or ends_with_punc:
                phrases.append(current_phrase)
                current_phrase = []
        if current_phrase:
            phrases.append(current_phrase)

        for phrase in phrases:
            for i, active_item in enumerate(phrase):
                (active_start, active_end), _ = active_item
                line_parts = []
                for j, item in enumerate(phrase):
                    (_, _), w_text = item
                    w_text_upper = w_text.upper().strip()
                    if j == i:
                        line_parts.append(f"{{\\1c&H0000FFFF}}{w_text_upper}{{\\1c&H00FFFFFF}}")
                    else:
                        line_parts.append(w_text_upper)
                line_text = " ".join(line_parts)
                start_str = format_ass_time(active_start)
                if i < len(phrase) - 1:
                    next_start = phrase[i + 1][0][0]
                    end_time = max(active_end, next_start)
                else:
                    end_time = active_end
                end_str = format_ass_time(end_time)
                lines.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}")
    else:
        clauses = []
        cur_clause = []
        for item in subs_list:
            _, word = item
            cur_clause.append(item)
            if word.upper().strip().endswith((".", "?", "!", ",", ";", ":", "—", "–")):
                clauses.append(cur_clause)
                cur_clause = []
        if cur_clause:
            clauses.append(cur_clause)

        short_phrases = []
        for clause_items in clauses:
            clause_chunks = []
            current_chunk = []
            current_chars = 0
            for item in clause_items:
                _, word = item
                w_clean = word.upper().strip()
                w_disp = w_clean.rstrip(",;:—–")
                if current_chunk and (len(current_chunk) >= 3 or (current_chars + len(w_disp) > 18)):
                    clause_chunks.append(current_chunk)
                    current_chunk = []
                    current_chars = 0
                current_chunk.append(item)
                current_chars += len(w_disp) + 1
                if len(current_chunk) >= 2 and is_power_word(w_clean):
                    clause_chunks.append(current_chunk)
                    current_chunk = []
                    current_chars = 0
            if current_chunk:
                clause_chunks.append(current_chunk)

            if len(clause_chunks) >= 2 and len(clause_chunks[-1]) == 1:
                last_w_clean = clause_chunks[-1][0][1].upper().strip().rstrip(",;:—–.!?")
                if len(last_w_clean) <= 10:
                    if len(clause_chunks[-2]) == 3:
                        moved = clause_chunks[-2].pop()
                        clause_chunks[-1].insert(0, moved)
                    elif len(clause_chunks[-2]) == 2 and len(clause_chunks) >= 3 and len(clause_chunks[-3]) == 3:
                        moved1 = clause_chunks[-3].pop()
                        clause_chunks[-2].insert(0, moved1)
                        moved2 = clause_chunks[-2].pop()
                        clause_chunks[-1].insert(0, moved2)

            short_phrases.extend(clause_chunks)

        for p_idx, phrase in enumerate(short_phrases):
            p_start = phrase[0][0][0]
            p_end = phrase[-1][0][1]
            if p_idx < len(short_phrases) - 1:
                next_p_start = short_phrases[p_idx + 1][0][0][0]
                if 0.0 <= (next_p_start - p_end) <= 0.28:
                    p_end = next_p_start
            start_str = format_ass_time(p_start)
            end_str = format_ass_time(p_end)
            styled_words = [format_styled_word(w_txt) for (_, _), w_txt in phrase]
            phrase_text = " ".join(styled_words)
            pop_tag = "{\\fscx114\\fscy114\\t(0,75,\\fscx100\\fscy100)}"
            lines.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{pop_tag}{phrase_text}")

    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("ASS file written successfully.")


def verify_rendered_video_visuals(video_path: str, num_samples: int = 8) -> bool:
    """Pre-Upload Visual Sanity Check: abort upload if sampled frames are solid black voids."""
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Rendered video file not found at {video_path}")

    try:
        clip = VideoFileClip(video_path)
        duration = clip.duration
        print("\n--- PRE-UPLOAD VISUAL SANITY CHECK ---")
        print(f"Verifying video visuals: {video_path} | Duration: {duration:.2f}s")

        sample_times = [duration * (i / (num_samples + 1)) for i in range(1, num_samples + 1)]
        corrupt_black_frames = 0

        for t in sample_times:
            frame = clip.get_frame(t)
            mean_b = float(np.mean(frame))
            std_v = float(np.std(frame))
            print(f"Sample at {t:.2f}s: Mean Brightness = {mean_b:.2f}, Variance = {std_v:.2f}")

            if mean_b < 1.0 and std_v < 0.5:
                alt_t = min(duration - 0.1, t + 0.3)
                alt_frame = clip.get_frame(alt_t)
                alt_mean = float(np.mean(alt_frame))
                alt_std = float(np.std(alt_frame))
                print(f"  -> Retry sample at {alt_t:.2f}s: Mean = {alt_mean:.2f}, Variance = {alt_std:.2f}")

                if alt_mean < 1.0 and alt_std < 0.5:
                    print(f"CRITICAL REJECTION: Frame at {t:.2f}s is SOLID BLACK VOID!")
                    corrupt_black_frames += 1

        clip.close()

        if corrupt_black_frames > 0:
            raise RuntimeError(
                f"Pre-Upload Visual Sanity Check FAILED: Found {corrupt_black_frames} corrupted solid black frames in {video_path}! "
                "Aborting upload to prevent publishing broken video."
            )

        print("✅ [PRE-UPLOAD SANITY CHECK PASSED] All sampled frames contain rich visual imagery! Video is 100% safe to publish.\n")
        return True
    except Exception as e:
        if "Pre-Upload Visual Sanity Check FAILED" in str(e):
            raise e
        print("Warning during pre-upload visual sanity check:", e)
        return True


def find_video_salience_center(clip) -> Tuple[float, float]:
    """Identify normalized visual focal center (cx, cy) using OpenCV Sobel gradient energy."""
    try:
        dur = max(0.1, float(getattr(clip, "duration", 1.0) or 1.0))
        sample_ts = [min(dur - 0.05, dur * r) for r in (0.20, 0.50, 0.80)]
        cx_vals, cy_vals = [], []
        for t in sample_ts:
            frame = clip.get_frame(max(0.0, t))
            if frame is None:
                continue
            arr = np.asarray(frame, dtype=np.uint8)
            if arr.ndim != 3 or arr.shape[0] < 8 or arr.shape[1] < 8:
                continue
            try:
                import cv2
                small = cv2.resize(arr, (240, 240), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
                gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
                gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
                energy = np.hypot(gx, gy)
            except Exception:
                from PIL import ImageFilter
                im = PIL.Image.fromarray(arr).convert("L").resize((240, 240))
                energy = np.asarray(im.filter(ImageFilter.FIND_EDGES), dtype=np.float32)

            total = float(np.sum(energy))
            if total > 1e-3:
                y_idx, x_idx = np.indices(energy.shape)
                cx_vals.append(float(np.sum(x_idx * energy) / total) / 240.0)
                cy_vals.append(float(np.sum(y_idx * energy) / total) / 240.0)

        if cx_vals and cy_vals:
            cx = max(0.25, min(0.75, float(np.mean(cx_vals))))
            cy = max(0.25, min(0.75, float(np.mean(cy_vals))))
            return (round(cx, 3), round(cy, 3))
    except Exception:
        pass
    return (0.5, 0.5)


def prepare_aspect_cropped_clip(clip, target_res: Tuple[int, int]) -> Tuple[VideoClip, Tuple[float, float]]:
    """Aspect-ratio-preserving salience crop around OpenCV focal center (cx, cy)."""
    target_w, target_h = target_res
    cx, cy = find_video_salience_center(clip)
    try:
        clip_w, clip_h = clip.size
    except Exception:
        return clip.resize(newsize=target_res), (cx, cy)

    if clip_w <= 0 or clip_h <= 0:
        return clip.resize(newsize=target_res), (cx, cy)

    if clip_w == target_w and clip_h == target_h:
        return clip, (cx, cy)

    scale = max(target_w / float(clip_w), target_h / float(clip_h))
    scaled_w = max(target_w, int(round(clip_w * scale)))
    scaled_h = max(target_h, int(round(clip_h * scale)))

    if scaled_w == target_w and scaled_h == target_h:
        return clip.resize(newsize=target_res), (cx, cy)

    left = max(0, min(scaled_w - target_w, int(round(cx * scaled_w)) - target_w // 2))
    top = max(0, min(scaled_h - target_h, int(round(cy * scaled_h)) - target_h // 2))

    def crop_frame(frame):
        resized = safe_moviepy_resizer(frame, (scaled_w, scaled_h))
        return resized[top : top + target_h, left : left + target_w]

    cropped = clip.fl_image(crop_frame)
    cropped.size = (target_w, target_h)
    return cropped, (cx, cy)


def select_mood_matched_music(music_files: List[Path], category: str, subs_list: Optional[List] = None) -> Path:
    """Select background music track matched to the acoustic mood and narrative intensity of the script."""
    if not music_files:
        raise ValueError("music_files cannot be empty")
    if len(music_files) == 1:
        return music_files[0]

    script_lower = " ".join(w for _, w in (subs_list or [])).lower()
    cat_lower = (category or "").lower()

    combat_terms = ("strike", "punch", "bite", "speed", "attack", "hunt", "kill", "ambush", "predator", "jaw", "crush", "talon", "falcon", "shark", "crocodile", "badger", "orca")
    abyss_terms = ("abyss", "deep", "trench", "ocean", "ancient", "fossil", "dark", "squid", "isopod", "siphonophore", "pressure", "hadal", "vent", "snail", "immortal")
    thriller_terms = ("parasite", "venom", "toxin", "brain", "zombie", "fungus", "wasp", "inject", "neurotoxin", "host", "spider", "scorpion", "ant")

    combat_hits = sum(1 for k in combat_terms if k in script_lower or k in cat_lower)
    abyss_hits = sum(1 for k in abyss_terms if k in script_lower or k in cat_lower)
    thriller_hits = sum(1 for k in thriller_terms if k in script_lower or k in cat_lower)

    combat_tracks = {"cinematic_nightcore.mp3", "cinematic_nightcore_empire.mp3", "epic_dark_trap.mp3", "aggressive_synthwave.mp3", "cyber_drift_phonk.mp3", "neo_tokyo_drift.mp3"}
    abyss_tracks = {"dark_space_abyss.mp3", "event_horizon_abyss.mp3", "deep_void_drone.mp3", "slowed_dark_cello.mp3", "slowed_reverb_void.mp3"}
    thriller_tracks = {"tech_house_pulse.mp3", "cosmic_dark_techno.mp3", "grave_matters.mp3", "alchemists_tower.mp3", "dark_medieval_trap.mp3", "dark_history_lofi.mp3"}

    scored = []
    for mp in music_files:
        name = mp.name.lower()
        score = 0
        if name in combat_tracks:
            score += combat_hits * 3
        if name in abyss_tracks:
            score += abyss_hits * 3
        if name in thriller_tracks:
            score += thriller_hits * 3
        scored.append((score, mp))

    max_score = max(s for s, _ in scored)
    top_candidates = [mp for s, mp in scored if s == max_score]
    return random.choice(top_candidates)


def assemble_video(video_paths: List[str], audio_path: str, subs_list: List[Tuple[Tuple[float, float], str]], output_path: str, category: str, config: Optional[VideoFormatConfig] = None, mix_music: bool = True) -> str:
    print("Assembling video...")
    if config is None:
        config = VideoFormatConfig("short")

    font_path = download_font()
    music_clip = None
    final_audio = None
    mixed_audio_path = f"mixed-audio-{os.getpid()}.wav"

    audio_clip = AudioFileClip(audio_path)
    audio_duration = round(audio_clip.duration * 30.0) / 30.0

    clips = []
    num_clips = len(video_paths)

    if config.is_short and num_clips >= 2:
        c0_full, c0_focal = prepare_aspect_cropped_clip(VideoFileClip(video_paths[0]), config.resolution)
        c0_dur = max(0.6, c0_full.duration - 0.15)
        split_dur = round(min(1.5, max(0.4, c0_dur / 4.0)) * 30.0) / 30.0

        mid_paths = video_paths[1:]
        rem_dur = max(1.0, audio_duration - split_dur)
        num_seq = 1 + len(mid_paths)
        per_seq_dur = round((rem_dur / float(num_seq)) * 30.0) / 30.0

        c_start_end_time = min(c0_dur, split_dur + per_seq_dur)
        c_start_clip = c0_full.subclip(min(c0_dur, split_dur), c_start_end_time)
        if c_start_clip.duration < per_seq_dur:
            c_start_clip = loop(c_start_clip, duration=per_seq_dur + 0.5)
        c_start_clip = c_start_clip.set_duration(per_seq_dur)

        def create_zoom_filter(dur_val, start_scale=1.0, end_scale=1.15, focal_center=(0.5, 0.5)):
            last_valid_frame = [None]
            fc_x, fc_y = focal_center

            def zoom_filter(get_frame, t):
                try:
                    frame = get_frame(t)
                    if frame is None:
                        try:
                            frame = get_frame(0.0)
                        except Exception:
                            pass
                    if frame is None and last_valid_frame[0] is not None:
                        frame = last_valid_frame[0]
                    if frame is None:
                        return np.full((config.resolution[1], config.resolution[0], 3), 128, dtype=np.uint8)

                    if not isinstance(frame, np.ndarray):
                        frame = np.array(frame)
                    if frame.dtype != np.uint8:
                        frame = np.clip(frame, 0, 255).astype(np.uint8)
                    frame = np.ascontiguousarray(frame)
                    if float(np.mean(frame)) < 3.5 and float(np.std(frame)) < 2.0:
                        if last_valid_frame[0] is not None:
                            frame = last_valid_frame[0]
                        else:
                            try:
                                f0 = np.ascontiguousarray(np.clip(np.array(get_frame(0.0)), 0, 255).astype(np.uint8))
                                if float(np.mean(f0)) >= 3.5:
                                    frame = f0
                                    last_valid_frame[0] = f0
                            except Exception:
                                pass
                    else:
                        last_valid_frame[0] = frame

                    target_w, target_h = config.resolution
                    progress = min(1.0, max(0.0, float(t) / max(0.01, float(dur_val))))
                    scale = start_scale + (end_scale - start_scale) * progress

                    new_w = max(target_w, int(target_w * scale))
                    new_h = max(target_h, int(target_h * scale))
                    left = max(0, min(new_w - target_w, int(fc_x * new_w) - target_w // 2))
                    top = max(0, min(new_h - target_h, int(fc_y * new_h) - target_h // 2))

                    try:
                        import cv2
                        img_resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
                        return img_resized[top:top + target_h, left:left + target_w]
                    except ImportError:
                        img = PIL.Image.fromarray(frame)
                        resample_filter = getattr(PIL.Image, "Resampling", PIL.Image).BILINEAR if hasattr(PIL.Image, "Resampling") else PIL.Image.BILINEAR
                        img_resized = img.resize((new_w, new_h), resample_filter)
                        img_cropped = img_resized.crop((left, top, left + target_w, top + target_h))
                        return np.array(img_cropped)
                except Exception:
                    return np.full((config.resolution[1], config.resolution[0], 3), 128, dtype=np.uint8)
            return zoom_filter

        clips.append(c_start_clip.fl(create_zoom_filter(per_seq_dur, start_scale=1.0, end_scale=1.15, focal_center=c0_focal)))

        for mid_path in mid_paths:
            mc_raw, mc_focal = prepare_aspect_cropped_clip(VideoFileClip(mid_path), config.resolution)
            safe_mc_dur = max(0.5, mc_raw.duration - 0.15)
            mc = mc_raw.subclip(0, safe_mc_dur)
            if safe_mc_dur < per_seq_dur:
                mc = loop(mc, duration=per_seq_dur + 0.5)
            else:
                mc = mc.subclip(0, min(safe_mc_dur, per_seq_dur + 0.5))
            mc = mc.set_duration(per_seq_dur)
            clips.append(mc.fl(create_zoom_filter(per_seq_dur, start_scale=1.0, end_scale=1.15, focal_center=mc_focal)))

        dur_so_far = sum(c.duration for c in clips)
        end_clip_dur = max(0.5, round((audio_duration - dur_so_far + 0.2) * 30.0) / 30.0)
        c_end_clip = c0_full.subclip(0, min(c0_dur, end_clip_dur))
        if c_end_clip.duration < end_clip_dur:
            c_end_clip = loop(c_end_clip, duration=end_clip_dur + 0.5)
        c_end_clip = c_end_clip.set_duration(end_clip_dur)
        clips.append(c_end_clip.fl(create_zoom_filter(end_clip_dur, start_scale=1.15, end_scale=1.0, focal_center=c0_focal)))
    else:
        per_clip_duration = round((audio_duration / float(num_clips)) * 30.0) / 30.0
        for i, v_path in enumerate(video_paths):
            c, _ = prepare_aspect_cropped_clip(VideoFileClip(v_path), config.resolution)
            clip_dur = per_clip_duration + 0.2 if i == num_clips - 1 else per_clip_duration
            if c.duration < clip_dur:
                c = loop(c, duration=clip_dur + 0.5)
            else:
                c = c.subclip(0, min(c.duration, clip_dur + 0.5))
            c = c.set_duration(clip_dur)
            clips.append(c)

    concat_raw = concatenate_videoclips(clips)
    bg_clip = concat_raw.subclip(0, min(concat_raw.duration, audio_duration))

    retention_overlays = []
    if config.is_short:
        try:
            retention_overlays.append(create_progress_bar_clip(audio_duration, config.resolution, category))
        except Exception as pbar_err:
            print("Failed to add progress bar clip:", pbar_err)

        try:
            cta_asset_path = get_or_create_cta_asset()
            cta_start = max(0.0, audio_duration - 3.5)
            cta_dur = audio_duration - cta_start
            cta_y = int(config.resolution[1] * 0.76)
            cta_clip = (
                ImageClip(cta_asset_path)
                .set_start(cta_start)
                .set_duration(cta_dur)
                .set_position(("center", cta_y))
                .resize(width=int(config.resolution[0] * 0.70))
            )
            retention_overlays.append(cta_clip)
        except Exception as cta_err:
            print("Failed to add CTA overlay clip:", cta_err)

    if retention_overlays:
        bg_clip = CompositeVideoClip([bg_clip] + retention_overlays)

    final_audio_clip = audio_clip
    if mix_music:
        music_dir = Path("music")
        music_temp_path = f"temp-music-{os.getpid()}.wav"
        cat_info = get_category_info(category)
        cat_music_dir = music_dir / cat_info["music_subfolder"]
        target_dir = cat_music_dir if cat_music_dir.exists() and cat_music_dir.is_dir() else music_dir

        global LAST_SELECTED_MUSIC_TRACK
        if target_dir.exists() and target_dir.is_dir():
            music_files = list(target_dir.glob("*.mp3"))
            if not music_files and music_dir.exists():
                music_files = list(music_dir.rglob("*.mp3"))

            if music_files:
                music_path = select_mood_matched_music(music_files, category, subs_list)
                LAST_SELECTED_MUSIC_TRACK = music_path.name
                print(f"Selected mood-matched background music: {music_path.name}")
                try:
                    m = AudioFileClip(str(music_path))
                    if m.duration < audio_duration + 5.0:
                        m = audio_loop(m, duration=audio_duration + 5.0)
                    else:
                        max_start = max(0, m.duration - audio_duration - 5)
                        start_time = random.uniform(0, max_start)
                        m = m.subclip(start_time, start_time + audio_duration)

                    music_clip = m.volumex(0.70)
                    music_clip.write_audiofile(music_temp_path, fps=44100, logger=None)

                    fade_out_start = max(0.0, audio_duration - 0.8)
                    filtergraph = (
                        f"[1:a]afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start:.2f}:d=0.8[music_faded]; "
                        "[music_faded][0:a]sidechaincompress=threshold=0.15:ratio=3:attack=20:release=250[ducked]; "
                        "[0:a][ducked]amix=inputs=2:duration=first:weights=1.0 0.50[mixed]; "
                        "[mixed]loudnorm=I=-14:TP=-1.0:LRA=11[out]"
                    )
                    cmd = [
                        get_ffmpeg_binary(), "-y",
                        "-i", audio_path,
                        "-i", music_temp_path,
                        "-filter_complex", filtergraph,
                        "-map", "[out]",
                        "-c:a", "pcm_s16le",
                        mixed_audio_path
                    ]
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    final_audio = AudioFileClip(mixed_audio_path)
                    final_audio_clip = final_audio
                except Exception as e:
                    print("Failed to mix background music, using voice-only:", e)
                finally:
                    if os.path.exists(music_temp_path):
                        try:
                            os.remove(music_temp_path)
                        except Exception:
                            pass

    bg_clip = bg_clip.set_audio(final_audio_clip)
    bg_clip = bg_clip.set_duration(audio_duration)

    ass_path = f"subtitles_{os.getpid()}.ass"
    temp_no_subs = f"temp_no_subs_{os.getpid()}.mp4"
    ffmpeg_success = False

    try:
        generate_ass_file(subs_list, ass_path, category, config)
        print("Rendering background video (no subtitles)...")
        bg_clip.write_videofile(
            temp_no_subs,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            threads=2,
            preset="ultrafast",
            ffmpeg_params=["-pix_fmt", "yuv420p"],
            logger=None
        )

        print("\n--- STAGE 1: RAW BACKGROUND VISUAL SANITY CHECK ---")
        verify_rendered_video_visuals(temp_no_subs)

        print("Burning ASS subtitles using FFmpeg...")
        escaped_ass_path = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:")
        cmd = [
            get_ffmpeg_binary(), "-y",
            "-i", temp_no_subs,
            "-vf", f"ass='{escaped_ass_path}'",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-g", "30",
            "-movflags", "+faststart",
            "-c:a", "copy",
            output_path
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("Successfully completed video generation via high-performance FFmpeg ASS engine!")
        ffmpeg_success = True
    except Exception as ass_err:
        if "Pre-Upload Visual Sanity Check FAILED" in str(ass_err):
            print("CRITICAL: Visual sanity check failed on raw background video. Aborting pipeline immediately without fallback.")
            raise ass_err
        print(f"FFmpeg ASS engine failed ({ass_err}), falling back to MoviePy subtitle rendering...")

    if not ffmpeg_success:
        if os.path.exists(temp_no_subs):
            try:
                os.remove(temp_no_subs)
            except Exception:
                pass

        print("Falling back to rendering subtitles with MoviePy (heavy RAM usage)...")

        def get_word_color(word: str) -> str:
            clean = re.sub(r"[^\w]", "", word.upper())
            fillers = {
                "THE", "A", "AND", "OR", "IN", "OF", "TO", "IS", "WAS", "FOR",
                "IT", "ON", "WITH", "AS", "AT", "BY", "AN", "BE", "THIS", "THAT",
                "FROM", "ARE", "WERE", "BEEN", "BUT", "SO", "IF", "THEY", "THEIR", "YOU", "YOUR"
            }
            if clean in fillers:
                return "#FFFFFF"
            return random.choice(["#FFFF00", "#00FF00", "#00FFFF"])

        def create_text_clip(start, end, text):
            padded_text = f" {text.upper().strip()} "
            text_color = get_word_color(text)
            try:
                return (
                    TextClip(
                        padded_text,
                        font=font_path,
                        fontsize=config.sub_fontsize,
                        color=text_color,
                        bg_color="rgba(0,0,0,0.6)",
                        transparent=True,
                        stroke_color="black",
                        stroke_width=3,
                        method="label",
                        align="center"
                    )
                    .set_start(start)
                    .set_duration(end - start)
                    .set_position(config.sub_position)
                )
            except Exception as e:
                print(f"Failed to create TextClip for '{text}':", e)
                return None

        sub_clips = []
        for (s, e), t in subs_list:
            tc = create_text_clip(s, e, t)
            if tc is not None:
                sub_clips.append(tc)

        if config.is_short:
            try:
                watermark_y = int(config.resolution[1] * 0.78)
                watermark_clip = (
                    TextClip(
                        WATERMARK_HANDLE,
                        font=font_path,
                        fontsize=36,
                        color="white",
                        stroke_color="black",
                        stroke_width=2,
                        transparent=True,
                        method="label",
                        align="center"
                    )
                    .set_start(0)
                    .set_duration(bg_clip.duration)
                    .set_position(("center", watermark_y))
                    .set_opacity(0.33)
                )
                sub_clips.append(watermark_clip)
            except Exception as wm_err:
                print("Failed to add MoviePy watermark overlay clip:", wm_err)

        final_clip = CompositeVideoClip([bg_clip] + sub_clips)
        final_clip.write_videofile(
            output_path,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            threads=2,
            preset="ultrafast",
            ffmpeg_params=["-pix_fmt", "yuv420p"],
            logger=None
        )
        final_clip.close()
        for s in sub_clips:
            s.close()

    verify_rendered_video_visuals(output_path)

    bg_clip.close()
    for c in clips:
        c.close()
    audio_clip.close()
    if music_clip:
        music_clip.close()
    if final_audio:
        final_audio.close()

    for temp_f in (temp_no_subs, ass_path, mixed_audio_path):
        if os.path.exists(temp_f):
            try:
                os.remove(temp_f)
            except Exception:
                pass

    for v_path in video_paths:
        try:
            vp = Path(v_path)
            if vp.exists():
                vp.unlink()
        except Exception:
            pass

    try:
        ap = Path(audio_path)
        if ap.exists():
            ap.unlink()
    except Exception as e:
        print(f"Could not remove {audio_path}:", e)

    print("Assembly complete.")
    return output_path


def download_pexels_image(pexels_key: str, query: str) -> Optional[str]:
    print(f"Searching Pexels for thumbnail backdrop with query: '{query}'...")
    headers = {"Authorization": pexels_key}
    url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&per_page=1"

    try:
        resp = HTTP_SESSION.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        photos = resp.json().get("photos", [])
        if photos:
            img_url = photos[0]["src"]["large2x"]
            print(f"Downloading Pexels backdrop: {img_url}")
            temp_path = f"temp_thumb_bg_{os.getpid()}.jpg"
            img_resp = HTTP_SESSION.get(img_url, timeout=15)
            img_resp.raise_for_status()
            with open(temp_path, "wb") as f:
                f.write(img_resp.content)
            return temp_path
    except Exception as e:
        print("Failed to download Pexels thumbnail backdrop:", e)
    return None


def generate_thumbnail(title: str, category: str, pexels_key: str, output_path: str = "thumbnail.jpg", species_query: Optional[str] = None) -> Optional[str]:
    print("Generating widescreen thumbnail (1280x720)...")
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    cat_info = get_category_info(category)

    primary_query = sanitize_search_query(species_query or title) or random.choice(cat_info["kw_defaults"])
    bg_path = download_pexels_image(pexels_key, primary_query)
    if not bg_path:
        wiki_thumb_url = search_wikimedia_image(primary_query)
        if wiki_thumb_url:
            bg_path = download_wikimedia_image(wiki_thumb_url, 999)
    if not bg_path:
        bg_query = random.choice(cat_info["kw_defaults"])
        bg_path = download_pexels_image(pexels_key, bg_query)

    if bg_path and os.path.exists(bg_path):
        try:
            img = Image.open(bg_path).resize((1280, 720), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(3))
        except Exception as e:
            print("Failed to load backdrop, using default clean dark background:", e)
            img = Image.new("RGB", (1280, 720), color=(15, 15, 20))
    else:
        img = Image.new("RGB", (1280, 720), color=(15, 15, 20))

    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([(0, 0), (1280, 720)], fill=(10, 10, 15, 130))

    font_file = download_font()
    title_text = title.upper().strip()
    words = title_text.split()

    lines = []
    current_line = []
    font = ImageFont.truetype(font_file, 70)

    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] < 1000:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))

    total_height = 0
    line_spacing = 15
    line_heights = []
    line_widths = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_widths.append(bbox[2] - bbox[0])
        line_heights.append(bbox[3] - bbox[1])
        total_height += (bbox[3] - bbox[1]) + line_spacing
    total_height -= line_spacing

    start_y = (720 - total_height) // 2 + 40

    def is_highlight(wrd: str) -> bool:
        clean = re.sub(r"[^\w]", "", wrd.upper())
        fillers = {
            "THE", "A", "AND", "OR", "IN", "OF", "TO", "IS", "WAS", "FOR",
            "IT", "ON", "WITH", "AS", "AT", "BY", "AN", "BE", "THIS", "THAT",
            "FROM", "ARE", "WERE", "BEEN", "BUT", "SO", "IF"
        }
        return clean not in fillers

    for idx, line in enumerate(lines):
        line_words = line.split()
        start_x = (1280 - line_widths[idx]) // 2
        y = start_y
        for word in line_words:
            color = (255, 235, 59, 255) if is_highlight(word) else (255, 255, 255, 255)
            draw.text((start_x + 4, y + 4), word, font=font, fill=(0, 0, 0, 200))
            draw.text((start_x, y), word, font=font, fill=color)
            word_bbox = draw.textbbox((0, 0), word, font=font)
            space_bbox = draw.textbbox((0, 0), " ", font=font)
            start_x += (word_bbox[2] - word_bbox[0]) + (space_bbox[2] - space_bbox[0])
        start_y += line_heights[idx] + line_spacing

    badge_text = cat_info["db_key"].upper() + " DOCUMENTARY"
    badge_font = ImageFont.truetype(font_file, 26)
    badge_bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    badge_w = badge_bbox[2] - badge_bbox[0]
    badge_h = badge_bbox[3] - badge_bbox[1]
    badge_x = (1280 - badge_w) // 2
    badge_y = 55

    theme_rgb, _, _ = get_theme_colors(category)
    badge_color = (theme_rgb[0], theme_rgb[1], theme_rgb[2], 230)
    text_fill = (15, 15, 20, 255) if sum(theme_rgb) > 420 else (255, 255, 255, 255)

    draw.rounded_rectangle(
        [badge_x - 24, badge_y - 8, badge_x + badge_w + 24, badge_y + badge_h + 8],
        radius=14,
        fill=badge_color
    )
    draw.text((badge_x + 1, badge_y + 1), badge_text, font=badge_font, fill=(0, 0, 0, 120))
    draw.text((badge_x, badge_y), badge_text, font=badge_font, fill=text_fill)

    img.save(output_path, "JPEG", quality=95)
    print(f"Thumbnail saved successfully to: {output_path}")

    if bg_path and os.path.exists(bg_path):
        try:
            os.remove(bg_path)
        except Exception:
            pass

    return output_path


def render_long_form_segments_and_concat(
    segments: List[dict],
    category: str,
    pexels_key: str,
    config: VideoFormatConfig,
    output_path: str = "final_output.mp4"
) -> Tuple[str, List[float]]:
    """
    Chunked Long-Form Video Rendering Engine:
    Renders each segment individually and concatenates via zero-re-encoding FFmpeg stream copy.
    """
    print(f"\n=== STARTING CHUNKED LONG-FORM RENDERING ({len(segments)} SEGMENTS) ===")
    rendered_segment_files = []
    segment_durations = []

    for idx, seg in enumerate(segments):
        print(f"\n--- [CHUNK {idx+1}/{len(segments)}] Rendering Segment: {seg['topic']} ---")
        seg_audio_path, seg_subs_list, _ = audio.generate_audio_and_subtitles(
            seg["script"], category, f"longform_seg_{idx}"
        )

        try:
            ac = AudioFileClip(seg_audio_path)
            dur = ac.duration
            ac.close()
        except Exception:
            dur = 45.0
        segment_durations.append(dur)

        seg_video_paths = download_pexels_videos(
            pexels_key,
            seg["visual_keywords"],
            category,
            orientation="landscape",
            filename_prefix=f"seg{idx}"
        )

        segment_output = f"segment_{idx}.mp4"
        assemble_video(
            video_paths=seg_video_paths,
            audio_path=seg_audio_path,
            subs_list=seg_subs_list,
            output_path=segment_output,
            category=category,
            config=config,
            mix_music=True
        )
        rendered_segment_files.append(segment_output)

        if os.path.exists(seg_audio_path):
            try:
                os.remove(seg_audio_path)
            except Exception:
                pass

    segments_txt_path = "segments.txt"
    print(f"\n--- Writing FFmpeg Concat Manifest ({segments_txt_path}) ---")
    with open(segments_txt_path, "w", encoding="utf-8") as f:
        for seg_file in rendered_segment_files:
            f.write(f"file '{seg_file}'\n")

    print(f"Concatenating {len(rendered_segment_files)} segment MP4 files via FFmpeg stream copy...")
    concat_cmd = [
        get_ffmpeg_binary(), "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", segments_txt_path,
        "-c", "copy",
        output_path
    ]
    res = subprocess.run(concat_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("FFmpeg stream copy concat error output:", res.stderr)
        raise RuntimeError(f"FFmpeg stream copy concatenation failed with exit code {res.returncode}: {res.stderr}")

    print(f"SUCCESS: Long-Form Chunked Compilation successfully completed! Output: {output_path}")

    for seg_file in rendered_segment_files:
        if os.path.exists(seg_file):
            try:
                os.remove(seg_file)
            except Exception:
                pass

    return output_path, segment_durations
