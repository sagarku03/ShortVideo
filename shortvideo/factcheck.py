"""Atomic Claim Extraction, Authoritative Web Verification (Wikipedia/Wikidata/OpenAlex),
and Iterative Self-Correction Loop (FActScore + CoVe + CRITIC) for @SochWhatIf Scripts.
"""

import json
import re
import urllib.parse
import urllib.request

from .growth import _extract_tokens, score_script

_HTTP_HEADERS = {"User-Agent": "SochWhatIfFactCheck/1.1 (+https://github.com/sagarku03/ShortVideo)"}

_METRIC_CLAIM_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|km/h|km|m/s|meter|metre|sec|second|seconds|min|minute|minutes|"
    r"ghanta|ghante|hour|hours|din|day|days|saal|year|years|crore|lakh|million|billion|trillion|"
    r"degree|degrees|°c|kg|ton|tons|guna|x)\b",
    re.I,
)
_YEAR_RE = re.compile(r"\b(?:1[4-9]\d{2}|20[0-2]\d)\b")
_EXTREME_ABSOLUTE_RE = re.compile(
    r"\b(?:100%|0\s+seconds?|ek hi second mein sab|har ek insaan mar|hamesha ke liye khatam|"
    r"completely destroys earth|instantly explodes everyone)\b",
    re.I,
)
_OVER_PRECISE_DECIMAL_RE = re.compile(r"\b\d+\.\d{2,}\s*%")
_NICHE_DRIFT_RE = re.compile(
    r"\b(?:subscribe|like karo|comment below|follow me|dopamine|self[- ]help|morning routine|"
    r"motivation|positive mindset|asli zindagi mein bhi humein|moral of the story)\b",
    re.I,
)

# High-value canonical entities mapped directly for Hinglish/English scientific & historical terms
_CANONICAL_ENTITY_ALIASES = {
    "oxygen": "Oxygen",
    "gravity": "Gravity",
    "chand": "Moon",
    "moon": "Moon",
    "suraj": "Sun",
    "sun": "Sun",
    "prithvi": "Earth",
    "earth": "Earth",
    "samundar": "Ocean",
    "ocean": "Ocean",
    "kohinoor": "Koh-i-Noor",
    "titanic": "Titanic",
    "apollo": "Apollo 11",
    "sahara": "Sahara",
    "amazon": "Amazon rainforest",
    "mariana": "Mariana Trench",
    "upi": "Unified Payments Interface",
    "sona": "Gold",
    "gold": "Gold",
    "petrol": "Petroleum",
    "oil": "Petroleum",
    "bees": "Bee",
    "madhumakkhi": "Honey bee",
    "antarctica": "Antarctica",
    "internet": "Submarine communications cable",
    "cables": "Submarine communications cable",
    "suez": "Suez Canal",
    "hormuz": "Strait of Hormuz",
    "nadiyan": "River",
    "ganga": "Ganges",
    "nuclear": "Nuclear weapon",
    "plastic": "Plastic",
    "railways": "Indian Railways",
    "sleep": "Sleep",
    "neend": "Sleep",
}

_STOP_CAP_WORDS = {
    "Agar", "Lekin", "Par", "Magar", "Isliye", "Toh", "Phir", "Kyunki", "Aaj", "Kal", "Jab", "Sab",
    "Pehle", "Aap", "Aapke", "Aapka", "Duniya", "Har", "Sirf", "Ab", "Yeh", "Wo", "Kya", "Kyun",
    "What", "If", "The", "This", "That", "But", "And", "Therefore", "Because", "When", "Imagine",
}


