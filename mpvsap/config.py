"""
Shared configuration, constants, UTC helpers, metadata sanitization, and topic deduplication.

Constraint: Only Python standard library + `requests` may be imported at module top level
so lightweight scripts (`maintenance_sync.py`, `scripts/validate_kokoro.py`) never pull in MoviePy.
"""

import datetime
import os
import re
import shutil
import socket
from pathlib import Path
from typing import List, Optional, Tuple

import requests

# Enforce global 45-second socket timeout to prevent network upload hangs
socket.setdefaulttimeout(45)

# Auto-load .env file variables if present
_env_path = Path(".env")
if _env_path.exists():
    for _line in _env_path.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip("'\""))

# Global shared HTTP session for connection pooling
HTTP_SESSION = requests.Session()
HTTP_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
})

WIKIMEDIA_HEADERS = {
    "User-Agent": "MPVSAP_VideoBot/2.5 (https://github.com/thienphucnt/MPVSAP; bot@mpvsap.org)"
}

WATERMARK_HANDLE = os.getenv("WATERMARK_HANDLE", "@WildApexShorts")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")


def utc_now() -> datetime.datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.datetime.now(datetime.timezone.utc)


def utc_iso() -> str:
    """Return ISO-8601 UTC timestamp string ending in 'Z'."""
    return utc_now().isoformat().replace("+00:00", "Z")


# Global mapping for our four unified Extreme Wildlife & Biology sub-pillars
CATEGORIES = {
    "Bizarre Biological Superpowers": {
        "db_key": "superpowers",
        "playlist_env": "YT_PLAYLIST_SPACE",
        "topic_desc": "an organism with a real, verifiable biological superpower that seems to break physics or aging (e.g. biological immortality, cavitation punch, limb/brain regeneration, extreme thermal or sonic weapons)",
        "tone": "authoritative, punchy, visceral scientific documentary",
        "music_subfolder": "space",
        "kw_examples": "superpowers: 'mantis shrimp closeup', 'jellyfish underwater', 'octopus reef', 'axolotl amphibian', 'coral reef macro'",
        "kw_defaults": ["jellyfish underwater", "octopus closeup", "coral reef underwater", "tropical fish swimming", "deep blue ocean", "marine life closeup", "shrimp underwater", "sea turtle"],
        "yt_tags": ["shorts", "animals", "wildlife", "nature", "biology", "animalfacts"],
        "title_hashtags": "#animals #nature #shorts",
        "yt_category_id": "15"
    },
    "Apex Predators & Deadly Matchups": {
        "db_key": "predators",
        "playlist_env": "YT_PLAYLIST_HISTORY",
        "topic_desc": "lethal hunting mechanics, evolutionary combat adaptations, and surprising real-world predator-prey matchups",
        "tone": "high-tension, authoritative, visceral wildlife documentary",
        "music_subfolder": "history",
        "kw_examples": "predators: 'lion hunting', 'grizzly bear', 'crocodile water', 'great white shark', 'eagle flying'",
        "kw_defaults": ["lioness hunting", "grizzly bear", "crocodile underwater", "shark swimming", "hawk flying", "wild predator", "cheetah running", "wolf pack"],
        "yt_tags": ["shorts", "wildlife", "predators", "nature", "animals", "survival"],
        "title_hashtags": "#wildlife #predators #shorts",
        "yt_category_id": "15"
    },
    "Mind-Control Parasites & Venom": {
        "db_key": "parasites",
        "playlist_env": "YT_PLAYLIST_TECH",
        "topic_desc": "visceral biological horror grounded in 100% real zoology: host-hijacking parasites, neurotoxins, and lethal venoms",
        "tone": "dark, gripping, scientifically accurate zoological thriller",
        "music_subfolder": "tech",
        "kw_examples": "parasites: 'praying mantis macro', 'ants colony', 'scorpion closeup', 'wasp insect', 'venomous snake'",
        "kw_defaults": ["ants macro", "praying mantis", "scorpion closeup", "spider web macro", "rattlesnake closeup", "poisonous frog", "wasp macro", "beetle closeup"],
        "yt_tags": ["shorts", "biology", "parasites", "venom", "naturefacts", "science"],
        "title_hashtags": "#nature #biology #shorts",
        "yt_category_id": "15"
    },
    "Deep Sea & Prehistoric Survivors": {
        "db_key": "deep_sea",
        "playlist_env": "YT_PLAYLIST_SPACE",
        "topic_desc": "abyssal deep-sea anomalies and living fossils that have survived multiple mass extinctions unchanged",
        "tone": "ominous, awe-inspiring, scientifically grounded ocean documentary",
        "music_subfolder": "space",
        "kw_examples": "deep_sea: 'deep sea jellyfish', 'shark underwater dark', 'giant squid ocean', 'crab underwater', 'bioluminescent fish'",
        "kw_defaults": ["deep sea underwater", "bioluminescent jellyfish", "shark dark water", "ocean abyss", "crab ocean floor", "stingray swimming", "octopus dark ocean", "eel underwater"],
        "yt_tags": ["shorts", "ocean", "deepsea", "marinebiology", "wildlife", "animals"],
        "title_hashtags": "#ocean #deepsea #shorts",
        "yt_category_id": "15"
    }
}

