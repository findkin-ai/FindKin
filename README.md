<div align="center">

# FindKin

**Cross-age face verification research for missing-person photo review**

[Research approach](#research-approach) · [Results](#results) · [Dataset acknowledgments](#dataset-acknowledgments) · [Public showcase](#public-showcase)

</div>

Missing-person reports may rely on a childhood photograph even when a recent photo is available for comparison. FindKin studies how well a compact face model can compare two authorized photos taken years apart. A similarity score can support human review. An independent reviewer must verify identity.

## Research approach

1. **Compare pretrained models.** We evaluated MobileFaceNet with ArcFace, ResNet-18 with ArcFace, and a ResNet model with AdaFace. ResNet-18 with ArcFace was selected for stronger childhood-transition recall and fewer false accepts than the MobileFaceNet candidate on the exploratory comparison.
2. **Prepare chronological pairs.** The prepared corpus contained **22,004 images** and yielded **215,754 positive training pairs**. Genuine pairs share an identity label. Impostor pairs use different identities. The train, validation, and test splits used separate identity labels.
3. **Fine-tune ResNet-18.** Training started with a new identity head and then unfroze the final residual stage. ArcFace, embedding distillation, and consistency between genuine pairs guided training. The inference backbone has **24.02 million parameters**.
4. **Calibrate and evaluate.** We calibrated the cosine similarity threshold on validation pairs and then evaluated the chosen model on held-out pairs. Recall measures how many genuine pairs passed the cutoff. The false acceptance rate measures how many impostor pairs passed it.

## Results

### Held-out pair verification

The test used **53,440 pairs**. Of these, 50,425 were cross-age pairs and 3,246 were child-to-adult pairs.

| Metric | Pretrained ResNet-18 | Fine-tuned ResNet-18 |
| --- | ---: | ---: |
| Overall accuracy | 95.09% | **95.81%** |
| Cross-age accuracy | 94.94% | **95.70%** |
| Cross-age recall | 90.75% | **92.36%** |
| Child-to-adult recall | 67.41% | **75.97%** |
| Ages 0–5 to adulthood recall | 23.88% | **48.13%** |
| Cross-age false acceptance rate | 0.87% | 0.96% |

Fine-tuning improved child-to-adult recall by **8.56 percentage points** and youngest-group recall by **24.25 points**. It also increased the cross-age false acceptance rate slightly. In the youngest group, the model still missed more than half of genuine pairs.

### Childhood-focused validation experiment

A later no-augmentation experiment reached **58.97% recall for ages 0–5 to adulthood** at its selected validation checkpoint. Its child-to-adult recall was **74.54%** and its validation false acceptance rate was **0.80%**. This variant has no independent held-out test result in the report.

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

Each dataset is subject to its own terms. This repository includes a runnable showcase and a separate reference for the reporting, review, and matching implementation. Research images, prepared datasets, trained weights, and private case records remain outside the public repository.

## Public showcase

The [standalone showcase](showcase/) includes the FindKin homepage and the public gallery interface. Find the non-authentication frontend and backend implementation in the [source reference](source/). You can select a query photo, add a temporary gallery, and clear both. The public version keeps gallery photos in the browser and has live face matching disabled.

To run it locally with Node.js 20 or newer:

```bash
cd showcase/frontend
npm ci
npm run dev
```

Open the local address printed by Next.js. See the [showcase README](showcase/README.md) for the release scope and the [repository license](LICENSE) for the public code.