def _fetch_json(url: str, timeout: float = 4.0) -> dict | None:
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def _norm_entity_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _extract_entities_from_text(text: str) -> list[str]:
    """Identify canonical Wikipedia/Wikidata search entities inside a Hinglish/English claim."""
    entities: list[str] = []
    seen_low = set()
    low = text.lower()
    for key, canon in _CANONICAL_ENTITY_ALIASES.items():
        nk = _norm_entity_key(canon)
        if re.search(rf"\b{re.escape(key)}\b", low) and nk not in seen_low:
            seen_low.add(nk)
            seen_low.add(_norm_entity_key(key))
            entities.append(canon)
    for m in re.findall(r"\b[A-Z][a-zA-Z0-9-]{2,}(?:\s+[A-Z][a-zA-Z0-9-]{2,})*", text):
        if m in _STOP_CAP_WORDS or m.split()[0] in _STOP_CAP_WORDS:
            continue
        nk = _norm_entity_key(m)
        if nk not in seen_low:
            seen_low.add(nk)
            entities.append(m)
    return entities[:6]


def verify_entity_wikipedia(entity: str, timeout: float = 4.0) -> dict | None:
    """Look up canonical Wikipedia REST summary for objective fact verification."""
    q = urllib.parse.quote(entity.strip())
    search_data = _fetch_json(f"https://en.wikipedia.org/w/rest.php/v1/search/page?q={q}&limit=1", timeout=timeout)
    if not search_data:
        return None
    pages = search_data.get("pages") or []
    if not pages:
        return None
    key = urllib.parse.quote(str(pages[0].get("key", "")))
    summary = _fetch_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{key}", timeout=timeout)
    if not summary or not summary.get("extract"):
        return None
    return {
        "source": "wikipedia_rest",
        "query": entity,
        "title": summary.get("title"),
        "description": summary.get("description"),
        "extract": str(summary.get("extract", ""))[:520],
        "url": summary.get("content_urls", {}).get("desktop", {}).get("page", ""),
    }


def verify_concept_openalex(query: str, timeout: float = 4.0) -> dict | None:
    """Look up top cited scholarly reference via OpenAlex API without needing an API key."""
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode({"search": query, "per-page": 1, "sort": "cited_by_count:desc"})
    data = _fetch_json(url, timeout=timeout)
    if not data:
        return None
    works = data.get("results") or []
    if not works:
        return None
    w = works[0]
    return {
        "source": "openalex_scholarly",
        "query": query,
        "title": w.get("title"),
        "publication_year": w.get("publication_year"),
        "cited_by_count": w.get("cited_by_count"),
        "doi": w.get("doi"),
    }


def verify_entity_wikidata(entity: str, timeout: float = 4.0) -> dict | None:
    """Verify structured entity identity via Wikidata wbsearchentities API."""
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbsearchentities",
        "search": entity,
        "language": "en",
        "format": "json",
        "limit": 1,
    })
    data = _fetch_json(url, timeout=timeout)
    if not data:
        return None
    hits = data.get("search") or []
    if not hits:
        return None
    h = hits[0]
    return {
        "source": "wikidata",
        "query": entity,
        "id": h.get("id"),
        "label": h.get("label"),
        "description": h.get("description"),
    }


def extract_atomic_claims(script_text: str) -> list[dict]:
    """Decompose script into verifiable atomic claims (FActScore / CoVe style)."""
    sentences = [s.strip() for s in re.findall(r"[^.!?\n।]+[.!?।]?", script_text.strip()) if _extract_tokens(s)]
    claims = []
    for idx, sent in enumerate(sentences, start=1):
        metrics = _METRIC_CLAIM_RE.findall(sent)
        years = _YEAR_RE.findall(sent)
        entities = _extract_entities_from_text(sent)
        has_absolute = bool(_EXTREME_ABSOLUTE_RE.search(sent))
        has_over_precise = bool(_OVER_PRECISE_DECIMAL_RE.search(sent))
        is_verifiable = bool(metrics or years or entities or has_absolute)
        if is_verifiable:
            claims.append({
                "sentence_index": idx,
                "claim": sent,
                "metrics": metrics,
                "years": years,
                "entities": entities,
                "has_extreme_absolute": has_absolute,
                "has_unattributed_decimal": has_over_precise,
                "verification_question": (
                    f"Verify facts, dates {years or 'N/A'}, and magnitudes {metrics or 'N/A'} for entities {entities or ['scenario']}."
                ),
            })
    return claims


