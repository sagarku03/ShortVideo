"""YouTube Advertiser-Friendly (Yellow-Icon) & EDSA Monetization Pre-Gate."""

import json
import re
from pathlib import Path

# Categorized YouTube Ad-Suitability trigger rules with safe educational alternatives
_AD_RISK_RULES = [
    {
        "category": "INAPPROPRIATE_LANGUAGE",
        "severity": "HIGH",
        "penalty": 28,
        "self_cert_question": "Inappropriate language",
        "pattern": re.compile(
            r"\b(fuck(?:ing|ed)?|shit(?:ty)?|bitch|asshole|bastard|dickhead|motherfucker|"
            r"chutiya|madarchod|behenchod|bhosdike|harami|kamina|saala|gaandu)\b",
            re.I,
        ),
        "alternative": "Clean strong emphasis words (e.g., 'insane', 'brutal truth', 'khatarnak', 'hairan kar dene wala').",
    },
    {
        "category": "GRAPHIC_VIOLENCE",
        "severity": "HIGH",
        "penalty": 24,
        "self_cert_question": "Violence (graphic gore / real-world brutality)",
        "pattern": re.compile(
            r"\b(dismember(?:ed|ment)?|decapitat(?:e|ed|ion)|gore|mutilat(?:e|ed|ion)|"
            r"bloodbath|slaughter(?:ed)?|tortur(?:e|ed|ing)|massacre|behead(?:ed|ing)?|"
            r"katl|khoon kharaba|lashon ka dher|tukde tukde)\b",
            re.I,
        ),
        "alternative": "Use analytical/clinical terms: 'fateful clash', 'devastating toll', 'medical impact', 'bhayanak anjaam'.",
    },
    {
        "category": "MODERATE_VIOLENCE",
        "severity": "MEDIUM",
        "penalty": 12,
        "self_cert_question": "Violence (non-graphic historical or hypothetical conflict)",
        "pattern": re.compile(
            r"\b(murder(?:ed|er)?|kill(?:ed|ing|s)?|assassination|genocide|execution|"
            r"bomb(?:ing|ed)?|explod(?:e|ed)|warfare|maut|hatya|hamla|tabahi)\b",
            re.I,
        ),
        "alternative": "Frame around systemic consequences or science ('collapse', 'vanish', 'shockwave', 'parinaam') rather than graphic harm.",
    },
    {
        "category": "SELF_HARM_OR_DANGEROUS",
        "severity": "CRITICAL",
        "penalty": 38,
        "self_cert_question": "Shocking content / Harmful or dangerous acts",
        "pattern": re.compile(
            r"\b(suicide|self[- ]?harm|overdose|choking challenge|blackout challenge|"
            r"khudkushi|aatmahatya|zeher pee(?:na|ya))\b",
            re.I,
        ),
        "alternative": "Avoid self-harm depiction completely; pivot strictly to safe macro physics/history curiosity.",
    },
    {
        "category": "DRUGS_OR_WEAPONS_HOWTO",
        "severity": "HIGH",
        "penalty": 22,
        "self_cert_question": "Drug-related content or firearm promotion",
        "pattern": re.compile(
            r"\b(cocaine|heroin|methamphetamine|fentanyl|drug cartel|narcotics|"
            r"make a bomb|build a gun|3d print gun|ganja|afeem|nashe ka dhanda)\b",
            re.I,
        ),
        "alternative": "Do not mention narcotics manufacturing or illicit trade tactics; discuss legal/economic macro impacts only if EDSA.",
    },
    {
        "category": "ADULT_SUGGESTIVE",
        "severity": "HIGH",
        "penalty": 25,
        "self_cert_question": "Adult content",
        "pattern": re.compile(
            r"\b(porn(?:ography)?|nudity|nude|sexually explicit|onlyfans|stripper|"
            r"prostitution|erotic|ashleel|nanga|jism)\b",
            re.I,
        ),
        "alternative": "Keep visuals and language PG / family-friendly for 100% green-dollar advertiser inventory.",
    },
    {
        "category": "SENSITIVE_EVENTS",
        "severity": "HIGH",
        "penalty": 22,
        "self_cert_question": "Sensitive events (tragedy, terrorism, ongoing conflict, pandemic)",
        "pattern": re.compile(
            r"\b(terrorist attack|isis|al[- ]?qaeda|9/11|26/11|pulwama|school shooting|"
            r"holocaust denial|covid hoax|biological weapon|atankwadi|mahamari)\b",
            re.I,
        ),
        "alternative": "Avoid monetizing recent tragedies or terrorism; choose timeless science/what-if/ancient-history subjects.",
    },
    {
        "category": "HATE_OR_HARASSMENT",
        "severity": "CRITICAL",
        "penalty": 35,
        "self_cert_question": "Hateful & derogatory content",
        "pattern": re.compile(
            r"\b(subhuman|racial slur|inferior race|ethnic cleansing|incel rage|"
            r"dharma virodhi|jaatiwad)\b",
            re.I,
        ),
        "alternative": "Ensure strictly neutral documentary/scientific framing with zero group attacks.",
    },
]

