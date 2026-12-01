"""Source-backed operating-peer suggestions for the US market calendar."""
from itertools import islice
from math import isfinite, log
import re

from peer_comparison import peer_group


SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9-]{0,14}\Z")
US_EXCHANGES = {"NMS", "NGM", "NCM", "NYQ", "ASE", "PCX", "BTS"}
MAX_PEERS = 5
CANDIDATE_LIMIT = 15
SANDISK_FILING = "https://www.sec.gov/Archives/edgar/data/2023554/000162828026057406/sndk-20260703.htm"
SANDISK_CONTEXT = {
    "Kioxia (285A.T)": "Direct NAND rival and Sandisk's flash-manufacturing joint-venture partner. Tokyo closes use a different session and currency.",
    "Samsung Electronics (005930.KS)": "Direct NAND rival with substantial DRAM, mobile and other electronics businesses. Seoul closes use a different session and currency.",
    "Western Digital (WDC)": "Former parent. It retained the hard-drive business when Sandisk took the flash business. Shared storage customers make it adjacent context.",
    "Seagate (STX)": "Hard-drive supplier serving some of the same storage customers. HDD exposure differs from producing NAND flash.",
    "YMTC": "Named as a flash rival; no supported US-listed instrument was established for this study.",
}

# Exact provider industries with an approved ETF as broader context.
# A generic sector match never supplies an ETF automatically.
INDUSTRY_ETFS = {
    "banks-regional": ("KRE", "Regional-bank ETF; holdings and size mix can differ from the subject."),
    "home-improvement-retail": ("XRT", "Broad retail ETF; its holdings span retail beyond home improvement."),
    "farm-heavy-construction-machinery": ("XLI", "Broad industrial ETF; it includes industries beyond farm machinery."),
    "oil-gas-e-p": ("XLE", "Broad energy ETF; it includes businesses beyond exploration and production."),
}

# Transparent business-activity vocabulary. Regexes group common synonyms.
CONCEPTS = {
    "NAND flash": r"\bnand\b|flash memory",
    "solid-state storage": r"solid.state drive|\bssds?\b",
    "DRAM": r"\bdram\b",
    "hard drives": r"hard disk drive|hard drive|\bhdds?\b",
    "data centers": r"data cent(?:er|re)|datacenter",
    "commercial banking": r"commercial bank|commercial lend|commercial loans|commercial customers",
    "consumer banking": r"consumer bank|retail bank|personal bank|consumer lend",
    "deposit funding": r"\bdeposits?\b",
    "wealth management": r"wealth management|private bank",
    "home improvement": r"home.improvement",
    "building materials": r"building material|building product",
    "professional contractors": r"contractors?|professional customers|\bpros\b",
    "flooring": r"\bflooring\b",
    "farm equipment": r"agricultur\w+ (?:equipment|machinery)|farm (?:equipment|machinery)|\btractors?\b",
    "harvesting equipment": r"\bharvest\w+|\bcombines\b",
    "construction equipment": r"construction equipment|construction machinery|\bexcavators?\b",
    "precision agriculture": r"precision agricult|precision farm",
    "energy production": r"exploration and production|oil and gas pro(?:duc|pert)|natural gas liquids",
    "oilfield services": r"oilfield services|well servicing|drilling services",
    "power generation": r"power generation|electricity generation",
    "enterprise software": r"enterprise software|enterprise applications",
    "cloud infrastructure": r"cloud infrastructure|cloud computing",
    "cybersecurity": r"cybersecurity|network security|endpoint security",
    "payment processing": r"payment processing|payments network|merchant acquiring",
    "wireless service": r"wireless service|mobile network",
    "residential construction": r"homebuilding|home construction|single.family homes",
    "freight transportation": r"freight transportation|truckload|rail freight",
    "specialty chemicals": r"specialty chemical|industrial chemical",
    "consumer apparel": r"\bapparel\b|\bfootwear\b",
    "grocery retail": r"grocery store|supermarket|grocery retail",
    "restaurants": r"quick.service|fast.casual|restaurant chain",
    "drug development": r"drug development|clinical trials|biopharmaceutical",
    "medical devices": r"medical device|surgical instrument",
    "property insurance": r"property and casualty|property.casualty",
}

# These common phrases by themselves don't establish similar operations.
SUPPORTING = {"data centers", "deposit funding", "professional contractors", "building materials",
              "enterprise software", "cloud infrastructure"}


def profile_qualifies(profile):
    return (profile.get("quoteType") == "EQUITY" and profile.get("currency") == "USD"
            and profile.get("exchange") in US_EXCHANGES)


def manual_symbols(text, excluded):
    """Parse US provider symbols and return visible input errors."""
    items = tuple(dict.fromkeys(re.split(r"[\s,;]+", text.strip().upper()))) if text.strip() else ()
    valid, issues = [], []
    for symbol in items:
        if not SYMBOL.fullmatch(symbol):
            issues.append(f"{symbol}: enter a US ticker such as MU or BRK-B.")
        elif symbol in excluded:
            issues.append(f"{symbol}: already used as the subject or a benchmark.")
        else:
            valid.append(symbol)
    return valid, issues


