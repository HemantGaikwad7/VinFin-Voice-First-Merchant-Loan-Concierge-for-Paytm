# VaniFin — Voice-First Merchant Loan Concierge for Paytm

**Track 2: AI-Powered Financial Journeys** · Paytm Build for India AI Hackathon, Mumbai Edition

> Make merchant lending simpler, faster and more human: a shopkeeper hears about the offer, understands it and accepts it in their own language, with every claim backed by the actual loan terms.

---

## 1. The Idea in One Line

VaniFin turns Paytm's pre-approved merchant loan into a **conversation in the merchant's language**. The offer reaches them on the Soundbox or WhatsApp. Their data is already filled in. The Key Fact Statement (KFS) is **spoken in plain language with clause citations**. If they are rejected, they get a reason and a path to approval.

---

## 2. The Problem

Paytm's merchant loans are already pre-approved and mostly digital. Typing is **not** the bottleneck. These are:

| Pain point | What happens today |
|---|---|
| **Discovery** | The offer is a banner in an app that many shopkeepers open only to check payments. |
| **Comprehension** | APR, tenure, processing fee and daily deduction appear as numbers and sliders, not as "what this means for my shop". |
| **Language** | The KFS and agreement are mostly in English. Merchants accept without reading or ask a relative, which stalls the journey. |
| **Trust** | Fear of hidden charges and "what if I have a bad sales day" leads to drop-off at the consent step. |
| **Dead ends** | Ineligible merchants see a generic message and never come back. |

---

## 3. The Solution: Journey Walkthrough

```
 ┌───────────┐   ┌────────────┐   ┌────────────┐   ┌────────────┐   ┌──────────┐   ┌────────────┐
 │ 1.Nudge   │──▶│ 2.Purpose  │──▶│ 3.Confirm  │──▶│ 4.Audio KFS│──▶│ 5.Consent│──▶│ 6.Post-loan│
 │ Soundbox/ │   │ "Diwali    │   │ pre-filled │   │ plain-lang │   │ OTP +    │   │ weekly     │
 │ WhatsApp  │   │  stock"    │   │ details    │   │ + citations│   │ voice ack│   │ voice recap│
 └───────────┘   └────────────┘   └────────────┘   └────────────┘   └──────────┘   └────────────┘
                                                                         │
                                                       not eligible ─────▶ Rejection Coach
```

1. **Proactive nudge.** Based on UPI sales, the Soundbox or a WhatsApp voice note says: *"Aapki is mahine ki sale ke hisaab se ₹50,000 tak ka loan mil sakta hai. Jaanna hai?"*
2. **Purpose-led amount.** The merchant says what the money is for (*"Diwali ke liye stock lena hai"*). VaniFin suggests an amount and explains repayment in terms of the merchant's own sales: *"Roz approx ₹420 katega — aapki daily sale ka ~6%."*
3. **Confirm, don't dictate.** KYC, bank and business details are **pre-filled** from Paytm or Account Aggregator data. Voice only confirms: *"Bank account SBI wala hi rahega?"*
4. **Audio KFS.** A 15–30 second spoken summary covers total cost, daily deduction, late fee and prepayment, and each statement links to its KFS clause. Free-form questions (*"Agar ek din sale nahi hui toh?"*) get cited answers.
5. **Consent.** The regulatory OTP e-sign and e-mandate stay unchanged. A recorded verbal acknowledgement (*"haan, samajh gaya"*) is added as proof of understanding.
6. **After the loan.** A weekly voice recap: *"₹12,600 chuka diya, 18 din baaki."*
7. **Rejection Coach.** A plain-language reason and a concrete next step (*"Sale 30 din consistent rahi toh ₹30k offer mil sakta hai"*), with an automatic re-nudge when the merchant becomes eligible.

---

## 4. Today vs VaniFin

| Stage | Today | With VaniFin | Track goal |
|---|---|---|---|
| Discovery | Banner in app | Soundbox / WhatsApp voice nudge | Less friction |
| Amount & tenure | Sliders and EMI numbers | Purpose-led, explained in daily-sales terms | Less complexity |
| Data entry | Mostly pre-filled | Pre-filled; voice confirms only | Small gain (not oversold) |
| Terms (KFS) | English document, scrolled past | Spoken summary in vernacular with clause citations and Q&A | **Confidence** |
| Consent | Checkbox + OTP | Checkbox + OTP + recorded verbal acknowledgement | Confidence + audit trail |
| Rejection | Generic "not eligible" | Reason, improvement plan, re-nudge | Turns dead ends into future conversions |
| Repayment | Deductions noticed in settlements | Weekly voice progress update | Trust, repeat borrowing |

---

## 5. Benefits

