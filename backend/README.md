# Backend

`demo_api.py` serves the exported frontend and optional model inference on
localhost. The demo has no accounts or database. Gallery images and their
embeddings are not persisted.

The `app/` directory contains the published implementation of reports,
case review, photo handling, notifications, retention and matching. The
private application supplies its authentication and infrastructure.
The public launcher leaves these endpoints disconnected and keeps the
original role checks in the code.
