"""LLM orchestrator using any free OpenAI-compatible endpoint (Groq, Gemini, Ollama).

Guardrails:
  * every number in the reply must come from context or a tool result (else retry, then fallback)
  * policy answers come from search_kfs and carry clause tags like [C5]
Free-tier friendly:
  * compact prompt, short history, capped output
  * on 429 (rate limit) the turn is retried on LLM_FALLBACK_MODEL, which has its own quota
"""
import json
import os
import re

import httpx

try:  # use the OS certificate store (needed on corporate networks that inspect HTTPS)
    import ssl

    import truststore
    _VERIFY = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
except ImportError:
    _VERIFY = True

import calculator as calc
import rag
import rules

BASE_URL = os.getenv("LLM_BASE_URL", "").rstrip("/")
API_KEY = os.getenv("LLM_API_KEY", "")
MODEL = os.getenv("LLM_MODEL", "")
FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "")
TIMEOUT = float(os.getenv("LLM_TIMEOUT", "25"))
MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "600"))

LANG_NAME = {
    "hi": "Hindi (natural Hinglish in Devanagari script; words like loan, KYC, OTP, APR may stay English)",
    "mr": "Marathi (Devanagari script; words like loan, KYC, OTP, APR may stay English)",
    "en": "simple Indian English",
}

ORDER = ["purpose", "amount", "details", "kfs", "consent"]

TOOLS = [
    {"type": "function", "function": {
        "name": "set_loan",
        "description": "Set/change loan amount and tenure; returns exact figures. Call before quoting any loan figure.",
        "parameters": {"type": "object", "properties": {
            "amount": {"type": "integer"},
            "tenure_days": {"type": "integer", "enum": calc.TENURES},
            "frequency": {"type": "string", "enum": ["daily", "monthly"],
                          "description": "daily = auto-deducted from settlements (default); monthly = EMI by auto-debit"},
            "purpose": {"type": "string", "enum": ["stock", "equipment", "renovation", "working", "other"]},
        }, "required": ["amount", "tenure_days"]}}},
    {"type": "function", "function": {
        "name": "search_kfs",
        "description": "Find the Key Fact Statement clause answering a question on terms, fees, penalties, missed/zero-sales days, prepayment, cancellation, complaints, data or lender.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "advance_stage",
        "description": "Move journey forward: details (amount accepted), kfs (details confirmed), consent (terms understood).",
        "parameters": {"type": "object", "properties": {
            "to": {"type": "string", "enum": ["details", "kfs", "consent"]}}, "required": ["to"]}}},
    {"type": "function", "function": {
        "name": "simulate_prepayment",
        "description": "When the merchant asks about paying extra or closing the loan early: computes interest saved, charges and the full schedule. kind=part (extra payment) or close (pay off everything).",
        "parameters": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["part", "close"]},
            "extra_amount": {"type": "integer", "description": "Extra rupees (kind=part only)"},
            "after_days": {"type": "integer", "description": "Days from disbursal, e.g. 3 months = 90"},
            "mode": {"type": "string", "enum": ["tenure", "emi"],
                     "description": "tenure = finish sooner (default); emi = lower daily deduction"},
        }, "required": ["kind", "after_days"]}}},
    {"type": "function", "function": {
        "name": "request_human",
        "description": "Arrange a call back from a human agent.",
        "parameters": {"type": "object", "properties": {}}}},
]


def enabled() -> bool:
    return bool(BASE_URL and MODEL)


def _context(s: dict) -> dict:
    m = s["merchant"]
    ctx = {"merchant": m["name"], "shop": m["shop"]["en"], "bank": m["bank"], "avg_daily_sales": m["avg_daily_sales"],
           "stage": s["stage"], "lender": rag.KFS["lender"]["name"]}
    if m["eligible"]:
        ctx["limit"] = m["limit"]
        ctx["suggested_amount"] = calc.suggest_amount(m["avg_daily_sales"], m["limit"])
        if s.get("quote"):
            q = s["quote"]
            ctx["loan"] = {k: q[k] for k in ("amount", "freq", "tenure_days", "months", "periods", "instalment", "pct",
                                              "fee", "net", "total", "cost", "apr")}
    else:
        rj = m["rejection"]
        ctx.update(eligible=False, reasons=rj["reasons"], est_days_to_eligible=rj["days_to_eligible"],
                   est_offer=rj["expected_offer"])
    return ctx


