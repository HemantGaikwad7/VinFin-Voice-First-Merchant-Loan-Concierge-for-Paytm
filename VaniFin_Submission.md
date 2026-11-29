# VaniFin — Submission Answers

## Project Title
**VaniFin — Voice-First Vernacular Merchant Loan Concierge**

## Description and Problem Solved
Paytm merchants get pre-approved loans, but many drop off because they miss the offer, can't understand the English loan terms, or don't trust hidden charges. VaniFin turns the loan into a voice conversation in Hindi, Marathi or English. The Soundbox announces the offer, the application fills itself from what the merchant says, and the Key Fact Statement is read aloud in plain language with each point linked to its clause. Merchants can choose daily or monthly EMI repayment, ask questions any time, see savings from extra payments, and sign with OTP plus a recorded verbal acknowledgement. Rejected merchants get the reason and a plan to qualify.

## Technology Stack
- **Frontend:** HTML, CSS, JavaScript
- **Backend:** Python, FastAPI, Uvicorn
- **Database:** SQLite (consent audit log, A/B results); JSON files for merchant and KFS data
- **APIs:** Groq API (LLM), browser Web Speech API (speech-to-text, text-to-speech), own REST API
- **Cloud:** Groq Cloud (free tier) for the models; the app runs locally
- **Mocked for demo:** merchant data, lender, KYC, e-sign, e-mandate, Soundbox

## AI/ML Tools and Models
- **LLMs on Groq:** qwen/qwen3.8-27b (primary), openai/gpt-oss-120b (fallback), using tool calling
- **Speech:** browser Web Speech API pre-trained models (Google in Chrome, Microsoft in Edge) for hi-IN, mr-IN, en-IN
- **Retrieval:** custom BM25 search over KFS clauses
- **Guardrails:** all amounts from a deterministic loan calculator; regulated answers use approved wording; offline rule engine as fallback
- No models trained or fine-tuned; all pre-trained
