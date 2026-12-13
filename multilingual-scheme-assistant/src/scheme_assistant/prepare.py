"""Build comparable corpora and optionally audit excerpts against fresh pages."""

import argparse
import json
import logging
import unicodedata
from collections.abc import Iterator
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from .config import load_settings
from .schema import IST, Scheme

SECTIONS = ("eligibility", "benefits", "documents_needed")


def clean(text: str) -> str:
    """Normalize Unicode and whitespace. Preserve punctuation, negation and units."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def read_records(path: Path) -> list[Scheme]:
    """Validate all inputs before replacing any generated files."""
    records = {}
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            scheme = Scheme.model_validate_json(line)
        except ValueError as error:
            raise ValueError(f"Invalid record on line {n}: {error}") from error
        if scheme.scheme_id in records:
            raise ValueError(f"Duplicate ID on line {n}")
        records[scheme.scheme_id] = scheme
    if not records:
        raise ValueError("Empty corpus")
    return list(records.values())


def windows(text: str, size: int, overlap: int) -> Iterator[tuple[int, str]]:
    """Emit word offsets and overlapping spans, without a duplicate trailing window."""
    if not 0 <= overlap < size:
        raise ValueError("Expected 0 <= overlap < size")
    words = clean(text).split()
    for start in range(0, len(words), size - overlap):
        yield start, " ".join(words[start:start + size])
        if start + size >= len(words):
            break


def chunks(record: Scheme, size: int, overlap: int) -> Iterator[dict]:
    """Keep each passage within one source, section and scheme."""
    for source in record.sources:
        for section in SECTIONS:
            facts = [f for f in getattr(record, section)
                     if f.source_id == source.source_id]
            body = " ".join(dict.fromkeys(clean(f.quote) for f in facts))
            locators = list(dict.fromkeys(f.locator for f in facts))
            for offset, passage in windows(body, size, overlap):
                key = [record.scheme_id, source.source_id, section, size, overlap,
                       offset, passage, str(source.source_url)]
                digest = sha256(json.dumps(key).encode()).hexdigest()
                yield {
                    "chunk_id": digest,
                    "scheme_id": record.scheme_id,
                    "scheme_name": record.scheme_name,
                    "scope": record.scope,
                    "states": record.states,
                    "categories": record.categories,
                    "review_status": record.review_status,
                    "section": section,
                    **source.model_dump(mode="json"),
                    "locators": locators,
                    "word_offset": offset,
                    "word_limit": size,
                    "overlap": overlap,
                    "text": passage,
                }


def write_rows(path: Path, rows: list[dict]) -> None:
    """Write JSON Lines atomically with readable Unicode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


def audit(records: list[Scheme], root: Path) -> None:
    """Flag missing or changed quotations without auto-approving any record."""
    folder = root / "raw" / datetime.now(IST).date().isoformat()
    rows = []
    for record in records:
        for source in record.sources:
            url = str(source.source_url).split("#")[0]
            file = folder / (sha256(url.encode()).hexdigest() + ".txt")
            body = clean(file.read_text(encoding="utf-8")) if file.exists() else ""
            for section in SECTIONS:
                for fact in getattr(record, section):
                    if fact.source_id != source.source_id:
                        continue
                    status = "found" if clean(fact.quote) in body else "check"
                    rows.append({"scheme_id": record.scheme_id, "section": section,
                                 "url": url, "locator": fact.locator, "quote": fact.quote,
                                 "status": status if body else "unavailable"})
    write_rows(root / "processed" / "audit.jsonl", rows)


def main() -> None:
    """Load the curated seed file or a manually expanded replacement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=[64, 128, 256])
    parser.add_argument("--overlap", type=int, default=12)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--reviewed-only", action="store_true")
    args = parser.parse_args()
    try:
        cfg = load_settings()
        logging.basicConfig(level=cfg.log_level, format="%(levelname)s %(message)s")
        root = cfg.data_dir
        records = read_records(args.input or root / "seeds" / "schemes.jsonl")
        if args.reviewed_only:
            records = [r for r in records if r.review_status == "reviewed"]
        if not records:
            parser.error("No reviewed records available")
        if not 0 <= args.overlap < min(args.sizes):
            parser.error("Overlap must be nonnegative and below every size")
        processed = [r.model_dump(mode="json") for r in records]
        write_rows(root / "processed" / "schemes.jsonl", processed)
        logging.info("%d records, %d partial", len(records),
                     sum(r.review_status == "partial" for r in records))
        for size in sorted(set(args.sizes)):
            rows = [row for r in records for row in chunks(r, size, args.overlap)]
            name = f"words-{size}-overlap-{args.overlap}.jsonl"
            write_rows(root / "chunks" / name, rows)
            logging.info("%s: %d passages", name, len(rows))
        if args.fetch:
            from .collect import collect

            sources = [s for r in records for s in r.sources]
            skipped = collect(sources, root, cfg.crawl_delay)
            audit(records, root)
            logging.info("Skipped %d URLs. Inspect processed/audit.jsonl", skipped)
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
