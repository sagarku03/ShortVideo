"""Bilingual EN/Hinglish visual trigger-word detector for millisecond-synced audio-visual cuts."""

import re

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by", "can", "could",
    "did", "do", "does", "for", "from", "had", "has", "have", "he", "her", "here", "him", "his",
    "how", "i", "if", "in", "into", "is", "it", "its", "just", "like", "more", "most", "no",
    "not", "now", "of", "on", "only", "or", "our", "out", "she", "so", "some", "such", "than",
    "that", "the", "their", "them", "then", "there", "these", "they", "this", "to", "too", "us",
    "was", "we", "were", "what", "when", "where", "which", "while", "who", "why", "will", "with",
    "you", "your",
    # Hinglish / Hindi function & filler words
    "ab", "abhi", "agar", "aap", "aapka", "aapke", "aapki", "aur", "baad", "bahut", "bas", "bhi",
    "bilkul", "chaliye", "dekho", "dheere", "ek", "gaya", "gaye", "gayi", "hai", "hain", "hamara",
    "har", "hi", "ho", "hoga", "hoge", "hogi", "hota", "hoti", "hua", "hue", "hui", "hum", "in",
    "is", "isi", "iska", "iske", "iski", "isliye", "itna", "jab", "jaise", "jaye", "jayega",
    "jayenge", "jisme", "jo", "kabhi", "kahan", "kaise", "kal", "kar", "kare", "karein", "karo",
    "kaun", "ke", "ki", "kisi", "koi", "kuch", "kya", "kyun", "kyunki", "lag", "lage", "lagega",
    "lagegi", "lagta", "lekin", "liye", "log", "logon", "maan", "magar", "main", "maine", "mein",
    "mera", "mere", "meri", "mil", "na", "nahi", "ne", "or", "par", "pehle", "phir", "poora",
    "poori", "poore", "raha", "rahe", "rahi", "saara", "saare", "saari", "sab", "sabse", "sahi",
    "sakte", "samajh", "se", "sirf", "soch", "socho", "tab", "tak", "taraf", "tera", "tha", "the",
    "thi", "toh", "tum", "ulta", "un", "unka", "unke", "unki", "us", "uska", "uske", "uski",
    "usse", "waale", "wala", "wale", "wali", "wapas", "wo", "woh", "ya", "yahan", "yahin", "ye",
    "yeh",
    # Common Devanagari Hindi stopwords
    "अगर", "अब", "अभी", "और", "आप", "एक", "इस", "इसका", "इसके", "इसकी", "इसमें", "इसलिए",
    "उसे", "उसका", "उसके", "उसकी", "कैसे", "क्या", "क्यों", "क्योंकि", "कर", "करो", "का",
    "की", "के", "को", "कुछ", "कोई", "गया", "गई", "गये", "जब", "जैसे", "जाए", "जाएगा",
    "जो", "तब", "तक", "था", "थी", "थे", "तो", "नहीं", "ने", "पर", "फिर", "बस",
    "भी", "मगर", "में", "मैं", "मैंने", "मेरा", "मेरे", "मेरी", "या", "यह", "यहाँ", "ये",
    "रहा", "रही", "रहे", "लेकिन", "लिए", "लोग", "लोगों", "वह", "वो", "वाला", "वाली", "वाले",
    "सब", "सबसे", "सिर्फ", "से", "सोचो", "हम", "हर", "ही", "हुआ", "हुई", "हुए", "है", "हैं",
    "हो", "होगा", "होगी", "होता", "होती",
}