### For the merchant
- **Hears about the offer** on devices they already use, without searching the app.
- **Understands the loan** in their own language and in terms of their own sales.
- **Gets answers immediately** without calling customer care or asking someone else.
- **Knows what to do next** when not eligible.

### For Paytm and lending partners
- **Higher conversion** of pre-approved offers, especially at the consent step where doubt causes drop-off.
- **Compliance:** RBI requires the KFS to be in a language the borrower understands. VaniFin delivers it with an auditable record.
- **Fewer disputes and complaints:** merchants who understood the daily deduction are less likely to contest it.
- **Better repeat borrowing** through post-loan engagement and a re-engagement funnel for rejected merchants.
- **Lower support cost:** routine "what does this mean" calls are handled by the assistant.

### What VaniFin does **not** change
- **Credit decisions.** Underwriting stays with the lending partner. VaniFin converts and retains approved merchants; it does not approve more.
- **Mandatory steps.** OTP e-sign, e-mandate and regulated KYC remain. VaniFin explains them rather than replacing them.

---

## 6. Tech Stack

| Layer | Choice | Why |
|---|---|---|
| **Frontend** | Next.js + Tailwind | Split-screen demo: conversation on one side, live form and KFS citations on the other |
| **Real-time transport** | WebSockets (FastAPI) | Streams audio in and partial transcripts and tokens out for conversational latency |
| **Speech-to-text** | Sarvam AI (Indic STT), Whisper as fallback | Handles code-mixed Hinglish, Marathi and Tamil |
| **Text-to-speech** | Sarvam AI (Indic TTS) | Natural vernacular voices |
| **LLM orchestration** | Claude Sonnet 5.5 with tool calling (any tool-calling LLM can be swapped in) | Structured actions: `get_offer`, `confirm_field`, `explain_clause`, `simulate_repayment` |
| **RAG** | Hybrid search: BM25 + embeddings in **pgvector** | Exact clause retrieval from KFS and agreement documents; answers must cite a clause ID |
| **Backend API** | FastAPI (Python) | Async, simple, well suited to AI pipelines |
| **Database** | PostgreSQL (+ pgvector) | Merchants, offers, sessions, consent logs, KFS chunks |
| **Cache / session state** | Redis | Conversation state, rate limits, hot offer data |
| **Repayment calculator** | Deterministic Python service | **All numbers come from code, not the LLM**, so amounts are never invented |
| **Channels** | Web app (demo), WhatsApp Business API, simulated Soundbox (audio player) | Reaches merchants where they already are |
| **Integrations (mocked for hackathon)** | Paytm merchant data, Account Aggregator, DigiLocker, partner NBFC offer API, e-sign / e-mandate | Real rails exist; mocked with realistic sample data for the demo |
| **Observability** | Structured logs + LangFuse (or similar) | Trace every turn: transcript, tool calls, cited clauses, latency |
| **Deployment** | Docker; any cloud (stateless API, horizontally scalable) | Simple to run on-site and to scale later |

### 6a. What the hackathon build uses (all free)

The table above is the production target. The working prototype in [app/](app/) uses free equivalents behind the same interfaces:

| Production target | Hackathon build (free) |
|---|---|
| Sarvam STT / TTS | Browser **Web Speech API** (hi-IN, mr-IN, en-IN) in Chrome/Edge |
| Paid LLM | Any **OpenAI-compatible free tier**: Groq, Google Gemini, or local **Ollama**, plus an **offline rule engine** that needs no key |
| BM25 + pgvector | Pure-Python **multilingual BM25** over KFS clauses |
| PostgreSQL + Redis | **SQLite** (consent and quiz logs) + in-memory sessions |
| Next.js | Plain **HTML/JS** served by FastAPI (no build step, fewer things to break on stage) |
| WhatsApp / Soundbox | Simulated Soundbox nudge in the web app |

---

## 7. Architecture

```mermaid
flowchart LR
    subgraph Channels
        SB[Soundbox<br/>simulated]
        WA[WhatsApp<br/>Business API]
        WEB[Next.js Web App<br/>split-screen]
    end

    subgraph Gateway
        WS[FastAPI<br/>WebSocket Gateway]
    end

    subgraph Voice
        STT[Sarvam STT<br/>Whisper fallback]
        TTS[Sarvam TTS]
    end

    subgraph Brain["Conversation Orchestrator"]
        LLM[LLM with Tool Calling]
        GR[Guardrails<br/>citation check · PII mask · no-advice rules]
    end

    subgraph Tools
        OFFER[Offer Service]
        CALC[Repayment Calculator<br/>deterministic]
        RAG[KFS RAG<br/>BM25 + pgvector]
        PROF[Merchant Profile<br/>pre-fill]
        CONSENT[Consent Logger]
        COACH[Rejection Coach]
    end

    subgraph Data
        PG[(PostgreSQL + pgvector)]
        RD[(Redis)]
    end

    subgraph External["External rails (mocked)"]
        PAYTM[Paytm Merchant Data]
        AA[Account Aggregator / DigiLocker]
        NBFC[Partner NBFC Offer API]
        ESIGN[e-Sign / e-Mandate]
    end

    SB & WA & WEB <--> WS
    WS --> STT --> LLM
    LLM --> TTS --> WS
    LLM <--> GR
    LLM <--> OFFER & CALC & RAG & PROF & CONSENT & COACH
    OFFER --> NBFC
    PROF --> PAYTM & AA
    CONSENT --> ESIGN
    RAG & CONSENT & PROF --> PG
    WS & LLM --> RD
```

