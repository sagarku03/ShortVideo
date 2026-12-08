"""Autonomous What-If Topic Discovery & Viral Scoring Engine (@SochWhatIf).

Combines live public signals (Google Trends RSS, YouTube Autocomplete, Wikimedia Pageviews),
high-TAM Evergreen What-If angles, niche Outlier patterns, past-project deduplication, and a
5-pillar scientific scorer (Curiosity Gap, STEPPS Arousal/DM Shares, TAM, Velocity/Shelf-Life,
and @SochWhatIf Niche + YPP Ad-Safety) — zero paid external APIs required.
"""

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .growth import (
    CONCRETE_RE,
    CURIOSITY_RE,
    STAKE_RE,
    YOU_RE,
    _extract_tokens,
    lint_packaging,
    rank_outliers,
    score_hooks,
    score_single_hook,
)

_HTTP_HEADERS = {"User-Agent": "SochWhatIfStudio/1.1 (+https://github.com/sagarku03/ShortVideo)"}

# Strictly banned by NICHE_LOCK (psychology/moralizing) or high-risk YPP Sensitive Events (gore/tragedy/hate)
_DISALLOWED_TOPIC_RE = re.compile(
    r"\b(?:dopamine|self[- ]help|morning routine|mindset hack|psychology trick|attract girls|"
    r"crush|sigma|motivational|astrology|horoscope|rashifal|"
    r"murder|suicide|rape|gore|genocide|porn|nsfw|terrorism|communal riot)\b",
    re.I,
)

_TRAGIC_SENSITIVE_RE = re.compile(
    r"\b(?:killed|dead bodies|massacre|plane crash victims|terror attack|assassination|murdered)\b",
    re.I,
)

_TAM_HIGH_WORDS = {
    "oxygen", "hawa", "paani", "water", "samundar", "ocean", "sona", "gold", "rupee", "paisa",
    "money", "upi", "internet", "wifi", "phone", "mobile", "bijli", "electricity", "suraj", "sun",
    "chand", "moon", "prithvi", "earth", "gravity", "petrol", "oil", "train", "flight", "shehar",
    "city", "india", "bharat", "delhi", "mumbai", "taj", "kohinoor", "titanic", "sleep", "neend",
    "plastic", "coffee", "salt", "namak", "trees", "ped", "ai", "robots", "satellite", "gps",
}

_AROUSAL_SHARE_WORDS = {
    "gayab", "vanish", "band", "stop", "freeze", "crash", "collapse", "flood", "doob", "explode",
    "free", "unlimited", "double", "10x", "100x", "illegal", "ban", "secret", "locked", "tabah",
    "shock", "ulta", "reverse", "zero", "last", "aakhiri", "khatam", "udega", "andhera", "alert",
}

# Domain adapters converting live trend topics into safe, high-TAM News-Pegged Evergreen What-If scenarios
_DOMAIN_ADAPTERS = [
    {
        "category": "economy",
        "match": r"\b(?:gold|silver|sona|bitcoin|crypto|rupee|dollar|rbi|bank|upi|tax|share market|nifty|sensex|petrol|diesel|fuel)\b",
        "template_hinglish": "Agar {entity} Ki Value Aaj Raat 10x Badh Ya Gir Jaye, Toh Aapke Ghar Ki Savings Ka Kya Hoga?",
        "title_tpl": "Agar {short_entity} 10x Crash Ho Jaye?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "CRASHES 90% TODAY? 💰",
        "worlds": [
            "World 1: Middle-Class Indian Living Room & Local Jewellery/Bank Counter (warm daylight, realistic clutter)",
            "World 2: Chaotic Stock Exchange / Digital Payment Terminal Fallout (cool emergency blue-amber lighting)",
        ],
    },
    {
        "category": "technology",
        "match": r"\b(?:ai|chatgpt|gemini|openai|google|apple|iphone|android|5g|internet|server|outage|upi|cyber|hacker|drone|chip|semiconductor|tesla|starlink)\b",
        "template_hinglish": "Agar {entity} Technology Achanak 7 Din Ke Liye Poori Duniya Mein Band Ho Jaye, Toh Aapka Pehla Ghanta Kaisa Hoga?",
        "title_tpl": "Agar {short_entity} 7 Din Band Ho Jaye?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "STOPS FOR 7 DAYS? ⚡",
        "worlds": [
            "World 1: Bustling Indian Metro Commute & Smartphone Street Market (sudden froze screens blackout)",
            "World 2: Darkened Data Center Corridor & Analog Paper Emergency Desk (stark red backup glow)",
        ],
    },
    {
        "category": "science_space",
        "match": r"\b(?:isro|nasa|moon|chand|sun|solar|eclipse|grahan|asteroid|comet|mars|space|satellite|rocket|spacex|black hole|aurora)\b",
        "template_hinglish": "Agar {entity} Apni Jagah Se Sirf 5% Bhi Hil Jaye, Toh Agle 24 Ghante Mein Prithvi Par Kya Dikhega?",
        "title_tpl": "Agar {short_entity} 5% Shift Ho Jaye?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "SHIFTS BY 5% TODAY? 🚀",
        "worlds": [
            "World 1: Rooftop Night-Sky Observation Deck in India (deep indigo sky & glowing horizon)",
            "World 2: Global Tide & Weather Control Room Map (stark radar cyan + warning orange)",
        ],
    },
    {
        "category": "earth_nature",
        "match": r"\b(?:rain|monsoon|heatwave|flood|earthquake|cyclone|glacier|ocean|river|ganga|yamuna|air|aqi|pollution|climate|volcano)\b",
        "template_hinglish": "Agar {entity} Ka Natural Pattern Ek Mahine Ke Liye Ulta Chale, Toh Hamare Shehron Mein Pehli Tabahi Kahan Hogi?",
        "title_tpl": "Agar {short_entity} Ulta Chalne Lage?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "REVERSES THIS MONTH? 🌍",
        "worlds": [
            "World 1: Everyday Indian City Street & Riverfront Embankment (dramatic sky shift)",
            "World 2: Satellite Coastal Relief Map & Submerged Highway Perspective (slate storm blue)",
        ],
    },
    {
        "category": "geopolitics",
        "match": r"\b(?:canal|strait|hormuz|suez|oil|trade|tariff|sanction|passport|visa|border|port|shipping|arctic|un|treaty)\b",
        "template_hinglish": "Agar {entity} Route 30 Din Ke Liye Block Ho Jaye, Toh Aapki Rasoi Se Petrol Pump Tak Kya Badlega?",
        "title_tpl": "Agar {short_entity} 30 Din Block Ho Jaye?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "SHUTS FOR 30 DAYS? ⚠️",
        "worlds": [
            "World 1: Maritime Choke-Point Sea Route With Anchored Cargo Ships (misty teal ocean)",
            "World 2: Local Indian Grocery Market & Fuel Pump Price Board (tense amber evening glow)",
        ],
    },
    {
        "category": "history",
        "match": r"\b(?:kohinoor|taj mahal|harappa|mughal|british|titanic|library|alexandria|ashoka|empire|ancient|temple|fort|dynasty)\b",
        "template_hinglish": "Agar Itihaas Mein {entity} Ka Ek Faisla Ulta Hua Hota, Toh Aaj 2026 Ka Bharat Aur Duniya Kaisi Dikhti?",
        "title_tpl": "Agar {short_entity} Itihaas Palat Jaye?",
        "line1": "WHAT IF {UPPER_ENTITY}",
        "line2": "NEVER HAPPENED? 🏛️",
        "worlds": [
            "World 1: Dramatic Historical Turning-Point Hall / Archive (warm parchment & candle/lantern contrast)",
            "World 2: Alternate Present-Day 2026 Modern City Skyline & Museum Vault (crisp museum cool slate)",
        ],
    },
]

