"""Medicine Knowledge Base.

The seed models and loader live in :mod:`app.knowledge.seed` (also importable as
:mod:`app.knowledge.loader`). Read queries live in :mod:`app.knowledge.service`.
The package ``__init__`` stays free of imports so ``python -m app.knowledge.seed``
runs without a runpy warning.
"""