"""Small helpers for immutable, hashable data classes in the pure core layers.

Frozen data classes cannot hold dicts or lists and stay hashable. Mapping-like
fields are stored as a tuple of ``(key, value)`` pairs sorted by key, so two
equal mappings always give equal (and equally hashed) tuples.
"""

from collections.abc import Hashable, Mapping

Pairs = tuple[tuple[str, Hashable], ...]


def to_pairs(mapping: Mapping[str, Hashable]) -> Pairs:
    """Return ``mapping`` as a tuple of pairs sorted by key.

    Raises ``TypeError`` at once if a value is not hashable (for example a list),
    instead of failing later when the containing object is hashed.
    """
    pairs = tuple(sorted(mapping.items(), key=lambda item: item[0]))
    hash(pairs)
    return pairs


def pairs_to_dict(pairs: Pairs) -> dict[str, Hashable]:
    """Return a plain dict copy of ``pairs`` (for serialising a result)."""
    return dict(pairs)
