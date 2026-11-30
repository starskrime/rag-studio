import hashlib
import json


def canonical_json(obj: object) -> str:
    """Compact, key-sorted, non-ASCII-preserving JSON: the one form every stored hash is taken over."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_hash(obj: object) -> str:
    return hashlib.sha256(canonical_json(obj).encode()).hexdigest()