LEGACY_CATEGORY_ALIASES = {
    "superpowers": "Bizarre Biological Superpowers",
    "predators": "Apex Predators & Deadly Matchups",
    "parasites": "Mind-Control Parasites & Venom",
    "deep_sea": "Deep Sea & Prehistoric Survivors",
    "space": "Bizarre Biological Superpowers",
    "scary space mysteries": "Bizarre Biological Superpowers",
    "history": "Apex Predators & Deadly Matchups",
    "morbid or silly history facts": "Apex Predators & Deadly Matchups",
    "tech": "Mind-Control Parasites & Venom",
    "exciting tech facts": "Mind-Control Parasites & Venom",
}

CATEGORY_ANGLE_POOLS = {
    "superpowers": [
        "Physics-Defying Anatomy",
        "Biological Immortality",
        "Cellular Regeneration",
        "Sonic & Thermal Weapons",
        "Evolutionary Cheat Codes",
        "Extreme Survival Limits",
        "Microscopic Titans"
    ],
    "predators": [
        "Lethal Hunting Mechanics",
        "Apex Predator Showdown",
        "Evolutionary Overkill",
        "Unstoppable Bite Force",
        "Stealth Ambush Tactics",
        "Venom Immunity",
        "Pack Strategy Mastery"
    ],
    "parasites": [
        "Neural Host Hijacking",
        "Biochemical Mind Control",
        "Lethal Neurotoxin Cocktail",
        "Parasitic Body Snatchers",
        "Venomous Precision",
        "Zombie Behavior Manipulation",
        "Chemical Warfare"
    ],
    "deep_sea": [
        "Abyssal Zone Nightmares",
        "Prehistoric Living Fossils",
        "Crushing Pressure Adaptations",
        "Bioluminescent Lures",
        "Mass Extinction Survivors",
        "Alien Ocean Anatomy",
        "Deep Trench Giants"
    ],
    "space": [
        "Physics-Defying Anatomy",
        "Biological Immortality",
        "Cellular Regeneration",
        "Sonic & Thermal Weapons",
        "Evolutionary Cheat Codes"
    ],
    "history": [
        "Lethal Hunting Mechanics",
        "Apex Predator Showdown",
        "Evolutionary Overkill",
        "Unstoppable Bite Force",
        "Stealth Ambush Tactics"
    ],
    "tech": [
        "Neural Host Hijacking",
        "Biochemical Mind Control",
        "Lethal Neurotoxin Cocktail",
        "Parasitic Body Snatchers",
        "Venomous Precision"
    ]
}

