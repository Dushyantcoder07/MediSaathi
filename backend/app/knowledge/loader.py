"""Compatibility name for the knowledge base seed loader.

The implementation lives in :mod:`app.knowledge.seed`; this module keeps the
``app.knowledge.loader`` import path working for callers and management scripts.
"""

from app.knowledge.seed import (
    DEFAULT_DATA_DIR,
    SeedReport,
    dataset_label,
    knowledge_base_loaded,
    load_knowledge_base,
    main,
    seed_knowledge_base,
)

__all__ = [
    "DEFAULT_DATA_DIR",
    "SeedReport",
    "dataset_label",
    "knowledge_base_loaded",
    "load_knowledge_base",
    "main",
    "seed_knowledge_base",
]