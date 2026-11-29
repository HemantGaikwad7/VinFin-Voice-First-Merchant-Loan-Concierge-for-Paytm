"""VaniFin API — FastAPI app serving the API and the static frontend."""
import hashlib
import json
import random
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import calculator as calc  # noqa: E402
import llm  # noqa: E402
import rag  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402

MERCHANTS = {m["id"]: m for m in json.loads((ROOT / "data" / "merchants.json").read_text(encoding="utf-8"))}
KFS_HASH = hashlib.sha256((ROOT / "data" / "kfs.json").read_bytes()).hexdigest()[:16]
DEMO_OTP = "123456"
SESSIONS: dict[str, dict] = {}

app = FastAPI(title="VaniFin")
store.init()


# ---------------------------------------------------------------- helpers
def public_merchant(m: dict) -> dict:
    out = {k: m[k] for k in ("id", "name", "first", "shop", "city", "phone", "pan", "bank", "kyc", "vintage_months",
                             "active_days_30", "avg_daily_sales", "eligible", "limit", "default_lang")}
    if m.get("rejection"):
        out["rejection"] = m["rejection"]
    return out


def get_session(sid: str) -> dict:
    s = SESSIONS.get(sid)
    if not s:
        raise HTTPException(404, "session not found — start a new conversation")
    return s


def state(s: dict) -> dict:
    return {
        "session_id": s["id"], "stage": s["stage"], "lang": s["lang"], "engine": s["engine"],
        "quote": s.get("quote"), "purpose": s.get("purpose"), "handoff": s.get("handoff", False),
        "verbal_ack": s.get("ack_text"), "merchant": public_merchant(s["merchant"]), "prepay": s.get("prepay"),
        "llm_available": llm.enabled(),
    }


def citations(text: str) -> list:
    import re
    return sorted(set(re.findall(r"\[(C\d+)\]", text)), key=lambda c: int(c[1:]))


def reply_payload(s: dict, reply: str, engine_used: str, trace=None, note=None) -> dict:
    s["history"] += [{"role": "assistant", "content": reply}]
    return {"reply": reply, "citations": citations(reply), "engine_used": engine_used, "trace": trace or [],
            "note": note, "state": state(s)}


# ---------------------------------------------------------------- models
class NewSession(BaseModel):
    merchant_id: str
    lang: str | None = None
    engine: str | None = None  # "llm" | "rules"


class ChatIn(BaseModel):
    session_id: str
    text: str


class ConsentIn(BaseModel):
    session_id: str
    otp: str


class SessionRef(BaseModel):
    session_id: str


class ScheduleIn(BaseModel):
    session_id: str
    kind: str | None = None        # None = use the session's current scenario; "none" | "part" | "close"
    extra: int = 0
    after_day: int = 0
    mode: str = "tenure"           # "tenure" (finish sooner) | "emi" (lower daily deduction)


class FrequencyIn(BaseModel):
    session_id: str
    freq: str  # "daily" | "monthly"


class QuizIn(BaseModel):
    mode: str
    lang: str = "hi"
    session_id: str | None = None
    answers: list[int]
    seconds: float = 0


# ---------------------------------------------------------------- API
@app.get("/api/config")
def config():
    return {"llm_available": llm.enabled(), "llm_model": llm.MODEL if llm.enabled() else None,
            "demo_otp": DEMO_OTP, "kfs_version": rag.KFS["version"], "lender": rag.KFS["lender"],
            "lsp": rag.KFS["lsp"]}


@app.get("/api/merchants")
def merchants():
    return [public_merchant(m) for m in MERCHANTS.values()]


@app.get("/api/kfs")
def kfs():
    return rag.KFS


@app.get("/api/nudge/{merchant_id}")
def nudge(merchant_id: str, lang: str = "hi"):
    m = MERCHANTS.get(merchant_id)
    if not m:
        raise HTTPException(404, "unknown merchant")
    if not m["eligible"]:
        return {"text": None}
    return {"text": rules.nudge(m, lang if lang in ("hi", "mr", "en") else "hi")}


@app.post("/api/session")
def new_session(body: NewSession):
    m = MERCHANTS.get(body.merchant_id)
    if not m:
        raise HTTPException(404, "unknown merchant")
    lang = body.lang if body.lang in ("hi", "mr", "en") else m["default_lang"]
    engine = body.engine if body.engine in ("llm", "rules") else ("llm" if llm.enabled() else "rules")
    if engine == "llm" and not llm.enabled():
        engine = "rules"
    sid = uuid.uuid4().hex[:12]
    s = {"id": sid, "merchant": m, "lang": lang, "engine": engine, "stage": "offer", "history": [],
         "started": time.time()}
    SESSIONS[sid] = s
    greeting = rules.start(s)
    return reply_payload(s, greeting, "rules")


