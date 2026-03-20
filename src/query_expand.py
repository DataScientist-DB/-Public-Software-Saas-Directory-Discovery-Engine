from __future__ import annotations

def expand_queries(q: str) -> list[str]:
    """
    Simple safe expansion (no AI, no external calls).
    Keeps Actor deterministic and fast.

    You can expand this later with a richer thesaurus.
    """
    q = (q or "").strip()
    if not q:
        return ["CRM"]

    base = q
    variants = [
        base,
        f"best {base}",
        f"{base} alternative",
        f"open source {base}",
        f"free {base}",
        f"{base} for small business",
    ]

    # de-dup keep order
    out = []
    seen = set()
    for v in variants:
        vv = v.strip()
        if vv and vv.lower() not in seen:
            seen.add(vv.lower())
            out.append(vv)
    return out
