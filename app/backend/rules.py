"""Offline rule engine: works with no API key and no internet (except browser speech).

Also used as the safety fallback whenever the LLM fails or breaks a guardrail.
"""
import re

import calculator as calc
import rag
from i18n import FREQ, PLAIN, PURPOSE, T

RAG_THRESHOLD = 2.5

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

WORD_NUM = {
    # Hindi / Marathi / romanised / English
    "एक": 1, "ek": 1, "one": 1, "दो": 2, "do": 2, "two": 2, "दोन": 2, "तीन": 3, "teen": 3, "three": 3,
    "चार": 4, "char": 4, "four": 4, "पांच": 5, "पाच": 5, "panch": 5, "five": 5,
    "छह": 6, "छः": 6, "छे": 6, "सहा": 6, "chhe": 6, "che": 6, "six": 6,
    "नौ": 9, "नऊ": 9, "nau": 9, "nine": 9, "दस": 10, "दहा": 10, "das": 10, "ten": 10,
    "बारह": 12, "बारा": 12, "barah": 12, "bara": 12, "twelve": 12,
    "पंद्रह": 15, "पंधरा": 15, "fifteen": 15, "बीस": 20, "वीस": 20, "bees": 20, "twenty": 20,
    "पच्चीस": 25, "पंचवीस": 25, "pachchis": 25, "twenty-five": 25,
    "saat": 7, "सात": 7, "seven": 7, "aath": 8, "आठ": 8, "eight": 8, "gyarah": 11, "ग्यारह": 11, "eleven": 11,
    "pandrah": 15, "pandrah": 15, "pachees": 25, "pachis": 25, "chalees": 40, "pachaas": 50, "paanch": 5,
    "तीस": 30, "tees": 30, "thirty": 30, "पैंतीस": 35, "पस्तीस": 35, "thirty-five": 35,
    "चालीस": 40, "चाळीस": 40, "chalis": 40, "forty": 40, "पैंतालीस": 45, "पंचेचाळीस": 45,
    "पचास": 50, "पन्नास": 50, "pachas": 50, "fifty": 50, "पचपन": 55, "पंचावन्न": 55,
    "साठ": 60, "साठ": 60, "saath": 60, "sixty": 60, "पैंसठ": 65, "पासष्ट": 65,
    "सत्तर": 70, "सत्तर": 70, "sattar": 70, "seventy": 70, "पचहत्तर": 75, "पंचाहत्तर": 75, "seventy-five": 75,
}

YES = {"haan", "han", "ha", "haa", "ji", "yes", "yeah", "yep", "ok", "okay", "theek", "thik", "chalega", "sahi",
       "bilkul", "sure", "correct", "right", "हाँ", "हां", "हा", "जी", "ठीक", "चलेगा", "सही", "बिल्कुल",
       "बिलकुल", "होय", "हो", "बरोबर", "चालेल", "ओके", "ओक", "ठिक", "नक्की", "perfect", "done", "great",
       "हाँजी", "जरूर", "ज़रूर", "zaroor", "jarur"}
NO = {"nahi", "nahin", "nai", "no", "nope", "galat", "wrong", "नहीं", "नही", "ना", "नको", "नाही", "गलत", "चूक"}
UNDERSTOOD = ["samajh", "samaj", "understood", "understand", "got it", "clear", "समझ", "समज", "कळल", "कळले", "क्लियर"]
HUMAN = ["agent", "human", "insaan", "insan", "person", "someone", "इंसान", "आदमी", "किसी से बात", "कोणाशी", "बात करनी",
         "call me", "कॉल", "customer care", "कस्टमर केयर", "माणूस"]
NOT_NOW = ["abhi nahi", "not now", "later", "baad me", "बाद में", "अभी नहीं", "नंतर", "आता नको", "रहने दो", "नहीं चाहिए",
           "don't want", "dont want"]
QUESTION = ["?", "क्या", "कैसे", "कितना", "कितनी", "कितने", "कब", "क्यों", "अगर", "kya", "kaise", "kitna", "kitni", "kab",
            "kyun", "kyu", "agar", "what", "how", "when", "why", "if ", "काय", "किती", "कसे", "कधी", "कशाला", "जर",
            "कोण", "कौन", "who", "can i", "सकता", "सकती", "शकतो", "शकते"]