@app.post("/api/chat")
def chat(body: ChatIn):
    s = get_session(body.session_id)
    text = body.text.strip()[:500]
    if not text:
        raise HTTPException(400, "empty message")
    note, trace, used = None, [], "rules"
    if s["engine"] == "llm" and llm.enabled() and rules.fast_path(s, text):
        reply = rules.respond(s, text)
        trace = [{"router": "fast path: confident simple intent handled deterministically (no LLM tokens)"}]
    elif s["engine"] == "llm" and llm.enabled():
        try:
            reply, trace = llm.respond(s, text)
            used = "llm"
        except Exception as e:  # network, quota, guardrail — never break the demo
            note = f"LLM fallback: {type(e).__name__}: {str(e)[:160]}"
            reply = rules.respond(s, text)
    else:
        reply = rules.respond(s, text)
    s["history"].append({"role": "user", "content": text})  # reply_payload appends the assistant turn after it
    return reply_payload(s, reply, used, trace, note)


@app.post("/api/consent")
def consent(body: ConsentIn):
    s = get_session(body.session_id)
    if s["stage"] != "consent":
        raise HTTPException(400, "Consent is available only after the key terms are explained and acknowledged.")
    if body.otp.strip() != DEMO_OTP:
        raise HTTPException(400, f"Incorrect OTP (demo OTP is {DEMO_OTP})")
    m = s["merchant"]
    secs = round(time.time() - s["started"], 1)
    log_id = store.add_consent({
        "session_id": s["id"], "merchant_id": m["id"], "merchant_name": m["name"], "lang": s["lang"],
        "engine": s["engine"], "quote": {**s["quote"], "lender": rag.KFS["lender"]["name"]},
        "verbal_ack": s.get("ack_text") or "",
        "kfs_version": rag.KFS["version"], "kfs_hash": KFS_HASH, "otp_verified": 1, "seconds_to_consent": secs,
    })
    s["stage"] = "done"
    s["consent_id"] = log_id
    s["seconds_to_consent"] = secs
    out = reply_payload(s, rules.say(s, "done"), "rules")
    out["consent_id"] = log_id
    out["seconds_to_consent"] = secs
    return out


@app.post("/api/recap")
def weekly_recap(body: SessionRef):
    s = get_session(body.session_id)
    if s["stage"] != "done":
        raise HTTPException(400, "Recap is available after the loan is approved.")
    return reply_payload(s, rules.recap(s), "rules")


@app.post("/api/frequency")
def set_frequency(body: FrequencyIn):
    """On-screen Daily / Monthly EMI toggle. Changing terms sends the merchant back to confirm the amount."""
    s = get_session(body.session_id)
    if body.freq not in calc.FREQS:
        raise HTTPException(400, "Choose daily or monthly.")
    q = s.get("quote")
    if not q or s["stage"] not in ("amount", "details", "kfs"):
        raise HTTPException(400, "Repayment type can be changed after a loan amount is set and before consent.")
    if q["freq"] == body.freq:
        return reply_payload(s, rules.say(s, "recalc"), "rules")
    capped = rules.set_quote(s, q["amount"], q["tenure_days"], body.freq)
    s["stage"] = "amount"
    return reply_payload(s, rules._quote_reply(s, "recalc", capped), "rules")


SCHEDULE_ERRORS = {
    "close_too_early": "The loan can be closed only after 30 days (clause C6). Extra payments are allowed any time.",
    "extra_too_small": "Extra payment must be at least ₹1,000.",
    "after_day_range": "Choose a day within the loan tenure.",
}


@app.post("/api/schedule")
def schedule(body: ScheduleIn):
    """Full repayment schedule: original vs with an extra payment or early closure."""
    s = get_session(body.session_id)
    q = s.get("quote")
    if not q:
        raise HTTPException(400, "Set a loan amount first.")
    if body.kind is None:  # whatever the conversation last set
        p = s.get("prepay") or {"kind": "none"}
    else:
        p = {"kind": body.kind, "extra": body.extra, "after_day": body.after_day, "mode": body.mode}
    p.setdefault("extra", 0), p.setdefault("after_day", 0), p.setdefault("mode", "tenure")
    try:
        plan = calc.plan(q["amount"], q["tenure_days"], p["kind"], p["extra"], p["after_day"], p["mode"], q["freq"])
    except ValueError as e:
        raise HTTPException(400, SCHEDULE_ERRORS.get(str(e), str(e)))
    if body.kind is not None:  # planner used on screen: keep the conversation in sync
        if p["kind"] == "none":
            s.pop("prepay", None)
        else:
            s["prepay"] = {"kind": plan["kind"], "extra": plan.get("extra", 0), "after_day": p["after_day"],
                           "mode": p["mode"]}
    plan["amount"] = q["amount"]
    return plan


