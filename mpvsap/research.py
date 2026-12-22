"""Biological & zoological source ingestion via Playwright, Wikipedia API, and Europe PMC."""

import random
import re
import subprocess
import sys
import time
from typing import List

from mpvsap.config import HTTP_SESSION, _CURATED_SPECIES_SEED_BANK, get_category_info


def fetch_playwright_scraped_source_text(category: str, past_topics: List[dict]) -> dict:
    """Ingest rich biological species source text using headless Playwright Chromium, with fail-safe Wikipedia API fallback."""
    print(f"Launching Playwright Headless Scraping for wildlife category '{category}'...")
    cat_info = get_category_info(category)
    db_key = cat_info.get("db_key", "superpowers")

    existing_titles = {item.get("title", "").lower().strip() for item in past_topics}
    existing_topics = {item.get("topic", "").lower().strip() for item in past_topics if item.get("topic")}

    seed_pool = list(_CURATED_SPECIES_SEED_BANK.get(db_key, _CURATED_SPECIES_SEED_BANK["superpowers"]))
    random.shuffle(seed_pool)

    unused_species = [
        sp for sp in seed_pool
        if sp.lower() not in existing_titles
        and sp.lower() not in existing_topics
        and not any(sp.lower() in t for t in existing_titles | existing_topics)
    ]
    if not unused_species:
        unused_species = seed_pool

    urls = [f"https://en.wikipedia.org/wiki/{sp.replace(' ', '_')}" for sp in unused_species[:5]]

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as launch_err:
                if "Executable doesn't exist" in str(launch_err) or "playwright install" in str(launch_err):
                    print("Notice: Playwright Chromium executable missing. Auto-installing Chromium binary...")
                    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
                    browser = p.chromium.launch(headless=True)
                else:
                    raise launch_err
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
            page = context.new_page()

            for target_url in urls:
                try:
                    page.goto(target_url, timeout=15000, wait_until="domcontentloaded")
                    time.sleep(0.5)
                    title = page.title().replace(" - Wikipedia", "").strip()

                    paragraphs = page.locator("#mw-content-text p").all_inner_texts()
                    if not paragraphs:
                        paragraphs = page.locator("p").all_inner_texts()
                    clean_text = " ".join([p.strip() for p in paragraphs if len(p.strip()) > 35])
                    words = clean_text.split()[:1200]

                    if len(words) >= 80:
                        print(f"Playwright successfully scraped species '{title}' ({len(words)} words) from {target_url}")
                        browser.close()
                        return {
                            "title": title,
                            "text": " ".join(words),
                            "url": target_url
                        }
                except Exception as ex:
                    print(f"Playwright navigation attempt failed for {target_url}: {ex}")
            browser.close()
    except Exception as e:
        print(f"Playwright scraper error ({e}). Falling back to Wikipedia API...")

    return fetch_wikipedia_source_text(category, past_topics)


def prioritize_biological_extract_sections(extract: str, max_words: int = 1200) -> str:
    """
    Prioritize the lead summary (first 600 words) plus high-density biomechanical, predatory,
    and physiological sentences when a Wikipedia species article exceeds max_words.
    """
    words = extract.split()
    if len(words) <= max_words:
        return " ".join(words)

    lead_text = " ".join(words[:600])
    remainder_text = " ".join(words[600:])
    sentences = re.split(r'(?<=[.!?])\s+', remainder_text)

    bio_keywords = (
        "venom", "toxin", "bite", "force", "speed", "strike", "hunt", "prey", "predat",
        "pressure", "depth", "meter", "anatomy", "defense", "regenerat", "parasit",
        "host", "bioluminesc", "survive", "jaw", "claw", "tentacle", "organ", "shock",
        "muscle", "brain", "nervous", "chemical", "acid", "temperature"
    )
    scored_sentences = []
    for idx, sent in enumerate(sentences):
        s_low = sent.lower()
        hits = sum(1 for kw in bio_keywords if kw in s_low)
        has_num = 1 if re.search(r'\d', sent) else 0
        scored_sentences.append((hits * 2 + has_num, idx, sent))

    scored_sentences.sort(key=lambda x: (-x[0], x[1]))
    selected = []
    budget = max_words - 600
    used_words = 0
    for _, idx, sent in scored_sentences:
        s_words = len(sent.split())
        if used_words + s_words <= budget:
            selected.append((idx, sent))
            used_words += s_words
        if used_words >= budget - 25:
            break

    selected.sort(key=lambda x: x[0])
    enriched_tail = " ".join(s for _, s in selected)
    return f"{lead_text} {enriched_tail}".strip()


def fetch_europepmc_scientific_facts(species_name: str) -> str:
    """
    Query the open Europe PMC REST API (0 API keys required) for peer-reviewed zoological abstracts
    on the target species.
    """
    if not species_name or len(species_name.strip()) < 3:
        return ""
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    params = {
        "query": f'"{species_name.strip()}"',
        "format": "json",
        "pageSize": 2,
        "resultType": "core"
    }
    try:
        resp = HTTP_SESSION.get(url, params=params, timeout=4)
        if resp.status_code != 200:
            return ""
        data = resp.json()
        results = (data.get("resultList") or {}).get("result") or []
        snippets = []
        for item in results[:2]:
            abs_text = item.get("abstractText", "")
            if abs_text:
                clean_abs = re.sub(r"<[^>]+>", " ", abs_text)
                clean_abs = re.sub(r"\s+", " ", clean_abs).strip()
                if len(clean_abs) > 60:
                    snippets.append(" ".join(clean_abs.split()[:150]))
        if snippets:
            return "\n\nPEER-REVIEWED SCIENTIFIC LITERATURE EXTRACTS (EUROPE PMC):\n" + "\n".join(f"- {s}" for s in snippets)
    except Exception:
        pass
    return ""