# Concrete visual nouns, geography, physics, and objects across EN + Hinglish
_CONCRETE_VISUAL_TERMS = {
    # Indian & global geography / landmarks / nature
    "delhi", "hyderabad", "chennai", "mumbai", "kolkata", "bengaluru", "bangalore", "jaipur",
    "ahmedabad", "pune", "surat", "lucknow", "patna", "bhopal", "agra", "varanasi", "kashmir",
    "ladakh", "himalaya", "himalayas", "ganga", "yamuna", "bharat", "india", "china", "america",
    "usa", "russia", "japan", "london", "paris", "dubai", "tokyo", "egypt", "antarctica",
    "sahara", "amazon", "titanic", "nasa", "isro", "earth", "prithvi", "dharti", "world",
    "mars", "mangal", "sun", "suraj", "moon", "chand", "space", "antariksh", "galaxy",
    "planet", "planets", "ocean", "oceans", "samundar", "sea", "nadi", "nadiyan", "river",
    "sky", "aasman", "cloud", "baadal", "ozone", "atmosphere", "oxygen", "hawa", "air", "wind",
    "water", "paani", "ice", "baraf", "fire", "aag", "lightning", "bijli", "earthquake",
    "bhukamp", "tsunami", "volcano", "jwalamukhi", "storm", "toofan", "flood", "baadh",
    "rain", "baarish", "desert", "registan", "forest", "jungle", "tree", "ped", "mountain",
    "pahad", "soil", "mitti", "zameen", "ground", "floor", "underground",
    # Architecture, transport, society, anatomy, objects
    "city", "cities", "shehar", "shehron", "village", "gaon", "building", "buildings", "imarat",
    "bridge", "bridges", "pul", "flyover", "flyovers", "road", "sadak", "highway", "tunnel",
    "dam", "tower", "home", "house", "ghar", "window", "khidki", "door", "darwaza", "room",
    "plane", "planes", "airplane", "hawai", "jahaz", "helicopter", "car", "cars", "gaadi",
    "train", "trains", "metro", "bus", "ship", "rocket", "satellite", "robot", "ai", "computer",
    "phone", "mobile", "screen", "camera", "radar", "machine", "engine", "engines", "factory",
    "grid", "power", "electricity", "battery", "bulb", "clock", "watch", "ghadi", "calendar",
    "gold", "sona", "diamond", "kohinoor", "heera", "vault", "bank", "money", "paisa",
    "rupee", "dollar", "currency", "market", "economy", "court", "judge", "judges", "gavel",
    "lawyer", "police", "army", "soldier", "soldiers", "fauj", "jail", "prison", "lock", "padlock",
    "hospital", "ambulance", "doctor", "heart", "dil", "brain", "dimag", "ear", "ears", "kaan",
    "parde", "eardrum", "eye", "eyes", "aankh", "aankhen", "skin", "twacha", "blood", "khoon",
    "lungs", "saans", "breath", "hand", "hands", "haath", "crowd", "bheed", "people", "insaan",
    "king", "raja", "queen", "rani", "crown", "taj", "flag", "jhanda", "map", "naksha",
    "steel", "lohe", "concrete", "cement", "glass", "sheesha", "mirror", "shadow", "andhera",
    "darkness", "roshni", "light", "rays", "kirnein", "radiation", "dust", "dhool", "smoke",
    "dhuan", "steam", "bhaap", "gravity", "magnet", "laser", "nuclear", "bomb", "missile",
    # Devanagari concrete nouns
    "दिल्ली", "मुंबई", "कोलकाता", "चेन्नई", "हैदराबाद", "कश्मीर", "लद्दाख", "हिमालय", "गंगा",
    "भारत", "पृथ्वी", "धरती", "दुनिया", "सूरज", "चाँद", "चांद", "मंगल", "अंतरिक्ष", "समुद्र",
    "नदी", "आसमान", "बादल", "पानी", "बर्फ", "आग", "बिजली", "भूकंप", "तूफान", "बाढ़",
    "बारिश", "रेगिस्तान", "जंगल", "पेड़", "पहाड़", "मिट्टी", "जमीन", "शहर", "गाँव", "इमारत",
    "पुल", "सड़क", "घर", "खिड़की", "दरवाजा", "गाड़ी", "ट्रेन", "रॉकेट", "रोबोट", "फोन",
    "बैंक", "पैसा", "रुपया", "डॉलर", "सोना", "हीरा", "कोहिनूर", "पुलिस", "सेना", "अस्पताल",
    "दिल", "दिमाग", "आँख", "खून", "हाथ", "भीड़", "राजा", "रानी", "झंडा", "नक्शा", "अंधेरा", "रोशनी",
}