def audit_script_loop(
    script_text: str,
    topic: str | None = None,
    iteration: int = 1,
    max_iterations: int = 4,
    wpm: float = 170.0,
    closing_line: str | None = None,
    include_web_research: bool = True,
) -> dict:
    """CRITIC + CoVe iterative verification loop checking factual accuracy, web evidence, and retention metrics."""
    clean = script_text.strip()
    if not clean:
        return {
            "iteration": iteration,
            "loop_status": "RETRY_REQUIRED",
            "fact_audit_score": 0,
            "blocking_issues": ["Empty script_text provided."],
            "correction_steps": ["Write a full 45-66s (flexible 40-70s / 115-205w) simple conversational Hindi What-If script before auditing."],
        }

    retention_res = score_script(clean, wpm=wpm, closing_line=closing_line, mode="shorts")
    claims = extract_atomic_claims(clean)

    # Collect authoritative evidence (Wikipedia REST + Wikidata + OpenAlex) for top unique entities
    ref_entities: list[str] = []
    seen_e = set()
    if topic:
        for e in _extract_entities_from_text(topic):
            if e.lower() not in seen_e:
                seen_e.add(e.lower())
                ref_entities.append(e)
    for cl in claims:
        for e in cl["entities"]:
            if e.lower() not in seen_e:
                seen_e.add(e.lower())
                ref_entities.append(e)

    authoritative_sources: list[dict] = []
    seen_titles: set[str] = set()
    if include_web_research and ref_entities:
        for idx_e, ent in enumerate(ref_entities[:4]):
            wiki = verify_entity_wikipedia(ent, timeout=3.5)
            if wiki:
                tk = _norm_entity_key(str(wiki.get("title") or ent))
                if tk not in seen_titles:
                    seen_titles.add(tk)
                    authoritative_sources.append(wiki)
            elif idx_e < 2:
                wd = verify_entity_wikidata(ent, timeout=3.5)
                if wd:
                    tk = _norm_entity_key(str(wd.get("label") or ent))
                    if tk not in seen_titles:
                        seen_titles.add(tk)
                        authoritative_sources.append(wd)
        # Add 1 OpenAlex scholarly cross-check for clean primary entity
        oa = verify_concept_openalex(ref_entities[0], timeout=3.5)
        if oa:
            authoritative_sources.append(oa)

    blocking_issues: list[str] = []
    warnings: list[str] = []
    fact_score = 94

    # Check Niche Lock / monetization / CTA leakage
    niche_leaks = _NICHE_DRIFT_RE.findall(clean)
    if niche_leaks:
        fact_score -= 25
        blocking_issues.append(
            f"Off-niche or CTA drift detected ({list(dict.fromkeys(niche_leaks))}): keep 100% inside @SochWhatIf scenario without lectures or Subscribe/Like asks."
        )

    # Check extreme exaggeration / hallucinated false precision / year contradictions against verified Wikipedia extract
    wiki_text_blob = " ".join(
        f"{s.get('title', '')} {s.get('extract', '')}"
        for s in authoritative_sources
        if s.get("source") == "wikipedia_rest"
    )
    wiki_years = set(_YEAR_RE.findall(wiki_text_blob))

    for cl in claims:
        if cl["has_extreme_absolute"]:
            fact_score -= 14
            blocking_issues.append(
                f"Sentence {cl['sentence_index']} uses an over-extreme universal absolute ('{cl['claim']}'). "
                "Replace with accurate physical/systemic cause-and-effect timing."
            )
        if cl["has_unattributed_decimal"]:
            fact_score -= 10
            warnings.append(
                f"Sentence {cl['sentence_index']} uses high-precision decimals ({cl['claim']}) — verify exact figure or round honestly."
            )
        # Year check against verified Wikipedia summary if matching entity exists
        if wiki_years and cl["years"]:
            entity_matched_extract = " ".join(
                str(s.get("extract", ""))
                for s in authoritative_sources
                if s.get("source") == "wikipedia_rest"
                and any(e.lower() in str(s.get("title", "")).lower() or e.lower() in str(s.get("query", "")).lower() for e in cl["entities"])
            )
            if entity_matched_extract:
                ent_years = set(_YEAR_RE.findall(entity_matched_extract))
                if ent_years and not any(y in ent_years for y in cl["years"]):
                    warnings.append(
                        f"Sentence {cl['sentence_index']} cites year(s) {cl['years']}, while Wikipedia summary lists {sorted(ent_years)[:4]} — double-check date accuracy."
                    )

    if not claims:
        fact_score -= 18
        warnings.append("Zero verifiable concrete numbers, years, or entities found — add real-world grounded facts/scale.")

    # Enforce script completeness & retention quality gates inside the unified loop
    if retention_res["word_count"] < 45:
        fact_score -= 10
        blocking_issues.append(
            f"Script too short ({retention_res['word_count']} words, ~{retention_res['estimated_duration_sec']}s): expand into ~45-66s sweet spot (flexible 40-70s / 115-205w) in simple daily Hindi."
        )
    if retention_res.get("jargon_words_found"):
        fact_score -= min(18, len(retention_res["jargon_words_found"]) * 6)
        warnings.append(
            f"Textbook jargon detected ({retention_res['jargon_words_found'][:4]}): simplify into everyday conversational Hindi so a 7-year-old understands."
        )
    if retention_res["verdict"] < 76:
        fact_score -= 8
        blocking_issues.extend(retention_res.get("swipe_risk_zones", []) or [f"Retention score {retention_res['verdict']} < 76 threshold."])
    elif retention_res.get("long_sentences_gt_14w"):
        warnings.append(f"{len(retention_res['long_sentences_gt_14w'])} sentences exceed 14 words; tighten phrasing for clean spoken clarity.")

    fact_score = max(0, min(100, fact_score))
    approved = (not blocking_issues) and fact_score >= 82 and retention_res["verdict"] >= 76

    if approved:
        loop_status = "APPROVED_FINAL"
        loop_instruction = (
            "Script passed factual integrity + retention checks with zero blocking issues. "
            "Proceed to expressive Sonic-3 narration (shortvideo_generate_voice)."
        )
    elif iteration >= max_iterations:
        loop_status = "MAX_ITERATIONS_REACHED"
        loop_instruction = (
            f"Reached max loop iteration ({iteration}/{max_iterations}) with remaining issues. "
            "Fix all blocking_issues carefully before recording audio."
        )
    else:
        loop_status = "RETRY_REQUIRED"
        loop_instruction = (
            f"Iteration {iteration}/{max_iterations}: Fix EVERY item in correction_steps below, then RE-CALL "
            f"shortvideo_fact_check_script(..., iteration={iteration + 1}) until loop_status == 'APPROVED_FINAL'."
        )

    correction_steps = list(dict.fromkeys(blocking_issues + retention_res.get("fixes", []) + warnings))

    return {
        "iteration": iteration,
        "max_iterations": max_iterations,
        "loop_status": loop_status,
        "approved_for_voice": approved,
        "fact_audit_score": fact_score,
        "retention_verdict": retention_res["verdict"],
        "retention_band": retention_res["band"],
        "atomic_claims_count": len(claims),
        "atomic_claims": claims,
        "web_research_used": include_web_research and bool(authoritative_sources),
        "authoritative_sources": authoritative_sources,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "correction_steps": correction_steps,
        "loop_instruction": loop_instruction,
        "retention_details": retention_res,
    }
