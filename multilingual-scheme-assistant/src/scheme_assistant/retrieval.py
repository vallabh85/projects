"""Exact, unfiltered FAISS retrieval with a checked row-to-citation mapping."""

import json
from hashlib import sha256
from pathlib import Path

import faiss
import numpy as np

from .embeddings import MODEL, REVISION, Encoder
from .prepare import clean

FORMAT = 1


def passage(row: dict) -> str:
    """Make short fragments self-contained without adding eligibility guesses."""
    state = ", ".join(row["states"]) or "India"
    section = row["section"].replace("_", " ")
    return clean(f"{row['scheme_name']} | {state} | {section} | {row['text']}")


def read_corpus(path: Path) -> tuple[list[dict], str]:
    """Keep file order stable because FAISS returns integer row positions."""
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not rows or len({r["chunk_id"] for r in rows}) != len(rows):
        raise ValueError("Empty corpus or duplicate chunk IDs")
    for row in rows:
        if not row["text"].strip() or not row["source_url"] or not row["review_status"]:
            raise ValueError("Missing evidence or provenance")
        passage(row)
    return rows, sha256(raw).hexdigest()


def build(corpus: Path, folder: Path, encoder: Encoder) -> tuple[int, int]:
    """Persist a flat index plus a manifest that binds it to the input file."""
    rows, digest = read_corpus(corpus)
    vectors = encoder.encode([passage(row) for row in rows], "passage")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    binary = faiss.serialize_index(index).tobytes()
    manifest = {
        "format": FORMAT, "model": MODEL, "revision": REVISION,
        "corpus_sha256": digest, "index_sha256": sha256(binary).hexdigest(),
        "rows": index.ntotal, "dimensions": index.d,
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in [
        ("vectors.faiss", binary),
        ("manifest.json", json.dumps(manifest, indent=2).encode()),
    ]:
        tmp = folder / (name + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(folder / name)
    return index.ntotal, index.d


class Retriever:
    """Reuse an index and encoder for multiple queries. Load local builds only."""

    def __init__(self, corpus: Path, folder: Path, encoder: Encoder) -> None:
        self.encoder = encoder
        self.rows, digest = read_corpus(corpus)
        info = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        binary = (folder / "vectors.faiss").read_bytes()
        expected = {
            "format": FORMAT, "model": MODEL, "revision": REVISION,
            "corpus_sha256": digest, "index_sha256": sha256(binary).hexdigest(),
            "rows": len(self.rows),
        }
        if any(info.get(key) != value for key, value in expected.items()):
            raise ValueError("Stale or mismatched index. Rebuild before searching.")
        self.index = faiss.deserialize_index(np.frombuffer(binary, dtype=np.uint8).copy())
        if self.index.ntotal != len(self.rows) or self.index.d != info["dimensions"]:
            raise ValueError("Invalid index shape")

    def search(self, query: str, k: int = 5) -> list[dict]:
        """Return the top k passages. Scores are similarities, not probabilities."""
        if k < 1 or not query.strip():
            raise ValueError("Use a nonempty query and positive k")
        vector = self.encoder.encode([clean(query)], "query")
        if vector.shape[1] != self.index.d:
            raise ValueError("Unexpected model dimension")
        scores, positions = self.index.search(vector, min(k, len(self.rows)))
        return [
            {**self.rows[int(pos)], "rank": rank, "score": float(score)}
            for rank, (score, pos) in enumerate(zip(scores[0], positions[0]), 1)
        ]