_ACTION_TURN_TERMS = {
    "gayab", "disappear", "vanish", "barbaad", "destroy", "collapse", "gir", "girega", "girte",
    "phat", "explode", "explosion", "dhamaka", "burn", "jala", "jal", "freeze", "jam", "melt",
    "pighal", "weld", "chipak", "stick", "stop", "band", "ruk", "udne", "ud", "fly", "crash",
    "takra", "flood", "doob", "sinking", "dhansne", "evaporate", "crack", "toot", "break",
    "achanak", "suddenly", "turant", "instantly", "palat", "flip", "reverse", "ulta",
    "chha", "dark", "blackout", "fail", "failure", "warn", "alarm",
    "गायब", "बर्बाद", "धमाका", "भूकंप", "टूटे", "फट", "जम", "पिघल", "डूब", "रुक", "बंद", "अचानक", "तुरंत",
}

_QUANT_UNITS = {
    "second", "seconds", "sec", "minute", "minutes", "min", "hour", "hours", "ghante", "ghanta",
    "day", "days", "din", "year", "years", "saal", "percent", "km", "kmh", "baje", "crore",
    "karod", "lakh", "million", "billion", "degree", "degrees", "feet", "meter", "meters",
    "सेकंड", "मिनट", "घंटे", "घंटा", "दिन", "साल", "करोड़", "लाख", "प्रतिशत", "किलो", "डिग्री", "मीटर",
}


def clean_token(tok: str) -> str:
    """Normalize a word token keeping Devanagari matras, inner hyphens, and numbers while trimming outer punctuation."""
    return re.sub(r"^[^\w%\u0900-\u097f]+|[^\w%\u0900-\u097f]+$", "", tok)


def extract_visual_triggers(
    phrase_text: str,
    word_timings: list[dict] | None = None,
    explicit_triggers: list[str] | None = None,
) -> list[dict]:
    """Identify high-salience visual trigger words inside a spoken phrase ordered by timeline appearance."""
    tokens = [w for w in str(phrase_text).split() if w.strip()]
    if not tokens:
        return []

    explicit_set = {clean_token(t).lower() for t in (explicit_triggers or []) if clean_token(t)}
    triggers: list[dict] = []

    for idx, raw_tok in enumerate(tokens):
        clean = clean_token(raw_tok)
        if not clean:
            continue
        low = clean.lower()
        if low in _STOPWORDS:
            continue

        category = None
        priority = 0

        if low in explicit_set:
            category = "explicit_trigger"
            priority = 100
        elif low in _CONCRETE_VISUAL_TERMS:
            category = "concrete_entity"
            priority = 95 if (idx > 0 and clean[:1].isupper()) else 85
        elif idx > 0 and len(clean) >= 3 and clean[0].isupper() and any(c.islower() for c in clean[1:]):
            # Mid-sentence capitalized Proper Noun (e.g. Delhi, Hyderabad, Chennai, Titanic, CERN)
            category = "proper_noun"
            priority = 92
        elif clean.isupper() and len(clean) >= 2 and clean.isalpha():
            category = "acronym_entity"
            priority = 90
        elif re.fullmatch(r"\d+(?:[.,:/-]\d+)*%?", clean):
            category = "quant_event"
            priority = 78
        elif low in _ACTION_TURN_TERMS:
            category = "action_turn"
            priority = 72
        elif idx > 0 and clean_token(tokens[idx - 1]).lower().isdigit() and low in _QUANT_UNITS:
            # Skip redundant unit word right after a numeric trigger already emitted
            continue

        if category is None:
            continue

        t_start = None
        t_end = None
        if word_timings and idx < len(word_timings):
            wt = word_timings[idx]
            t_start = round(float(wt["start"]), 3)
            t_end = round(float(wt["end"]), 3)

        display_word = clean
        if category == "quant_event" and idx + 1 < len(tokens):
            nxt = clean_token(tokens[idx + 1])
            if nxt.lower() in _QUANT_UNITS:
                display_word = f"{clean} {nxt}"

        triggers.append({
            "word_idx": idx,
            "word": raw_tok,
            "clean": clean,
            "display": display_word,
            "category": category,
            "priority": priority,
            "start": t_start,
            "end": t_end,
            "visual_cue": f"Exact onset of '{display_word}' ({category}): frame must depict '{display_word}' directly.",
        })

    return triggers
