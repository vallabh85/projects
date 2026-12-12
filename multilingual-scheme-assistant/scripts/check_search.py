"""Exercise the complete build/reload path with public example prompts."""

from pathlib import Path
from tempfile import TemporaryDirectory

from scheme_assistant.embeddings import Encoder
from scheme_assistant.retrieval import Retriever, build

QUERIES = {
    "en": "I am a farmer in Telangana. Is there life insurance for farmers?",
    "hi": "मैं तेलंगाना का किसान हूँ। क्या किसानों के लिए जीवन बीमा है?",
    "te": "నేను తెలంగాణ రైతును. రైతులకు జీవిత బీమా ఉందా?",
}


def main() -> None:
    """Print observed rankings without treating a smoke check as a benchmark."""
    encoder = Encoder()
    corpus = Path("data/chunks/words-128-overlap-12.jsonl")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        count, dim = build(corpus, folder, encoder)
        print(f"Built {count} vectors of dimension {dim}")
        engine = Retriever(corpus, folder, encoder)
        for lang, prompt in QUERIES.items():
            hits = engine.search(prompt, 3)
            print(lang, [(x["scheme_id"], x["section"], round(x["score"], 4))
                         for x in hits])
            assert len(hits) == min(3, count)
            assert hits[0]["score"] >= hits[-1]["score"]
            assert all(x["source_url"].startswith("https://") for x in hits)
        assert len(engine.search(QUERIES["en"], count + 1)) == count
        changed = folder / "changed.jsonl"
        changed.write_bytes(corpus.read_bytes() + b"\n")
        try:
            Retriever(changed, folder, encoder)
        except ValueError as exc:
            assert "mismatched" in str(exc)
        else:
            raise AssertionError("A stale index was accepted")


if __name__ == "__main__":
    main()
