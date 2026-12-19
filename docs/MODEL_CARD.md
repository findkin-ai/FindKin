# Model card

## Intended use

FindKin studies cross-age **pair verification** for research and independent human review. The public demo is designed for authorized photos of consenting adults. A high similarity score cannot confirm identity, relationship, custody, or location.

## Model and evaluation

| Item | Summary |
| --- | --- |
| Backbone | ResNet-18 with ArcFace, approximately 24.02 million inference parameters |
| Input and output | Aligned RGB face crop, 112 × 112 pixels, producing a 512-value embedding |
| Comparison | Cosine similarity on normalized embeddings |
| Protocol | Separate labeled identities across training, validation, and test. Validation calibration precedes the held-out evaluation. |
| Held-out evaluation | 53,440 pairs. The fine-tuned model reached 95.81% overall accuracy, 75.97% child-to-adult recall, and 48.13% recall for ages 0–5 to adulthood. |
| Follow-up experiment | A no-augmentation variant reached 58.97% recall for ages 0–5 to adulthood at its selected validation checkpoint. The report does not contain a held-out result for that variant. |

Recall is the share of genuine pairs accepted. The false acceptance rate is the share of impostor pairs accepted. Results in this table summarize the project's IEEE-format report. See the [README results and dataset credits](../README.md#results).

## Limitations

- Earliest-childhood photos and occlusion remain difficult. The youngest held-out subgroup missed more than half of genuine pairs.
- Verification pairs may share images or identities and are correlated. Separate source labels do not rule out overlap across source datasets or with pretraining.
- The held-out threshold was calibrated for the evaluated model and protocol. Pairwise false acceptance does not measure false candidates in a large gallery. Recalibrate when changing models or protocols.
- The observed GPU timings measure model inference. End-to-end latency also includes detection, preprocessing, transfer, and gallery operations.

## Release contents

This repository contains adapters, scoring, and the public demo. The research checkpoint, prepared datasets, and case data are excluded. The [local setup](LOCAL_DEMO.md) accepts a compatible encoder its operator is authorized to use.
