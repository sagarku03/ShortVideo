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

from .hook_retention_scoring import (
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
from .published_history import check_topic_duplicate, generate_canonical_key, load_published_ledger
from .analytics_memory import load_channel_memory
from .web_research import _parse_date_any, validate_public_url

_HTTP_HEADERS = {"User-Agent": "SochWhatIfStudio/1.1 (+https://github.com/sagarku03/ShortVideo)"}

# Strictly banned by NICHE_LOCK (psychology/moralizing) or high-risk YPP Sensitive Events (gore/tragedy/hate)
_DISALLOWED_TOPIC_RE = re.compile(
    r"\b(?:dopamine|self[- ]help|morning routine|mindset hack|psychology trick|attract girls|"
    r"crush|sigma|motivational|astrology|horoscope|rashifal|"
    r"murder|suicide|rape|gore|genocide|porn|nsfw|terrorism|communal riot|"
    r"share price|ipo gmp|lottery|exam result|men's basketball|womens basketball|live score)\b",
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
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "90% Crash Ho Jaye? 💰",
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
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "7 Din Band Ho Jaye? ⚡",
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
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "5% Hil Jaye Toh? 🚀",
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
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Ulta Chalne Lage? 🌍",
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
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "30 Din Block Ho? ⚠️",
        "worlds": [
            "World 1: Maritime Choke-Point Sea Route With Anchored Cargo Ships (misty teal ocean)",
            "World 2: Local Indian Grocery Market & Fuel Pump Price Board (tense amber evening glow)",
        ],
    },
    {
        "category": "history",
        "match": r"\b(?:kohinoor|taj mahal|harappa|mughal empire|british empire|titanic|library of alexandria|ashoka|roman empire|ancient|temple|fort|dynasty)\b",
        "template_hinglish": "Agar Itihaas Mein {entity} Ka Ek Faisla Ulta Hua Hota, Toh Aaj 2026 Ka Bharat Aur Duniya Kaisi Dikhti?",
        "title_tpl": "Agar {short_entity} Itihaas Palat Jaye?",
        "line1": "Agar {UPPER_ENTITY}",
        "line2": "Kabhi Na Hota Toh? 🏛️",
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
        "line1": "Agar Bharat Ka UPI",
        "line2": "7 Din Band Ho Jaye? ⚡",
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
        "line1": "Agar Sabko Sona",
        "line2": "Bilkul Free Mile? 💰",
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
        "line1": "Agar Samundar Ki",
        "line2": "Cables Kat Jayein? 🌐",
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
        "line1": "Agar Insaan Ko",
        "line2": "Neend Na Aaye Toh? 🧠",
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
        "line1": "Agar Samundar Ka",
        "line2": "Namak Gayab Ho Jaye? 🌊",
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
        "line1": "Agar Titanic Us Raat",
        "line2": "Bach Jaati Toh? 🚢",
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
        "line1": "Agar Saari Nadiyan",
        "line2": "Ulta Behne Lagein? 🌊",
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
        "line1": "Agar Gravity 10 Sec",
        "line2": "Aadhi Ho Jaye Toh? ⚡",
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
        "line1": "Agar Saare Borders",
        "line2": "Khatam Ho Jayein? ✈️",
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
        "line1": "Agar Apollo 11 Chand",
        "line2": "Se Na Lauta Hota? 🌕",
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
        "line1": "Agar Madhumakkhiyan",
        "line2": "Kal Gayab Ho Jayein? 🐝",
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
        "line1": "Agar Insaan 150 Saal",
        "line2": "Zinda Rehne Lage? ⏳",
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
        "line1": "Agar Sahara Registan",
        "line2": "Jungle Ban Jaye Toh? 🌴",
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
        "line1": "Agar Saara Petrol",
        "line2": "Ek Raat Sookh Jaye? ⛽",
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
        "line1": "Agar Chand 2x Zyada",
        "line2": "Kareeb Aa Jaye Toh? 🌕",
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
        "line1": "Agar Har Jhooth",
        "line2": "Maathe Par Dikhe? 💡",
        "hooks": [
            "Agar kal se aapke jhooth bolte hi maathe par red light jalne lage, toh pehle 10 minute mein aap kis-se baat band karenge?",
            "Sach bolna achha lagta hai — par 24 ghante mein hi courts, interviews aur diplomatic deals kaise tootenge?",
        ],
        "worlds": [
            "World 1: Bright Office Job Interview Room With Red Lie Indicator Above Desk (crisp comedy tension)",
            "World 2: Global Summit Table & Bustling Family Room In Awkward Silence (high contrast shadows)",
        ],
        "tam_score": 91,
        "novelty_angle": "Concrete institutional/social-contract dominoes in interviews, trade & diplomacy",
    },
    {
        "topic": "Agar Duniya Ka Saara Plastic Kal Ek Second Mein Gayab Ho Jaye Toh Hospital Aur Ghar Kaise Chalenge?",
        "category": "technology",
        "title": "Saara Plastic Gayab Ho Jaye Toh?",
        "line1": "Agar Saara Plastic",
        "line2": "Aaj Gayab Ho Jaye? ⚠️",
        "hooks": [
            "Aapko lagta hai saara plastic gayab hone se prithvi saaf ho jayegi — par 60 second mein hospitals aur bijli kaise rukegi?",
        ],
        "worlds": [
            "World 1: Sudden Plastic-Free Kitchen & Crumbled Food Containers (warm morning contrast)",
            "World 2: Hospital ICU & Naked Copper Power Wires Without Insulation (cool medical crisis tone)",
        ],
        "tam_score": 88,
        "novelty_angle": "Contrarian twist: syringes, IV drips, wire insulation & car dashboards vanish instantly",
    },
    {
        "topic": "Agar 1849 Mein Kohinoor Kabhi Bharat Se Bahar Na Gaya Hota Toh Aaj Kahan Hota?",
        "category": "history",
        "title": "Kohinoor Kabhi Na Jata Toh?",
        "line1": "Agar Kohinoor Bharat",
        "line2": "Se Na Gaya Hota? 💎",
        "hooks": [
            "Agar 1849 mein Kohinoor Lahore se kabhi London gaya hi na hota, toh aaj 2026 mein woh kis vault mein hota?",
        ],
        "worlds": [
            "World 1: 1849 Royal Sikh Darbar Treasure Vault In Lahore (warm brass & torchlight)",
            "World 2: 2026 Indian National Museum Vault Security Display (cool slate glass reflection)",
        ],
        "tam_score": 86,
        "novelty_angle": "Traces 1849 Treaty of Lahore custody chain into post-1947 Partition split claims",
    },
    {
        "topic": "Agar Bharat Mein Kal Se Har School Aur College Sirf AI Teachers Padhayein Toh Kya Hoga?",
        "category": "technology",
        "title": "School Mein Sirf AI Teacher?",
        "line1": "Agar School Mein",
        "line2": "Sirf AI Padhaye? 🤖",
        "hooks": [
            "Agar kal se har classroom mein insaan teacher hata kar AI hologram laga diya jaye, toh 6 mahine mein kya badlega?",
        ],
        "worlds": [
            "World 1: Colorful Indian Classroom With Hologram Screen At Blackboard (bright crisp daylight)",
            "World 2: Empty Playground & Identical Exam Answer Sheets Stacked High (cool sterile blue)",
        ],
        "tam_score": 85,
        "novelty_angle": "Personalized 1-on-1 pace vs collapse of social empathy & copycat memorization",
    },
    {
        "topic": "Agar Kal Se Duniya Ka Saara Cement Aur Concrete Ret Ban Jaye Toh Cities Kitni Der Tikengi?",
        "category": "earth_nature",
        "title": "Cement Ret Ban Jaye Toh?",
        "line1": "Agar Saara Cement",
        "line2": "Ret Ban Jaye Toh? 🏙️",
        "hooks": [
            "Agar aaj raat duniya ka saara concrete aur cement achanak ret ban jaye, toh 5 second baad kya khada bachega?",
        ],
        "worlds": [
            "World 1: Skyline High-Rise Crumbling Into Fine Dust Clouds (stark amber chaos)",
            "World 2: Old Bamboo, Wood & Stone Village Cottages Standing Safe (earthy warm calm)",
        ],
        "tam_score": 84,
        "novelty_angle": "Highlights why dams, bridges & skyscrapers vanish while wooden/stone houses survive",
    },
    {
        "topic": "Agar Duniya Ke Sabhi Nuclear Weapons Ek Saath Samundar Ki Sabse Gehri Khai Mein Phode Jayein?",
        "category": "science_space",
        "title": "Mariana Trench Mein Nuke?",
        "line1": "Agar Mariana Trench",
        "line2": "Mein Nuke Phodein? 💀",
        "hooks": [
            "Agar insaan apne saare 12,000 nuclear bombs 11 km gehri Mariana Trench mein phod de, toh kya Prithvi toot jayegi?",
        ],
        "worlds": [
            "World 1: Pitch-Black 11km Ocean Abyss With Sinking Metallic Payload (abyssal teal)",
            "World 2: Calm Surface Pacific Wave Swell & Atmospheric Vapor Plume (crisp oceanic slate)",
        ],
        "tam_score": 83,
        "novelty_angle": "Hydrostatic pressure crushes the fireball within 1 second — surprising anti-apocalypse physics",
    },
    {
        "topic": "Agar Kal Se Har Cigarette Aur Junk Food Ka Taste Paani Jaisa Bina Swad Ho Jaye?",
        "category": "economy",
        "title": "Junk Food Bina Swad Ho Jaye?",
        "line1": "Agar Junk Food",
        "line2": "Paani Jaisa Lage? 🍔",
        "hooks": [
            "Agar aaj se burger, pizza aur cold drink ka swad bilkul sada paani jaisa ho jaye, toh kitni billion-dollar industries band hongi?",
        ],
        "worlds": [
            "World 1: Shocked Diner Staring At Tasteless Fast-Food Burger (warm diner neon)",
            "World 2: Empty Mega Mall Food Court & Healthcare Boom Charts (clean crisp emerald)",
        ],
        "tam_score": 82,
        "novelty_angle": "Tracks trilliion-dollar snack supply chain shock & 40% drop in lifestyle hospital visits",
    },
    {
        "topic": "Agar Suez Canal Aur Strait of Hormuz 60 Din Ek Saath Band Ho Jayein Toh Bharat Mein Kya Mehnga Hoga?",
        "category": "geopolitics",
        "title": "2 Sea Routes Block Ho Jayein?",
        "line1": "Agar 2 Sea Routes",
        "line2": "60 Din Block Hon? 🚢",
        "hooks": [
            "Agar aaj duniya ki do sabse chhoti samundari galiyan 60 din band ho jayein, toh aapki rasoi ka budget kaise double hoga?",
        ],
        "worlds": [
            "World 1: Jammed Red Sea Bottleneck Aerial Satellite View (teal sea & crimson lines)",
            "World 2: Indian Kitchen Spice Jar, Cooking Oil Shelf & Rising Price Tag (amber alarm glow)",
        ],
        "tam_score": 81,
        "novelty_angle": "Chokepoint economics connecting Cape of Good Hope detour directly to cooking oil & fertilizer",
    },
    {
        "topic": "Agar Aapke Ghar Ki Bijli Aur Battery Ek Hafte Ke Liye Poori Duniya Mein Zero Ho Jaye?",
        "category": "technology",
        "title": "Duniya 7 Din Bina Bijli?",
        "line1": "Agar Duniya 7 Din",
        "line2": "Bina Bijli Rahe? 🔋",
        "hooks": [
            "Agar kal shaam 6 baje duniya ki har battery aur power plant ek saath band ho jaye, toh teesre din paani kahan se aayega?",
        ],
        "worlds": [
            "World 1: Darkened Metropolitan Skyline With Glowing Candle Windows (deep midnight navy)",
            "World 2: Dry High-Rise Water Tap & Silent Electric Pump Room (dusty grey urgency)",
        ],
        "tam_score": 90,
        "novelty_angle": "Day-3 hidden crisis isn't light — electric water pumps stop filling overhead city tanks",
    },
    {
        "topic": "Agar Duniya Mein Sabko Pata Chal Jaye Ki Woh Exact Kis Din Marega?",
        "category": "science_space",
        "title": "Apni Death Date Pata Ho Toh?",
        "line1": "Agar Apni Death Date",
        "line2": "Pehle Pata Ho Toh? ⏳",
        "hooks": [
            "Agar aapke phone par aaj ek countdown aa jaye jo aapka aakhiri din bataye, toh banks aur insurance ka kya hoga?",
        ],
        "worlds": [
            "World 1: Glowing Countdown Timer Reflection On Office Commuter Glasses (moody teal)",
            "World 2: Panicked Bank Loan Counter Refusing 30-Year Mortgages (dramatic red-amber contrast)",
        ],
        "tam_score": 87,
        "novelty_angle": "Avoids preachy philosophy — tracks cold credit-market, insurance & retirement system collapse",
    },
    {
        "topic": "Agar Antarctica Ki Saari Barf Ek Hafte Mein Pighal Jaye Toh Bharat Ka Kaunsa Shehar Sabse Pehle Doobega?",
        "category": "earth_nature",
        "title": "Antarctica Pighle Toh India?",
        "line1": "Agar Antarctica Ek",
        "line2": "Saath Pighal Jaye? 🧊",
        "hooks": [
            "Agar Antarctica ki 3 kilometer moti barf pighal jaye, toh samundar kitna oopar uthega aur Bharat ka map kaise badlega?",
        ],
        "worlds": [
            "World 1: Giant Glaciers Crashing Into Ocean Under Bright Polar Sun (icy sapphire)",
            "World 2: 60-Meter Rising Coastline Map Showing Submerged Mumbai & Kolkata Ports (slate alarm)",
        ],
        "tam_score": 89,
        "novelty_angle": "Concrete 58–60m sea-level geometry redrawing Indian port infrastructure",
    },
    {
        "topic": "Agar 1947 Mein Railways Aur Telegraph Network Kabhi Bana Hi Na Hota Toh Bharat Kaisa Hota?",
        "category": "history",
        "title": "India Mein Railways Na Hoti Toh?",
        "line1": "Agar India Mein",
        "line2": "Railways Na Hoti? 🚂",
        "hooks": [
            "Agar 1853 mein Bharat mein pehli train kabhi chali hi na hoti, toh aaj Delhi se Mumbai pahunchne mein kitne din lagte?",
        ],
        "worlds": [
            "World 1: 1853 Coastal Pier Without Iron Tracks & Horse Carriages (warm sepia illustration)",
            "World 2: Alternate 2026 Hyper-Highway Express Grid & Dense Cargo Canals (crisp daylight)",
        ],
        "tam_score": 78,
        "novelty_angle": "Explores how bullock/river corridors vs early highway-aviation growth might have evolved",
    },
    {
        "topic": "Agar Kal Se Har Gaadi Aur Bike Ki Top Speed Sirf 20 km/h Lock Ho Jaye Toh?",
        "category": "economy",
        "title": "Top Speed 20 km/h Lock Ho Jaye?",
        "line1": "Agar Top Speed",
        "line2": "20 km/h Lock Ho? 🚗",
        "hooks": [
            "Agar kal se duniya ki har car, train aur truck ki speed 20 km/h par lock ho jaye, toh pehle din kitni zindagiyan bachengi — aur kitni rukengi?",
        ],
        "worlds": [
            "World 1: Bumper-to-Bumper Snail-Pace Expressway Under Hot Sun (muted ochre)",
            "World 2: Spoiled Fruit Truck Stalled Hours Outside City Gate (urgent twilight contrast)",
        ],
        "tam_score": 77,
        "novelty_angle": "Accidents drop 90%, yet emergency ambulances & perishable milk/veggie supply fails",
    },
    {
        "topic": "Agar Insaanon Ke Paas Aaj Se Sirf 1,000 Shabd Bolne Ki Daily Limit Ho Jaye Toh?",
        "category": "technology",
        "title": "Roz Sirf 1000 Shabd Ki Limit?",
        "line1": "Agar Din Mein Sirf",
        "line2": "1,000 Shabd Milen? 🗣️",
        "hooks": [
            "Agar aaj se har insaan ko din mein sirf 1,000 shabd bolne ka quota mile, toh kaunsi jobs ek din mein band hongi?",
        ],
        "worlds": [
            "World 1: Neon Word-Counter Wristband Blinking '12 LEFT' In Meeting Room (crisp comic contrast)",
            "World 2: Quiet Bustling Sign-Language & Text-Only Courtroom Bench (cool editorial slate)",
        ],
        "tam_score": 80,
        "novelty_angle": "Voice-word economy replacing calls, sales pitches & podcasts with micro-text treaties",
    },
    {
        "topic": "Agar Prithvi Par Din 24 Ghante Ki Jagah Sirf 6 Ghante Ka Ho Jaye Toh Kya Badlega?",
        "category": "science_space",
        "title": "Din Sirf 6 Ghante Ka Ho Jaye?",
        "line1": "Agar Din Sirf 6 Ghante",
        "line2": "Ka Ho Jaye Toh? 🌪️",
        "hooks": [
            "Agar Prithvi aaj apni speed se 4 guna tez ghoomne lage aur din sirf 6 ghante ka ho jaye, toh hawaon ki raftaar kya hogi?",
        ],
        "worlds": [
            "World 1: Sun Racing Across Sky At 4x Blur Over Indian Rooftop (vibrant golden horizon)",
            "World 2: Permanent Equatorial Super-Hurricanes Whipping Coastal Cities (storm indigo)",
        ],
        "tam_score": 82,
        "novelty_angle": "Fast day-night cycle seems fun until Coriolis super-cyclones flatten the equator",
    },
]


