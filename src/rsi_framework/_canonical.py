"""One encoding for strategy fingerprints and registry entries."""

import hashlib
import json
from collections.abc import Mapping


def encode(value: object) -> bytes:
    def convert(item):
        if isinstance(item, Mapping):
            return dict(item)
        raise TypeError("Expected JSON data")

    return json.dumps(
        value, default=convert, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def digest(value: object) -> str:
    return hashlib.sha256(encode(value)).hexdigest()