_CURATED_SPECIES_SEED_BANK = {
    "superpowers": [
        "Peacock mantis shrimp", "Pistol shrimp", "Tardigrade", "Immortal jellyfish",
        "Axolotl", "Bombardier beetle", "Electric eel", "Platypus",
        "Star-nosed mole", "Lyrebird", "Mimic octopus", "Cuttlefish",
        "Horned lizard", "Archerfish", "Hairy frog", "Iberian ribbed newt",
        "Naked mole-rat", "Wood frog", "Antarctic icefish", "Peregrine falcon",
        "Saharan silver ant", "Leafcutter ant", "Ironclad beetle", "Echidna",
        "Flying snake", "Basilisk lizard", "Gerenuk", "Kangaroo rat",
        "Sea cucumber", "Planarian", "Geoduck", "Pangolin"
    ],
    "predators": [
        "Honey badger", "Orca", "Saltwater crocodile", "Komodo dragon",
        "Secretarybird", "Harpy eagle", "Jaguar", "Polar bear",
        "Wolverine", "Cassowary", "Mantis", "Dragonfly",
        "Giant otter", "Leopard seal", "Golden eagle", "Eurasian eagle-owl",
        "Nile crocodile", "Great white shark", "Tiger", "Snow leopard",
        "African wild dog", "Spotted hyena", "Goshawk", "Shrike",
        "Tasmanian devil", "Fossa", "Black mamba", "King cobra",
        "Goliath birdeater", "Giant centipede", "Bull shark", "Caracal"
    ],
    "parasites": [
        "Ophiocordyceps unilateralis", "Emerald cockroach wasp", "Cymothoa exigua", "Sacculina",
        "Leucochloridium paradoxum", "Toxoplasma gondii", "Hairworm", "Tarantula hawk",
        "Cone snail", "Box jellyfish", "Blue-ringed octopus", "Inland taipan",
        "Poison dart frog", "Stonefish", "Brazilian wandering spider", "Sydney funnel-web spider",
        "Deathstalker", "Bullet ant", "Asian giant hornet", "Gila monster",
        "Slow loris", "Komodo dragon", "Boomslang", "Gaboon viper",
        "Botfly", "Candiru", "Vampire bat", "Cookiecutter shark",
        "Lamprey", "Portuguese man o' war", "Irukandji jellyfish", "Pufferfish"
    ],
    "deep_sea": [
        "Giant squid", "Colossal squid", "Goblin shark", "Vampire squid",
        "Anglerfish", "Barreleye", "Frilled shark", "Coelacanth",
        "Nautilus", "Horseshoe crab", "Giant isopod", "Japanese spider crab",
        "Pacific viperfish", "Gulper eel", "Black swallower", "Sperm whale",
        "Megamouth shark", "Greenland shark", "Oarfish", "Dumbo octopus",
        "Giant siphonophore", "Bigfin squid", "Hydrothermal vent", "Giant tube worm",
        "Yeti crab", "Scaly-foot gastropod", "Pelican eel", "Dragonfish",
        "Cookiecutter shark", "Hagfish", "Chimaera", "Tuatara"
    ]
}
_CURATED_SPECIES_SEED_BANK["space"] = _CURATED_SPECIES_SEED_BANK["deep_sea"]
_CURATED_SPECIES_SEED_BANK["history"] = _CURATED_SPECIES_SEED_BANK["predators"]
_CURATED_SPECIES_SEED_BANK["tech"] = _CURATED_SPECIES_SEED_BANK["superpowers"]