EVERGREEN_WHATIF_BANK = [
    {
        "topic": "Agar Bharat Ka UPI System 7 Din Ke Liye Poori Tarah Band Ho Jaye Toh Kya Hoga?",
        "category": "technology",
        "title": "Agar UPI 7 Din Band Ho Jaye?",
        "line1": "IF INDIA'S UPI",
        "line2": "CRASHES FOR 7 DAYS ⚡",
        "hooks": [
            "Agar kal subah poore Bharat ka UPI 7 din band ho jaye, toh pehle 2 ghante mein aapke haath mein kya hoga?",
            "Aap sochte ho cash wapas aa jayega — par UPI rukne ke 60 minute baad hi ATMs khaali kyun honge?",
        ],
        "worlds": [
            "World 1: Busy Indian Chai Stall & Metro Ticket Counter With Frozen QR Codes (warm chaotic morning)",
            "World 2: Crowded ATM Street Queue & Dark Banking Server Room (cool cobalt + red alert lights)",
        ],
        "tam_score": 96,
        "novelty_angle": "Minute-1 micro-transaction freeze across 40 crore daily UPI scans, not vague banking theory",
    },
    {
        "topic": "Agar Duniya Mein Sabko Unlimited Sona Free Milne Lage Toh Aapke Ghar Ka Gold Kitne Ka Bachega?",
        "category": "economy",
        "title": "Sabko Free Sona Mile Toh?",
        "line1": "IF GOLD BECOMES",
        "line2": "100% FREE TODAY? 💰",
        "hooks": [
            "Agar kal aasmaan se sabko unlimited free sona milne lage, toh 48 ghante mein aap ameer honge ya barbaad?",
            "Aapko lagta hai sona sabko ameer karega — par pehle 24 ghante mein hi bread ₹5,000 ki kyun hogi?",
        ],
        "worlds": [
            "World 1: Overflowing Glittering Jewellery Shop & Home Locker (warm gold highlight)",
            "World 2: Empty Hyperinflation Grocery Shelf With Shocked Shoppers (desaturated harsh tungsten)",
        ],
        "tam_score": 94,
        "novelty_angle": "Contrarian scarcity-collapse chain showing why electronics cheapen while jewellery crashes",
    },
    {
        "topic": "Agar Samundar Ke Neeche Ki Internet Cables Aaj Ek Saath Kat Jayein Toh Kya Hoga?",
        "category": "technology",
        "title": "Ocean Cables Kat Jayein Toh?",
        "line1": "IF UNDERSEA CABLES",
        "line2": "SNAP RIGHT NOW? 🌐",
        "hooks": [
            "Duniya ka 99% internet satellites nahi samundar ki patli taarein chalati hain — agar aaj sab kat jayein toh kya hoga?",
            "Agar samundar ke neeche ki internet cables aaj kat jayein, toh pehle 10 minute mein aapka phone kya dikhayega?",
        ],
        "worlds": [
            "World 1: Deep Dark Ocean Floor With Glowing Snapped Fiber Cable (cyan abyssal contrast)",
            "World 2: Indian Home & Flight Control Tower With Spinning Offline Screens (stark warning red)",
        ],
        "tam_score": 92,
        "novelty_angle": "Breaks the satellite myth inside 5 seconds and tracks banking/aviation dominoes",
    },
    {
        "topic": "Agar Kal Se Aapko Zindagi Bhar Kabhi Neend Na Aaye Toh Aapke Shareer Ka Kya Hoga?",
        "category": "science_space",
        "title": "Agar Neend Gayab Ho Jaye?",
        "line1": "IF HUMANS NEVER",
        "line2": "NEEDED SLEEP AGAIN? 🧠",
        "hooks": [
            "Agar aaj se aapko zindagi bhar ek minute bhi sone ki zaroorat na pade, toh kya aapko 8 extra ghante free milenge?",
            "Sab sochte hain neend khatam hone se kaam double hoga — par pehle 30 din mein office shift 16 ghante ki kaise hogi?",
        ],
        "worlds": [
            "World 1: Bright 3 AM Indian City Balcony With Wide-Awake Streets (electric neon dusk)",
            "World 2: Exhausted 24-Hour Office Desk & Midnight Rush Hour Traffic (cool sterile fluorescent)",
        ],
        "tam_score": 95,
        "novelty_angle": "Second-person economic + biological twist: extra hours get eaten by 16-hour workdays",
    },
    {
        "topic": "Agar Samundar Ka Saara Namak Ek Raat Mein Gayab Ho Jaye Toh Prithvi Ka Kya Hoga?",
        "category": "earth_nature",
        "title": "Samundar Meetha Ho Jaye Toh?",
        "line1": "IF ALL OCEAN SALT",
        "line2": "VANISHED TONIGHT? 🌊",
        "hooks": [
            "Agar aaj raat duniya ke saare samundar meetha paani ban jayein, toh kya peene ke paani ki kami khatam ho jayegi?",
            "Lagta hai samundar meetha hone se sabki pyaas bujhegi — par 72 ghante mein Europe kyun jam jayega?",
        ],
        "worlds": [
            "World 1: Coastal Indian Beach & Deep Blue Ocean Surface (crisp sunlit coastal palette)",
            "World 2: Frozen North Atlantic Current Map & Collapsing Marine Food Chain (icy steel blue)",
        ],
        "tam_score": 89,
        "novelty_angle": "Thermohaline conveyor halt freezing cities + mass marine oxygen collapse",
    },
    {
        "topic": "Agar Titanic Us Raat Iceberg Se Bach Jaati Toh Aaj 2026 Ki Sea Safety Kaisi Hoti?",
        "category": "history",
        "title": "Titanic Bach Jaati Toh Kya Hota?",
        "line1": "IF TITANIC MISSED",
        "line2": "THE ICEBERG? 🚢",
        "hooks": [
            "Agar 1912 mein Titanic iceberg se takrayi hi na hoti, toh kya aaj aakhiri cruise ships zyada safe hoti?",
            "Titanic ke doobne se 1,500 jaanein gayin — par agar woh bach jaati toh aaj har saal kitne hazaar log doobte?",
        ],
        "worlds": [
            "World 1: 1912 Moonlit North Atlantic Deck & Captain's Bridge (icy brass-and-indigo contrast)",
            "World 2: Alternate Timeline Crowded Modern Mega-Ship With Too Few Lifeboats (storm grey)",
        ],
        "tam_score": 91,
        "novelty_angle": "SOLAS maritime law paradox: surviving meant zero 24-hour radio & lifeboat mandates",
    },
    {
        "topic": "Agar Duniya Ki Saari Nadiyan Aaj Se Ulta Pahaadon Ki Taraf Behne Lagein Toh Kya Hoga?",
        "category": "earth_nature",
        "title": "Nadiyan Ulta Behein Toh?",
        "line1": "IF EVERY RIVER",
        "line2": "FLOWED BACKWARDS? 🌊",
        "hooks": [
            "Agar kal subah Ganga aur saari nadiyan samundar se pahaadon ki taraf ulta behne lagein, toh pehle kaunsa shehar doobega?",
            "Socho agar har nadi aaj se ulta behne lage — 6 ghante mein aapke ghar ke nal se kya niklega?",
        ],
        "worlds": [
            "World 1: Iconic Indian Riverbank Ghat Watching Water Flow Upstream (golden mist & stunned crowd)",
            "World 2: Saltwater Flooded Plains & Dry Coastal Delta Cross-Section (moody teal & mud brown)",
        ],
        "tam_score": 88,
        "novelty_angle": "Freshwater-saltwater backflow ruining farms + flooded mountain valleys",
    },
    {
        "topic": "Agar Prithvi Par Gravity Sirf 10 Second Ke Liye 50% Kam Ho Jaye Toh Kya Udega?",
        "category": "science_space",
        "title": "10 Sec Gravity Aadhi Ho Jaye?",
        "line1": "IF GRAVITY DROPS",
        "line2": "50% FOR 10 SECONDS? ⚡",
        "hooks": [
            "Agar aapke shehar mein gravity sirf 10 second ke liye aadhi ho jaye, toh aapke aas-paas pehli cheez kya udegi?",
            "Lagta hai aadhi gravity mein aap bas ooncha koodoge — par 11th second mein zameen par wapas girte hi kya tootega?",
        ],
        "worlds": [
            "World 1: Indian Street Traffic & Rooftop Cricket Ground Floating Slightly (bright noon shock)",
            "World 2: 11th-Second Slam Impact Inside Living Room & Cracked Asphalt Road (dusty amber aftermath)",
        ],
        "tam_score": 95,
        "novelty_angle": "Focuses on the deadly 11th-second snap-back impact & atmosphere expansion",
    },
    {
        "topic": "Agar Kal Se Har Desh Ka Passport Aur Visa System Hamesha Ke Liye Khatam Ho Jaye Toh Kya Hoga?",
        "category": "geopolitics",
        "title": "Saare Passports Khatam Ho Jayein?",
        "line1": "IF BORDERS & VISAS",
        "line2": "VANISH TOMORROW? ✈️",
        "hooks": [
            "Agar kal se duniya ke saare borders aur visas khatam ho jayein, toh pehle 30 din mein sabse zyada bheed kis shehar mein hogi?",
            "Aapko lagta hai koi bhi kahin bhi bas jayega — par pehle hafte mein hi ghar ka kiraya aur salaries kahan pahunchengi?",
        ],
        "worlds": [
            "World 1: Airport Terminal With Torn Passport Checkpoints & Open Gates (bright bustling terminal)",
            "World 2: Mega-City Skyline Rent Board Spike & Rural Ghost Town Contrast (warm vs cold split)",
        ],
        "tam_score": 90,
        "novelty_angle": "Rent shock, brain-drain reversal & tax-system Domino effect in 30 days",
    },
    {
        "topic": "Agar 1969 Mein Neil Armstrong Chand Par Pahunchne Ke Baad Wapas Na Laut Paate Toh Kya Hota?",
        "category": "history",
        "title": "Apollo 11 Wapas Na Aata Toh?",
        "line1": "IF APOLLO 11 STAYED",
        "line2": "ON THE MOON? 🌕",
        "hooks": [
            "1969 mein agar Apollo 11 ka engine chand par start hi na hota, toh NASA ne pehle se kya secret speech likh rakhi thi?",
            "Agar Neil Armstrong chand se wapas na aate, toh aaj 2026 mein ISRO aur SpaceX ke rockets ban paate ya nahi?",
        ],
        "worlds": [
            "World 1: Dusty Silent Lunar Surface & Stranded Eagle Lander Module (high-contrast silver/black)",
            "World 2: 1969 White House & Space Control Room Reading Secret Disaster Speech (sepia tension)",
        ],
        "tam_score": 89,
        "novelty_angle": "Real historical William Safire contingency speech + 20-year spacefreeze fallout",
    },
    {
        "topic": "Agar Duniya Ki Saari Bees Aur Madhumakkhiyan Kal Gayab Ho Jayein Toh Kya Bachega?",
        "category": "earth_nature",
        "title": "Madhumakkhiyan Gayab Ho Jayein?",
        "line1": "IF EVERY BEE DIED",
        "line2": "TOMORROW MORNING? 🐝",
        "hooks": [
            "Agar kal subah duniya ki saari madhumakkhiyan gayab ho jayein, toh aapko lagta hai sirf shahad khatam hoga?",
            "Lagta hai bees sirf honey banati hain — par 90 din baad aapki thali se kaunse 70% phal aur sabzi gayab honge?",
        ],
        "worlds": [
            "World 1: Quiet Empty Orchard Flower Field With Zero Buzzing Wings (sunlit stillness)",
            "World 2: Barren Supermarket Produce Aisle With Empty Wooden Crates (cool fluorescent reality)",
        ],
        "tam_score": 88,
        "novelty_angle": "Translates pollination collapse directly onto the everyday Indian kitchen plate & coffee",
    },
    {
        "topic": "Agar Aaj Se Har Insaan Ki Umr Fixed 150 Saal Ho Jaye Toh Zindagi Kaisi Badlegi?",
        "category": "economy",
        "title": "Insaan 150 Saal Jeene Lage Toh?",
        "line1": "IF HUMANS LIVED",
        "line2": "TO 150 YEARS OLD? ⏳",
        "hooks": [
            "Agar kal se har insaan 150 saal jeene lage, toh aapko lagta hai 60 ki umr mein retirement milegi?",
            "150 saal ki umr achi lagti hai — par jab aap 110 saal ke honge, tab aapka retirement age kya hoga?",
        ],
        "worlds": [
            "World 1: Bustling 5-Generation Indian Dining Table With 120-Year-Old Great-Grandfather (warm amber)",
            "World 2: Overcrowded City Skyline & 'Retirement Age: 115' Office Billboard (slate dystopian)",
        ],
        "tam_score": 91,
        "novelty_angle": "Pension collapse, 115-year retirement age & promotion deadlock",
    },
    {
        "topic": "Agar Duniya Ka Sabse Bada Sahara Desert Kal Hara-Bhara Jungle Ban Jaye Toh Amazon Ka Kya Hoga?",
        "category": "earth_nature",
        "title": "Sahara Jungle Bana Toh Amazon Khatam?",
        "line1": "IF SAHARA TURNED",
        "line2": "GREEN TOMORROW? 🌴",
        "hooks": [
            "Agar Sahara registan kal poora hara-bhara jungle ban jaye, toh kya Amazon rainforest bach payega?",
            "Aap sochte ho hara Sahara duniya ko thanda karega — par wahi dhool na udne se Amazon kaise sookh jayega?",
        ],
        "worlds": [
            "World 1: Lush Emerald Rainforest Replacing Sahara Sand Dunes (vibrant tropical green)",
            "World 2: Atlantic Wind Stream Map Showing Starved Dry Amazon Canopy (dusty ochre & storm blue)",
        ],
        "tam_score": 90,
        "novelty_angle": "Real NASA CALIPSO dust-phosphorus teleconnection: green Sahara starves Amazon",
    },
    {
        "topic": "Agar Duniya Ki Saari Oil Aur Petrol Reserves Ek Raat Mein Sookh Jayein Toh Pehle Week Kya Hoga?",
        "category": "economy",
        "title": "Petrol Ek Raat Mein Sookh Jaye Toh?",
        "line1": "IF ALL OIL DRIED",
        "line2": "UP OVERNIGHT? ⛽",
        "hooks": [
            "Agar aaj raat duniya ke saare petrol aur crude oil wells sookh jayein, toh aapko lagta hai sirf gaadiyan rukengi?",
            "Lagta hai electric cars bacha lengi — par bina oil ke 72 ghante mein hospital aur dawaaiyan kaise rukengi?",
        ],
        "worlds": [
            "World 1: Silent Highway Jammed With Empty Cars & Zero-Gauge Fuel Pumps (burnt orange dusk)",
            "World 2: Empty Supermarket Cold Chain & Plastic/Pharma Factory Shutdown (cold industrial blue)",
        ],
        "tam_score": 92,
        "novelty_angle": "Focuses on hidden oil dependencies: plastics, fertilizers, medicine & diesel trucks",
    },
    {
        "topic": "Agar Chand Aaj Raat Prithvi Ke Aadhe Raaste Kareeb Aa Jaye Toh Samundar Kahan Pahunchenge?",
        "category": "science_space",
        "title": "Chand 2x Kareeb Aa Jaye Toh?",
        "line1": "IF THE MOON MOVED",
        "line2": "TWICE AS CLOSE? 🌕",
        "hooks": [
            "Agar aaj raat Chand apni jagah se aadhe faasle kareeb aa jaye, toh Mumbai aur Chennai mein raat 12 baje kya dikhega?",
            "Aasmaan mein bada Chand sundar lagega — par uski gravity samundar ki lahron ko 8 guna ooncha kaise uthayegi?",
        ],
        "worlds": [
            "World 1: Giant Looming Silver Moon Over Coastal Marine Drive Skyline (dramatic moonlight glow)",
            "World 2: Towering Tidal Surge Crashing Over City Waterfront & Active Volcanoes (dark teal & lava)",
        ],
        "tam_score": 91,
        "novelty_angle": "Inverse-cube tidal math (2x closer = 8x tides) + crustal volcano earthquakes",
    },
    {
        "topic": "Agar Har Insaan Ek Doosre Ka Sach Aur Jhooth Maathe Par Padh Sake Toh Society Kitni Der Tikegi?",
        "category": "technology",
        "title": "Har Jhooth Maathe Par Dikhe Toh?",
        "line1": "IF EVERY LIE SHOWED",
        "line2": "ON YOUR FOREHEAD? 💡",
        "hooks": [
            "Agar kal se aapke jhooth bolte hi maathe par red light jalne lage, toh pehle 10 minute mein aap kis-se baat band karenge?",
            "Sach bolna achha lagta hai — par 24 ghante mein hi courts, interviews aur diplomatic deals kaise tootenge?",
        ],
        "worlds": [
            "World 1: Bright Office Job Interview Room With Red Lie Indicator Above Desk (crisp comedy tension)",
            "World 2: Global Summit Table & Bustling Family Room In Awkward Silence (high contrast shadows)",
        ],
        "tam_score": 93,
        "novelty_angle": "Concrete institutional/social-contract dominoes in interviews, trade & diplomacy",
    },
]


