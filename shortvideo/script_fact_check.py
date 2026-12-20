"""Atomic Claim Extraction, 50+ Source Real Deep Web Consensus Verification,
and Iterative Self-Correction Loop (FActScore + CoVe + CRITIC) for @SochWhatIf Scripts.
"""

import json
import re
from pathlib import Path

from .hook_retention_scoring import _split_sentences_decimal_safe, score_script
from .web_research import deep_research_topic, verify_claims_against_sources

_METRIC_CLAIM_RE = re.compile(
    r"(?:"
    r"(?:₹|rs\.?|inr|\$|usd|eur|€)\s*\d+(?:[.,]\d+)?(?:\s*(?:crore|lakh|million|billion|trillion))?"
    r"|"
    r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|km/h|km|m/s|meter|metre|sec|second|seconds|min|minute|minutes|"
    r"ghanta|ghante|hour|hours|din|day|days|saal|year|years|crore|lakh|million|billion|trillion|"
    r"degree|degrees|°c|kg|ton|tons|guna|x|log|people)\b"
    r")",
    re.I,
)
_YEAR_RE = re.compile(r"\b(?:1[4-9]\d{2}|20[0-3]\d)\b")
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
    "insaan": "Human lifespan",
    "mars": "Mars",
    "taj mahal": "Taj Mahal",
}

_STOP_CAP_WORDS = {
    "Agar", "Lekin", "Par", "Magar", "Isliye", "Toh", "Phir", "Kyunki", "Aaj", "Kal", "Jab", "Sab",
    "Pehle", "Aap", "Aapke", "Aapka", "Duniya", "Har", "Sirf", "Ab", "Yeh", "Wo", "Kya", "Kyun",
    "What", "If", "The", "This", "That", "But", "And", "Therefore", "Because", "When", "Imagine",
}


def _norm_entity_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _extract_entities_from_text(text: str) -> list[str]:
    """Identify canonical search entities inside a Hinglish/English claim."""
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
    return entities[:12]


