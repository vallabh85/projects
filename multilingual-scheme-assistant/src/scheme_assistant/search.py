"""Build the baseline index or search it from the terminal."""

import argparse
import json
import logging
from pathlib import Path

from .config import load_settings
from .embeddings import MODEL, Encoder
from .retrieval import Retriever, build


def main() -> None:
    """Use --build once, then supply a query or enter interactive mode."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        cfg = load_settings()
        logging.basicConfig(level=cfg.log_level)
        if cfg.vector_store != "faiss" or cfg.embedding_model != MODEL:
            parser.error(f"This baseline uses faiss and {MODEL}")
        k = cfg.top_k if args.top_k is None else args.top_k
        if not 1 <= k <= 100:
            parser.error("Use a top-k between 1 and 100")
        corpus = args.corpus or cfg.data_dir / "chunks" / "words-128-overlap-12.jsonl"
        folder = args.index or Path("artifacts") / corpus.stem
        if not corpus.is_file():
            parser.error("Run python -m scheme_assistant.prepare first")
        if not args.build and not (folder / "manifest.json").is_file():
            parser.error("Run with --build first")
        encoder = Encoder(cfg.device)
        if args.build:
            count, dim = build(corpus, folder, encoder)
            logging.info("Indexed %d passages with %d dimensions", count, dim)
            if args.query is None:
                return
        engine = Retriever(corpus, folder, encoder)
        while True:
            query = args.query if args.query is not None else input("Search (Enter exits)> ")
            if args.query is None and not query.strip():
                return
            hits = engine.search(query, k)
            if args.json:
                print(json.dumps(hits, ensure_ascii=False))
            else:
                print("Search only. Verify eligibility on the official portal.")
                for hit in hits:
                    print(f"{hit['rank']}. {hit['scheme_name']} [{hit['review_status']}]"
                          f" | {hit['section']} | cosine {hit['score']:.4f}")
                    print(hit["text"])
                    print(hit["source_url"])
            if args.query is not None:
                return
    except (EOFError, KeyboardInterrupt):
        return
    except (ValueError, OSError, RuntimeError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
