"""Run the experiment and assemble a self-contained dashboard in one command."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .data import read
from .experiment import write_outputs

ROOT = Path(__file__).resolve().parents[1]


def render(web: Path, bundle: Path, destination: Path) -> None:
    """Embed trusted local assets and a numeric JSON payload with no remote scripts."""
    template = (web / "index.html").read_text(encoding="utf-8")
    for tag, filename in (
        ("STYLE", "style.css"), ("MOTOR", "motor.svg"),
        ("ENGINE", "engine.js"), ("APP", "app.js"),
    ):
        marker = "{{" + tag + "}}"
        if template.count(marker) != 1:
            raise ValueError(f"Missing or ambiguous {tag} placeholder")
        template = template.replace(marker, (web / filename).read_text(encoding="utf-8"))
    if template.count("{{BUNDLE}}") != 1:
        raise ValueError("Missing or ambiguous dataset placeholder")
    data = bundle.read_text(encoding="utf-8").replace("<", r"\u003c")
    destination.write_text(template.replace("{{BUNDLE}}", data), encoding="utf-8")


def main() -> None:
    """Write to a staging directory to make rebuilds auditable in CI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT, help="Artifact directory")
    output = parser.parse_args().out
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    write_outputs(read(), output / "build", output / "results")
    render(ROOT / "web", output / "build/bundle.json", output / "FaultLine.html")
    logging.info("Dashboard ready at %s", output / "FaultLine.html")


if __name__ == "__main__":
    main()