def _fetch_url(url: str, timeout: float = 4.0) -> str | None:
    req = urllib.request.Request(url, headers=_HTTP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def fetch_google_trends_rss(geo: str = "IN", limit: int = 12, timeout: float = 4.0) -> list[dict]:
    """Fetch live daily trending topics from public Google Trends RSS without API keys."""
    url = f"https://trends.google.com/trending/rss?geo={urllib.parse.quote(geo.upper())}"
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
        ns = {"ht": "https://trends.google.com/trending/rss"}
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            traffic_el = item.find("ht:approx_traffic", ns)
            news_el = item.find("ht:news_item/ht:news_item_title", ns)
            traffic_raw = (traffic_el.text or "").strip() if traffic_el is not None else ""
            traffic_num = int(re.sub(r"[^0-9]", "", traffic_raw) or "0")
            headline = (news_el.text or "").strip() if news_el is not None else ""
            if title:
                out.append({
                    "source": f"google_trends_{geo.upper()}",
                    "query": title,
                    "traffic_raw": traffic_raw,
                    "traffic_num": traffic_num,
                    "context": headline,
                })
            if len(out) >= limit:
                break
    except Exception:
        return []
    return out


def fetch_wikimedia_spikes(project: str = "en.wikipedia", limit: int = 15, timeout: float = 4.0) -> list[dict]:
    """Fetch top daily Wikipedia articles via public Wikimedia REST API to catch attention spikes."""
    skip_prefixes = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:", "Help:", "Category:", "मुखपृष्ठ")
    for days_ago in (1, 2):
        dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
        url = (
            f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{project}/all-access/"
            f"{dt:%Y/%m/%d}"
        )
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            continue
        try:
            data = json.loads(raw)
            articles = data["items"][0]["articles"]
            out = []
            for row in articles:
                art = str(row.get("article", "")).strip()
                if not art or any(art.startswith(p) for p in skip_prefixes):
                    continue
                out.append({
                    "source": f"wikimedia_{project}",
                    "query": art.replace("_", " "),
                    "views": int(row.get("views", 0)),
                    "rank": int(row.get("rank", 999)),
                })
                if len(out) >= limit:
                    break
            if out:
                return out
        except Exception:
            continue
    return []


def fetch_autocomplete_whatif(
    queries: list[str] | None = None,
    timeout: float = 4.0,
) -> list[dict]:
    """Fetch real-time YouTube search suggestions for rising What-If phrasing."""
    seeds = queries or ["agar duniya ", "kya hota agar ", "what if earth ", "what if india "]
    seen = set()
    out = []
    for q in seeds[:6]:
        url = (
            "https://suggestqueries.google.com/complete/search?"
            + urllib.parse.urlencode({"client": "firefox", "ds": "yt", "q": q})
        )
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
            suggestions = parsed[1] if isinstance(parsed, list) and len(parsed) > 1 else []
            for s in suggestions:
                text = str(s).strip()
                if text and text.lower() not in seen:
                    seen.add(text.lower())
                    out.append({"source": "youtube_autocomplete", "seed": q.strip(), "query": text})
        except Exception:
            continue
    return out


def _clean_short_entity(raw_entity: str, max_len: int = 18) -> str:
    words = [w for w in re.split(r"\s+", raw_entity.strip()) if w]
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if len(cand) <= max_len:
            out = cand
        else:
            break
    return out or raw_entity[:max_len].strip()


def _is_safe_whatif_entity(text: str) -> bool:
    if not text or len(text.strip()) < 3:
        return False
    if _DISALLOWED_TOPIC_RE.search(text) or _TRAGIC_SENSITIVE_RE.search(text):
        return False
    return True


def _trend_to_whatif_candidate(item: dict) -> dict | None:
    """Convert a live trending topic/spike into an Ad-Safe News-Pegged Evergreen What-If scenario."""
    raw_q = str(item.get("query", "")).strip()
    ctx = str(item.get("context", "")).strip()
    combined = f"{raw_q} {ctx}".strip()
    if not _is_safe_whatif_entity(combined):
        return None

    short_ent = _clean_short_entity(raw_q, max_len=16)
    upper_ent = short_ent.upper()
    matched_adapter = None
    for ad in _DOMAIN_ADAPTERS:
        if re.search(ad["match"], combined, re.I):
            matched_adapter = ad
            break

    # Skip pure gossip/sports score noise unless it clearly hits one of the 6 @SochWhatIf domains or already reads like What If
    is_whatif_query = bool(re.search(r"\b(?:what if|kya hota agar|agar )\b", raw_q, re.I))
    if matched_adapter is None and not is_whatif_query:
        return None

    if matched_adapter:
        topic_text = matched_adapter["template_hinglish"].format(entity=raw_q)
        title = matched_adapter["title_tpl"].format(short_entity=short_ent)[:40].strip()
        line1 = matched_adapter["line1"].format(UPPER_ENTITY=upper_ent)[:22].strip()
        line2 = matched_adapter["line2"]
        cat = matched_adapter["category"]
        worlds = matched_adapter["worlds"]
        hooks = [
            topic_text,
            f"Aaj {raw_q} har jagah trend ho raha hai — par agar kal yeh 10x palat jaye toh aapka kya hoga?",
            f"Sab {short_ent} ki news dekh rahe hain — lekin agar yeh kal se 7 din band ho jaye toh pehla asar kya dikhega?",
        ]
    else:
        topic_text = raw_q if raw_q.endswith("?") else f"{raw_q}?"
        title = topic_text[:40].strip()
        line1 = "WHAT IF THIS"
        line2 = f"HAPPENS IN {upper_ent[:12]}? ⚡"
        cat = "science_space"
        worlds = [
            f"World 1: Everyday Scene Impacted By '{raw_q}' (bright crisp comic daylight)",
            f"World 2: Macro Systemic Fallout Map & Skyline After '{short_ent}' Shift (dramatic dusk contrast)",
        ]
        hooks = [
            f"{topic_text} — pehle 10 second mein hi duniya kaise badlegi?",
            f"Agar kal sach mein {raw_q.lower()} ho jaye, toh aapke shehar mein pehle kya badlega?",
        ]

    return {
        "topic": topic_text,
        "category": cat,
        "lane": "TREND_HYBRID",
        "title": title,
        "line1": line1,
        "line2": line2,
        "hooks": hooks,
        "worlds": worlds,
        "source_signal": item.get("source", "live_trend"),
        "source_query": raw_q,
        "source_traffic": item.get("traffic_num") or item.get("views") or 0,
        "tam_score": 84,
        "novelty_angle": f"News-pegged counterfactual converting '{raw_q}' trend into timeless cause-and-effect.",
    }


def _scan_past_projects(projects_dir: Path | None = None) -> dict:
    """Scan prior *_project directories to detect previously used topics/tokens and lane ratios."""
    search_roots: list[Path] = []
    if projects_dir:
        search_roots.append(Path(projects_dir))
    else:
        for cand in (Path.cwd(), Path.cwd() / "output", Path.cwd() / "projects", Path.cwd().parent / "output"):
            if cand.exists() and cand not in search_roots:
                search_roots.append(cand)

    past_items = []
    seen_files = set()
    for root in search_roots:
        if not root.exists():
            continue
        for fname in ("project.json", "plan.json"):
            for p in list(root.glob(f"*_project/{fname}")) + list(root.glob(fname)):
                rp = str(p.resolve())
                if rp in seen_files:
                    continue
                seen_files.add(rp)
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                texts = [
                    str(data.get("title", "")),
                    str(data.get("top_header", "")),
                    str(data.get("line1", "")),
                    str(data.get("line2", "")),
                ]
                for w in data.get("worlds") or []:
                    texts.append(str(w))
                joined = " ".join(t for t in texts if t).strip()
                if joined:
                    toks = set(_extract_tokens(joined))
                    past_items.append({"path": rp, "summary": joined[:140], "tokens": toks})
    return {"past_count": len(past_items), "items": past_items}


def _past_overlap_ratio(candidate_text: str, past_history: dict) -> tuple[float, str | None]:
    c_toks = {t for t in _extract_tokens(candidate_text) if len(t) >= 4}
    if not c_toks or not past_history.get("items"):
        return 0.0, None
    best_r, best_match = 0.0, None
    for it in past_history["items"]:
        p_toks = {t for t in it["tokens"] if len(t) >= 4}
        if not p_toks:
            continue
        inter = len(c_toks & p_toks)
        ratio = inter / max(1, min(len(c_toks), len(p_toks)))
        if ratio > best_r:
            best_r, best_match = ratio, it["summary"]
    return round(best_r, 3), best_match


def score_topic_candidate(candidate: dict, past_history: dict | None = None) -> dict:
    """Score one What-If topic candidate across 5 research-backed viral dimensions (0-100)."""
    topic = str(candidate.get("topic", "")).strip()
    hooks = [h for h in (candidate.get("hooks") or [topic]) if h and h.strip()]
    title = str(candidate.get("title") or topic[:40]).strip()
    line1 = str(candidate.get("line1") or "WHAT IF").strip()
    line2 = str(candidate.get("line2") or "THIS HAPPENS?").strip()
    header_full = f"{line1} {line2}".strip()

    best_hook_res = score_hooks(hooks, mode="shorts")["winner"] if hooks else score_single_hook(topic, mode="shorts")
    pkg = lint_packaging(title, header_text=header_full)
    toks = _extract_tokens(f"{topic} {' '.join(hooks)}")

    # 1. Counterfactual Curiosity & Info Gap (Loewenstein + Roese)
    c_hits = len(CURIOSITY_RE.findall(f"{topic} {hooks[0]}"))
    n_nums = len(CONCRETE_RE.findall(f"{topic} {hooks[0]}"))
    curiosity_score = min(100, max(35, round(best_hook_res["verdict"] * 0.65 + c_hits * 12 + (12 if n_nums else 0))))

    # 2. STEPPS Arousal + Mosseri DM Sends-per-Reach Shareability
    arousal_hits = sum(1 for t in toks if t in _AROUSAL_SHARE_WORDS)
    you_hits = len(YOU_RE.findall(f"{topic} {' '.join(hooks)}"))
    stake_hits = len(STAKE_RE.findall(f"{topic} {' '.join(hooks)}"))
    share_score = min(100, max(35, 42 + arousal_hits * 13 + min(24, you_hits * 10) + min(20, stake_hits * 10)))

    # 3. Total Addressable Market (Paddy Galloway TAM)
    tam_hits = sum(1 for t in toks if t in _TAM_HIGH_WORDS)
    base_tam = int(candidate.get("tam_score", 72))
    tam_score = min(100, max(40, round(base_tam * 0.72 + min(28, tam_hits * 9))))

    # 4. Trend Velocity + Evergreen Shelf-Life
    lane = str(candidate.get("lane", "EVERGREEN"))
    traffic = int(candidate.get("source_traffic", 0) or 0)
    if lane == "TREND_HYBRID":
        velocity_score = min(100, 82 + (14 if traffic >= 20000 else (8 if traffic >= 2000 else 4)))
    elif lane == "OUTLIER":
        velocity_score = 90
    else:
        velocity_score = 84

    # 5. @SochWhatIf Niche Lock + Anti-Cannibalization + YPP Ad Safety
    safety_score = 96
    issues = []
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        safety_score = 10
        issues.append("Violates @SochWhatIf Niche Lock or YPP Sensitive Events safety.")
    if pkg["score"] < 70:
        safety_score -= 14
        issues.extend(pkg.get("issues", []))

    overlap_ratio, overlap_summary = _past_overlap_ratio(f"{topic} {title}", past_history or {})
    if overlap_ratio >= 0.45:
        safety_score -= 48
        issues.append(f"Overlaps prior channel video ({overlap_ratio:.0%}): {overlap_summary}")

    safety_score = max(0, min(100, safety_score))

    dims = {
        "CURIOSITY_GAP": curiosity_score,
        "STEPPS_SHAREABILITY": share_score,
        "TAM_RELATABILITY": tam_score,
        "VELOCITY_SHELF_LIFE": velocity_score,
        "NICHE_AD_SAFETY": safety_score,
    }
    vals = list(dims.values())
    viral_score = round(0.65 * (sum(vals) / len(vals)) + 0.35 * min(vals))
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        viral_score = min(viral_score, 20)

    return {
        "topic": topic,
        "category": candidate.get("category", "science_space"),
        "lane": lane,
        "title": title,
        "line1": line1,
        "line2": line2,
        "hooks": hooks,
        "winner_hook": best_hook_res,
        "packaging_lint": pkg,
        "worlds": candidate.get("worlds", []),
        "novelty_angle": candidate.get("novelty_angle", ""),
        "source_signal": candidate.get("source_signal", "evergreen_bank"),
        "past_overlap_ratio": overlap_ratio,
        "dimensions": dims,
        "viral_score": viral_score,
        "issues": list(dict.fromkeys(issues)),
    }


def discover_topics(
    mode: str = "auto",
    geo: str = "IN",
    count: int = 5,
    projects_dir: Path | None = None,
    outliers_path: Path | None = None,
    include_live_trends: bool = True,
    seed_trends: list[dict] | None = None,
    seed_keywords: list[str] | None = None,
) -> dict:
    """Autonomously discover, filter, score, and rank What-If topics for Shorts & Reels."""
    past_history = _scan_past_projects(projects_dir)
    candidates: list[dict] = []
    live_signals: dict = {"google_trends": [], "wikimedia": [], "autocomplete": [], "outliers": []}

    want_trends = mode in ("auto", "trending")
    want_evergreen = mode in ("auto", "evergreen")
    want_outliers = mode in ("auto", "outliers") or bool(outliers_path)

    if want_trends:
        trend_items: list[dict] = list(seed_trends or [])
        if include_live_trends and not seed_trends:
            in_trends = fetch_google_trends_rss(geo=geo, limit=12)
            global_trends = fetch_google_trends_rss(geo="US", limit=8) if geo.upper() != "US" else []
            wiki_en = fetch_wikimedia_spikes("en.wikipedia", limit=12)
            wiki_hi = fetch_wikimedia_spikes("hi.wikipedia", limit=8)
            ac_queries = fetch_autocomplete_whatif(queries=seed_keywords)
            live_signals["google_trends"] = in_trends + global_trends
            live_signals["wikimedia"] = wiki_en + wiki_hi
            live_signals["autocomplete"] = ac_queries
            trend_items.extend(in_trends + global_trends + wiki_en + wiki_hi + ac_queries)
        else:
            live_signals["google_trends"] = trend_items

        for item in trend_items:
            converted = _trend_to_whatif_candidate(item)
            if converted:
                candidates.append(converted)

    if want_outliers and outliers_path and Path(outliers_path).exists():
        try:
            out_res = rank_outliers(Path(outliers_path), min_multiple=1.5)
            live_signals["outliers"] = out_res.get("outliers", [])[:5]
            for row in out_res.get("outliers", [])[:5]:
                t_raw = str(row.get("title", "")).strip()
                if t_raw and _is_safe_whatif_entity(t_raw):
                    candidates.append({
                        "topic": f"Naya Angle on Outlier ({row.get('multiple')}x): {t_raw}",
                        "category": "history" if re.search(r"\b1[6-9]\d{2}\b", t_raw) else "science_space",
                        "lane": "OUTLIER",
                        "title": t_raw[:40],
                        "line1": "PROVEN OUTLIER",
                        "line2": f"{row.get('multiple')}X DEMAND ⚡",
                        "hooks": [t_raw],
                        "worlds": [
                            f"World 1: Fresh Counterfactual Take On '{t_raw[:40]}' (clean comic daylight)",
                            "World 2: Second-Order Fallout Scale Contrast (dramatic dusk blue)",
                        ],
                        "source_signal": f"outlier_{row.get('channel', 'niche')}",
                        "tam_score": 88,
                        "novelty_angle": f"Outlier replication ({row.get('multiple')}x median) with fresh independent script & visuals.",
                    })
        except Exception:
            pass

    if want_evergreen or not candidates:
        for row in EVERGREEN_WHATIF_BANK:
            item = dict(row)
            item["lane"] = "EVERGREEN"
            item["source_signal"] = "evergreen_whatif_bank"
            candidates.append(item)

    # Deduplicate candidate titles & score all candidates
    dedup_seen = set()
    scored = []
    for c in candidates:
        key = c["title"].lower()
        if key in dedup_seen:
            continue
        dedup_seen.add(key)
        res = score_topic_candidate(c, past_history=past_history)
        if res["viral_score"] > 25:
            scored.append(res)

    scored.sort(key=lambda r: (-r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))
    limit_n = max(1, int(count))
    if mode == "auto" and limit_n >= 3:
        top_n: list[dict] = []
        used_titles: set[str] = set()
        # Surface strongest candidate from each available lane (>=60 viral_score) for balanced portfolio discovery
        for lane_pref in ("TREND_HYBRID", "OUTLIER", "EVERGREEN"):
            match = next((r for r in scored if r["lane"] == lane_pref and r["viral_score"] >= 60 and r["title"] not in used_titles), None)
            if match and len(top_n) < limit_n:
                top_n.append(match)
                used_titles.add(match["title"])
        for r in scored:
            if len(top_n) >= limit_n:
                break
            if r["title"] not in used_titles:
                top_n.append(r)
                used_titles.add(r["title"])
        top_n.sort(key=lambda r: (-r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))
    else:
        top_n = scored[:limit_n]
    winner = top_n[0] if top_n else None

    lane_counts = {"TREND_HYBRID": 0, "EVERGREEN": 0, "OUTLIER": 0}
    for r in top_n:
        lane_counts[r["lane"]] = lane_counts.get(r["lane"], 0) + 1

    return {
        "mode": mode,
        "geo": geo.upper(),
        "past_projects_scanned": past_history["past_count"],
        "candidate_pool_size": len(scored),
        "recommended_lane": winner["lane"] if winner else "EVERGREEN",
        "selected_topic": winner,
        "candidates": top_n,
        "lane_distribution": lane_counts,
        "live_signals_summary": {
            "google_trends_count": len(live_signals["google_trends"]),
            "wikimedia_count": len(live_signals["wikimedia"]),
            "autocomplete_count": len(live_signals["autocomplete"]),
            "outliers_count": len(live_signals["outliers"]),
            "sample_live_trends": [x.get("query") for x in live_signals["google_trends"][:6]],
        },
        "next_step_autopilot": [
            "1. Validate selected_topic hooks + title via shortvideo_score_hooks and shortvideo_lint_packaging.",
            "2. Write a 32-45s (95-135 words, <=14w/sentence) ABT script around selected_topic and pass shortvideo_score_script (verdict >= 78).",
            "3. Synthesize narration via shortvideo_generate_voice (0.25-0.30s dramatic pauses).",
            "4. Plan 1.2s-2.5s scenes via shortvideo_plan_continuity -> shortvideo_prepare_flow_job -> shortvideo_sync_flow_media.",
            "5. Scaffold with auto-rotating presets, verify via shortvideo_validate_project + shortvideo_audit_channel, and render MP4.",
        ],
    }
