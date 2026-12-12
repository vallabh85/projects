"""Phase 1 checks and JSON Schema export."""

import argparse
import json
import logging
from pathlib import Path

from .config import load_settings
from .schema import Scheme


def main() -> None:
    """Validate one record, inspect the schema or check configuration."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--schema", action="store_true")
    group.add_argument("--validate", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        cfg = load_settings()
        if args.schema:
            print(json.dumps(Scheme.model_json_schema(), indent=2))
        elif args.validate:
            Scheme.model_validate_json(args.validate.read_bytes())
            logging.info("Valid structure")
        else:
            logging.info("Configuration OK | device=%s | store=%s | top_k=%d",
                         cfg.device, cfg.vector_store, cfg.top_k)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