_TRENDING_KEYWORDS = {
    "superpowers": [
        ["biological immortality", "cavitation shockwave", "limb regeneration", "cryptobiosis survival", "electroreception"],
        ["bioluminescent defense", "thermal chemical spray", "echolocation sonar", "camouflage chromatophores", "magnetic navigation"],
        ["acoustic mimicry", "freeze tolerance", "radiation resistance", "hydrostatic skeleton", "regenerative stem cells"],
        ["infrared pit organs", "superhydrophobic skin", "sonic stun weapon", "autotomy defense", "metabolic hibernation"],
        ["dermal armor plates", "high-speed strike", "photosynthetic symbiosis", "anti-freeze blood proteins", "pressure adaptation"],
    ],
    "predators": [
        ["apex bite force", "ambush hunting mechanics", "venom immunity", "pack hunting coordination", "stealth camouflage"],
        ["raptor talon grip", "constrictor asphyxiation", "cooperative pod hunting", "ballistic tongue strike", "nocturnal night vision"],
        ["electro-sensory hunting", "crushing jaw pressure", "high-speed pursuit", "territorial dominance", "venomous fang delivery"],
        ["aerial dive velocity", "aquatic ambush", "armored prey defense", "endurance persistence hunting", "keen olfactory tracking"],
        ["apex predator showdown", "evolutionary arms race", "lethal claw mechanics", "hypercarnivore diet", "surprise counterattack"],
    ],
    "parasites": [
        ["zombie ant fungus", "neural host manipulation", "neurotoxin paralysis", "parasitoid wasp lifecycle", "hemotoxic venom"],
        ["tongue-eating isopod", "dopamine brain hijack", "cone snail insulin shock", "cytotoxic tissue venom", "host behavior control"],
        ["brood parasitism", "cardiotoxic marine venom", "microscopic brain parasite", "biochemical puppet master", "venomous barb defense"],
        ["symbiotic manipulation", "anticoagulant saliva", "sensory hijack", "deadly neurotoxic peptide", "metamorphic host control"],
        ["chemical mimicry", "aposematic warning colors", "lethal sting mechanism", "parasitic castration", "nervous system override"],
    ],
    "deep_sea": [
        ["abyssal zone gigantism", "transparent head anatomy", "hydrothermal vent survival", "bioluminescent photophores", "living fossil species"],
        ["hadal trench pressure", "hinged pharyngeal jaws", "vampire squid filaments", "blue copper blood", "prehistoric shark anatomy"],
        ["chemosynthetic bacteria", "abyssal ambush lure", "mass extinction survivor", "gelatinous decompression", "deep sea scavengers"],
        ["infrared deep sea vision", "detritus marine snow", "bioluminescent ink cloud", "cartilaginous skeleton", "ancient marine lineage"],
        ["cold seep ecosystem", "pelagic midnight zone", "giant deep-sea isopod", "pressurized cellular membranes", "echinoderm regeneration"],
    ],
    "space": [
        ["biological immortality", "cavitation shockwave", "limb regeneration", "cryptobiosis survival", "electroreception"],
    ],
    "history": [
        ["apex bite force", "ambush hunting mechanics", "venom immunity", "pack hunting coordination", "stealth camouflage"],
    ],
    "tech": [
        ["zombie ant fungus", "neural host manipulation", "neurotoxin paralysis", "parasitoid wasp lifecycle", "hemotoxic venom"],
    ],
}


class VideoFormatConfig:
    def __init__(self, format_type: str = "short"):
        self.format_type = format_type
        if format_type == "short":
            self.resolution = (1080, 1920)
            self.sub_fontsize = 74
            self.sub_position = ("center", 1120)
            self.clip_count = 8
            self.segment_count = 1
            self.is_short = True
        else:
            self.resolution = (1920, 1080)
            self.sub_fontsize = 55
            self.sub_position = ("center", 800)
            self.clip_count = 3
            self.segment_count = 7
            self.is_short = False


def resolve_category_name(category: str) -> str:
    """Resolve any category name or db_key (including legacy 'space'/'history'/'tech') to a canonical CATEGORIES key."""
    if category in CATEGORIES:
        return category
    low = (category or "").lower().strip()
    if low in LEGACY_CATEGORY_ALIASES:
        return LEGACY_CATEGORY_ALIASES[low]
    for k, v in CATEGORIES.items():
        if v.get("db_key") == low or k.lower() == low:
            return k
    return "Bizarre Biological Superpowers"


