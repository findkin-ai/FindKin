<div align="center">

# FindKin

Built by [Mazhar Guftar](https://github.com/mazharguftar).

**Cross-age face verification research for missing-person photo review**

[Live website](https://d38yel2wm5lqvg.cloudfront.net/) · [AWS gallery demo](https://d38yel2wm5lqvg.cloudfront.net/demo) · [Run locally](#run-locally) · [Research results](#results)

</div>

Missing-person reports may rely on a childhood photograph even when a recent photo is available for comparison. FindKin studies how well a compact face model can compare two authorized photos taken years apart. A similarity score can support human review. An independent reviewer must verify identity.

## What to review first

| Research question | What we tested |
| --- | --- |
| Can fine-tuning improve comparisons that start with a childhood photo? | We compared pretrained encoders, selected ResNet-18 with ArcFace, and evaluated the fine-tuned model on held-out pairs. |
| How does the youngest group perform? | Ages 0–5 to adulthood reached **53.13% held-out recall**. A separate no-augmentation variant reached **58.57% validation recall**. |
| What is available to reviewers? | An account-free hosted gallery preview, public implementation source, and a Windows launcher for local inference with an authorized model. |

## Research approach

1. **Compare pretrained models.** We evaluated MobileFaceNet with ArcFace, ResNet-18 with ArcFace, and a ResNet model with AdaFace. ResNet-18 with ArcFace was selected for stronger childhood-transition recall and fewer false accepts than the MobileFaceNet candidate on the exploratory comparison.
2. **Prepare chronological pairs.** The prepared corpus contained **22,004 images** and yielded **215,754 positive training pairs**. Genuine pairs share an identity label. Impostor pairs use different identities. The train, validation, and test splits used separate identity labels.
3. **Fine-tune ResNet-18.** Training started with a new identity head and then unfroze the final residual stage. ArcFace, embedding distillation, and consistency between genuine pairs guided training. The inference backbone has **24.02 million parameters**.
4. **Calibrate and evaluate.** We calibrated the cosine similarity threshold on validation pairs and then evaluated the chosen model on held-out pairs. Recall measures how many genuine pairs passed the cutoff. The false acceptance rate measures how many impostor pairs passed it.

### How we selected the pretrained baseline

The exploratory AgeDB comparison kept the pretrained weights frozen. At a shared **0.50** cosine threshold, ResNet-18 + ArcFace led the three models in overall accuracy and recall. After fitting separate thresholds on validation pairs, MobileFaceNet had the highest overall accuracy and ResNet + AdaFace had the lowest false acceptance rate.

| Pretrained model | Fixed-threshold accuracy | Calibrated accuracy | Calibrated recall | Calibrated false acceptance rate |
| --- | ---: | ---: | ---: | ---: |
| MobileFaceNet + ArcFace | 63.96% | **94.92%** | **91.00%** | 1.17% |
| ResNet-18 + ArcFace | **71.00%** | 94.63% | 90.14% | 0.88% |
| ResNet + AdaFace | 64.29% | 93.78% | 88.21% | **0.65%** |

We chose **ResNet-18 + ArcFace** for fine-tuning because its calibrated childhood-transition recall was **61.51%**, compared with **57.11%** for MobileFaceNet + ArcFace. Its false acceptance rate on those transitions was **0.24%**, compared with **0.59%** for MobileFaceNet + ArcFace. These are exploratory model-selection results. The final fine-tuning evaluation uses a separate held-out protocol below.

## Results

### Held-out pair verification

The test used **53,440 pairs**. Of these, 50,425 were cross-age pairs and 3,246 were child-to-adult pairs.

| Metric | Pretrained ResNet-18 | Fine-tuned ResNet-18 |
| --- | ---: | ---: |
| Overall accuracy | 95.09% | **95.81%** |
| Cross-age accuracy | 94.94% | **95.70%** |
| Cross-age recall | 90.75% | **92.36%** |
| Child-to-adult recall | 67.41% | **75.97%** |
| Ages 0–5 to adulthood recall | 23.88% | **53.13%** |
| Cross-age false acceptance rate | 0.87% | 0.96% |

Fine-tuning improved child-to-adult recall by **8.56 percentage points** and youngest-group recall by **29.25 points**. It also increased the cross-age false acceptance rate slightly. In the youngest group, the model still missed nearly half of genuine pairs.

### Childhood-focused validation experiment

A later no-augmentation experiment reached **58.57% recall for ages 0–5 to adulthood** at its selected validation checkpoint. The project did not use this variant as the final model, and the report does not include an independent held-out test for it.

### Robustness and efficiency

- **Blurred queries.** On the same held-out cohort with added query blur, macro F1 was **91.00%** and child-to-adult recall fell to **56.99%**.
- **Model compression.** Partial INT8 quantization reduced model size by **40.09%**. CPU inference still exceeded the study’s 100 ms target.
- **GPU benchmark.** The FP32 model averaged **4.14–4.75 ms** on Tesla T4 in model-only tests. These timings exclude face detection, preprocessing, network requests, and gallery search.

> These are pair-verification results. Large-gallery search, earliest-childhood photos, and occlusion need further validation before operational use.

## Dataset acknowledgments

Thank you to the dataset creators and maintainers whose work supported this research. Counts below are for FindKin’s prepared corpus.

| Dataset | Prepared images | Role in the study |
| --- | ---: | --- |
| [AgeDB](https://ibug.doc.ic.ac.uk/resources/agedb/) | 14,962 | Age-labeled photos with longitudinal variation |
| [Large Age-Gap (LAG)](https://doi.org/10.1016/j.patrec.2017.03.006) | 3,963 | Additional childhood-to-adult comparisons |
| [FEI Face Database](https://fei.edu.br/~cet/facedatabase.html) | 2,083 | Same-session variation in view and appearance |
| [FG-NET Aging Database](https://doi.org/10.1049/iet-bmt.2014.0053) | 996 | Additional longitudinal face photos |

Each dataset is subject to its own terms. This repository includes the runnable local gallery and source for the reporting, review, and matching implementation. Research images, prepared datasets, trained weights, and private case records remain outside the public repository.

## Try FindKin

| Entry point | What it does |
| --- | --- |
| [AWS website](https://d38yel2wm5lqvg.cloudfront.net/) | Opens the original FindKin homepage. |
| [AWS gallery demo](https://d38yel2wm5lqvg.cloudfront.net/demo) | Opens the public photo gallery directly. |
| [Windows launcher](START_FINDKIN.bat) | Runs the public app locally. Add an authorized compatible encoder to enable matching. |

## Run locally

1. Install Node.js 20 or later and 64-bit Python 3.11 or later. Download or clone this repository.
2. Double-click [START_FINDKIN.bat](START_FINDKIN.bat). The first run uses the internet to install dependencies, builds the site, and opens it on localhost.
3. Open **Gallery demo**. You can try the temporary gallery immediately. For matching, follow the [local model instructions](models/README.md).

See the [local setup and troubleshooting guide](docs/LOCAL_DEMO.md) for manual startup, model readiness, and stopping the server.

The homepage and temporary gallery open immediately after setup. To enable face matching, add an authorized compatible ONNX encoder using the [model instructions](models/README.md). The gallery prepares each photo once per session and keeps the resulting embeddings in browser memory. Clear the gallery, refresh, or close the tab to discard them. There is no demo database.

| Folder | What you can find there |
| --- | --- |
| [frontend](frontend/) | Runnable Next.js homepage and gallery, plus reporting and review components for reference |
| [backend](backend/) | Local gallery API and the source for private case-management workflows |
| [models](models/) | Model adapter, scoring research and model setup instructions |
| [startup](startup/) | Windows setup and local startup script |

The [hosted gallery](https://d38yel2wm5lqvg.cloudfront.net/demo) opens the browser gallery. The downloadable app adds optional local inference. It does not register private reporting, account, or admin endpoints. The original research datasets, account records, and trained checkpoint are excluded. See the [repository license](LICENSE) for the public code. The launcher can fetch YuNet from OpenCV when an encoder is present.

## Technologies

| Area | Stack |
| --- | --- |
| Interface | Next.js, React, TypeScript |
| Local API | Python, FastAPI |
| Face processing | OpenCV YuNet and five-point alignment |
| Research and inference | ResNet-18, ArcFace, PyTorch, ONNX Runtime |
| Original hosting | AWS and CloudFront |

## Documentation

| Guide | What it covers |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Frontend, local API, model adapter, and the boundary around private case workflows |
| [Model card](docs/MODEL_CARD.md) | Model variants, evaluation cohorts, metrics, and limitations |
| [Contributing](CONTRIBUTING.md) | Local checks, test data, and pull request expectations |
| [Security and privacy](SECURITY.md) | Reporting issues privately and protecting photos, credentials, and restricted artifacts |