WHY = ["kyun", "kyu", "why", "क्यों", "क्यूं", "का नाही", "कारण", "वजह", "reason"]
WHEN = ["kab", "when", "कब", "कधी", "kaise", "how", "कैसे", "कसे", "क्या करूँ", "क्या करना", "काय करू"]
RECAP = ["recap", "update", "kitna chuka", "कितना चुका", "किती फेड", "how much paid", "repaid", "बाकी"]

PURPOSE_KW = {
    "stock": ["stock", "स्टॉक", "माल", "सामान", "inventory", "diwali", "दिवाली", "दिवाळी", "festival", "त्योहार", "सण",
              "season", "सीजन", "खरीद", "खरेदी", "kharid", "maal", "saman"],
    "equipment": ["machine", "मशीन", "fridge", "फ्रिज", "equipment", "उपकरण", "freezer", "फ्रीजर", "counter", "काउंटर",
                  "मिक्सर", "tools", "औज़ार", "laptop", "printer"],
    "renovation": ["repair", "renovation", "मरम्मत", "दुरुस्ती", "रंग", "paint", "पेंट", "renovate", "interior", "शटर", "shutter"],
    "working": ["salary", "rent", "किराया", "भाड़ा", "भाडे", "पगार", "बिजली", "वीज", "bill", "बिल", "kiraya", "staff"],
}


