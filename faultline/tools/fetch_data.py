"""Download and check the UCI AI4I dataset using only the Python standard library."""

from __future__ import annotations

import csv
import hashlib
import io
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

URL = "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"
DEST = Path(__file__).resolve().parents[1] / "data" / "ai4i2020.csv"
SHA256 = "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"
COLUMNS = [
    "UDI", "Product ID", "Type", "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]", "Machine failure",
    "TWF", "HDF", "PWF", "OSF", "RNF",
]


def validate(raw: bytes) -> str:
    """Reject changed schemas and malformed records before replacing local data."""
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    if next(reader, None) != COLUMNS:
        raise ValueError("Unexpected UCI header")
    count = 0
    for count, row in enumerate(reader, 1):
        if len(row) != len(COLUMNS) or row[0] != str(count) or row[2] not in {"L", "M", "H"}:
            raise ValueError(f"Malformed row or out-of-order ID at {count}")
        if any(value not in {"0", "1"} for value in row[8:]):
            raise ValueError(f"Non-binary outcome at {count}")
    if count != 10_000:
        raise ValueError(f"Expected 10,000 observations, found {count}")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SHA256:
        raise ValueError("Dataset changed. Review the upstream file before retraining.")
    return digest


def download() -> bytes:
    """Bound the archive size and extract a single expected member in memory."""
    for attempt in range(3):
        try:
            url = URL if attempt != 1 else URL.replace("+", "%2B")
            with urlopen(url, timeout=35) as response:
                content = response.read(2_000_001)
            if len(content) > 2_000_000:
                raise ValueError("Download exceeds 2 MB")
            with ZipFile(io.BytesIO(content)) as archive:
                info = archive.getinfo(DEST.name)
                if info.file_size > 1_000_000:
                    raise ValueError("CSV exceeds 1 MB")
                return archive.read(info)
        except (URLError, TimeoutError, BadZipFile) as error:
            if attempt == 2:
                raise RuntimeError(f"Unable to retrieve the UCI archive from {URL}") from error
            time.sleep(2**attempt)
    raise RuntimeError("No download attempted")


if __name__ == "__main__":
    data = download()
    fingerprint = validate(data)
    DEST.parent.mkdir(exist_ok=True)
    temp = DEST.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(DEST)
    print(f"DATA_OK rows=10000 sha256={fingerprint}")
