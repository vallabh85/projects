"""Deterministic metadata extraction and optional multilingual pair scoring."""

from functools import lru_cache

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from .retrieval import passage

RANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
RANKER_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
STATES = {
    "Telangana": ("telangana", "तेलंगाना", "తెలంగాణ"),
    "Maharashtra": ("maharashtra", "महाराष्ट्र", "మహారాష్ట్ర"),
}
TOPICS = {
    "education": ("scholarship", "college", "tuition", "छात्रवृत्ति", "कॉलेज",
                  "स्कूल", "स्कॉलरशिप", "కళాశాల", "ఉపకార వేతనం", "స్కాలర్"),
    "agriculture": ("farmer", "agricultur", "किसान", "खेती", "రైతు", "సాగు"),
    "energy": ("electric", "power bill", "बिजली", "కరెంటు", "విద్యుత్"),
    "health": ("hospital", "treatment", "इलाज", "अस्पताल", "చికిత్స", "ఆసుపత్రి"),
}


def unique_match(text: str, groups: dict) -> str | None:
    """Leave ambiguous fields unset instead of dropping plausible results."""
    matches = [k for k, words in groups.items() if any(w in text.lower() for w in words)]
    return matches[0] if len(matches) == 1 else None


def filtered(query: str, hits: list[dict], state: str | None = None,
             topic: str | None = None) -> list[dict]:
    """Use explicit geography and topic. Social identity is never a topic."""
    state = state or unique_match(query, STATES)
    topic = topic or unique_match(query, TOPICS)
    return [h for h in hits if (not state or not h["states"] or state in h["states"])
            and (not topic or topic in h["categories"])]


@lru_cache(maxsize=1)
def pair_model() -> tuple:
    """Load only when reranking is requested."""
    return (AutoTokenizer.from_pretrained(RANKER, revision=RANKER_REVISION),
            AutoModelForSequenceClassification.from_pretrained(
                RANKER, revision=RANKER_REVISION, use_safetensors=True
            ).eval())


@torch.inference_mode()
def rerank(query: str, hits: list[dict]) -> list[dict]:
    """Rescore the leading twelve passages and preserve the remaining order."""
    if not hits:
        return []
    tokenizer, model = pair_model()
    pool = hits[:12]
    inputs = tokenizer([query] * len(pool), [passage(h) for h in pool],
                       padding=True, truncation=True, max_length=512, return_tensors="pt")
    logits = model(**inputs).logits.view(-1).tolist()
    if len(logits) != len(pool):
        raise ValueError("Expected one relevance logit per pair")
    paired = [dict(h, logit=s) for h, s in zip(pool, logits)]
    return sorted(paired, key=lambda h: -h["logit"]) + hits[len(pool):]


def distinct(hits: list[dict]) -> list[dict]:
    """Rank schemes by their first occurrence so duplicates cannot crowd out recall."""
    first = {}
    for hit in hits:
        first.setdefault(hit["scheme_id"], hit)
    return list(first.values())
