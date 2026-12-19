# Contributing to FindKin

The public gallery and local API are the runnable parts of the repository. The reporting and review components under the reference paths document the original workflows and depend on private infrastructure. Start with the [architecture](docs/ARCHITECTURE.md) and [local setup](docs/LOCAL_DEMO.md).

## Check a change locally

From the repository root:

```text
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build
python -m compileall -q backend/demo_api.py models/model_adapter
```

For gallery changes, run the local app and check image selection, clear, refresh, and the behavior when no encoder is installed. For matching changes, use authorized test material and note the protocol and model used. Keep held-out metrics separate from validation metrics, and describe any limitations.

## Open a pull request

- Describe the behavior that changed and the checks you ran.
- Include a screenshot when it helps explain a UI change. Use synthetic or appropriately licensed sample material.
- Keep datasets, model checkpoints, accounts, photos, secrets, and private authentication code out of the commit.
- For a potential vulnerability or accidental data disclosure, follow the [security guidance](SECURITY.md).
