"""Compare only known test-file labels inside one submission. No case search or identification."""
from collections import Counter
from datetime import datetime
import hashlib
import hmac
import json

from app import core

PURPOSE = "LOCAL_TEST_SUBMISSION_CONSISTENCY"


def location():
    return core.root / "submission-groups.json"


def tag(value):
    return hmac.new(core.signing, (PURPOSE + ":" + value).encode(), hashlib.sha256).hexdigest()


def seal(data):
    return tag(json.dumps(data, sort_keys=True, separators=(",", ":")))


def labels():
    path = location()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_bytes())
        signature = data.pop("signature")
        if not hmac.compare_digest(seal(data), signature) or data["purpose"] != PURPOSE:
            return {}
        if datetime.fromisoformat(data["expires_at"]) <= core.now():
            return {}
        for filename, expected in data["bindings"].items():
            if filename not in ("research-intake.json", "volunteer-comparison.json"):
                return {}
            if hashlib.sha256((core.root / filename).read_bytes()).hexdigest() != expected:
                return {}
        return data["labels"]
    except (KeyError, ValueError, OSError, AttributeError, TypeError):
        # Revocation or changed files leave evidence on the existing human-only path.
        return {}


def conflicts(batch, prior, owner):
    """Positions refer only to the caller's new uploads. Ignore removed or third-party evidence."""
    table = labels()
    if not table:
        return set()

    def group(digest, pixels):
        return table.get(tag(digest)) or (table.get(tag(pixels)) if pixels else None)

    existing = [group(p.file_hash, p.pixel_digest) for p in prior
                if p.uploader_id == owner and p.deleted_at is None]
    fresh = {i: group(meta["file_hash"], meta.get("pixel_digest"))
             for i, (_, meta) in enumerate(batch, 1)}
    known = Counter(label for label in fresh.values() if label)
    older = set(filter(None, existing))
    if len(older) == 1:
        return {pos for pos, label in fresh.items() if label and label not in older}
    if len(known) < 2:
        return set()
    majority, count = known.most_common(1)[0]
    if count * 2 <= sum(known.values()):
        majority = None  # Do not guess which is the intended group.
    return {pos for pos, label in fresh.items() if label and label != majority}
