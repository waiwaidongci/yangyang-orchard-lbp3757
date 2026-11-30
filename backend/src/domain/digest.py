"""Content digest for stored observation batches."""
import hashlib
import json


def rows_sha256(rows):
    return hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
    ).hexdigest()