def _parse_traffic_min(raw: str) -> int:
    """Parse Google Trends traffic tokens like '50K+', '5M+', or '200,000+' into minimum integer volume."""
    cleaned = re.sub(r"\s+", "", (raw or "").upper()).rstrip("+")
    if not cleaned:
        return 0
    mult = 1
    if cleaned.endswith("M"):
        mult = 1_000_000
        cleaned = cleaned[:-1]
    elif cleaned.endswith("K"):
        mult = 1_000
        cleaned = cleaned[:-1]
    try:
        return int(float(cleaned.replace(",", "")) * mult)
    except ValueError:
        digits = re.sub(r"[^0-9]", "", cleaned)
        return int(digits) if digits else 0


def _fetch_url(url: str, timeout: float = 4.0) -> str | None:
    try:
        safe = validate_public_url(url)
    except ValueError:
        return None
    req = urllib.request.Request(safe, headers=_HTTP_HEADERS)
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
        for rank, item in enumerate(root.findall("./channel/item"), start=1):
            title = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
            traffic_el = item.find("ht:approx_traffic", ns)
            news_el = item.find("ht:news_item/ht:news_item_title", ns)
            pub_raw = (item.findtext("pubDate") or "").strip()
            pub_dt = _parse_date_any(pub_raw) if pub_raw else None
            traffic_raw = (traffic_el.text or "").strip() if traffic_el is not None else ""
            traffic_num = _parse_traffic_min(traffic_raw)
            headline = re.sub(r"\s+", " ", (news_el.text or "")).strip() if news_el is not None else ""
            if title:
                out.append({
                    "source": f"google_trends_{geo.upper()}",
                    "rank": rank,
                    "query": title,
                    "traffic_raw": traffic_raw,
                    "traffic_num": traffic_num,
                    "started_at": pub_dt.isoformat() if pub_dt else None,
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


def fetch_google_news_top_stories(
    geo: str = "IN",
    limit: int = 15,
    timeout: float = 5.0,
) -> list[dict]:
    """Fetch real-time top breaking headlines from Google News RSS as fresh Today-dated trend seeds."""
    g = geo.upper()
    params = {"hl": "en-IN", "gl": "IN", "ceid": "IN:en"} if g == "IN" else {"hl": "en-US", "gl": g, "ceid": f"{g}:en"}
    url = "https://news.google.com/rss?" + urllib.parse.urlencode(params)
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out: list[dict] = []
    try:
        root = ET.fromstring(raw)
        for item in root.findall("./channel/item"):
            title = re.sub(r"\s+-\s+[^-]+$", "", (item.findtext("title") or "").strip()).strip()
            pub = (item.findtext("pubDate") or "").strip()
            if not title or len(title) < 10 or not _is_safe_whatif_entity(title):
                continue
            out.append({
                "source": f"google_news_top_{g}",
                "query": title[:110],
                "context": f"live_news {pub}",
                "published_date": pub,
                "traffic_num": 30000,
            })
            if len(out) >= limit:
                break
    except Exception:
        return []
    return out


def fetch_hackernews_curiosity(limit: int = 10, timeout: float = 4.5) -> list[dict]:
    """Fetch fresh science/tech front-page topics via Hacker News Algolia API (no key needed)."""
    url = "https://hn.algolia.com/api/v1/search_by_date?" + urllib.parse.urlencode({
        "tags": "front_page",
        "hitsPerPage": max(1, min(15, limit)),
    })
    raw = _fetch_url(url, timeout=timeout)
    if not raw:
        return []
    out: list[dict] = []
    try:
        for h in json.loads(raw).get("hits") or []:
            t = str(h.get("title") or "").strip()
            if t and len(t) >= 10 and _is_safe_whatif_entity(t):
                out.append({
                    "source": "hackernews_frontpage",
                    "query": t[:110],
                    "context": f"hn_points_{h.get('points', 0)}",
                    "traffic_num": max(10000, int(h.get("points", 0) or 0) * 100),
                })
    except Exception:
        return []
    return out


def fetch_reddit_curiosity(
    subreddits: list[str] | None = None,
    limit_per_sub: int = 4,
    timeout: float = 4.0,
) -> list[dict]:
    """Fetch science/history/curiosity RSS headlines from safe Reddit feeds (with graceful fallback on rate limits)."""
    subs = subreddits or ["todayilearned", "explainlikeimfive", "Damnthatsinteresting", "science", "history"]
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    seen = set()
    out: list[dict] = []
    for sub in subs[:4]:
        url = f"https://www.reddit.com/r/{sub}/hot/.rss?limit={max(1, min(10, limit_per_sub))}"
        raw = _fetch_url(url, timeout=timeout)
        if not raw:
            break
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        entries = root.findall("atom:entry", ns) or root.findall(".//entry") or root.findall(".//item")
        taken = 0
        for entry in entries:
            t_el = entry.find("atom:title", ns)
            if t_el is None:
                t_el = entry.find("title")
            raw_title = re.sub(r"^(?:TIL(?:\s+that)?|ELI5:?)\s*", "", str(t_el.text if t_el is not None and t_el.text else ""), flags=re.I).strip()
            if not raw_title or len(raw_title) < 12 or not _is_safe_whatif_entity(raw_title):
                continue
            low = raw_title.lower()
            if low in seen:
                continue
            seen.add(low)
            out.append({
                "source": f"reddit_{sub}",
                "query": raw_title[:110],
                "context": f"r/{sub}",
                "traffic_num": 15000,
            })
            taken += 1
            if taken >= limit_per_sub:
                break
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


def _strip_whatif_prefix(raw_q: str) -> str:
    return re.sub(
        r"^(?:what\s+if\s+|kya\s+hota\s+agar\s+|kya\s+ho\s+agar\s+|agar\s+)",
        "",
        raw_q.strip(),
        flags=re.I,
    ).strip()


def _trend_to_whatif_candidate(item: dict) -> dict | None:
    """Convert a live trending topic/spike into an Ad-Safe News-Pegged Evergreen What-If scenario."""
    raw_q = str(item.get("query", "")).strip()
    ctx = str(item.get("context", "")).strip()
    combined = f"{raw_q} {ctx}".strip()
    if not _is_safe_whatif_entity(combined):
        return None

    from .video_renderer import _smart_title_case
    is_whatif_query = bool(re.search(r"\b(?:what if|kya hota agar|kya ho agar|agar )\b", raw_q, re.I))
    core_ent = _strip_whatif_prefix(raw_q) if is_whatif_query else raw_q
    if not core_ent or len(core_ent) < 3:
        core_ent = raw_q
    # Skip autocomplete fragments that still contain dangling Hindi suffixes without full premise unless clean
    if str(item.get("source", "")).startswith("youtube_autocomplete") and len(core_ent.split()) < 3:
        return None

    short_ent = _clean_short_entity(core_ent, max_len=16)
    title_ent = _smart_title_case(short_ent)
    matched_adapter = None
    for ad in _DOMAIN_ADAPTERS:
        if re.search(ad["match"], combined, re.I):
            matched_adapter = ad
            break

    if matched_adapter is None and not is_whatif_query:
        return None

    if matched_adapter and not is_whatif_query:
        topic_text = matched_adapter["template_hinglish"].format(entity=core_ent)
        title = matched_adapter["title_tpl"].format(short_entity=short_ent)[:40].strip()
        line1 = _smart_title_case(matched_adapter["line1"].format(UPPER_ENTITY=title_ent)[:22].strip())
        line2 = matched_adapter["line2"]
        cat = matched_adapter["category"]
        worlds = matched_adapter["worlds"]
        hooks = [
            topic_text,
            f"Aaj {core_ent} har jagah trend ho raha hai — par agar kal yeh 10x palat jaye toh aapka kya hoga?",
            f"Sab {short_ent} ki news dekh rahe hain — lekin agar yeh kal se 7 din band ho jaye toh pehla asar kya dikhega?",
        ]
    else:
        clean_q = _smart_title_case(raw_q.rstrip("?"))
        topic_text = f"{clean_q}?"
        title = _smart_title_case(short_ent if len(raw_q) > 40 else clean_q)[:40].strip()
        if not title.endswith("?"):
            title = (title[:38] + "?").strip()
        line1 = "Agar Aisa Sach"
        line2 = f"Mein {title_ent[:13]} Ho? ⚡"
        cat = matched_adapter["category"] if matched_adapter else "science_space"
        worlds = matched_adapter["worlds"] if matched_adapter else [
            f"World 1: Everyday Scene Impacted By '{core_ent}' (bright crisp comic daylight)",
            f"World 2: Macro Systemic Fallout Map & Skyline After '{short_ent}' Shift (dramatic dusk contrast)",
        ]
        hooks = [
            f"{topic_text} Pehle 10 second mein hi duniya kaise badlegi?",
            f"Agar kal sach mein {core_ent.lower()} ho jaye, toh aapke shehar mein pehle kya badlega?",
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
    """Scan prior project directories + persistent published-video ledger to block repeated topics."""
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
        for fname in ("project.json", "continuity_plan.json", "plan.json"):
            for p in list(root.glob(f"*_project/{fname}")) + list(root.glob(f"*_v*/{fname}")) + list(root.glob(f"*/{fname}")) + list(root.glob(fname)):
                rp = str(p.resolve())
                if rp in seen_files:
                    continue
                seen_files.add(rp)
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    continue
                from .social_seo import _extract_title_lines_text

                texts = [
                    str(data.get("title", "")),
                    str(data.get("topic", "")),
                    _extract_title_lines_text(data),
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

    ledger = load_published_ledger()
    ledger_videos = [
        v for v in (ledger.get("videos") or [])
        if str(v.get("status", "published")) in ("published", "rendered")
    ]
    return {
        "past_count": len(past_items) + len(ledger_videos),
        "project_files_count": len(past_items),
        "ledger_count": len(ledger_videos),
        "ledger_videos": ledger_videos,
        "items": past_items,
    }


def _past_overlap_ratio(candidate_text: str, past_history: dict, title: str = "") -> tuple[float, str | None]:
    # 1. Cross-lingual Hinglish/English semantic duplicate guard against persistent published ledger
    dup = check_topic_duplicate(candidate_text, title=title)
    best_r = float(dup.get("similarity", 0.0)) if (dup.get("is_duplicate") or dup.get("is_partial_overlap")) else 0.0
    best_match = None
    if dup.get("matched_video") and best_r > 0.0:
        mv = dup["matched_video"]
        plats = ",".join(mv.get("platforms") or []) or mv.get("status", "tracked")
        best_match = f"[{mv.get('status')} | {plats}] {mv.get('title') or mv.get('topic')}"

    # 2. Local project directory overlap check
    c_toks = {t for t in _extract_tokens(f"{candidate_text} {title}") if len(t) >= 4}
    if c_toks and past_history.get("items"):
        for it in past_history["items"]:
            p_toks = {t for t in it["tokens"] if len(t) >= 4}
            if not p_toks:
                continue
            inter = len(c_toks & p_toks)
            ratio = inter / max(1, min(len(c_toks), len(p_toks)))
            if ratio > best_r:
                best_r, best_match = ratio, it["summary"]
    return round(best_r, 3), best_match


def score_topic_candidate(
    candidate: dict,
    past_history: dict | None = None,
    channel_memory: dict | None = None,
) -> dict:
    """Calibrated 5-pillar topic scorer (0-100) avoiding false score inflation across candidate lists."""
    topic = str(candidate.get("topic", "")).strip()
    hooks = [h for h in (candidate.get("hooks") or [topic]) if h and h.strip()]
    title = str(candidate.get("title") or topic[:40]).strip()
    line1 = str(candidate.get("line1") or "Agar Aisa").strip()
    line2 = str(candidate.get("line2") or "Hua Toh Kya Hoga?").strip()
    header_full = f"{line1} {line2}".strip()

    best_hook_res = score_hooks(hooks, mode="shorts")["winner"] if hooks else score_single_hook(topic, mode="shorts")
    pkg = lint_packaging(title, header_text=header_full)
    toks = _extract_tokens(f"{topic} {' '.join(hooks)}")

    # 1. Counterfactual Curiosity & Info Gap (Loewenstein + Roese) — calibrated curve (avoid 100 saturation)
    c_hits = min(3, len(CURIOSITY_RE.findall(f"{topic} {hooks[0]}")))
    n_nums = min(2, len(CONCRETE_RE.findall(f"{topic} {hooks[0]}")))
    curiosity_score = min(95, max(28, round(best_hook_res["verdict"] * 0.56 + 22 + c_hits * 7 + n_nums * 6)))

    # 2. STEPPS Arousal + Mosseri DM Sends-per-Reach Shareability
    arousal_hits = min(3, sum(1 for t in set(toks) if t in _AROUSAL_SHARE_WORDS))
    you_hits = min(2, len(YOU_RE.findall(f"{topic} {' '.join(hooks)}")))
    stake_hits = min(2, len(STAKE_RE.findall(f"{topic} {' '.join(hooks)}")))
    share_score = min(94, max(30, 38 + arousal_hits * 11 + you_hits * 9 + stake_hits * 8))

    # 3. Total Addressable Market (Paddy Galloway TAM)
    tam_hits = min(3, sum(1 for t in set(toks) if t in _TAM_HIGH_WORDS))
    base_tam = int(candidate.get("tam_score", 68))
    tam_score = min(95, max(32, round(base_tam * 0.78 + tam_hits * 7)))

    # 4. Trend Velocity + Evergreen Shelf-Life
    lane = str(candidate.get("lane", "EVERGREEN"))
    traffic = int(candidate.get("source_traffic", 0) or 0)
    if lane == "TREND_HYBRID":
        velocity_score = min(95, 76 + (12 if traffic >= 50000 else (8 if traffic >= 10000 else 4)))
    elif lane == "AUDIENCE_DEMAND":
        sig_strength = float(candidate.get("signal_strength", 10.0) or 10.0)
        velocity_score = min(95, 80 + (12 if sig_strength >= 50.0 else (7 if sig_strength >= 15.0 else 3)))
    elif lane == "OUTLIER":
        velocity_score = 86
    else:
        # Differentiate timeless evergreen shelf-life slightly by novelty angle richness
        has_micro_angle = bool(candidate.get("novelty_angle")) and len(str(candidate.get("novelty_angle", ""))) >= 35
        velocity_score = 80 if has_micro_angle else 68

    # 5. @SochWhatIf Niche Lock + Anti-Cannibalization + YPP Ad Safety
    safety_score = 92
    issues = []
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        safety_score = 10
        issues.append("Violates @SochWhatIf Niche Lock or YPP Sensitive Events safety.")
    if pkg["score"] < 85:
        safety_score -= max(6, round((85 - pkg["score"]) * 0.45))
        for p_iss in pkg.get("issues", []):
            issues.append(p_iss["message"] if isinstance(p_iss, dict) else str(p_iss))

    overlap_ratio, overlap_summary = _past_overlap_ratio(topic, past_history or {}, title=title)
    if overlap_ratio >= 0.45:
        safety_score -= 48
        issues.append(f"DUPLICATE_PUBLISHED ({overlap_ratio:.0%}): {overlap_summary}")
    elif overlap_ratio >= 0.28:
        safety_score -= 16
        issues.append(f"Partial overlap with prior channel video ({overlap_ratio:.0%}): {overlap_summary}")

    safety_score = max(0, min(96, safety_score))

    dims = {
        "CURIOSITY_GAP": curiosity_score,
        "STEPPS_SHAREABILITY": share_score,
        "TAM_RELATABILITY": tam_score,
        "VELOCITY_SHELF_LIFE": velocity_score,
        "NICHE_AD_SAFETY": safety_score,
    }
    vals = list(dims.values())
    mem_boost = 0
    if channel_memory:
        b_formulas = channel_memory.get("boosted_formulas") or {}
        b_kws = channel_memory.get("boosted_keywords") or {}
        if best_hook_res.get("formula") in b_formulas:
            mem_boost += 2
        if any(t in b_kws for t in toks):
            mem_boost += 2
    viral_score = min(96, round(0.65 * (sum(vals) / len(vals)) + 0.35 * min(vals)) + mem_boost)
    if not _is_safe_whatif_entity(f"{topic} {title}"):
        viral_score = min(viral_score, 20)

    tier = "S_TIER" if viral_score >= 85 else ("A_TIER" if viral_score >= 74 else ("B_TIER" if viral_score >= 60 else "WEAK"))

    return {
        "canonical_key": candidate.get("canonical_key") or generate_canonical_key(f"{topic} {title}"),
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
        "is_duplicate_published": overlap_ratio >= 0.45,
        "duplicate_match_summary": overlap_summary,
        "dimensions": dims,
        "viral_score": viral_score,
        "tier": tier,
        "issues": list(dict.fromkeys(issues)),
    }


def _evaluate_explicit_user_topic(raw_topic: str, past_history: dict) -> dict:
    """Package and honestly score an explicit topic provided by the user without replacing it."""
    clean = raw_topic.strip()
    converted = _trend_to_whatif_candidate({"source": "user_topic", "query": clean, "traffic_num": 0})
    if converted:
        converted["lane"] = "USER_TOPIC"
        converted["source_signal"] = "user_prompt"
        converted["novelty_angle"] = f"User-selected premise evaluated for hook strength, TAM, and YPP safety."
        return score_topic_candidate(converted, past_history=past_history)

    from .video_renderer import _smart_title_case
    short_t = _clean_short_entity(clean, max_len=36)
    title = (short_t + "?") if (len(short_t) < 39 and not short_t.endswith(("?", "!", "."))) else short_t[:40]
    mixed_w = _smart_title_case(_clean_short_entity(clean, max_len=16).upper())
    cand = {
        "topic": clean if clean.endswith(("?", "!")) else f"{clean}?",
        "category": "science_space",
        "lane": "USER_TOPIC",
        "title": title,
        "line1": "Agar Aisa Hua",
        "line2": f"{mixed_w}?" if mixed_w else "Toh Kya Hoga?",
        "hooks": [clean],
        "worlds": [
            f"World 1: Immediate Everyday Reality Of '{short_t}' (bright crisp comic scene)",
            f"World 2: Second-Order Global Domino Fallout After '{short_t}' (dramatic contrast lighting)",
        ],
        "source_signal": "user_prompt",
        "tam_score": 76,
        "novelty_angle": "User-chosen premise evaluated cleanly for hook/packaging/safety.",
    }
    return score_topic_candidate(cand, past_history=past_history)


def _mmr_select_diverse(scored: list[dict], limit_n: int, mode: str) -> list[dict]:
    """Select top-N topics using Maximal Marginal Relevance (MMR) to prevent homogeneous lists."""
    if not scored:
        return []
    if len(scored) <= limit_n:
        return scored

    selected: list[dict] = []
    remaining = list(scored)

    if mode == "auto" and limit_n >= 3:
        for lane_pref in ("TREND_HYBRID", "OUTLIER", "EVERGREEN"):
            idx = next((i for i, r in enumerate(remaining) if r["lane"] == lane_pref and r["viral_score"] >= 58), None)
            if idx is not None and len(selected) < limit_n:
                selected.append(remaining.pop(idx))

    while remaining and len(selected) < limit_n:
        if not selected:
            selected.append(remaining.pop(0))
            continue
        best_idx = 0
        best_mmr = -1e9
        for i, cand in enumerate(remaining):
            c_toks = {t for t in _extract_tokens(f"{cand['topic']} {cand['title']}") if len(t) >= 4}
            max_sim = 0.0
            same_cat_pen = 0.0
            for prev in selected:
                p_toks = {t for t in _extract_tokens(f"{prev['topic']} {prev['title']}") if len(t) >= 4}
                if c_toks and p_toks:
                    sim = len(c_toks & p_toks) / max(1, len(c_toks | p_toks))
                    max_sim = max(max_sim, sim)
                if prev.get("category") == cand.get("category"):
                    same_cat_pen += 2.5
            mmr = (0.72 * cand["viral_score"]) - (0.28 * (max_sim * 100.0)) - min(10.0, same_cat_pen)
            if mmr > best_mmr:
                best_mmr = mmr
                best_idx = i
        selected.append(remaining.pop(best_idx))

    selected.sort(key=lambda r: (-r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))
    return selected


def discover_topics(
    mode: str = "auto",
    geo: str = "IN",
    count: int = 5,
    projects_dir: Path | None = None,
    outliers_path: Path | None = None,
    comments_path: Path | None = None,
    include_live_trends: bool = True,
    seed_trends: list[dict] | None = None,
    seed_keywords: list[str] | None = None,
    topic: str | None = None,
    run_deep_research: bool = True,
    min_sources: int = 50,
    agent_sources: list[dict] | None = None,
) -> dict:
    """Autonomously discover, filter, MMR-diversify, and deeply research What-If topics (50+ live sources)."""
    from .web_research import deep_research_topic

    past_history = _scan_past_projects(projects_dir)
    channel_mem = load_channel_memory()
    blocked_summary = [
        f"{v.get('title') or v.get('topic')} [{v.get('status')}]"
        for v in (past_history.get("ledger_videos") or [])[:25]
    ]

    if topic and topic.strip():
        evaluated = _evaluate_explicit_user_topic(topic, past_history)
        dup_warn = None
        if evaluated.get("is_duplicate_published"):
            dup_warn = (
                f"WARNING: Topic overlaps already tracked video ({evaluated.get('duplicate_match_summary')}). "
                "Confirm a fresh sequel/Part-2 angle or pick a new topic before rendering."
            )
        research_summary = None
        if include_live_trends and run_deep_research:
            dossier = deep_research_topic(
                topic=topic.strip(),
                min_sources=min_sources,
                agent_sources=agent_sources,
                geo=geo,
            )
            research_summary = {
                "research_date": dossier["research_date"],
                "is_time_sensitive_topic": dossier["is_time_sensitive_topic"],
                "sources_checked_count": dossier["sources_checked_count"],
                "passed_min_sources": dossier["passed_min_sources"],
                "unique_domains_count": dossier["unique_domains_count"],
                "full_text_sources_read": dossier["full_text_sources_read"],
                "authority_breakdown": dossier["authority_breakdown"],
                "freshness_breakdown": dossier["freshness_breakdown"],
                "consensus_facts": dossier["consensus_facts"][:12],
                "consensus_years": dossier["consensus_years"][:8],
                "stale_warnings": dossier["stale_warnings"],
                "top_sources": dossier["sources"][:15],
            }
        return {
            "mode": "user_provided",
            "geo": geo.upper(),
            "past_projects_scanned": past_history["past_count"],
            "published_ledger_count": past_history["ledger_count"],
            "already_published_warning": dup_warn,
            "blocked_published_topics": blocked_summary,
            "candidate_pool_size": 1,
            "recommended_lane": evaluated["lane"],
            "selected_topic": evaluated,
            "candidates": [evaluated],
            "lane_distribution": {"USER_TOPIC": 1},
            "deep_research": research_summary,
            "live_signals_summary": {
                "deep_research_executed": bool(research_summary),
                "sources_checked_count": (research_summary or {}).get("sources_checked_count", 0),
                "research_date": (research_summary or {}).get("research_date"),
            },
            "next_step_autopilot": [
                "1. If already_published_warning is set, alert user or pivot to an untouched sequel angle before scripting.",
                "2. Write crisp 28-55s (flexible 25-66s / 75-190w, 7-yr Bolchal Hindi, infinite loop) script grounded strictly in deep_research.consensus_facts + your native web search tool -> loop shortvideo_fact_check_narration_script (50+ sources) until APPROVED_FINAL.",
                "3. Synthesize Hindi Rohan (sonic-3.6) voice -> plan -> Nano Banana 2.1 Flow -> validate -> render -> once user uploads, call shortvideo_mark_video_published.",
            ],
        }
    candidates: list[dict] = []
    live_signals: dict = {"google_trends": [], "google_news": [], "wikimedia": [], "autocomplete": [], "hackernews": [], "reddit": [], "outliers": [], "comments": []}

    want_trends = mode in ("auto", "trending")
    want_evergreen = mode in ("auto", "evergreen")
    want_outliers = mode in ("auto", "outliers") or bool(outliers_path)
    want_comments = mode in ("auto", "comments") or bool(comments_path)

    if want_trends:
        trend_items: list[dict] = list(seed_trends or [])
        if include_live_trends and not seed_trends:
            in_trends = fetch_google_trends_rss(geo=geo, limit=12)
            global_trends = fetch_google_trends_rss(geo="US", limit=8) if geo.upper() != "US" else []
            gnews_in = fetch_google_news_top_stories(geo=geo, limit=15)
            gnews_us = fetch_google_news_top_stories(geo="US", limit=10) if geo.upper() != "US" else []
            wiki_en = fetch_wikimedia_spikes("en.wikipedia", limit=12)
            wiki_hi = fetch_wikimedia_spikes("hi.wikipedia", limit=8)
            ac_queries = fetch_autocomplete_whatif(queries=seed_keywords)
            hn_top = fetch_hackernews_curiosity(limit=10)
            reddit_curiosity = fetch_reddit_curiosity(limit_per_sub=2)
            live_signals["google_trends"] = in_trends + global_trends
            live_signals["google_news"] = gnews_in + gnews_us
            live_signals["wikimedia"] = wiki_en + wiki_hi
            live_signals["autocomplete"] = ac_queries
            live_signals["hackernews"] = hn_top
            live_signals["reddit"] = reddit_curiosity
            trend_items.extend(
                in_trends + global_trends + gnews_in + gnews_us + wiki_en + wiki_hi + ac_queries + hn_top + reddit_curiosity
            )
        else:
            live_signals["google_trends"] = trend_items

        for item in trend_items:
            converted = _trend_to_whatif_candidate(item)
            if converted:
                candidates.append(converted)

    if want_outliers:
        outlier_rows = []
        if outliers_path and Path(outliers_path).exists():
            try:
                out_res = rank_outliers(Path(outliers_path), min_multiple=1.5)
                outlier_rows.extend(out_res.get("outliers", [])[:5])
            except Exception:
                pass
        elif include_live_trends:
            try:
                from .analytics_memory import load_outlier_swipe_bank
                from .youtube_ytdlp import search_youtube_ytdlp

                yt_hits = search_youtube_ytdlp("kya ho agar what if hindi", limit=10, shorts_only=True, timeout=18.0)
                if yt_hits:
                    for h in yt_hits[:5]:
                        if h.get("views", 0) >= 50000:
                            outlier_rows.append({
                                "title": h["title"],
                                "channel": h["channel"],
                                "multiple": round(max(1.5, h.get("velocity_per_day", 0.0) / 5000.0), 1),
                            })
                bank = load_outlier_swipe_bank()
                for b in (bank.get("items") or [])[:3]:
                    outlier_rows.append(b)
            except Exception:
                pass

        live_signals["outliers"] = outlier_rows[:5]
        for row in outlier_rows[:5]:
            t_raw = str(row.get("title", "")).strip()
            if t_raw and _is_safe_whatif_entity(t_raw):
                candidates.append({
                    "topic": f"Naya Angle on Outlier ({row.get('multiple', 2.0)}x): {t_raw}",
                    "category": "history" if re.search(r"\b1[6-9]\d{2}\b", t_raw) else "science_space",
                    "lane": "OUTLIER",
                    "title": t_raw[:40],
                    "line1": "Viral Outlier",
                    "line2": f"{row.get('multiple', 2.0)}x Demand ⚡",
                    "hooks": [t_raw],
                    "worlds": [
                        f"World 1: Fresh Counterfactual Take On '{t_raw[:40]}' (clean comic daylight)",
                        "World 2: Second-Order Fallout Scale Contrast (dramatic dusk blue)",
                    ],
                    "source_signal": f"outlier_{row.get('channel', 'niche')}",
                    "tam_score": 88,
                    "novelty_angle": f"Outlier replication ({row.get('multiple', 2.0)}x median) with fresh independent script & visuals.",
                })

    if want_comments and comments_path and Path(comments_path).exists():
        try:
            from shortvideo.comment_miner import mine_comments

            mined = mine_comments(comments_path=Path(comments_path), top_n=6)
            live_signals["comments"] = mined.get("follow_up_topics", [])
            for item in mined.get("follow_up_topics", []):
                if _is_safe_whatif_entity(item.get("topic", "")):
                    candidates.append(item)
        except Exception:
            pass

    if want_evergreen or not candidates:
        for row in EVERGREEN_WHATIF_BANK:
            item = dict(row)
            item["lane"] = "EVERGREEN"
            item["source_signal"] = "evergreen_whatif_bank"
            candidates.append(item)

    # Deduplicate candidate titles, hard-block already published/rendered topics, and score survivors
    dedup_seen = set()
    scored = []
    filtered_duplicates = []
    for c in candidates:
        key = c["title"].lower()
        if key in dedup_seen:
            continue
        dedup_seen.add(key)
        res = score_topic_candidate(c, past_history=past_history, channel_memory=channel_mem)
        if res.get("is_duplicate_published"):
            filtered_duplicates.append({"title": res["title"], "match": res.get("duplicate_match_summary")})
            continue
        if res["viral_score"] > 25:
            scored.append(res)

    scored.sort(key=lambda r: (-r["viral_score"], -r["dimensions"]["TAM_RELATABILITY"]))
    limit_n = max(1, min(25, int(count)))
    top_n = _mmr_select_diverse(scored, limit_n, mode)
    winner = top_n[0] if top_n else None

    lane_counts = {"TREND_HYBRID": 0, "EVERGREEN": 0, "OUTLIER": 0, "AUDIENCE_DEMAND": 0}
    for r in top_n:
        lane_counts[r["lane"]] = lane_counts.get(r["lane"], 0) + 1

    winner_research = None
    if winner and include_live_trends and run_deep_research and int(count) <= 8:
        dossier = deep_research_topic(
            topic=winner["topic"],
            min_sources=min_sources,
            agent_sources=agent_sources,
            geo=geo,
        )
        winner_research = {
            "research_date": dossier["research_date"],
            "is_time_sensitive_topic": dossier["is_time_sensitive_topic"],
            "sources_checked_count": dossier["sources_checked_count"],
            "passed_min_sources": dossier["passed_min_sources"],
            "unique_domains_count": dossier["unique_domains_count"],
            "full_text_sources_read": dossier["full_text_sources_read"],
            "authority_breakdown": dossier["authority_breakdown"],
            "freshness_breakdown": dossier["freshness_breakdown"],
            "consensus_facts": dossier["consensus_facts"][:12],
            "consensus_years": dossier["consensus_years"][:8],
            "stale_warnings": dossier["stale_warnings"],
            "top_sources": dossier["sources"][:15],
        }

    return {
        "mode": mode,
        "geo": geo.upper(),
        "past_projects_scanned": past_history["past_count"],
        "published_ledger_count": past_history["ledger_count"],
        "filtered_duplicate_count": len(filtered_duplicates),
        "filtered_duplicates": filtered_duplicates[:15],
        "blocked_published_topics": blocked_summary,
        "candidate_pool_size": len(scored),
        "recommended_lane": winner["lane"] if winner else "EVERGREEN",
        "selected_topic": winner,
        "selected_topic_research": winner_research,
        "candidates": top_n,
        "lane_distribution": lane_counts,
        "live_signals_summary": {
            "google_trends_count": len(live_signals["google_trends"]),
            "google_news_count": len(live_signals["google_news"]),
            "wikimedia_count": len(live_signals["wikimedia"]),
            "autocomplete_count": len(live_signals["autocomplete"]),
            "hackernews_count": len(live_signals["hackernews"]),
            "reddit_count": len(live_signals["reddit"]),
            "outliers_count": len(live_signals["outliers"]),
            "audience_comments_count": len(live_signals["comments"]),
            "winner_sources_checked": (winner_research or {}).get("sources_checked_count", 0),
            "research_date": (winner_research or {}).get("research_date"),
            "sample_live_trends": [x.get("query") for x in (live_signals["google_news"] + live_signals["google_trends"])[:6]],
        },
        "next_step_autopilot": [
            "1. Validate selected_topic hooks + title via shortvideo_score_opening_hooks and shortvideo_check_title_and_hook_fit.",
            "2. Run native web search tool + check selected_topic_research.consensus_facts, write 28-55s (flexible 25-66s / 80-175w, <=14w/sentence, simple daily Hindi) script & loop shortvideo_fact_check_narration_script (50+ sources) until APPROVED_FINAL.",
            "3. Synthesize Hindi Rohan (sonic-3.6) narration -> plan_storyboard -> Nano Banana 2.1 Flow -> validate -> render MP4 to Download/ShortVideos/.",
            "4. After user confirms upload to Instagram/YouTube/Facebook, call shortvideo_mark_video_published to commit & push memory without bumping repo version.",
        ],
    }