def get_category_info(category: str) -> dict:
    """Safely return the category configuration dictionary for any canonical or legacy category string."""
    return CATEGORIES[resolve_category_name(category)]


def get_rotating_category(target_date: Optional[datetime.date] = None) -> str:
    """Calculate daily rotating sub-pillar inside the single WildApex Shorts Wildlife & Bizarre Biology umbrella."""
    if target_date is None:
        target_date = utc_now().date()
    anchor_date = datetime.date(2026, 1, 1)
    days_elapsed = max(0, (target_date - anchor_date).days)
    rotation = list(CATEGORIES.keys())
    sub_pillar_index = days_elapsed % len(rotation)
    selected = rotation[sub_pillar_index]
    print(f"WildApex Daily Sub-Pillar Rotation: Day {days_elapsed + 1} -> Sub-Pillar #{sub_pillar_index + 1}/{len(rotation)}: '{selected}'")
    return selected


def fetch_trending_category_keywords(category: str) -> List[str]:
    """Return a rotating set of high-engagement category keywords (no external API, no rate limits)."""
    cat_info = get_category_info(category)
    db_key = cat_info.get("db_key", "superpowers")

    keyword_pool = _TRENDING_KEYWORDS.get(db_key, _TRENDING_KEYWORDS["superpowers"])
    day_index = utc_now().date().weekday() % len(keyword_pool)
    selected = keyword_pool[day_index]
    print(f"Selected rotating keyword bank [{db_key}][day={day_index}]: {selected}")
    return selected


def get_theme_colors(category: str) -> Tuple[Tuple[int, int, int], str, str]:
    """Return (RGB tuple for progress bar, ASS color tag, Hex string) for category."""
    cat_lower = (category or "").lower()
    if any(k in cat_lower for k in ["predator", "matchup", "history"]):
        return (255, 191, 0), "&H0000BFFF", "#FFBF00"  # Amber Gold
    elif any(k in cat_lower for k in ["parasite", "venom", "tech"]):
        return (0, 255, 102), "&H0066FF00", "#00FF66"  # Electric Green
    else:
        return (0, 229, 255), "&H00FFFF00", "#00E5FF"  # Neon Cyan (Superpowers & Deep Sea)


def is_power_word(word: str) -> bool:
    """Return True if word is a metric, number, or high-impact NLP trigger word."""
    clean = re.sub(r"[^\w]", "", word.lower())
    if not clean:
        return False
    if clean.isdigit():
        return True
    power_words = {
        "secret", "banned", "exploded", "classified", "hidden", "shocking",
        "deadly", "mystery", "discovered", "unknown", "stolen", "impossible",
        "unseen", "ancient", "forbidden", "fatal", "insane", "monster", "warning",
        "venom", "lethal", "parasite", "predator", "immortal", "boils", "paralyzes",
        "zombie", "crushing", "toxic", "neurotoxin", "hijacks", "survive"
    }
    return clean in power_words


def get_ffmpeg_binary() -> str:
    """Resolve valid FFmpeg binary path across system PATH and imageio_ffmpeg binaries."""
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def send_webhook_notification(title: str, message: str, status: str = "success", video_url: Optional[str] = None):
    """Send HTTP POST payload alert to Webhook URL (Discord/Telegram/Custom) for fail-safe monitoring."""
    if not WEBHOOK_URL:
        return

    color = 0x00FF00 if status == "success" else 0xFF0000
    embed = {
        "title": f"🔔 Pipeline Alert: {status.upper()}",
        "description": message,
        "color": color,
        "fields": [
            {"name": "Video Title", "value": title or "Unknown", "inline": True},
            {"name": "Status", "value": status.capitalize(), "inline": True}
        ],
        "timestamp": utc_iso()
    }

    if video_url:
        embed["fields"].append({"name": "Live YouTube URL", "value": f"[Watch Video]({video_url})", "inline": False})
        embed["url"] = video_url

    payload = {"embeds": [embed]}

    try:
        resp = HTTP_SESSION.post(WEBHOOK_URL, json=payload, timeout=10)
        resp.raise_for_status()
        print(f"Webhook notification ({status}) sent successfully.")
    except Exception as e:
        print(f"Failed to send webhook notification: {e}")