# ---------------------------------------------------------------- A/B comprehension quiz
QUIZ_TEXT = {
    "q1": {"hi": "इस लोन की हर किश्त कितनी है?", "mr": "या कर्जाचा प्रत्येक हप्ता किती आहे?",
           "en": "How much is each instalment?"},
    "q2m": {"hi": "अगर EMI की तारीख पर खाते में पैसा न हो तो क्या होगा?",
            "mr": "EMI च्या तारखेला खात्यात पैसे नसतील तर काय होईल?",
            "en": "What happens if your account is short on the EMI due date?"},
    "q2m_opts": {
        "hi": ["3 दिन तक कोई जुर्माना नहीं, उसके बाद ₹50 रोज़", "उसी दिन ₹500 जुर्माना लगेगा",
               "पूरा लोन तुरंत चुकाना होगा", "उस महीने की EMI माफ़ हो जाएगी"],
        "mr": ["3 दिवसांपर्यंत दंड नाही, त्यानंतर दररोज ₹50", "त्याच दिवशी ₹500 दंड लागेल",
               "संपूर्ण कर्ज लगेच फेडावे लागेल", "त्या महिन्याची EMI माफ होईल"],
        "en": ["No penalty for 3 days, then ₹50 a day", "A ₹500 fine the same day",
               "The whole loan becomes due immediately", "That month's EMI is waived"],
    },
    "q2": {"hi": "अगर किसी दिन सेल नहीं हुई तो क्या होगा?", "mr": "एखाद्या दिवशी विक्री झाली नाही तर काय होईल?",
           "en": "What happens if you have a day with no sales?"},
    "q3": {"hi": "आपके बैंक खाते में असल में कितने पैसे आएंगे?", "mr": "तुमच्या बँक खात्यात प्रत्यक्षात किती पैसे येतील?",
           "en": "How much money will actually reach your bank account?"},
    "q2_opts": {
        "hi": ["कोई जुर्माना नहीं, रकम अगले दिन जुड़ेगी (3 दिन तक)", "उसी दिन ₹50 जुर्माना लगेगा",
               "पूरा लोन तुरंत चुकाना होगा", "उस दिन की किश्त माफ़ हो जाएगी"],
        "mr": ["दंड नाही, रक्कम पुढच्या दिवशी जोडली जाईल (3 दिवसांपर्यंत)", "त्याच दिवशी ₹50 दंड लागेल",
               "संपूर्ण कर्ज लगेच फेडावे लागेल", "त्या दिवसाचा हप्ता माफ होईल"],
        "en": ["No penalty; it's carried to the next day (up to 3 days)", "A ₹50 fine the same day",
               "The whole loan becomes due immediately", "That day's instalment is waived"],
    },
}


def quiz_questions(mode: str, lang: str, sid: str | None):
    lang = lang if lang in ("hi", "mr", "en") else "hi"
    if mode == "vanifin" and sid and SESSIONS.get(sid, {}).get("quote"):
        q = SESSIONS[sid]["quote"]
    else:
        q = calc.quote(50000, 180, MERCHANTS["M001"]["avg_daily_sales"])
    inr = rules.inr
    monthly = q["freq"] == "monthly"
    raw = [
        (QUIZ_TEXT["q1"][lang], [f"₹{inr(q['instalment'])}", f"₹{inr(round(q['instalment'] * 1.4))}",
                                 f"₹{inr(round(q['instalment'] * 0.6))}", f"₹{inr(q['fee'])}"]),
        (QUIZ_TEXT["q2m" if monthly else "q2"][lang], QUIZ_TEXT["q2m_opts" if monthly else "q2_opts"][lang]),
        (QUIZ_TEXT["q3"][lang], [f"₹{inr(q['net'])}", f"₹{inr(q['amount'])}", f"₹{inr(q['amount'] - 2 * q['fee'])}",
                                 f"₹{inr(q['total'])}"]),
    ]
    out, answers = [], []
    for i, (question, opts) in enumerate(raw):
        order = list(range(4))
        random.Random(i * 7 + 3).shuffle(order)
        out.append({"q": question, "options": [opts[j] for j in order]})
        answers.append(order.index(0))  # option 0 is always the correct one before shuffling
    return out, answers, q


@app.get("/api/quiz")
def get_quiz(mode: str = "legacy", lang: str = "hi", sid: str | None = None):
    qs, _, q = quiz_questions(mode, lang, sid)
    return {"questions": qs, "quote": q}


@app.post("/api/quiz")
def post_quiz(body: QuizIn):
    _, answers, _ = quiz_questions(body.mode, body.lang, body.session_id)
    score = sum(1 for a, b in zip(body.answers, answers) if a == b)
    store.add_quiz({"mode": body.mode, "lang": body.lang, "session_id": body.session_id or "", "score": score,
                    "total": len(answers), "seconds": body.seconds})
    return {"score": score, "total": len(answers), "correct": answers}


@app.get("/api/legacy")
def legacy():
    """The 'today' flow: same loan, English KFS, no assistant."""
    return {"kfs": rag.KFS, "quote": calc.quote(50000, 180, MERCHANTS["M001"]["avg_daily_sales"]),
            "merchant": public_merchant(MERCHANTS["M001"])}


@app.get("/api/dashboard")
def dashboard():
    return {"consents": store.consents(), "quiz": store.quiz_summary()}


@app.post("/api/dashboard/reset")
def dashboard_reset():
    store.reset()
    return {"ok": True}


# ---------------------------------------------------------------- frontend
FRONT = ROOT / "frontend"


@app.get("/")
def index():
    return FileResponse(FRONT / "index.html")


app.mount("/", StaticFiles(directory=FRONT, html=True), name="static")