def inr(n) -> str:
    """Indian digit grouping: 150000 -> 1,50,000."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + s


def _norm(text: str) -> str:
    return rag.normalize(text).translate(DEV_DIGITS)


def _has(text: str, words) -> bool:
    return any(w in text for w in words)


def _words(text: str) -> set:
    return set(rag.tokenize(text))


def is_yes(text: str) -> bool:
    w = _words(text)
    return bool(w & {rag.normalize(y) for y in YES}) and not is_no(text)


def is_no(text: str) -> bool:
    return bool(_words(text) & {rag.normalize(x) for x in NO})


def is_understood(text: str) -> bool:
    return _has(text, UNDERSTOOD)


def is_question(text: str) -> bool:
    return _has(text, QUESTION)


def _num(token: str):
    token = token.replace(",", "")
    if re.fullmatch(r"\d+(\.\d+)?", token):
        return float(token)
    return WORD_NUM.get(token)


def parse_tenure(text: str):
    """Returns (days or None, text with the tenure phrase removed)."""
    t = _norm(text)
    num = r"(\d+|[^\s\d]+)"
    pats = [  # (?![a-z]) keeps "monthly" from reading as "month"
        (num + r"\s*(din|days?|दिन|दिवस)(?![a-z])", 1),
        (num + r"\s*(mahine|mahina|mahino|months?|महीने|महीना|महीनों|महिने|महिना|महिन्यांत|महिन्यात|मास)(?![a-z])", 30),
        (num + r"\s*(saal|sal|years?|साल|वर्ष|वर्षं|वर्षात)(?![a-z])", 365),
    ]
    for pat, mult in pats:
        for m in re.finditer(pat, t):  # every match: the first may be "it month..." with no number
            n = _num(m.group(1))
            if n:
                return calc.snap_tenure(int(n * mult)), t[:m.start()] + " " + t[m.end():]
    if re.search(r"\b(ek|one|एक)?\s*(saal|year|साल|वर्ष)\b", t):
        return 365, t
    return None, t


def parse_amount(text: str):
    t = _norm(text)
    m = re.search(r"(\d[\d,]*(?:\.\d+)?|[^\s\d]+)\s*(lakh|lac|लाख)", t)
    if m and _num(m.group(1)):
        return int(_num(m.group(1)) * 100000)
    if re.search(r"(^|\s)(ek\s+)?(lakh|लाख)", t):
        return 100000
    m = re.search(r"(\d[\d,]*(?:\.\d+)?|[^\s\d]+)\s*(k\b|hazar|hajar|hazaar|hazaar|thousand|हजार|हज़ार)", t)
    if m and _num(m.group(1)):
        return int(_num(m.group(1)) * 1000)
    for m in re.finditer(r"\d[\d,]*", t):
        v = int(m.group(0).replace(",", ""))
        if v >= 1000:
            return v
    return None


MONTHLY_KW = ["monthly", "मासिक", "हर महीने", "har mahine", "har mahina", "महीने की किश्त", "महीने की किस्त",
              "mahine ki kisht", "mahine ki kist", "दरमहा", "महिन्याचा हप्ता", "मासिक हप्ता", "per month", "every month",
              "महीनेवार", "mahine wala", "mahine wali", "महीने वाला", "महीने वाली", "monthly wala", "महिन्याचा", "महिन्याला", "ईएमआई"]
DAILY_KW = ["daily", "roz wala", "rozana", "रोज़ाना", "रोजाना", "रोज वाला", "रोज़ वाला", "रोज की किश्त", "रोज़ की किश्त",
            "दररोज", "रोजचा", "har din", "हर दिन", "प्रतिदिन", "every day", "settlement se", "सेटलमेंट से"]


COMPARE_KW = ["sasta", "sasti", "सस्ता", "सस्ती", "cheaper", "cheap", "स्वस्त", "compare", "तुलना", "difference",
              "फर्क", "फरक", "farak", "fark", "better", "बेहतर", "kaunsa", "konsa", "कौन सा", "कौनसा", "कोणता", "konta",
              "which is", "fayda", "फायदा", "फ़ायदा"]


def wants_compare(text: str) -> bool:
    """'roz wala sasta ya mahine wala?' -> compare daily vs monthly instead of switching."""
    t = _norm(text)
    has_m = "emi" in _words(t) or _has(t, [rag.normalize(k) for k in MONTHLY_KW])
    has_d = _has(t, [rag.normalize(k) for k in DAILY_KW])
    return (has_m and has_d) or ((has_m or has_d) and _has(t, [rag.normalize(k) for k in COMPARE_KW]))


def compare_reply(s: dict) -> str:
    q, m = s["quote"], s["merchant"]
    d = calc.quote(q["amount"], q["tenure_days"], m["avg_daily_sales"], "daily")
    mo = calc.quote(q["amount"], q["tenure_days"], m["avg_daily_sales"], "monthly")
    return say(s, "freq_compare", d_inst=inr(d["instalment"]), d_int=inr(d["interest"]), m_inst=inr(mo["instalment"]),
               m_int=inr(mo["interest"]), diff=inr(mo["interest"] - d["interest"]),
               cur=FREQ[s["lang"]][q["freq"]]["name"])


def parse_freq(text: str):
    """'monthly EMI chahiye' -> 'monthly'; 'रोज़ वाला ठीक है' -> 'daily'; otherwise None."""
    t = _norm(text)
    if "emi" in _words(t) or _has(t, [rag.normalize(k) for k in MONTHLY_KW]):
        return "monthly"
    if _has(t, [rag.normalize(k) for k in DAILY_KW]):
        return "daily"
    return None


def detect_purpose(text: str) -> str:
    t = _norm(text)
    for key, kws in PURPOSE_KW.items():
        if _has(t, [rag.normalize(k) for k in kws]):
            return key
    return "other"


def values(s: dict) -> dict:
    m, lang = s["merchant"], s["lang"]
    v = {
        "first": m["first"][lang], "name": m["name"], "shop": m["shop"][lang], "bank": m["bank"],
        "limit": inr(m["limit"]),
    }
    v["lender"] = rag.KFS["lender"]["name_local"][lang]
    q = s.get("quote")
    if q:
        v.update({k: inr(q[k]) for k in ("amount", "total", "interest", "fee", "net", "cost")})
        v.update({"months": q["months"], "days": q["tenure_days"], "apr": q["apr"], "pct": q["pct"],
                  "periods": q["periods"], "inst": inr(q["instalment"])})
        F = FREQ[lang][q["freq"]]
        v.update({"inst_txt": F["inst_txt"].format(inst=v["inst"]), "source": F["source"], "grace": F["grace"],
                  "grace_cap": F["grace"][:1].upper() + F["grace"][1:], "freq_name": F["name"], "upd": F["upd"]})
    if s.get("purpose"):
        v["purpose"] = PURPOSE[s["purpose"]][lang]
    return v


def say(s: dict, key: str, **extra) -> str:
    return T[s["lang"]][key].format(**{**values(s), **extra})


def plain(s: dict, cid: str) -> str:
    if not s.get("quote"):
        # explain using the suggested quote so numbers are still real
        m = s["merchant"]
        s = {**s, "quote": calc.quote(calc.suggest_amount(m["avg_daily_sales"], m["limit"]), 180, m["avg_daily_sales"])}
    texts = PLAIN[s["lang"]]
    if s["quote"]["freq"] == "monthly" and cid + "m" in texts:
        cid += "m"  # monthly-EMI wording for repayment / missed-payment clauses
    return texts[cid].format(**values(s))


def set_quote(s: dict, amount: int, days: int, freq: str | None = None) -> str:
    """Updates the loan; returns a prefix if the amount had to be capped. Keeps the current frequency
    unless a new one is given."""
    m = s["merchant"]
    freq = freq or (s.get("quote") or {}).get("freq") or "daily"
    prefix = ""
    capped = calc.clamp_amount(amount, m["limit"])
    if amount > m["limit"]:
        prefix = "over"
    s["quote"] = calc.quote(capped, days, m["avg_daily_sales"], freq)
    s.pop("prepay", None)  # an old extra-payment scenario no longer applies to a new loan
    s.pop("prepay_plan", None)
    return prefix


def rejection_bits(s: dict):
    m, L = s["merchant"], T[s["lang"]]
    rj = m["rejection"]
    reasons = L["and"].join(L["reason_" + r["key"]].format(**r) for r in rj["reasons"])
    plan = L["plan"].format(days=rj["days_to_eligible"], expected=inr(rj["expected_offer"]))
    return reasons, plan


def start(s: dict) -> str:
    if not s["merchant"]["eligible"]:
        s["stage"] = "rejected"
        reasons, plan = rejection_bits(s)
        return say(s, "reject", reasons=reasons, plan=plan)
    s["stage"] = "purpose"
    return say(s, "greet")


def nudge(merchant: dict, lang: str) -> str:
    return T[lang]["nudge"].format(first=merchant["first"][lang], limit=inr(merchant["limit"]))


def _answer(s: dict, text: str):
    hits = rag.search(text)
    if hits and hits[0]["score"] >= RAG_THRESHOLD:
        return plain(s, hits[0]["id"])
    return None


def _quote_reply(s: dict, key: str, capped: str) -> str:
    out = (say(s, "over_limit") if capped else "") + say(s, key)
    if s["quote"]["pct"] and s["quote"]["pct"] > 15:
        out += say(s, "high_pct")
    return out


def respond(s: dict, text: str) -> str:
    t = _norm(text)
    stage = s["stage"]

    if _has(t, [rag.normalize(h) for h in HUMAN]):
        s["handoff"] = True
        return say(s, "handoff")

    if stage in ("purpose", "amount") and _has(t, [rag.normalize(n) for n in NOT_NOW]):
        return say(s, "not_now")

    # ---- ineligible merchant: Rejection Coach --------------------------------
    if stage == "rejected":
        reasons, plan = rejection_bits(s)
        if _has(t, WHY):
            return say(s, "reject_why", reasons=reasons)
        if _has(t, WHEN) or is_question(t):
            ans = _answer(s, text) if not _has(t, WHEN) else None
            return ans or say(s, "reject_plan", plan=plan)
        return say(s, "reject_plan", plan=plan)

    # ---- extra payment / early closure planner -------------------------------
    if s.get("quote") and prepay_intent(text):
        reply = handle_prepay(s, text)
        return reply + (say(s, "more_q") if stage == "kfs" else "")

    # ---- daily ↔ monthly EMI ------------------------------------------------
    if s.get("quote") and stage in ("amount", "details", "kfs", "consent") and wants_compare(text):
        return compare_reply(s) + (say(s, "more_q") if stage == "kfs" else "")
    freq = parse_freq(text)
    if freq and s.get("quote") and stage in ("amount", "details", "kfs") and freq != s["quote"]["freq"]:
        q = s["quote"]
        days, rest = parse_tenure(text)
        capped = set_quote(s, parse_amount(rest) or q["amount"], days or q["tenure_days"], freq)
        s["stage"] = "amount"  # terms changed: the merchant re-confirms before details and KFS
        return _quote_reply(s, "recalc", capped)

    # ---- questions take priority when clearly asked ---------------------------
    if is_question(t) and stage not in ("done",):
        ans = _answer(s, text)
        if ans:
            follow = say(s, "more_q") if stage == "kfs" else ""
            return ans + follow

    if stage == "purpose":
        s["purpose"] = detect_purpose(text)
        amount, days = parse_amount(_strip_tenure(text)), parse_tenure(text)[0]
        m = s["merchant"]
        amount = amount or calc.suggest_amount(m["avg_daily_sales"], m["limit"])
        capped = set_quote(s, amount, days or 180, freq)
        s["stage"] = "amount"
        return _quote_reply(s, "suggest", capped)

    if stage == "amount":
        days, rest = parse_tenure(text)
        amount = parse_amount(rest)
        if amount or days:
            q = s["quote"]
            if amount and _has(t, [rag.normalize(k) for k in ADD_MORE_KW]):
                amount += q["amount"]  # "10 हज़ार extra चाहिए" = current amount + 10,000
            capped = set_quote(s, amount or q["amount"], days or q["tenure_days"])
            return _quote_reply(s, "recalc", capped)
        if is_yes(t):
            s["stage"] = "details"
            return say(s, "confirm")
        if is_no(t):
            return say(s, "ask_amount")
        return _answer(s, text) or say(s, "sorry") + say(s, "ask_amount")

    if stage == "details":
        if is_yes(t):
            s["stage"] = "kfs"
            return say(s, "kfs")
        if is_no(t):
            return say(s, "details_wrong")
        return _answer(s, text) or say(s, "sorry") + say(s, "confirm")

    if stage == "kfs":
        if is_understood(t) or is_yes(t):
            s["stage"] = "consent"
            s["ack_text"] = text
            return say(s, "ack")
        if is_no(t):
            return say(s, "which_part")
        ans = _answer(s, text)
        return (ans + say(s, "more_q")) if ans else say(s, "sorry") + say(s, "which_part")

    if stage == "consent":
        return _answer(s, text) or say(s, "otp_reminder")

    if stage == "done":
        if _has(t, [rag.normalize(r) for r in RECAP]):
            return recap(s)
        return _answer(s, text) or say(s, "done")

    return say(s, "sorry")


# ---------------------------------------------------------------- prepayment / foreclosure planner
PREPAY_KW = ["extra", "एक्स्ट्रा", "ज्यादा जमा", "zyada jama", "jyada jama", "अतिरिक्त", "prepay", "part payment",
             "part-payment", "advance", "एडवांस", "पहले चुका", "pehle chuka", "jaldi chuka", "जल्दी चुका", "आगाऊ",
             "जास्त भर", "जास्तीचे", "lump"]
# "10 हज़ार extra चाहिए" / "10k extra needed" = a bigger loan, not a prepayment — unless they say pay/जमा/भर
WANT_MORE_KW = ["chahiye", "चाहिए", "हवे", "हवेत", "हवा", "need", "needed", "want more", "more money"]
ADD_MORE_KW = ["extra", "एक्स्ट्रा", "more", "ज्यादा", "zyada", "jyada", "जास्त", "aur chahiye", "और चाहिए"]
PAY_KW = ["pay", "jama", "जमा", "bhar", "भर", "chuka", "चुका", "prepay", "फेड", "deposit"]
CLOSE_KW = ["close", "foreclose", "बंद कर", "band kar", "लोन बंद", "loan band", "कर्ज बंद", "पूरा चुका", "poora chuka",
            "pura chuka", "पूर्ण फेड", "पूर्ण बंद", "settle", "बंद करू", "बंद केल", "बंद करायच", "khatam", "खत्म",
            "pay off", "payoff", "pura kar", "पूरा कर", "निपटा", "nipta"]
LOWER_DAILY_KW = ["कटौती कम", "किश्त कम", "किस्त कम", "daily kam", "roz kam", "रोज़ कम", "रोज कम", "lower daily",
                  "reduce daily", "smaller daily", "कपात कमी", "हप्ता कमी", "emi kam", "emi कम", "ईएमआई कम",
                  "lower emi", "reduce emi", "smaller emi", "lower instalment", "lower installment"]


def prepay_intent(text: str):
    t = _norm(text)
    if _has(t, [rag.normalize(k) for k in CLOSE_KW]):
        return "close"
    if _has(t, [rag.normalize(k) for k in PREPAY_KW]):
        wants_more = _has(t, [rag.normalize(k) for k in WANT_MORE_KW])
        if not wants_more or _has(t, [rag.normalize(k) for k in PAY_KW]):
            return "part"
    return None


def parse_after(text: str):
    """'3 महीने बाद' / '3 महिन्यांनी' / 'after 45 days' -> (days, remaining text). Not snapped to tenures."""
    t = _norm(text)
    num = r"(\d+|[^\s\d]+)"
    for pat, mult in ((num + r"\s*(mahin\w*|months?|महीन\S*|महिन\S*|मास\S*)", 30),
                      (num + r"\s*(din\w*|days?|दिन\S*|दिवस\S*)", 1)):
        for m in re.finditer(pat, t):
            n = _num(m.group(1))
            if n:
                return int(n * mult), t[:m.start()] + " " + t[m.end():]
    return None, t


def _after_text(s: dict, days: int) -> str:
    L = T[s["lang"]]
    return L["after_m"].format(n=days // 30) if days % 30 == 0 else L["after_d"].format(n=days)


def apply_prepay(s: dict, kind: str, extra: int, after_day: int, mode: str = "tenure") -> str:
    """Runs the planner, stores the scenario on the session (the UI shows the schedule) and returns the reply."""
    q = s["quote"]
    try:
        p = calc.plan(q["amount"], q["tenure_days"], kind, extra or 0, after_day, mode, q["freq"])
    except ValueError as e:
        code = str(e)
        if code == "close_too_early":
            return say(s, "prepay_too_early")
        if code == "extra_too_small":
            return say(s, "prepay_small")
        return say(s, "prepay_range")
    s["prepay"] = {"kind": p["kind"], "extra": p.get("extra", 0), "after_day": after_day, "mode": mode}
    s["prepay_plan"] = {k: p.get(k) for k in ("kind", "extra", "after_day", "interest_saved", "foreclosure_fee",
                                               "net_saving", "days_saved", "payoff")}
    s["prepay_plan"]["instalment_after"] = p["scenario"]["inst_after"]
    vals = {"after": _after_text(s, after_day), "extra": inr(p.get("extra", 0)), "saved": inr(p["interest_saved"]),
            "days_saved": p["days_saved"], "new_inst": inr(p["scenario"]["inst_after"]),
            "fee": inr(p["foreclosure_fee"]), "net": inr(p["net_saving"]), "payoff": inr(p["payoff"] or 0)}
    if p["kind"] == "close":
        return say(s, "prepay_close" if p["net_saving"] > 0 else "prepay_close_loss", **vals)
    return say(s, "prepay_part_emi" if mode == "emi" else "prepay_part", **vals)


def parse_prepay(text: str):
    """Returns (kind, extra, after_day, mode) or None if the request isn't complete enough to calculate."""
    kind = prepay_intent(text)
    if not kind:
        return None
    after, rest = parse_after(text)
    extra = parse_amount(rest) if kind == "part" else 0
    if not after or (kind == "part" and not extra):
        return None
    mode = "emi" if _has(_norm(text), [rag.normalize(k) for k in LOWER_DAILY_KW]) else "tenure"
    return kind, extra, after, mode


