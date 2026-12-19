# Architecture

FindKin has three review surfaces. The AWS site is the original deployment. The downloadable local demo runs without an account or database. The repository also exposes selected case-management source for inspection.

```mermaid
flowchart LR
    U["Browser tab"] -->|"Select and compress an authorized photo"| G["Temporary gallery"]
    G -->|"One image at a time"| A["Loopback-only FastAPI"]
    A --> D["YuNet face detection"]
    D --> M["Alignment and local ONNX encoder"]
    M -->|"Normalized embedding"| G
    G --> C["Cosine scoring and ranked previews"]
```

## Local gallery

1. The UI compresses each selected image in browser memory.
2. On a locally running instance with a compatible encoder, the gallery sends one compressed photo at a time to the local API after the user confirms permission to use it.
3. The backend detects a single face, aligns its landmarks, and returns a normalized embedding. A photo without a usable single face is skipped.
4. The browser keeps gallery embeddings in memory for the current tab. Repeat searches process only the query, compare it against the cached gallery, and show up to ten results above the demo threshold.

The gallery clears when its tab is refreshed or closed. The local API does not persist submitted photos or embeddings. The public launcher binds to loopback and leaves protected case-management routes disconnected.

## Where to read the code

| Concern | Source |
| --- | --- |
| Gallery and previews | [Demo component](../frontend/components/Demo.tsx) and [gallery helpers](../frontend/lib/demo-gallery.mjs) |
| Local HTTP entry point | [Gallery API](../backend/demo_api.py) |
| Landmark alignment and model adaptation | [Model adapter](../models/model_adapter/) |
| Reporting and review implementation | [Backend source](../backend/app/) and [frontend reference components](../frontend/reference/) |
| Runnable setup | [Windows launcher](../START_FINDKIN.bat) and [setup guide](LOCAL_DEMO.md) |

The AWS link opens the browser gallery. The local app requires an authorized encoder for matching. Private authentication, case records, and deployment configuration are outside this release.