### Request flow (one conversational turn)

1. The merchant speaks. Audio chunks stream over WebSocket to the gateway.
2. **STT** returns a streaming transcript with language detection (e.g. `hi-en` code-mixed).
3. The **orchestrator** sends the transcript, session state from Redis and the tool list to the LLM.
4. The LLM calls tools. For example, `simulate_repayment(amount=50000, tenure_days=180)` goes to the **deterministic calculator**, and `explain_clause("late fee")` goes to the **RAG** service, which returns clause text and ID.
5. **Guardrails** check the response: every money figure must come from a tool result, every policy statement must carry a clause ID, PII is masked in logs, and the response is blocked or regenerated if it fails.
6. The response streams to **TTS** and back to the client. At the same time the UI updates form fields and highlights the cited KFS clause.
7. Consent events (verbal acknowledgement audio, transcript, timestamp, KFS version hash) are written to the **consent log**.

### Key design principles

- **Numbers from code, words from the LLM.** The LLM never computes or invents a rupee amount.
- **Every policy statement must cite a clause.** If retrieval finds no supporting clause, the assistant says it doesn't know and offers a human callback.
- **Pre-fill first, voice second.** Voice is used to explain and confirm, not to dictate PAN or account numbers.
- **Regulated steps stay regulated.** OTP e-sign, e-mandate and KYC go through the lender's licensed rails.
- **Human handoff** is available at any point (*"Kisi se baat karni hai"*).

---

## 8. Scalability

| Dimension | Approach | Real constraint |
|---|---|---|
| **Traffic** | Stateless FastAPI behind a load balancer; session state in Redis; managed STT/TTS/LLM APIs | Third-party API rate limits, handled with queuing and provider fallback |
| **Languages** | Language is a config setting plus an evaluation set per language | Dialects, noisy shops and low-end mics need per-language testing |
| **New products** | New offer schema + index the new KFS for RAG; tool set reused | Legal sign-off per partner on approved assistant wording |
| **Cost** | AI cost per completed journey is small next to what a lender spends to acquire one borrower; cache common explanations | TTS minutes are the largest variable cost; pre-generate standard KFS summaries |
| **Distribution** | Embedded in Paytm's merchant base (Soundbox + app) | Independent of tech; depends on partnership |

---

## 9. Hackathon Scope (MVP)

**Build:**
- Web split-screen demo in Hindi/Hinglish (+ one more language if time permits)
- Simulated Soundbox nudge (audio clip and button)
- Mock merchant profile and pre-approved offer
- Deterministic repayment calculator
- RAG over one sample KFS with clause-cited answers
- Audio KFS summary + free-form Q&A
- Consent log view
- Rejection Coach for one ineligible merchant profile

**Mock:** Paytm data, NBFC API, Account Aggregator, e-sign/e-mandate.

**Skip:** real KYC, real disbursal, production security hardening.

---

## 10. Demo Plan and Success Metrics

**A/B on stage (same loan, two ways):**
1. **Today's flow:** an English KFS screen. Ask a volunteer three questions afterwards: total repayment, daily deduction, what happens on a zero-sales day.
2. **VaniFin flow:** the voice journey in Hindi or Marathi, then the same three questions.

**Measure and show:**
- Time to decision
- Questions answered correctly out of 3
- "Would you accept this loan?" (yes/no)

**Production KPIs:** offer-to-acceptance conversion, consent-step drop-off, post-disbursal disputes and complaints, repeat-loan rate, re-activation of rejected merchants.

---

## 11. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| LLM states wrong terms | Clause-citation guardrail; numbers only from the calculator; refuse when unsupported |
| STT mishears in noisy shops | Confirm-back on every critical value; tap-to-correct UI; never collect IDs by voice |
| Voice spoofing / deepfake consent | Verbal acknowledgement supplements the OTP e-sign and never replaces it |
| Mis-selling perception | No push to borrow more than needed; purpose-led amount; easy "not now" |
| Data privacy | Consent-based data access (Account Aggregator), PII masking in logs, minimal retention |
| Latency | Streaming STT and TTS, partial responses, cached standard explanations |

---

*VaniFin: making merchant lending human again, one conversation at a time.*
