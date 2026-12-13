"""Evidence-first answers. No language model is allowed to invent a scheme fact."""

import json
import logging

from .config import Settings
from .language import Language, Plan, detect, extract, structured
from .ranking import STATES, TOPICS, distinct, filtered, rerank, unique_match
from .retrieval import Retriever

# Telangana Socio Economic Outlook 2026, section 5.8.2 (see source URL in seed).
ALIASES = {"tg-rythu-bima": "Farmers Group Life Insurance Scheme"}
PORTAL = "https://www.myscheme.gov.in/"
COPY = {
    "en": {
        "unsure": "I'm not sure. Please check the official myScheme portal.",
        "notice": "Information only. Partial records cannot establish eligibility. "
                  "Verify all conditions, documents and current rules on the official portal.",
        "eligibility": "One listed condition", "benefits": "Listed benefit",
        "documents_needed": "Document mentioned", "missing": "Document list unavailable.",
        "why": "Possible match based on the listed scope and your search. Check this condition.",
        "age": "Your stated age falls outside the quoted range. Check with the department.",
    },
    "hi": {
        "unsure": "मुझे पक्का नहीं पता। कृपया आधिकारिक myScheme पोर्टल देखें।",
        "notice": "केवल जानकारी के लिए। विवरण अधूरा है। पात्रता, दस्तावेज़ और नियम आधिकारिक पोर्टल पर जाँचें।",
        "eligibility": "एक शर्त", "benefits": "लाभ", "documents_needed": "बताया गया दस्तावेज़",
        "missing": "दस्तावेज़ों की सूची उपलब्ध नहीं है।",
        "why": "खोज और योजना के दायरे के आधार पर संभावित मेल। यह शर्त जाँचें।",
        "age": "आपकी बताई उम्र दी गई सीमा से बाहर है। विभाग से जाँचें।",
    },
    "te": {
        "unsure": "నాకు ఖచ్చితంగా తెలియదు. అధికారిక myScheme పోర్టల్ చూడండి.",
        "notice": "సమాచారం కోసం మాత్రమే. వివరాలు అసంపూర్ణం. అర్హత, పత్రాలు, నిబంధనలు అధికారిక పోర్టల్‌లో తనిఖీ చేయండి.",
        "eligibility": "ఒక అర్హత షరతు", "benefits": "ప్రయోజనం",
        "documents_needed": "పేర్కొన్న పత్రం", "missing": "పత్రాల జాబితా అందుబాటులో లేదు.",
        "why": "మీ శోధనకు, పథకం పరిధికి సరిపోవచ్చు. ఈ షరతు చూడండి.",
        "age": "మీరు పేర్కొన్న వయస్సు ఈ పరిధిలో లేదు. శాఖను సంప్రదించండి.",
    },
}


class Assistant:
    """Serve the same local pipeline from the API and browser."""

    def __init__(self, cfg: Settings, engine: Retriever) -> None:
        self.cfg, self.engine = cfg, engine
        self.translations = json.loads(
            (cfg.data_dir / "translation.json").read_text(encoding="utf8")
        )
        self.by_scheme = {}
        for row in engine.rows:
            self.by_scheme.setdefault(row["scheme_id"], []).append(row)

    def card(self, hit: dict, lang: Language, age: int | None, first: str) -> dict:
        """Bind every displayed claim to a real chunk with its original quote."""
        copy = COPY[lang]
        claims = []
        warning = ""
        rows = self.by_scheme[hit["scheme_id"]]
        for row in sorted(rows, key=lambda r: r["section"] != first):
            quote = row["text"]
            translation = self.translations.get(quote, {}).get(lang, quote)
            if (row["section"] == "eligibility" and age is not None
                    and quote == "landholding farmers aged 18 to 59 years"
                    and not 18 <= age <= 59):
                warning = copy["age"]
            claims.append({
                "section": row["section"], "label": copy[row["section"]],
                "text": translation, "quote": quote, "chunk_id": row["chunk_id"],
                "locators": row.get("locators", []),
                "url": row["source_url"], "collected": row["date_scraped"],
            })
        if warning:
            evidence = next(c for c in claims if c["section"] == "eligibility"
                            and c["quote"] == "landholding farmers aged 18 to 59 years")
            warning += " [" + evidence["chunk_id"][:8] + "]"
        missing = not any(c["section"] == "documents_needed" for c in claims)
        return {
            "scheme_id": hit["scheme_id"], "name": hit["scheme_name"],
            "status": hit["review_status"], "states": hit["states"],
            "why": warning or copy["why"], "claims": claims,
            "document_note": copy["missing"] if missing else "",
        }

    def answer(self, query: str, language: Language | None = None) -> dict:
        """Return possible matches, or abstain when evidence is weak."""
        query = query.strip()
        if not query or len(query) > 500:
            raise ValueError("Use 1 to 500 characters")
        lang = language or detect(query)
        copy = COPY[lang]
        result = {"language": lang, "notice": copy["notice"], "portal": PORTAL,
                  "message": copy["unsure"], "matches": [], "mode": "direct"}
        profile, enabled = extract(query, self.cfg)
        search = profile.english if detect(query) != "en" else query
        result["mode"] = "local-llm" if enabled else "direct"
        raw = self.engine.search(search, len(self.engine.rows))
        state = unique_match(query, STATES) or profile.state
        topic = unique_match(query, TOPICS) or profile.topic
        hits = filtered(search, raw, state, topic)
        hits = [h for h in hits if h["score"] >= self.cfg.min_score]
        if not hits:
            return result
        if self.cfg.use_reranker:
            hits = rerank(search, hits)
        candidates = distinct(hits)[:min(3, self.cfg.top_k)]
        first = "eligibility"
        if enabled:
            try:
                plan = structured(
                    self.cfg, Plan,
                    "Choose a focus_id from the supplied IDs. Set relevant=true if an "
                    "excerpt is useful for the user, even if it only partly answers "
                    "the question. Set relevant=false for unrelated requests. Choose "
                    "which section to explain first. Never determine eligibility.",
                    {"question": search, "evidence": [
                        {"id": h["scheme_id"], "title": h["scheme_name"],
                         "alias": ALIASES.get(h["scheme_id"]),
                         "states": h["states"], "topics": h["categories"],
                         "quotes": [x["text"] for x in self.by_scheme[h["scheme_id"]]]}
                        for h in candidates
                    ]},
                )
                if not plan.relevant or plan.focus_id not in {
                    h["scheme_id"] for h in candidates
                }:
                    return result
                candidates.sort(key=lambda h: h["scheme_id"] != plan.focus_id)
                first = plan.first
                result["mode"] = "local-llm-planned"
            except (ValueError, OSError, TypeError, KeyError):
                logging.warning("Answer planning unavailable. Keeping retrieval order.")
        if result["mode"] != "local-llm-planned" and not unique_match(query, TOPICS):
            # High E5 scores alone are weak evidence for unrelated prompts.
            keywords = ("insurance", "बीमा", "బీమా", "stipend", "allowance", "fee",
                        "grant", "भत्ता", "शुल्क", "భత్యం", "ఫీజు",
                        "వేతనం", "पढ़", "छूट", "रियायत", "రాయితీ", "training")
            named = any(h["scheme_name"].casefold() in query.casefold() for h in hits)
            if not named and not any(k in query.lower() for k in keywords):
                return result
        result["matches"] = [self.card(h, lang, profile.age, first) for h in candidates]
        result["message"] = ""
        return result
