# VaniFin — Voice-First Merchant Loan Concierge (Hackathon build)

🎥 **Video Demo:** [Watch VaniFin in Action](https://www.youtube.com/watch?v=mC31WC1TyMM)

Track 2 · AI-Powered Financial Journeys. **Every tool used is free.**

A shopkeeper hears about the loan on the Soundbox, talks in Hindi, Marathi or English, sees the application fill itself, hears the Key Fact Statement (KFS) in plain language with clause citations, and e-signs with OTP. Rejected merchants get a reason and a plan.

---

## Run it (2 minutes)

**Needs:** Python 3.10+ and **Chrome or Edge** (for free in-browser voice).

```bat
cd app
run.bat
```

Open **http://localhost:8000**. The first run creates `.venv` and installs 4 packages.

Manual alternative:

```bat
cd app
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd backend
..\.venv\Scripts\python -m uvicorn main:app --port 8000
```

### Offline vs AI engine

| Engine | Needs | What it does |
|---|---|---|
| **Offline** (default) | Nothing | Rule engine plus multilingual BM25 retrieval over the KFS. Fully deterministic, so it's a safe fallback on stage |
| **AI** | A free LLM key in `app/.env` | LLM with tool calling (`set_loan`, `search_kfs`, `advance_stage`, `request_human`) and guardrails. Falls back to Offline automatically on any error |

To enable AI, copy `.env.example` to `.env` and fill in **one** free option:
- **Groq** free tier: key from console.groq.com
- **Google Gemini** free tier: key from aistudio.google.com
- **Ollama**: local and fully offline, no key

Restart the server; the **AI** toggle in the header becomes active.

---

## Demo script (≈ 4 minutes)

1. **Soundbox nudge:** select *Sunita Sharma*, language *हिंदी*, click **▶ Play nudge**.
2. **Conversation:** tap the mic (or type):
   - "दिवाली के लिए स्टॉक लेना है" → the loan card fills, and the meter shows the share of daily sales
   - "40 हज़ार, 9 महीने" → capped at her ₹30,000 limit, recalculated live
   - "roz wala sasta padega ya mahine wala?" → compares daily vs monthly EMI (total interest for each) [C2][C4]
   - "monthly EMI चाहिए" (or click **Monthly EMI** in the Loan card) → EMI per month, auto-debit; "रोज़ वाला ठीक है" switches back
   - The **Lender** block in the Loan card shows who is lending (fictional NBFC) and that Paytm is the LSP; the key terms start by naming the lender [C10]
   - "हाँ चलेगा" → "हाँ सब सही है" → **audio KFS** with clause chips that highlight the KFS on the right
   - "अगर किसी दिन सेल नहीं हुई तो?" → cited answer [C5]
   - "समझ गया" → consent card shows the recorded verbal acknowledgement
3. **Extra payments and early closure** (any time after the loan is set, before or after signing):
   - "3 महीने बाद 10 हज़ार extra जमा करूँ तो?" → no charge [C6]; loan ends N days sooner and ₹X interest is saved
   - "...लेकिन रोज़ की कटौती कम करनी है" → daily deduction drops instead (e.g. ₹295 → ₹208)
   - "3 महीने बाद पूरा लोन बंद करूँ तो?" → pay-off amount, 2% + GST charge, interest saved, **net** saving
   - "char mahine baad pura khatam kar du?" → shows that closing late *costs more than it saves* and recommends a free extra payment instead
   - The **Repayment schedule** card shows the original vs new plan by month, a full daily schedule and a CSV download. The controls (Pay extra / Close early, amount, timing slider) also work by touch.
4. **e-Sign:** OTP `123456` → loan accepted → **▶ Weekly voice recap**.
5. **Rejection Coach:** switch to *Arjun Nair*. Ask "मुझे लोन क्यों नहीं मिला?" and "कब तक मिल सकता है?"
6. **Marathi:** switch to *Ramesh Patil* (Pune, Marathi). Use Edge for a Marathi voice.
7. **A/B proof:** have one volunteer use **Today's flow ↗** (English KFS) and another use VaniFin, then take the **3-question check**. **Dashboard ↗** compares accuracy and time, and shows the consent audit log.
8. **Under the hood:** in AI mode, expand *tool calls & guardrails* to show each tool call and any guardrail retry.

---

## Architecture

```
Browser (Chrome/Edge)                       FastAPI backend (Python)
┌──────────────────────────────┐            ┌──────────────────────────────────────────┐
│ Web Speech API  STT + TTS    │  JSON/HTTP │ main.py     sessions, consent, quiz, API │
│ (free, hi-IN / mr-IN / en-IN)│ ─────────▶ │ llm.py      LLM tool calling + guardrails│──▶ Groq / Gemini / Ollama
│ Split screen: chat | form    │ ◀───────── │ rules.py    offline engine + fallback    │    (free, OpenAI-compatible)
│ KFS clause highlighting      │            │ rag.py      multilingual BM25 over KFS   │
└──────────────────────────────┘            │ calculator  ALL rupee numbers (no LLM)   │
                                            │ store.py    SQLite consent + quiz log    │
                                            └──────────────────────────────────────────┘
```

**Guardrails**
- **Numbers from code, words from the LLM.** Every number in an AI reply must appear in context or a tool result. Otherwise the model gets one retry, and then the offline engine answers.
- **Cited answers.** Policy answers come from `search_kfs` and carry a clause tag like `[C5]`.
- **Stage machine.** The LLM can't skip to consent before the terms are explained.
- **No sensitive data by voice.** Details are pre-filled; the OTP is typed on screen.
- **Audit log.** Each consent stores the verbal acknowledgement, the exact quote, and the KFS version and hash.

## Project layout

```
app/
├── backend/
│   ├── main.py         API + static hosting
│   ├── llm.py          LLM orchestrator (tools, guardrails, fallback)
│   ├── rules.py        offline engine: intents, Hindi/Marathi number parsing, journey
│   ├── rag.py          BM25 retrieval over KFS clauses (Devanagari-aware)
│   ├── calculator.py   loan maths: daily instalment, fee, APR (IRR)
│   ├── i18n.py         Hindi / Marathi / English templates and plain-language clause answers
│   └── store.py        SQLite
├── data/
│   ├── merchants.json  3 mock merchants (2 eligible, 1 rejected)
│   └── kfs.json        Key Fact Statement clauses + multilingual keywords
├── frontend/           index.html, app.js, styles.css, legacy.html, quiz.html, dashboard.html
├── .env.example
├── requirements.txt
└── run.bat
```

## Notes and limits
- All data is **mock**: merchants, lender ("Sahyog Finance Ltd." is fictional) and OTP. No real KYC, e-sign or disbursal.
- Browser speech recognition in Chrome/Edge uses the browser vendor's cloud service, so it needs internet. Typing always works.
- Marathi text-to-speech voices come with **Edge**. Chrome falls back to a Hindi voice.
- Sessions are kept in memory; restarting the server clears them. The consent and quiz logs persist in `data/vanifin.db`.