def extract_atomic_claims(script_text: str) -> list[dict]:
    """Decompose script into verifiable atomic claims (FActScore / CoVe style)."""
    sentences = _split_sentences_decimal_safe(script_text)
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
    min_sources: int = 50,
    research_dossier_path: Path | str | None = None,
    agent_sources: list[dict] | None = None,
) -> dict:
    """CRITIC + CoVe iterative verification loop checking 50+ web sources, freshness, consensus & retention."""
    clean = script_text.strip()
    if not clean:
        return {
            "iteration": iteration,
            "loop_status": "RETRY_REQUIRED",
            "fact_audit_score": 0,
            "blocking_issues": ["Empty script_text provided."],
            "correction_steps": ["Write a tight 28-55s sweet-spot (flexible 25-66s / 75-190w) simple conversational Hindi What-If script after 50+ source web research."],
        }

    retention_res = score_script(clean, wpm=wpm, closing_line=closing_line, mode="shorts")
    claims = extract_atomic_claims(clean)

    dossier: dict | None = None
    has_explicit_dossier = bool(research_dossier_path and Path(research_dossier_path).exists())
    if has_explicit_dossier:
        try:
            loaded = json.loads(Path(research_dossier_path).read_text(encoding="utf-8"))
            same_topic = True
            if topic and loaded.get("topic"):
                t_cur = {w for w in re.findall(r"[a-z0-9]{3,}", str(topic).lower()) if w not in {"what", "agar", "kya", "hoga", "mein"}}
                t_old = {w for w in re.findall(r"[a-z0-9]{3,}", str(loaded.get("topic")).lower()) if w not in {"what", "agar", "kya", "hoga", "mein"}}
                if t_cur and t_old and not (t_cur & t_old):
                    same_topic = False
            if same_topic and (not include_web_research or int(loaded.get("sources_checked_count", 0)) >= min_sources):
                dossier = loaded
        except Exception:
            dossier = None

    # Always merge & dedupe newly passed agent_sources into cached dossier so fresh verified evidence isn't ignored
    if dossier is not None and agent_sources:
        existing_srcs = list(dossier.get("sources") or [])
        seen_urls = {str(s.get("url") or "").strip().lower() for s in existing_srcs if isinstance(s, dict)}
        merged_new = []
        for idx_a, src in enumerate(agent_sources, 1):
            if not isinstance(src, dict):
                continue
            u = str(src.get("url") or "").strip()
            if not u or u.lower() in seen_urls:
                continue
            seen_urls.add(u.lower())
            body = str(src.get("excerpt") or src.get("snippet") or src.get("full_text") or "").strip()
            dom = str(src.get("domain") or (u.split("/")[2].replace("www.", "") if "://" in u else "")).strip()
            merged_new.append({
                "rank": idx_a,
                "source_type": str(src.get("source_type") or "agent_native_web_search"),
                "authority_tier": str(src.get("authority_tier") or "tier2_reputable"),
                "domain": dom,
                "origin_cluster_id": dom,
                "publisher": str(src.get("publisher") or dom),
                "title": str(src.get("title") or dom),
                "url": u,
                "published_date": src.get("published_date"),
                "age_days": src.get("age_days", 30),
                "freshness_tier": str(src.get("freshness_tier") or "current_365d"),
                "full_text_read": bool(body),
                "excerpt": body[:600],
                "full_text": body,
            })
        if merged_new:
            dossier["sources"] = merged_new + existing_srcs
            dossier["sources_checked_count"] = len(dossier["sources"])
            dossier["agent_native_sources_count"] = int(dossier.get("agent_native_sources_count") or 0) + len(merged_new)
            dossier.pop("_evidence_texts", None)

    if include_web_research and dossier is None:
        claim_focus = []
        seen_cf = set()
        for cl in claims:
            for ent in cl.get("entities") or []:
                if ent.lower() not in seen_cf:
                    seen_cf.add(ent.lower())
                    claim_focus.append(ent)
        for cl in claims[:4]:
            if cl["claim"] not in claim_focus:
                claim_focus.append(cl["claim"])
        primary_q = (topic or "").strip() or (clean[:100])
        dossier = deep_research_topic(
            topic=primary_q,
            focus_claims=claim_focus[:8],
            min_sources=min_sources,
            agent_sources=agent_sources,
            out_path=research_dossier_path,
        )

    authoritative_sources = (dossier or {}).get("sources", [])[:25]
    blocking_issues: list[str] = []
    warnings: list[str] = []
    fact_score = 94

    # 1. Enforce 50+ Real Web Sources Floor when web research is active
    verified_count = int((dossier or {}).get("sources_checked_count", 0))
    if include_web_research and verified_count < min_sources:
        fact_score -= 25
        blocking_issues.append(
            f"INSUFFICIENT_WEB_RESEARCH: Only {verified_count}/{min_sources} web sources verified — "
            "run deep multi-source web research (50+ sources) before approving script."
        )

    # 2. Enforce Niche Lock / monetization / CTA leakage
    niche_leaks = _NICHE_DRIFT_RE.findall(clean)
    if niche_leaks:
        fact_score -= 25
        blocking_issues.append(
            f"Off-niche or CTA drift detected ({list(dict.fromkeys(niche_leaks))}): keep 100% inside @SochWhatIf scenario without lectures or Subscribe/Like asks."
        )

    # 3. Claim-by-Claim Multi-Source Consensus, Contradiction & Freshness Verification
    claim_verification = {
        "contradictions": [],
        "unverified_numeric_claims": [],
        "stale_claim_warnings": [],
        "verified_claims_count": 0,
        "claim_verdicts": [],
    }
    if dossier:
        claim_verification = verify_claims_against_sources(claims, dossier, topic=topic)
        for con in claim_verification["contradictions"]:
            fact_score -= 22
            blocking_issues.append(f"FACT_CONTRADICTION: {con['message']}")
        for unv in claim_verification["unverified_numeric_claims"]:
            fact_score -= 16
            blocking_issues.append(f"UNVERIFIED_CLAIM: {unv['message']}")
        # Enforce strict no-source-no-confirm rule on misleading/false verdicts
        for cv in claim_verification.get("claim_verdicts", []):
            if cv.get("verdict") in {"false", "misleading"} and not any(
                str(cv.get("sentence_index")) in str(b) for b in blocking_issues
            ):
                fact_score -= 12
                blocking_issues.append(
                    f"CLAIM_VERDICT_{cv['verdict'].upper()}: Sentence {cv['sentence_index']} failed evidence audit ('{cv['claim'][:90]}')."
                )
        for sw in claim_verification["stale_claim_warnings"]:
            warnings.append(sw)
        for dw in dossier.get("stale_warnings") or []:
            if dossier.get("freshness_breakdown", {}).get("recent_30d", 0) == 0:
                fact_score -= 15
                blocking_issues.append(f"STALE_TOPIC_SOURCES: {dw}")
            else:
                warnings.append(dw)

    # 4. Extreme exaggeration / false decimal precision guards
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
                f"Sentence {cl['sentence_index']} uses high-precision decimals ({cl['claim']}) — verify exact figure across >=2 sources or round honestly."
            )

    if not claims:
        fact_score -= 18
        warnings.append("Zero verifiable concrete numbers, years, or entities found — add real-world grounded facts/scale.")

    # 5. Enforce script completeness & retention quality gates inside the unified loop
    if retention_res["word_count"] < 45:
        fact_score -= 10
        blocking_issues.append(
            f"Script too short ({retention_res['word_count']} words, ~{retention_res['estimated_duration_sec']}s): expand into 28-55s tight sweet spot (flexible 25-66s / 75-190w) in simple daily Hindi."
        )
    if retention_res.get("jargon_words_found"):
        fact_score -= min(18, len(retention_res["jargon_words_found"]) * 6)
        j_msg = f"Textbook jargon detected ({retention_res['jargon_words_found'][:4]}): simplify into everyday conversational Hindi so a 7-year-old understands."
        if len(retention_res["jargon_words_found"]) >= 3:
            blocking_issues.append(j_msg)
        else:
            warnings.append(j_msg)
    if retention_res["verdict"] < 76:
        fact_score -= 8
        blocking_issues.extend(retention_res.get("swipe_risk_zones", []) or [f"Retention score {retention_res['verdict']} < 76 threshold."])
    elif retention_res.get("long_sentences_gt_14w"):
        warnings.append(f"{len(retention_res['long_sentences_gt_14w'])} sentences exceed 14 words; tighten phrasing for clean spoken clarity.")

    fact_score = max(0, min(100, fact_score))
    if not blocking_issues and fact_score < 82:
        blocking_issues.append(
            f"Overall factual audit score {fact_score}/100 is below 82 threshold — add concrete sourced facts and simplify flagged phrasing."
        )
    approved = (not blocking_issues) and fact_score >= 82 and retention_res["verdict"] >= 76

    if approved:
        loop_status = "APPROVED_FINAL"
        loop_instruction = (
            "Script passed 50+ source multi-domain factual consensus + freshness + retention checks with zero blocking issues. "
            "Proceed to expressive Sonic-3 narration (shortvideo_generate_voiceover_audio)."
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
            f"shortvideo_fact_check_narration_script(..., iteration={iteration + 1}) until loop_status == 'APPROVED_FINAL'."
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
        "web_research_used": bool(dossier and verified_count > 0),
        "sources_checked_count": verified_count,
        "min_sources_required": min_sources if include_web_research else 0,
        "unique_domains_count": (dossier or {}).get("unique_domains_count", 0),
        "independent_origins_count": (dossier or {}).get("independent_origins_count", 0),
        "full_text_sources_read": (dossier or {}).get("full_text_sources_read", 0),
        "research_date": (dossier or {}).get("research_date"),
        "as_of_utc": (dossier or {}).get("as_of_utc"),
        "freshness_breakdown": (dossier or {}).get("freshness_breakdown", {}),
        "consensus_facts": (dossier or {}).get("consensus_facts", [])[:12],
        "claim_verification": claim_verification,
        "authoritative_sources": authoritative_sources,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "correction_steps": correction_steps,
        "loop_instruction": loop_instruction,
        "retention_details": retention_res,
    }