def sanitize_metadata(title: str, description: str, is_short: bool, category: str) -> Tuple[str, str]:
    """Enforce strict title limit (< 70 chars with hashtags) and 5 relevant description hashtags."""
    clean_title = re.sub(r'#\S+', '', title)
    clean_title = re.sub(r'\s+', ' ', clean_title).strip()

    cat_info = get_category_info(category)
    db_key = cat_info.get("db_key", "superpowers")

    title_hashtags_map = {
        "superpowers": "#animals #nature #shorts",
        "predators": "#wildlife #predators #shorts",
        "parasites": "#nature #biology #shorts",
        "deep_sea": "#ocean #deepsea #shorts",
        "space": "#animals #nature #shorts",
        "history": "#wildlife #predators #shorts",
        "tech": "#nature #biology #shorts"
    }
    title_tag = cat_info.get("title_hashtags") or title_hashtags_map.get(db_key, "#animals #shorts")

    if is_short and title_tag not in clean_title:
        max_base_len = 70 - len(title_tag) - 1
        if len(clean_title) > max_base_len:
            clean_title = clean_title[:max_base_len - 3].rstrip() + "..."
        final_title = f"{clean_title} {title_tag}"
    else:
        if len(clean_title) > 65:
            clean_title = clean_title[:62].rstrip() + "..."
        final_title = clean_title

    hashtags = re.findall(r'#\w+', description)
    clean_desc = re.sub(r'#\w+', '', description)
    clean_desc = re.sub(r'\s+', ' ', clean_desc).strip()

    desc_hashtags_map = {
        "superpowers": ["#shorts", "#animals", "#wildlife", "#nature", "#biology"],
        "predators": ["#shorts", "#wildlife", "#predators", "#animals", "#nature"],
        "parasites": ["#shorts", "#biology", "#nature", "#wildlife", "#science"],
        "deep_sea": ["#shorts", "#ocean", "#deepsea", "#marinebiology", "#wildlife"],
        "space": ["#shorts", "#animals", "#wildlife", "#nature", "#biology"],
        "history": ["#shorts", "#wildlife", "#predators", "#animals", "#nature"],
        "tech": ["#shorts", "#biology", "#nature", "#wildlife", "#science"]
    }
    default_tags = desc_hashtags_map.get(db_key, ["#shorts", "#animals", "#wildlife", "#nature", "#biology"])

    valid_tags = []
    for tag in hashtags:
        if tag.lower() not in [t.lower() for t in valid_tags]:
            valid_tags.append(tag)

    for def_tag in default_tags:
        if len(valid_tags) < 5 and def_tag.lower() not in [t.lower() for t in valid_tags]:
            valid_tags.append(def_tag)

    final_hashtags = valid_tags[:5]
    final_description = f"{clean_desc}\n\n" + " ".join(final_hashtags)

    return final_title, final_description


# ---------------------------------------------------------------------------
# Shared topic normalization & deduplication (used by content.py & maintenance_sync.py)
# ---------------------------------------------------------------------------
_TOPIC_STOPWORDS = {
    "the", "a", "an", "is", "in", "of", "and", "to", "for", "with", "on", "at", "by", "from",
    "this", "that", "you", "your", "are", "will", "shorts", "space", "history", "tech", "mysteries",
    "facts", "shut", "down", "out", "up", "off", "over", "under", "into", "than", "more", "most",
    "make", "made", "take", "took", "see", "saw", "call", "called", "came", "come", "built", "build",
    "when", "what", "where", "how", "why", "who", "which", "new", "old", "first", "last", "one", "two",
    "day", "night", "time", "years", "year", "back", "ever", "even", "been", "have", "has", "had"
}