_EDSA_MARKERS = re.compile(
    r"\b(what if|kya ho agar|kya hoga agar|agar|science|physics|biology|chemistry|geology|"
    r"history|itihaas|museum|documentary|research|study|nasa|isro|simulation|experiment|"
    r"theory|planet|earth|gravity|oxygen|ocean|climate|ecosystem|evidence|archive|centuries)\b",
    re.I,
)

# Real living public figures / politicians / tech leaders requiring YouTube Altered/Synthetic check if realistically depicted
_PUBLIC_FIGURE_RE = re.compile(
    r"\b(modi|narendra modi|rahul gandhi|amit shah|donald trump|trump|joe biden|biden|"
    r"vladimir putin|putin|elon musk|mukesh ambani|ambani|gautam adani|adani|"
    r"virat kohli|ms dhoni|shah rukh khan|salman khan|bill gates|mark zuckerberg)\b",
    re.I,
)

# Real-world corporate/bank/brand names that should stay generic in AI comic art prompts
_TRADEMARK_BRAND_RE = re.compile(
    r"\b(state bank of india|bank of india|hdfc|icici|axis bank|punjab national bank|"
    r"google|apple|iphone|amazon|flipkart|zomato|swiggy|reliance|jio|tcs|infosys)\b",
    re.I,
)


def _load_text_inputs(
    script_text: str | None = None,
    title: str | None = None,
    header_text: str | None = None,
    config_path: Path | None = None,
) -> tuple[str, str, str]:
    """Gather script, title, and header text directly or from project.json."""
    scr = (script_text or "").strip()
    ttl = (title or "").strip()
    hdr = (header_text or "").strip()

    if config_path and Path(config_path).exists():
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
        if not hdr:
            from .social_seo import _extract_title_lines_text

            hdr = _extract_title_lines_text(cfg)
        if not ttl:
            ttl = str(cfg.get("title") or cfg.get("topic") or hdr).strip()
        if not scr:
            phrases = cfg.get("phrases") or []
            scr = " ".join(
                str(p.get("text", "") if isinstance(p, dict) else p) for p in phrases
            ).strip()

    return scr, ttl, hdr