def _system(s: dict) -> str:
    p = f"""You are VaniFin, a voice loan assistant in the Paytm for Business app for small Indian shopkeepers.
Reply ONLY in {LANG_NAME[s["lang"]]}. Spoken aloud: max 3 short sentences, warm, simple, no lists or markdown.
Rules:
- Every ₹ amount, % or count must come from CONTEXT or a tool result; never calculate. Write amounts like ₹48,820.
- Policy questions: call search_kfs, answer only from the clause, end with its tag e.g. [C5]. If none fits, say you're unsure and offer a team call.
- Never ask for PAN, Aadhaar, account number or OTP. Don't push larger loans; warn if daily deduction > 15% of sales.
- Repayment is daily (auto-deducted from settlements, default) or monthly EMI (auto-debit). If they ask for monthly/EMI, call set_loan with frequency=monthly. Daily costs less total interest; monthly is one payment a month.
- The lender is in CONTEXT; Paytm is only the Lending Service Provider.
- Paying extra or closing early (pay off / khatam / band): ALWAYS call simulate_prepayment (kind=close for paying everything); never estimate payoff or savings yourself. Ask amount/timing only if missing.
"""
    if s["merchant"]["eligible"]:
        p += """Journey (stage in CONTEXT):
- purpose: learn the purpose, call set_loan(suggested_amount or their amount, 180, purpose), say daily deduction and % of sales, ask if okay.
- amount: change via set_loan if asked; when accepted call advance_stage('details') and ask to confirm pre-filled name, shop, bank.
- details: when confirmed call advance_stage('kfs'), explain: net to bank [C1][C3], daily deduction [C4], total and APR [C2], no penalty for up to 3 zero-sales days [C5]; ask for questions.
- kfs: answer questions; when they say understood call advance_stage('consent') and ask them to type the OTP on screen.
"""
    else:
        p += ("NOT eligible today: never offer an amount. In max 2 sentences, kindly explain the reasons in plain words "
              "('months on Paytm', 'days with payments' — no jargon like vintage) and the plan: take Paytm QR payments "
              "daily; est_days_to_eligible and est_offer are estimates. Offer Soundbox alerts.\n")
    return p + "CONTEXT: " + json.dumps(_context(s), ensure_ascii=False, separators=(",", ":"))


def _run_tool(s: dict, name: str, args: dict) -> dict:
    if name == "set_loan":
        if not s["merchant"]["eligible"]:
            return {"error": "merchant not eligible"}
        if args.get("purpose"):
            s["purpose"] = args["purpose"]
        freq = args.get("frequency") if args.get("frequency") in calc.FREQS else None
        old_freq = (s.get("quote") or {}).get("freq")
        capped = rules.set_quote(s, int(args.get("amount") or 0), int(args.get("tenure_days") or 180), freq)
        if s["stage"] == "purpose" or (freq and freq != old_freq and s["stage"] in ("details", "kfs")):
            s["stage"] = "amount"  # new terms: re-confirm the amount before details and KFS
        q = s["quote"]
        out = {k: q[k] for k in ("amount", "freq", "tenure_days", "months", "periods", "instalment", "pct", "fee",
                                 "net", "total", "apr")}
        if capped:
            out["note"] = f"capped to limit {s['merchant']['limit']}"
        return out
    if name == "search_kfs":
        hits = [{"id": h["id"], "text": h["text"]} for h in rag.search(args.get("query", "")) if h["score"] >= 1.0]
        if hits and s.get("quote"):
            hits[0]["this_loan"] = {k: s["quote"][k] for k in ("freq", "instalment", "fee", "net", "total", "interest",
                                                               "apr")}
        return {"clauses": hits} if hits else {"clauses": [], "note": "no matching clause"}
    if name == "advance_stage":
        to, cur = args.get("to"), s["stage"]
        if to not in ORDER or cur not in ORDER or ORDER.index(to) <= ORDER.index(cur):
            return {"ok": False, "stage": cur}
        if not s.get("quote"):
            return {"ok": False, "reason": "call set_loan first"}
        if ORDER.index(to) - ORDER.index(cur) > 1:
            return {"ok": False, "reason": f"finish stage '{cur}' first"}
        s["stage"] = to
        return {"ok": True, "stage": to}
    if name == "simulate_prepayment":
        if not s.get("quote"):
            return {"error": "no loan set yet"}
        s["_prepay_reply"] = rules.apply_prepay(s, args.get("kind", "part"), int(args.get("extra_amount") or 0),
                                                int(args.get("after_days") or 0), args.get("mode") or "tenure")
        return s.get("prepay_plan") or {"note": "not allowed", "explanation": s["_prepay_reply"]}
    if name == "request_human":
        s["handoff"] = True
        return {"ok": True, "callback_minutes": 10}
    return {"error": "unknown tool"}


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set:
    text = re.sub(r"\[C\d+\]", " ", text).translate(rules.DEV_DIGITS)
    out = set()
    for m in _NUM.findall(text):
        try:
            out.add(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def _ungrounded(reply: str, evidence: str) -> list:
    allowed = _numbers(evidence)
    return [n for n in _numbers(reply) if n >= 10 and not any(abs(n - a) <= max(1, a * 0.005) for a in allowed)]


class RateLimited(Exception):
    pass


def _post(model: str, messages: list) -> dict:
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"
    body = {"model": model, "messages": messages, "tools": TOOLS, "tool_choice": "auto", "temperature": 0.3,
            "max_tokens": MAX_TOKENS}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    for attempt in range(3):  # unstable networks reset connections now and then: retry before falling back
        try:
            r = httpx.post(f"{BASE_URL}/chat/completions", headers=headers, timeout=TIMEOUT, verify=_VERIFY, json=body)
            break
        except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError, httpx.WriteError):
            if attempt == 2:
                raise
    if r.status_code == 429:
        raise RateLimited(f"{model} rate-limited")
    if r.status_code >= 400:
        raise RuntimeError(f"{model} HTTP {r.status_code}: {r.text[:200]}")
    return r.json()