def handle_prepay(s: dict, text: str) -> str:
    parsed = parse_prepay(text)
    if not parsed:
        return say(s, "prepay_ask")
    return apply_prepay(s, *parsed)


def fast_path(s: dict, text: str) -> bool:
    """True when the turn is a simple, unambiguous step the deterministic engine handles exactly.

    In AI mode this saves the LLM (and the free-tier token budget) for turns that need language understanding.
    """
    t = _norm(text)
    stage = s["stage"]
    if s.get("quote") and stage != "rejected" and parse_prepay(text):
        return True  # exact calculation request: the planner answers it
    if s.get("quote") and stage in ("amount", "details", "kfs", "consent") and wants_compare(text):
        return True  # daily vs monthly comparison is an exact calculation
    if s.get("quote") and stage in ("amount", "details", "kfs") and parse_freq(text) not in (None, s["quote"]["freq"]):
        return True  # daily <-> monthly switch is an exact recalculation
    if is_question(t) or stage not in ("amount", "details", "kfs"):
        return False
    if _has(t, [rag.normalize(h) for h in HUMAN]):
        return True
    short = len(rag.tokenize(t)) <= 4
    if stage == "amount":
        days, rest = parse_tenure(text)
        return bool(days or parse_amount(rest)) or (short and (is_yes(t) or is_no(t)))
    if stage == "details":
        return short and (is_yes(t) or is_no(t))
    return short and (is_understood(t) or is_yes(t))


def _strip_tenure(text: str) -> str:
    return parse_tenure(text)[1]


def recap(s: dict) -> str:
    r = calc.recap(s["quote"])
    return say(s, "recap", paid=inr(r["paid"]), remaining=inr(r["remaining"]), days_left=r["days_left"])
