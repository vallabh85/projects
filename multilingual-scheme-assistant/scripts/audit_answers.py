"""Check every displayed excerpt against the local evidence, including translations."""

import json
from pathlib import Path

from scheme_assistant.web import service, display


def main() -> None:
    """Check attribution separately from retrieval relevance or human judgment."""
    assistant = service()
    index = {r["chunk_id"]: r for r in assistant.engine.rows}
    total = supported = answered = relevant = 0
    for line in Path("evaluation/cases/questions.jsonl").read_text(encoding="utf8").splitlines():
        case = json.loads(line)
        result = assistant.answer(case["query"])
        assert result["language"] == case["language"]
        answered += bool(result["matches"])
        relevant += bool(set(case["relevant"]) & {m["scheme_id"] for m in result["matches"]})
        if not result["matches"]:
            print("ABSTAIN", case["group"], case["language"])
        if case["group"] in (1, 2, 3) and result["matches"]:
            for card in result["matches"]:
                if card["scheme_id"] in case["relevant"]:
                    print("REVIEW", case["group"], case["language"],
                          [claim["text"] for claim in card["claims"]])
        for match in result["matches"]:
            for claim in match["claims"]:
                total += 1
                row = index[claim["chunk_id"]]
                quote = row["text"]
                lang = result["language"]
                expected = quote if lang == "en" else assistant.translations[quote][lang]
                supported += (quote == claim["quote"] and expected == claim["text"]
                              and row["source_url"] == claim["url"]
                              and row["scheme_id"] == match["scheme_id"]
                              and row["section"] == claim["section"])
    print("AUDIT", answered, total, supported, relevant)
    assert total and supported == total
    assert "Rythu Bima" in display("Farmer insurance in Telangana", "en")
    assert not assistant.answer("Write a cake recipe")["matches"]


if __name__ == "__main__":
    main()