def _chat(messages: list, used: dict) -> dict:
    """Calls the primary model; on rate limit switches to the fallback model for the rest of the turn."""
    current = used.get("model") or MODEL
    other = FALLBACK_MODEL if current == MODEL else MODEL
    models = [current] + ([other] if FALLBACK_MODEL and other else [])
    last = None
    for model in models:
        try:
            data = _post(model, messages)
            used["model"] = model
            u = data.get("usage") or {}
            used["tokens"] = used.get("tokens", 0) + int(u.get("total_tokens") or 0)
            used["calls"] = used.get("calls", 0) + 1
            return data["choices"][0]["message"]
        except RateLimited as e:
            last = e
    raise last


def respond(s: dict, text: str) -> tuple[str, list]:
    """Returns (reply, trace). Raises on failure so the caller can fall back."""
    snapshot = {k: s.get(k) for k in ("stage", "quote", "purpose", "handoff", "prepay", "prepay_plan")}
    messages = [{"role": "system", "content": _system(s)}] + s["history"][-6:] + [{"role": "user", "content": text}]
    evidence = messages[0]["content"] + " " + text + " " + json.dumps(rag.KFS, ensure_ascii=False)
    trace, used = [], {}
    try:
        for attempt in range(2):
            for _ in range(4):
                msg = _chat(messages, used)
                calls = msg.get("tool_calls") or []
                if not calls:
                    break
                messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
                for c in calls:
                    name = c["function"]["name"]
                    try:
                        args = json.loads(c["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    result = _run_tool(s, name, args)
                    trace.append({"tool": name, "args": args, "result": result})
                    res_txt = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
                    evidence += " " + res_txt
                    messages.append({"role": "tool", "tool_call_id": c["id"], "content": res_txt})
            reply = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.S).strip()
            if not reply:
                raise RuntimeError("empty LLM reply")
            bad = _ungrounded(reply, evidence)
            if not bad:
                cited = list(dict.fromkeys(re.findall(r"\[(C\d+)\]", reply)))
                if not cited:  # model used the KFS but forgot the tag: cite the clause it retrieved
                    cited = [t["result"]["clauses"][0]["id"] for t in trace
                             if t.get("tool") == "search_kfs" and t["result"].get("clauses")][:1]
                if s.get("_prepay_reply"):
                    # extra-payment maths: exact planner result in approved wording
                    reply = s.pop("_prepay_reply")
                    trace.append({"guardrail": "prepayment answer uses exact planner result + approved wording"})
                elif s["stage"] == "kfs" and snapshot["stage"] == "details":
                    # the key-terms summary is regulated disclosure: always the approved, cited version
                    reply = rules.say(s, "kfs")
                    trace.append({"guardrail": "key-terms summary uses lender-approved wording"})
                elif cited and s["merchant"]["eligible"]:
                    # the LLM chose the clause; the merchant hears the approved, pre-translated wording of it
                    reply = " ".join(rules.plain(s, c) for c in cited[:2] if c in rules.PLAIN[s["lang"]])
                    if s["stage"] == "kfs":
                        reply += rules.say(s, "more_q")
                    trace.append({"guardrail": f"policy answer uses lender-approved wording for {cited[:2]}"})
                trace.append({"model": used.get("model"), "llm_calls": used.get("calls"), "tokens": used.get("tokens")})
                return reply, trace
            trace.append({"guardrail": "ungrounded numbers", "numbers": bad, "attempt": attempt + 1})
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": (
                f"[SYSTEM CHECK] These numbers are not in CONTEXT or tool results: {bad}. "
                "Rewrite using only those figures (call set_loan if needed). Same language.")})
        raise RuntimeError(f"guardrail failed: {bad}")
    except Exception:
        s.update(snapshot)  # undo any state change from the failed turn
        s.pop("_prepay_reply", None)
        raise