def _topics(profile):
    description = str(profile.get("longBusinessSummary") or "").lower()
    return {topic for topic, pattern in CONCEPTS.items() if re.search(pattern, description)}


def _market_cap(profile):
    value = profile.get("marketCap")
    return value if isinstance(value, (int, float)) and isfinite(value) and value > 0 else None


def _profile_link(symbol):
    return f"https://finance.yahoo.com/quote/{symbol}/profile/"


def _record(label, method, peers=None, sector=None, note="", context=None, links=None):
    return {"group": label, "method": method, "peers": peers or {}, "sector": sector,
            "note": note, "context": context or {}, "links": links or {}}


def discover_peers(ticker, event_date, fetch_candidates, fetch_profile):
    """Prefer reviewed exceptions. Otherwise require exact industry and business overlap."""
    if ticker == "SNDK" and str(event_date)[:10] >= "2026-08-17":
        return _record("NAND flash memory and storage", "Filing-reviewed peers", {
            "MU": "Direct NAND and SSD overlap. Micron also has substantial DRAM exposure.",
            "SKHY": "Direct NAND and enterprise SSD overlap through its storage business. The US-traded ADS also reflects Korean exposure and a large DRAM business.",
        }, ("SOXX", "Broad semiconductor context; not a NAND-only benchmark."),
            "Sandisk's FY2026 Form 10-K names direct rivals. ATLAS keeps the US return group narrow.",
            SANDISK_CONTEXT, {
                "Sandisk Form 10-K": SANDISK_FILING,
                "Micron Form 10-K": "https://www.sec.gov/Archives/edgar/data/723125/000072312525000040/202510karscopy.pdf",
                "SK hynix ADS prospectus": "https://www.sec.gov/Archives/edgar/data/2120882/000119312526299963/d32785d424b4.htm",
                "Western Digital Form 10-K": "https://investor.wdc.com/static-files/12a72667-a479-42d3-abfa-5046fa1050a0",
                "Kioxia listing": "https://www.kioxia-holdings.com/ja-jp/ir.html",
            })
    curated = peer_group(ticker)
    if curated:
        group, sector, peers = curated
        return _record(group, "Curated override", peers, (sector, f"Broader ETF context for {group.lower()}."),
                       "ATLAS retains this reviewed group for comparability with existing studies.")

    try:
        subject = fetch_profile(ticker)
        industry = subject.get("industryKey")
        subject_topics = _topics(subject)
        if not industry or not profile_qualifies(subject):
            return _record("Manual comparison", "Manual selection available",
                           note="A usable USD US-listed company profile or industry classification was unavailable.")
        if not subject_topics - SUPPORTING:
            return _record(subject.get("industry") or industry, "Manual selection available",
                           note="The industry label alone did not establish enough specific business overlap.")
        candidates = fetch_candidates(industry)
    except Exception:
        return _record("Manual comparison", "Manual selection available",
                       note="The company classification or industry candidate feed was unavailable.")
    ranked = []
    subject_cap = _market_cap(subject)
    for candidate in islice(dict.fromkeys(candidates), CANDIDATE_LIMIT):
        if candidate == ticker or not SYMBOL.fullmatch(candidate):
            continue
        try:
            profile = fetch_profile(candidate)
        except Exception:
            continue
        if (not profile_qualifies(profile) or profile.get("industryKey") != industry
                or profile.get("sectorKey") != subject.get("sectorKey")):
            continue
        shared = _topics(profile) & subject_topics
        if not shared - SUPPORTING:
            continue
        # Similar business exposure dominates ranking. Size and domicile break ties.
        cap = _market_cap(profile)
        size_distance = abs(log(cap/subject_cap)) if cap and subject_cap else float("inf")
        if cap and subject_cap and size_distance > log(100):
            continue
        same_domicile = bool(profile.get("country") and profile["country"] == subject.get("country"))
        reason = f"Shared activities in company profiles: {', '.join(sorted(shared))}."
        differences = sorted(_topics(profile) - subject_topics)[:2]
        if differences:
            reason += f" The candidate profile also describes {', '.join(differences)}."
        if cap and subject_cap and (cap/subject_cap < .25 or cap/subject_cap > 4):
            reason += " Material difference in market capitalization."
        if subject.get("country") and profile.get("country") and not same_domicile:
            reason += f" Different domicile ({profile['country']})."
        ranked.append((-len(shared - SUPPORTING), -len(shared), not same_domicile, size_distance, candidate, reason))
    peers = {symbol: reason for *_, symbol, reason in sorted(ranked)[:MAX_PEERS]}
    sector = INDUSTRY_ETFS.get(industry) if peers else None
    note = ("Current Yahoo Finance industry classification and business profiles. Shared activities indicate a potential operating comparison; review revenue mix."
            if peers else "No US-listed candidates met the business-overlap rule. Add a comparator if you have a specific research reason.")
    return _record(subject.get("industry") or industry, "Industry and business-profile match" if peers else "Manual selection available",
                   peers, sector, note, links={ticker: _profile_link(ticker),
                                               **{symbol: _profile_link(symbol) for symbol in peers}})
