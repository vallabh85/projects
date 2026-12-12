"""Run matched multilingual questions through all retrieval variants on CPU."""

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from .config import load_settings
from .embeddings import Encoder, REVISION
from .prepare import chunks, read_records, write_rows
from .ranking import distinct, filtered, pair_model, rerank
from .retrieval import Retriever, build


def metrics(ids: list[str], relevant: set[str]) -> dict:
    """Macro-average these per-question values. A missed target contributes zero."""
    if not relevant:
        raise ValueError("Empty relevance label")
    rr = next((1 / n for n, sid in enumerate(ids, 1) if sid in relevant), 0.0)
    return {**{f"R{k}": len(relevant.intersection(ids[:k])) / len(relevant)
               for k in (1, 3, 5)}, "MRR": rr}


def main() -> None:
    """Compute exact scheme ranks over all passages. Keep each question trace."""
    records = read_records(load_settings().data_dir / "seeds/schemes.jsonl")
    known = {r.scheme_id for r in records}
    lines = Path("evaluation/cases/questions.jsonl").read_text(encoding="utf8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    if not cases or len({c["query"] for c in cases}) != len(cases):
        raise ValueError("Missing cases or duplicate questions")
    for case in cases:
        if not set(case["relevant"]) <= known:
            raise ValueError("Unknown target")

    encoder = Encoder()
    results = []
    for size in (6, 10, 128):
        rows = [row for record in records for row in chunks(record, size, 2)]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            corpus = folder / "corpus.jsonl"
            write_rows(corpus, rows)
            build(corpus, folder, encoder)
            engine = Retriever(corpus, folder, encoder)
            for case in cases:
                query = case["query"]
                raw = engine.search(query, len(rows))
                variants = {"baseline": raw}
                if size == 128:
                    narrowed = filtered(query, raw)
                    variants["filtered"] = narrowed
                    variants["reranked"] = rerank(query, narrowed)
                for mode, hits in variants.items():
                    ranked = distinct(hits)
                    ids = [hit["scheme_id"] for hit in ranked]
                    scores = metrics(ids, set(case["relevant"]))
                    results.append(dict(case, mode=mode, size=size, count=len(rows),
                                        top5=ids[:5], **scores))
                    if size == 128:
                        print("TRACE", mode, case["group"], case["language"],
                              ",".join(ids[:5]) or "-", round(scores["MRR"], 6))

    groups = defaultdict(list)
    for row in results:
        for lang in ("all", row["language"]):
            groups[row["size"], row["mode"], lang].append(row)
    report = []
    for (size, mode, lang), items in groups.items():
        scores = {m: round(mean(x[m] for x in items), 5)
                  for m in ("R1", "R3", "R5", "MRR")}
        summary = dict(size=size, mode=mode, language=lang, questions=len(items),
                       chunks=items[0]["count"], **scores)
        report.append(summary)
        print("RESULT", json.dumps(summary))
    print("REVISIONS", REVISION, pair_model()[1].config._commit_hash)
    root = Path("evaluation/runs")
    write_rows(root / "details.jsonl", results)
    write_rows(root / "summary.jsonl", report)


if __name__ == "__main__":
    main()