def fetch_wikipedia_source_text(category: str, past_topics: List[dict]) -> dict:
    """Fetch raw, verified zoological and biological species articles from Wikipedia REST/Action APIs + Europe PMC."""
    print(f"Fetching raw Wikipedia biological source text for category '{category}'...")
    cat_info = get_category_info(category)
    db_key = cat_info.get("db_key", "superpowers")

    headers = {"User-Agent": "MPVSAP-WildApexPipeline/3.0 (https://github.com/thienphucnt/MPVSAP; bot@wildapex.org)"}
    existing_titles = {item.get("title", "").lower().strip() for item in past_topics}
    existing_topics = {item.get("topic", "").lower().strip() for item in past_topics if item.get("topic")}

    cm_url = "https://en.wikipedia.org/w/api.php"

    seed_pool = list(_CURATED_SPECIES_SEED_BANK.get(db_key, _CURATED_SPECIES_SEED_BANK["superpowers"]))
    random.shuffle(seed_pool)

    for species_name in seed_pool:
        norm_sp = species_name.lower().strip()
        if norm_sp in existing_titles or norm_sp in existing_topics or any(norm_sp in t for t in existing_titles | existing_topics):
            continue
        try:
            ex_params = {
                "action": "query",
                "format": "json",
                "prop": "extracts",
                "exintro": False,
                "explaintext": True,
                "redirects": 1,
                "titles": species_name
            }
            er = HTTP_SESSION.get(cm_url, params=ex_params, headers=headers, timeout=12)
            er.raise_for_status()
            pages_dict = er.json().get("query", {}).get("pages", {})
            for pid, pdata in pages_dict.items():
                if pid == "-1":
                    continue
                page_title = pdata.get("title", species_name).strip()
                extract = pdata.get("extract", "").strip()
                if len(extract) > 250:
                    trimmed_text = prioritize_biological_extract_sections(extract, max_words=1200)
                    pmc_facts = fetch_europepmc_scientific_facts(page_title)
                    if pmc_facts:
                        trimmed_text = f"{trimmed_text}{pmc_facts}"
                    print(f"Successfully ingested curated Wikipedia species: '{page_title}' ({len(trimmed_text.split())} words)")
                    return {
                        "title": page_title,
                        "text": trimmed_text,
                        "url": f"https://en.wikipedia.org/wiki/{page_title.replace(' ', '_')}"
                    }
        except Exception as e:
            print(f"Wikipedia curated species query error for '{species_name}': {e}")

    category_queries = {
        "superpowers": [
            "Category:Bioluminescence",
            "Category:Electroreception",
            "Category:Extremophiles",
            "Category:Animal_locomotion"
        ],
        "predators": [
            "Category:Predators",
            "Category:Apex_predators",
            "Category:Carnivorans",
            "Category:Birds_of_prey"
        ],
        "parasites": [
            "Category:Venomous_animals",
            "Category:Parasites",
            "Category:Parasitoid_wasps",
            "Category:Neurotoxins"
        ],
        "deep_sea": [
            "Category:Deep_sea_fish",
            "Category:Cephalopods",
            "Category:Living_fossils",
            "Category:Abyssal_zone"
        ]
    }

    query_list = list(category_queries.get(db_key, category_queries["superpowers"]))
    random.shuffle(query_list)

    for cat_title in query_list:
        cm_params = {
            "action": "query",
            "format": "json",
            "list": "categorymembers",
            "cmtitle": cat_title,
            "cmlimit": 40,
            "cmtype": "page"
        }
        try:
            r = HTTP_SESSION.get(cm_url, params=cm_params, headers=headers, timeout=12)
            r.raise_for_status()
            pages = r.json().get("query", {}).get("categorymembers", [])
            random.shuffle(pages)

            for chosen in pages:
                page_title = chosen.get("title", "").strip()
                norm_p = page_title.lower()
                if norm_p in existing_titles or norm_p in existing_topics or len(page_title) < 3:
                    continue

                ex_params = {
                    "action": "query",
                    "format": "json",
                    "prop": "extracts",
                    "exintro": False,
                    "explaintext": True,
                    "titles": page_title
                }
                er = HTTP_SESSION.get(cm_url, params=ex_params, headers=headers, timeout=12)
                er.raise_for_status()
                pages_dict = er.json().get("query", {}).get("pages", {})
                for _, pdata in pages_dict.items():
                    extract = pdata.get("extract", "").strip()
                    if len(extract) > 200:
                        words = extract.split()[:1200]
                        trimmed_text = " ".join(words)
                        print(f"Successfully ingested Wikipedia biological article: '{page_title}' ({len(words)} words)")
                        return {
                            "title": page_title,
                            "text": trimmed_text,
                            "url": f"https://en.wikipedia.org/wiki/{page_title.replace(' ', '_')}"
                        }
        except Exception as e:
            print(f"Wikipedia query error for {cat_title}: {e}")

    print("Fallback: Biological ingestion default used.")
    return {
        "title": "Peacock Mantis Shrimp",
        "text": (
            "The peacock mantis shrimp (Odontodactylus scyllarus) is a marine crustacean renowned for possessing "
            "the fastest and most powerful raptorial strike in the animal kingdom. Its club-like appendages accelerate "
            "at over 10,000 Gs, reaching speeds of 23 meters per second (50 mph) underwater. The impact is so fast "
            "that it vaporizes the surrounding water into cavitation bubbles, which collapse with a secondary shockwave "
            "capable of shattering crab shells and aquarium glass, while briefly emitting a flash of sonoluminescence."
        ),
        "url": "https://en.wikipedia.org/wiki/Odontodactylus_scyllarus"
    }