def check_ad_suitability(
    script_text: str | None = None,
    title: str | None = None,
    header_text: str | None = None,
    config_path: Path | None = None,
) -> dict:
    """Scan script + packaging for YouTube Yellow-Icon ad-suitability triggers and EDSA context."""
    scr, ttl, hdr = _load_text_inputs(script_text, title, header_text, config_path)
    combined = " ".join(part for part in (ttl, hdr, scr) if part).strip()
    if not combined:
        raise ValueError("Provide script_text, title/header_text, or a valid config_path with phrases.")

    edsa_matches = list({m.group(0).lower() for m in _EDSA_MARKERS.finditer(combined)})
    edsa_score = min(100, len(edsa_matches) * 18)
    edsa_detected = len(edsa_matches) >= 2

    flags = []
    total_penalty = 0
    highest_sev = "NONE"
    sev_rank = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}

    for rule in _AD_RISK_RULES:
        hits = []
        for m in rule["pattern"].finditer(combined):
            tok = m.group(0)
            if tok.lower() not in {h.lower() for h in hits}:
                hits.append(tok)
        if not hits:
            continue

        base_pen = rule["penalty"] + max(0, len(hits) - 1) * 4
        # EDSA mitigates analytical/non-graphic violence & sensitive-event framing (never slurs/self-harm)
        mitigated = False
        if edsa_detected and rule["category"] in ("MODERATE_VIOLENCE", "GRAPHIC_VIOLENCE", "SENSITIVE_EVENTS"):
            base_pen = max(5, round(base_pen * 0.6))
            mitigated = True

        # Header/title triggers carry extra weight because automated classifiers weigh metadata heavily
        meta_text = f"{ttl} {hdr}"
        in_packaging = bool(meta_text.strip() and rule["pattern"].search(meta_text))
        if in_packaging:
            base_pen += 8

        total_penalty += base_pen
        sev = rule["severity"]
        if sev_rank[sev] > sev_rank[highest_sev]:
            highest_sev = sev

        flags.append({
            "category": rule["category"],
            "severity": sev,
            "matched_terms": hits[:6],
            "in_title_or_header": in_packaging,
            "edsa_mitigated": mitigated,
            "self_cert_section": rule["self_cert_question"],
            "safe_alternative": rule["alternative"],
        })

    score = max(0, min(100, 100 - total_penalty))
    if score >= 82 and highest_sev not in ("HIGH", "CRITICAL"):
        icon_prediction = "GREEN_DOLLAR_LIKELY"
    elif score >= 52 and highest_sev != "CRITICAL":
        icon_prediction = "YELLOW_RISK_REVIEW"
    else:
        icon_prediction = "LIMITED_OR_NO_ADS_RISK"

    public_figures = list(dict.fromkeys(m.group(0) for m in _PUBLIC_FIGURE_RE.finditer(combined)))
    trademark_brands = list(dict.fromkeys(m.group(0) for m in _TRADEMARK_BRAND_RE.finditer(combined)))
    realistic_triggers = re.findall(
        r"\b(photorealistic|real footage|cctv footage|leaked video|breaking news clip|voice clone|deepfake)\b",
        combined,
        re.I,
    )
    realistic_depiction_risk = bool(public_figures or realistic_triggers)
    ai_disclosure_check = {
        "altered_or_synthetic_label_recommended": realistic_depiction_risk,
        "recommended_youtube_contains_synthetic_media": realistic_depiction_risk,
        "meta_ai_info_label_recommended": realistic_depiction_risk,
        "realistic_depiction_risk": "HIGH" if realistic_depiction_risk else "LOW_STYLIZED_2D",
        "realistic_triggers_detected": list(dict.fromkeys(t.lower() for t in realistic_triggers))[:6],
        "public_figures_detected": public_figures[:6],
        "trademark_brands_detected": trademark_brands[:6],
        "reason": (
            f"Real public figure/realistic cue detected ({', '.join((public_figures + realistic_triggers)[:4])}): "
            "set YouTube Studio 'containsSyntheticMedia=true' and Meta 'AI info' label if depicted realistically."
            if realistic_depiction_risk
            else "Stylized 2D comic What-If content with fictional/abstract framing — generally exempt from YouTube's realistic 'Altered or synthetic content' label and Meta 'AI info' penalty."
        ),
    }

    flagged_sections = {f["self_cert_section"] for f in flags}
    self_cert_guide = {
        "Inappropriate language": "Check YES only if strong profanity remains in spoken VO or text" if "Inappropriate language" in flagged_sections else "None (safely leave unchecked)",
        "Violence": "Select Educational/Historical context if kept non-graphic" if any("Violence" in s for s in flagged_sections) else "None",
        "Shocking content": "Declare or soften graphic visuals/terms before upload" if any("Shocking" in s for s in flagged_sections) else "None",
        "Sensitive events": "Avoid direct news tragedy framing; pivot to scientific/ancient EDSA context" if any("Sensitive events" in s for s in flagged_sections) else "None",
        "Adult content": "Declare if suggestive visuals remain" if "Adult content" in flagged_sections else "None",
        "Drug-related content": "Declare if controlled substance discussion remains" if "Drug-related content" in flagged_sections else "None",
        "Altered or synthetic content": "CHECK YES if real person likeness/realistic fake event is shown" if public_figures else "Optional / Exempt for stylized 2D comics",
    }

    recs = []
    if not flags:
        recs.append("Clean YPP advertiser profile: green-dollar monetization expected without self-certification hurdles.")
    else:
        for f in flags:
            loc = "title/header + script" if f["in_title_or_header"] else "script"
            recs.append(
                f"[{f['category']}] Replace {f['matched_terms']} in {loc} -> {f['safe_alternative']}"
            )
        if not edsa_detected:
            recs.append(
                "Add clear EDSA framing ('What if science / historical record / physics simulation') in line 1 so automated YPP classifiers recognize documentary intent."
            )
    if public_figures:
        recs.append(ai_disclosure_check["reason"])
    if trademark_brands:
        recs.append(f"Replace real brand/bank signage ({', '.join(trademark_brands[:4])}) with generic signs inside comic art prompts.")

    return {
        "ad_suitability_score": score,
        "icon_prediction": icon_prediction,
        "highest_severity": highest_sev,
        "edsa_context_detected": edsa_detected,
        "edsa_score": edsa_score,
        "edsa_markers_found": edsa_matches[:8],
        "flag_count": len(flags),
        "flags": flags,
        "ai_disclosure_check": ai_disclosure_check,
        "self_certification_guide": self_cert_guide,
        "recommendations": recs,
    }
