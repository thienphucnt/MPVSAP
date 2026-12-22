"""Kokoro-82M ONNX neural TTS, acoustic-valley alignment, Edge-TTS fallback, and audio mastering.

Constraint: No top-level `moviepy` imports so `scripts/validate_kokoro.py` stays lightweight.
"""

import asyncio
import os
import re
import subprocess
import urllib.request
import zipfile
from pathlib import Path
from typing import List, Tuple

from mpvsap.config import get_category_info, get_ffmpeg_binary

LAST_USED_VOICE_ACTOR = "am_fenrir (Kokoro-82M ONNX)"

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
MIN_KOKORO_MODEL_SIZE = 300 * 1024 * 1024   # 300 MB
MIN_KOKORO_VOICES_SIZE = 25 * 1024 * 1024   # 25 MB


def master_tts_audio(input_wav: str, output_wav: str) -> str:
    """Master TTS audio with Studio Audio Chain (80Hz Highpass filter, 2500Hz EQ boost, dynamic compand compressor)."""
    try:
        cmd = [
            get_ffmpeg_binary(), "-y",
            "-i", input_wav,
            "-af", "highpass=f=80,equalizer=f=2500:width_type=o:width=1:g=2,compand=attacks=0.02:decays=0.2:points=-60/-60|-24/-12|-12/-6|0/-3:gain=2",
            "-c:a", "pcm_s16le",
            output_wav
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("Studio audio mastering chain applied successfully.")
        return output_wav
    except Exception as e:
        print("Studio audio mastering chain fallback to raw audio:", e)
        return input_wav


def trim_trailing_silence(audio_path: str, silence_threshold_db: float = -45.0, padding_ms: float = 50.0) -> str:
    """
    Analyze audio samples from the end backward and trim trailing silence below silence_threshold_db,
    leaving a padding_ms (default 50ms) room-tone decay buffer for seamless looping speech cadence.
    """
    try:
        import numpy as np
        import soundfile as sf

        data, samplerate = sf.read(audio_path)
        if len(data) == 0:
            return audio_path

        if data.ndim > 1:
            amplitude = np.max(np.abs(data), axis=1)
        else:
            amplitude = np.abs(data)

        amplitude_db = 20 * np.log10(np.maximum(amplitude, 1e-7))
        above_thresh_indices = np.where(amplitude_db > silence_threshold_db)[0]

        if len(above_thresh_indices) == 0:
            return audio_path

        last_sample_idx = above_thresh_indices[-1]
        padding_samples = int((padding_ms / 1000.0) * samplerate)
        trim_end_idx = min(len(data), last_sample_idx + padding_samples)

        if trim_end_idx < len(data):
            trimmed_data = data[:trim_end_idx]
            sf.write(audio_path, trimmed_data, samplerate)
            print(f"Trimmed trailing silence: reduced audio duration by {((len(data) - trim_end_idx) / samplerate):.3f}s (padding: {padding_ms}ms).")

        return audio_path
    except Exception as e:
        print("Trailing silence trim notice:", e)
        return audio_path


def ensure_kokoro_model_files(verbose: bool = False) -> Tuple[Path, Path]:
    """Ensure Kokoro-v1.0 ONNX model weights and voices files exist and pass integrity checks."""
    cache_dir = Path.home() / ".cache" / "kokoro"
    cache_dir.mkdir(parents=True, exist_ok=True)

    model_path = cache_dir / "kokoro-v1.0.onnx"
    voices_path = cache_dir / "voices-v1.0.bin"

    def is_voices_zip_valid(path: Path) -> bool:
        if not path.exists() or path.stat().st_size < MIN_KOKORO_VOICES_SIZE:
            return False
        try:
            with zipfile.ZipFile(str(path), "r") as zf:
                bad = zf.testzip()
                return bad is None and len(zf.namelist()) > 0
        except Exception as e:
            print(f"Kokoro voices ZIP integrity check failed: {e}")
            return False

    def is_model_valid(path: Path) -> bool:
        return path.exists() and path.stat().st_size >= MIN_KOKORO_MODEL_SIZE

    def robust_download(url: str, dest: Path):
        temp = dest.with_suffix(".tmp")
        print(f"Downloading Kokoro asset '{dest.name}'...")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MPVSAP/3.0 KokoroDownloader"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                with open(temp, "wb") as f:
                    while True:
                        chunk = resp.read(2 * 1024 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
            temp.replace(dest)
            print(f"Downloaded '{dest.name}' ({dest.stat().st_size / 1024 / 1024:.1f} MB)")
        except Exception as e:
            if temp.exists():
                temp.unlink(missing_ok=True)
            raise RuntimeError(f"Failed to download Kokoro asset '{dest.name}': {e}") from e

    if not is_model_valid(model_path):
        if model_path.exists():
            print(f"Kokoro model invalid ({model_path.stat().st_size} bytes < {MIN_KOKORO_MODEL_SIZE}). Re-downloading...")
            model_path.unlink(missing_ok=True)
        robust_download(KOKORO_MODEL_URL, model_path)
    elif verbose:
        print(f"Model OK: {model_path.name} ({model_path.stat().st_size / 1e6:.1f} MB)")

    if not is_voices_zip_valid(voices_path):
        if voices_path.exists():
            print("Kokoro voices-v1.0.bin ZIP invalid or corrupt. Purging and re-downloading...")
            voices_path.unlink(missing_ok=True)
        robust_download(KOKORO_VOICES_URL, voices_path)
        if not is_voices_zip_valid(voices_path):
            raise RuntimeError("voices-v1.0.bin failed ZIP integrity check after fresh download. Cannot continue.")
    elif verbose:
        with zipfile.ZipFile(str(voices_path)) as zf:
            entry_count = len(zf.namelist())
        print(f"Voices OK: {voices_path.name} ({voices_path.stat().st_size / 1e6:.1f} MB, {entry_count} voice entries, ZIP valid)")

    return model_path, voices_path


def sanitize_script_for_tts(text: str) -> str:
    """Strip markdown symbols and apply phonetic acronym expansions so TTS engine pronounces terms naturally."""
    if not text:
        return ""
    clean = re.sub(r"\[.*?\]", "", text)
    clean = re.sub(r"\([^\)]*(?:pause|gasp|sigh|music|laughter|chuckle)[^\)]*\)", "", clean, flags=re.IGNORECASE)

    clean = re.sub(r"\bWWI\b|\bWW1\b", "World War One", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\bWWII\b|\bWW2\b", "World War Two", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\bUS\b", "United States", clean)
    clean = re.sub(r"\bUK\b", "United Kingdom", clean)

    clean = re.sub(r"[*_~`#]+", "", clean)
    clean = clean.replace("’", "'").replace("‘", "'")
    clean = re.sub(r'["“”]', "", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def get_syllable_count(word: str) -> int:
    """Estimate syllable count of an English word for phonetic duration weighting."""
    w = re.sub(r"[^\w]", "", word.lower())
    if not w or len(w) <= 3:
        return 1
    vowels = "aeiouy"
    count = 0
    prev_is_vowels = False
    for char in w:
        is_v = char in vowels
        if is_v and not prev_is_vowels:
            count += 1
        prev_is_vowels = is_v
    if w.endswith("e") and not w.endswith("le") and count > 1:
        count -= 1
    return max(1, count)


_UNSTRESSED_FUNCTION_WORDS = {
    "the", "a", "an", "to", "in", "of", "on", "at", "by", "for",
    "with", "and", "or", "as", "is", "was", "its", "it", "into", "from", "that", "this"
}


def align_clause_words_to_acoustic_valleys(
    kokoro_instance,
    clause_text: str,
    clause_samples,
    sample_rate: int,
    clause_start_sec: float,
) -> List[Tuple[float, float, str]]:
    """
    Align words inside a single synthesized Kokoro clause waveform to exact acoustic RMS valleys.
    """
    import numpy as np

    c_dur = len(clause_samples) / float(sample_rate) if sample_rate > 0 else 0.0
    word_matches = re.findall(r"(\w+(?:[\-']\w+)*)([.,!?;:—–]*)", clause_text)
    if not word_matches or c_dur <= 0.0:
        return []
    if len(word_matches) == 1:
        w, p = word_matches[0]
        return [(round(clause_start_sec, 2), round(clause_start_sec + c_dur, 2), f"{w}{p}".upper())]

    hop = max(1, int(0.005 * sample_rate))
    win = max(hop, int(0.015 * sample_rate))
    if len(clause_samples) >= win:
        rms = np.array([
            np.sqrt(np.mean(clause_samples[i : min(len(clause_samples), i + win)] ** 2))
            for i in range(0, len(clause_samples), hop)
        ])
        rms_norm = rms / (float(np.max(rms)) + 1e-8)
    else:
        rms_norm = np.zeros(max(1, len(clause_samples) // hop))

    weights = []
    for w, p in word_matches:
        try:
            pho = kokoro_instance.tokenizer.phonemize(w, lang="en-us")
            toks = kokoro_instance.tokenizer.tokenize(pho)
            tc = max(1, len(toks))
        except Exception:
            tc = max(1, len(w))
        wt = float(tc) ** 0.78
        if w.lower() in _UNSTRESSED_FUNCTION_WORDS:
            wt *= 0.62
        weights.append((w, p, wt))

    total_wt = sum(wt for _, _, wt in weights)
    raw_bounds = [0.0]
    acc = 0.0
    for _, _, wt in weights:
        acc += (wt / total_wt) * c_dur
        raw_bounds.append(acc)

    snapped = [0.0]
    for idx in range(1, len(raw_bounds) - 1):
        t_est = raw_bounds[idx]
        prev_t = snapped[-1] + 0.05
        next_t = raw_bounds[idx + 1] - 0.05
        lo_t = max(prev_t, t_est - 0.065)
        hi_t = min(next_t, t_est + 0.065)
        if hi_t > lo_t and len(rms_norm) > 2:
            lo_idx = max(0, int(lo_t / 0.005))
            hi_idx = min(len(rms_norm) - 1, int(hi_t / 0.005))
            if hi_idx > lo_idx:
                indices = np.arange(lo_idx, hi_idx + 1)
                dist_pen = 0.15 * np.abs(indices * 0.005 - t_est) / 0.065
                best_idx = lo_idx + int(np.argmin(rms_norm[lo_idx : hi_idx + 1] + dist_pen))
                snapped.append(best_idx * 0.005)
            else:
                snapped.append(t_est)
        else:
            snapped.append(t_est)
    snapped.append(c_dur)

    out = []
    for i, (w, p, _) in enumerate(weights):
        s_sec = round(clause_start_sec + snapped[i], 2)
        e_sec = round(clause_start_sec + snapped[i + 1], 2)
        if e_sec <= s_sec:
            e_sec = round(s_sec + 0.05, 2)
        out.append((s_sec, e_sec, f"{w}{p}".upper()))
    return out


def calculate_kokoro_native_phoneme_timestamps(kokoro_instance, text: str, total_duration: float) -> List[Tuple[float, float, str]]:
    """Kokoro Prosodic Phoneme Token Alignment Fallback."""
    tokens = re.findall(r"(\w+(?:[\-']\w+)*)([.,!?;:—–]*)\s*", text)
    if not tokens:
        return []

    word_items = []
    for word, punct in tokens:
        clean_w = word.strip()
        if not clean_w:
            continue

        try:
            pho = kokoro_instance.tokenizer.phonemize(clean_w, lang="en-us")
            toks = kokoro_instance.tokenizer.tokenize(pho)
            token_count = max(1, len(toks))
        except Exception:
            token_count = max(1, len(clean_w))

        weighted_tokens = float(token_count) ** 0.78
        if clean_w.lower() in _UNSTRESSED_FUNCTION_WORDS:
            weighted_tokens *= 0.62

        pause_tokens = 0.0
        if "..." in punct or "—" in punct or "–" in punct:
            pause_tokens = 3.5
        elif any(p in punct for p in [".", "!", "?"]):
            pause_tokens = 3.0
        elif any(p in punct for p in [",", ";", ":"]):
            pause_tokens = 1.6

        word_items.append((clean_w, punct, weighted_tokens, pause_tokens))

    total_tokens = sum(tc + pt for _, _, tc, pt in word_items)
    if total_tokens <= 0:
        return []

    seconds_per_token = total_duration / total_tokens
    timestamps = []
    current_sec = 0.0

    for word, punct, weighted_tokens, pause_tokens in word_items:
        word_dur = weighted_tokens * seconds_per_token
        pause_dur = pause_tokens * seconds_per_token

        start_sec = round(current_sec, 2)
        end_sec = round(current_sec + word_dur, 2)
        timestamps.append((start_sec, end_sec, f"{word}{punct}".upper()))

        current_sec += word_dur + pause_dur

    return timestamps


def synthesize_kokoro_audio_and_timestamps(text: str, category: str, audio_path: str, voice_mode: str = "solo") -> List[Tuple[float, float, str]]:
    """
    Synthesize local CPU neural audio using Kokoro-82M ONNX with Clause-Locked
    Sample Anchoring and Acoustic Valley Word-Boundary Alignment.
    """
    import importlib.metadata
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro

    clean_text = sanitize_script_for_tts(text)

    kokoro_ver = importlib.metadata.version("kokoro-onnx")
    print(f"Initializing Kokoro-82M ONNX engine (kokoro-onnx v{kokoro_ver})...")

    model_path, voices_path = ensure_kokoro_model_files()
    kokoro = Kokoro(str(model_path), str(voices_path))

    cat_info = get_category_info(category)
    db_key = cat_info.get("db_key", "superpowers")
    primary_voice = "am_fenrir"
    hook_voice = "af_heart"
    speech_speed = 1.10

    raw_clauses = re.findall(r"[^.,!?;:—–]+[.,!?;:—–]*", clean_text)
    clauses = [c.strip() for c in raw_clauses if c.strip()]
    if not clauses:
        clauses = [clean_text]

    hook_end_idx = -1
    if voice_mode == "duo" and len(clauses) > 1:
        for idx, cl in enumerate(clauses[:-1]):
            if cl.endswith((".", "!", "?")):
                hook_end_idx = idx
                break
        if hook_end_idx == -1:
            hook_end_idx = 0

    print(f"Synthesizing Clause-Locked Kokoro-82M Neural Speech ({len(clauses)} clauses, mode='{voice_mode}', primary='{primary_voice}', speed={speech_speed}, category='{db_key}')...")

    all_audio_segments = []
    all_word_timestamps: List[Tuple[float, float, str]] = []
    cursor_samples = 0
    sample_rate = 24000

    for idx, clause in enumerate(clauses):
        active_voice = hook_voice if (voice_mode == "duo" and idx <= hook_end_idx) else primary_voice
        try:
            c_samples, sample_rate = kokoro.create(clause, voice=active_voice, speed=speech_speed, lang="en-us", trim=True)
        except Exception:
            c_samples, sample_rate = kokoro.create(clause, voice=primary_voice, speed=speech_speed, lang="en-us", trim=True)
        if len(c_samples) == 0:
            continue

        clause_start_sec = cursor_samples / float(sample_rate)
        clause_words = align_clause_words_to_acoustic_valleys(
            kokoro, clause, c_samples, sample_rate, clause_start_sec
        )
        all_word_timestamps.extend(clause_words)

        all_audio_segments.append(c_samples)
        cursor_samples += len(c_samples)

        if idx < len(clauses) - 1:
            pause_sec = 0.24 if clause.endswith((".", "!", "?")) else 0.12
            pause_samples = int(round(pause_sec * sample_rate))
            all_audio_segments.append(np.zeros(pause_samples, dtype=np.float32))
            cursor_samples += pause_samples
        else:
            tail_samples = int(round(0.05 * sample_rate))
            all_audio_segments.append(np.zeros(tail_samples, dtype=np.float32))
            cursor_samples += tail_samples

    if all_audio_segments:
        samples = np.concatenate(all_audio_segments)
        sf.write(audio_path, samples, sample_rate)
        return all_word_timestamps

    samples, sample_rate = kokoro.create(clean_text, voice=primary_voice, speed=speech_speed, lang="en-us")
    sf.write(audio_path, samples, sample_rate)
    total_duration = len(samples) / float(sample_rate)
    return calculate_kokoro_native_phoneme_timestamps(kokoro, clean_text, total_duration)


async def synthesize_speech_and_get_timestamps(text: str, voice: str, audio_path: str, rate: str = "+12%") -> List[Tuple[float, float, str]]:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words = []

    with open(audio_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_sec = chunk["offset"] / 10000000.0
                duration_sec = chunk["duration"] / 10000000.0
                end_sec = start_sec + duration_sec
                word_text = chunk["text"].strip()
                clean_word = re.sub(r"[^\w\s\-'’]", "", word_text)
                if clean_word:
                    words.append((start_sec, end_sec, clean_word))

    return words


def generate_audio_and_subtitles(script_text: str, category: str, topic: str = "", voice_mode: str = "solo") -> Tuple[str, List[Tuple[Tuple[float, float], str]], str]:
    global LAST_USED_VOICE_ACTOR
    clean_topic = re.sub(r"[^\w]", "_", topic) if topic else "voice"
    raw_audio_path = f"{clean_topic}.wav"

    clean_script = sanitize_script_for_tts(script_text)

    words = []
    voice_used = ""
    kokoro_voice = "af_heart + am_fenrir" if voice_mode == "duo" else "am_fenrir"

    try:
        print(f"Generating Local Neural TTS voiceover via Kokoro-82M ONNX ({kokoro_voice}, mode={voice_mode})...")
        words = synthesize_kokoro_audio_and_timestamps(clean_script, category, raw_audio_path, voice_mode=voice_mode)
        voice_used = f"{kokoro_voice} (Kokoro-82M ONNX)"
    except Exception as e:
        import traceback
        print(f"Kokoro-82M TTS fallback due to [{type(e).__name__}]: {e}")
        traceback.print_exc()
        primary_voice = "en-US-BrianNeural"
        fallback_voice = "en-US-AndrewNeural"
        try:
            words = asyncio.run(synthesize_speech_and_get_timestamps(clean_script, primary_voice, raw_audio_path))
            voice_used = f"{primary_voice} (Edge-TTS Fallback)"
        except Exception:
            words = asyncio.run(synthesize_speech_and_get_timestamps(script_text, fallback_voice, raw_audio_path))
            voice_used = f"{fallback_voice} (Edge-TTS Fallback)"

    mastered_audio_path = f"{clean_topic}_mastered.wav"
    audio_path = master_tts_audio(raw_audio_path, mastered_audio_path)
    if audio_path != raw_audio_path and os.path.exists(raw_audio_path):
        try:
            os.remove(raw_audio_path)
        except OSError:
            pass
    audio_path = trim_trailing_silence(audio_path, silence_threshold_db=-45.0, padding_ms=50.0)

    subs_list = []
    for start_sec, end_sec, text in words:
        if text:
            subs_list.append(((start_sec, end_sec), text.upper()))

    LAST_USED_VOICE_ACTOR = voice_used
    print(f"Generated {len(subs_list)} short-burst subtitle cues. Voice: {voice_used}")
    return audio_path, subs_list, voice_used
