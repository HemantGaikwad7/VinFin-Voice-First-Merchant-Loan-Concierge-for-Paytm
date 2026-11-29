"""Tiny multilingual BM25 retriever over KFS clauses. Pure Python, no paid vector DB."""
import json
import math
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
KFS = json.loads((DATA / "kfs.json").read_text(encoding="utf-8"))
CLAUSES = {c["id"]: c for c in KFS["clauses"]}

_SPLIT = re.compile(r"[\s,.!?।;:()\"'“”‘’/\-–—₹]+")


def normalize(text: str) -> str:
    text = text.lower()
    text = text.replace("़", "")          # nukta: ज़ -> ज
    text = text.replace("ँ", "ं")    # chandrabindu -> anusvara
    return text


def tokenize(text: str) -> list[str]:
    return [t for t in _SPLIT.split(normalize(text)) if t]


def _doc_tokens(c: dict) -> list[str]:
    toks = tokenize(c["title"] + " " + c["text"])
    for kw in c["keywords"]:
        # keywords are weighted 3x: they carry the Hindi/Marathi/Hinglish vocabulary
        toks += tokenize(kw) * 3
    return toks


_DOCS = {cid: _doc_tokens(c) for cid, c in CLAUSES.items()}
_AVGDL = sum(len(d) for d in _DOCS.values()) / len(_DOCS)
_STOP = set(tokenize(
    "the a an is to of and or for in on my me i what how if will be "
    "है हैं का की के को में से तो क्या मैं मेरा मेरी आप आपका यह वो भी "
    "आहे का की ला ने मी माझे तुम्ही हे ते पण "
    "hai ka ki ke ko me se to kya main mera aap bhi "
    "kitna kitni kitne कितना कितनी कितने किती how much many "
    "होगा होगी hoga hogi होईल होतील sakta sakti सकता सकती शकतो "
    "loan लोन कर्ज"
))


def _match(q: str, d: str) -> bool:
    if q == d:
        return True
    # light stemming for inflected Hindi/Marathi words (कटेगा/कटेंगे, मिलेगा/मिलेंगे)
    return len(q) >= 4 and len(d) >= 4 and (q.startswith(d[:4]) and d.startswith(q[:4])) and abs(len(q) - len(d)) <= 3


def search(query: str, k: int = 2, k1: float = 1.4, b: float = 0.75) -> list[dict]:
    q_toks = [t for t in tokenize(query) if t not in _STOP]
    if not q_toks:
        return []
    n = len(_DOCS)
    scores = {}
    for cid, doc in _DOCS.items():
        s = 0.0
        for qt in set(q_toks):
            tf = sum(1 for dt in doc if _match(qt, dt))
            if not tf:
                continue
            df = sum(1 for d in _DOCS.values() if any(_match(qt, dt) for dt in d))
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            s += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(doc) / _AVGDL))
        if s > 0:
            scores[cid] = s
    ranked = sorted(scores.items(), key=lambda x: -x[1])[:k]
    return [{"id": cid, "score": round(s, 2), "title": CLAUSES[cid]["title"], "text": CLAUSES[cid]["text"]}
            for cid, s in ranked]