def normalize_topic_text(text: str) -> str:
    """Strip hashtags and punctuation, lowercase, and collapse whitespace."""
    cleaned = re.sub(r"#\S+", "", (text or "").lower())
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def is_similar_entry(item1: dict, item2: dict) -> bool:
    """Check if two topic/title dict entries refer to the same or similar content."""
    t1 = normalize_topic_text(item1.get("title", ""))
    top1 = normalize_topic_text(item1.get("topic", ""))
    t2 = normalize_topic_text(item2.get("title", ""))
    top2 = normalize_topic_text(item2.get("topic", ""))

    if top1 and top2 and (top1 == top2 or top1 in top2 or top2 in top1):
        return True
    if t1 and t2 and (t1 == t2 or t1 in t2 or t2 in t1):
        return True

    words1 = {w for w in (t1 + " " + top1).split() if w not in _TOPIC_STOPWORDS and len(w) > 2}
    words2 = {w for w in (t2 + " " + top2).split() if w not in _TOPIC_STOPWORDS and len(w) > 2}
    if words1 and words2:
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        if len(intersection) / float(len(union)) >= 0.35:
            return True
    return False


def is_duplicate_topic(generated_title: str, generated_topic: str, generated_script: str, past_topics: List[dict]) -> Tuple[bool, str]:
    """
    Smart, Entity-Specific Duplicate Detection Guardrail:
    1. Exact normalized topic match (including long-form compilation `sub_topics`).
    2. Multi-word proper noun / distinct concept matching.
    3. Content noun Jaccard overlap (>= 0.40 with >= 2 shared tokens) on titles & topics.
    """
    if not past_topics:
        return False, ""

    norm_title = normalize_topic_text(generated_title)
    norm_topic = normalize_topic_text(generated_topic)

    title_words = {w for w in norm_title.split() if w not in _TOPIC_STOPWORDS and len(w) > 2}
    topic_words = {w for w in norm_topic.split() if w not in _TOPIC_STOPWORDS and len(w) > 2}
    combined_gen_words = title_words.union(topic_words)

    for item in past_topics:
        past_title = item.get("title", "")
        past_topic = item.get("topic", "")
        sub_topics = [st for st in (item.get("sub_topics") or []) if isinstance(st, str) and st.strip()]
        candidate_past_topics = [past_topic] if past_topic else []
        for st in sub_topics:
            if st not in candidate_past_topics:
                candidate_past_topics.append(st)
        if not candidate_past_topics:
            candidate_past_topics = [""]

        norm_past_title = normalize_topic_text(past_title)
        past_title_words = {w for w in norm_past_title.split() if w not in _TOPIC_STOPWORDS and len(w) > 2}

        for cand_topic in candidate_past_topics:
            norm_past_topic = normalize_topic_text(cand_topic)

            if norm_topic and norm_past_topic and norm_topic == norm_past_topic:
                return True, f"Exact topic match with past item '{cand_topic}'"

            past_topic_clean_words = [w for w in norm_past_topic.split() if w not in _TOPIC_STOPWORDS]
            if len(past_topic_clean_words) >= 2:
                meaningful_past_topic = " ".join(past_topic_clean_words)
                if len(meaningful_past_topic) > 6:
                    if meaningful_past_topic in norm_title or meaningful_past_topic in norm_topic:
                        return True, f"Specific topic '{cand_topic}' matches generated title/topic"

            past_topic_words = {w for w in norm_past_topic.split() if w not in _TOPIC_STOPWORDS and len(w) > 2}
            combined_past_words = past_title_words.union(past_topic_words)

            if combined_gen_words and combined_past_words:
                intersection = combined_gen_words.intersection(combined_past_words)
                union = combined_gen_words.union(combined_past_words)
                jaccard = len(intersection) / len(union) if union else 0.0
                if len(intersection) >= 2 and jaccard >= 0.40:
                    return True, (
                        f"High topic/title overlap ({jaccard:.2f}) with past item "
                        f"'{past_title or cand_topic}' (matching key terms: {intersection})"
                    )

    return False, ""
