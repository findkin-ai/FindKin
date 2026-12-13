# FindKin learning guide

## Final compliance evidence and viva practice

### Optimization and Pareto

In [slim_channels](../findkin/lfw_compliance_dev.py), rank each convolution's
filters by sum of absolute weights. Keep 24, 48 and 96 channels and remove
the matching downstream input columns and batch-normalization entries.
The 2×2 pooled cells for a channel are four consecutive linear inputs,
so removing one channel also removes those four projection inputs.
This removes dense operations and parameters. It differs from setting
weights to zero without changing tensor shapes.

Dynamic INT8 quantizes a float value approximately as
`q = clip(round(x / scale) + zero_point)`. The linear layer is packed;
convolutions remain floating point, and activation quantization happens
during inference. Quantization reduced size but added time on this CPU.
Slimming reduced size and time but shifted scores enough to cause 88/100
unknown accepts at the original threshold. Rank-1, model size, latency
and FAR answer different questions. A design dominates another if it is
no worse on every chosen axis and strictly better on at least one.
The reference dominates INT8 on latency and Rank-1, but not on size.
None dominates all others on the combined measured three axes. See the
[validation plot](../results/lfw/compliance/development-pareto.png).

### Locked shifted test

The paired comparison uses the same 80 locked images before and after
low light plus blur, with the original 80-image enrollment gallery.
Neither the historical clean probes nor fresh final probes were rescored.
A hash-checked protocol and receipt guard are in
[lfw_compliance_shift.py](../findkin/lfw_compliance_shift.py). The original
baseline drops 13.75% to 5.0% Rank-1 and the tuned model 23.75% to 12.5%.
Every shifted probe was rejected. Macro-F1 averages each enrolled class's
F1, where F1 is 2×precision×recall divided by their sum. A rejection is a
miss for its true class, so the gate-aware macro-F1 and recall are zero.
There are no unknown shifted probes, so shifted FAR is undefined. In
development, center masking loses 20 Rank-1 points while an equally
sized edge mask loses 6.25, supporting sensitivity to these aligned
central pixels. It does not isolate a feature.

### Calibration, attribution and debugging

The [cross-fitted diagram](../results/lfw/compliance/crossfit-reliability.png)
fits a correctness probability on four identity folds and predicts the
fifth. A bin plots observed top-candidate correctness versus mean
probability. Brier is mean squared error against binary correctness.
A constant can show low ECE by predicting the low overall prevalence.
That is why fresh ECE 0.09139 and Brier worse than constant can coexist.

[cosine_cam](../findkin/lfw_visuals.py) hooks the final convolution. It
differentiates the cosine of the query and fixed reference embedding,
pools gradients over spatial positions to obtain channel weights, sums
their weighted maps, clips at zero, and scales by peak positive support.
The cases show the same reference's CAM before/after the intervention.
The seven cases are in [development metrics](../results/lfw/compliance/development-metrics.json)
with the hypothesis and a suggested development experiment for each.
Do not use the heatmap as proof of what the CNN understands.

Viva questions to rehearse:
- Why can a smaller model accept more unknowns at the same cutoff? Discuss
  how channel removal changes similarity distributions.
- How can Rank-1 be 12.5% but macro-F1 zero? Separate the ranking and the
  frozen downstream rejection decision.
- Which model is nondominated when storage is removed from the axes?
  Show the paired comparisons and explain the role of the objective set.
- What isolates the shift effect? Name the paired probes, fixed gallery,
  fixed checkpoint and cutoff, and exact transformation.
- Why was the faster slim model not deployed? Use the 88% development FAR
  and the frozen head-to-head comparison.

Read [the final report](../report/lfw-compliance-report.pdf),
[the executed notebook](../report/lfw-compliance-analysis.ipynb), and
[the rubric checklist](../report/AI341_REQUIREMENTS.md). Uroosh led the
documented LFW branch. Emaan and Mazhar worked on separate project runs
whose metrics do not enter these tables.


## Follow-up architecture and final result

In the tuned CNN, a 2 × 2 adaptive average pooling grid keeps coarse
spatial layout. It averages each of 128 channels in four regions, giving
512 features before the affine projection to 128 coordinates. The embedding
CNN has 159,360 parameters. The training head has one output per training
identity, now 260. Only the normalized embedding model is exported.

A batch-hard triplet uses an anchor photo, the furthest different photo of
the same identity in the minibatch, and the closest photo of another
identity. For normalized embeddings the squared distance is
`d(a,b) = 2 - 2 dot(a,b)`. The loss is
`max(0, d(anchor,positive) - d(anchor,negative) + 0.20)`, aggregated
over anchors. For example, a positive distance of 0.50 and negative
distance of 0.55 gives 0.15 loss. This loss pushes a hard positive inside
the negative by a margin. Batches sample 16 identities and three views
each, so every anchor has known positives and negatives. Batch-hard
selection can amplify label errors and hard appearances. The chosen
training loss was cross-entropy plus 0.5 times the triplet loss. Supervised
contrastive instead averages positive log-softmax scores against all
non-self examples. CosFace normalizes classifier weights and subtracts
a margin from the target-class cosine before softmax.

The original 720-image training set was expanded to 2,219 images across
260 identities after reserving the fresh cohort. During tuning the old
training and validation identities served their original roles. Candidate
models were selected before any fresh inference. The triplet model gave
42.5% and 37.5% validation Rank-1 on seeds 42 and 123. The original seed-42
baseline gave 13.75% on the same validation queries. The frozen seed-42
checkpoint kept a cosine cutoff of 0.819485. Final evaluation reported
25/100 Rank-1, 53/100 Rank-5, 3/100 correct enrolled accepts and 9/150
unknown accepts. The expanded final gallery and different identities make
these results a separate experiment from the old clean test.

Gate selection compared raw cosine, top-versus-next-identity margin,
gallery-cohort standardization and a regularized logistic fusion using
identity-grouped validation folds. For cohort standardization, subtract
the mean similarity of gallery photos outside the top identity and
divide by their standard deviation. The selected gate was raw cosine.
A separate regularized logistic map models candidate correctness. It
improved grouped validation Brier loss but gave 0.09987 on the fresh
test versus 0.09790 for a constant validation prevalence. ECE 0.09139
alone was insufficient to establish useful confidence. Know the
difference between recognition ranking, candidate correctness
discrimination and acceptance calibration.

Use [the follow-up workflow](lfw-tuned.md) and [updated report](../report/lfw-tuned-report.pdf)
for the current demo. The original shifted test remains sealed.
The remaining guide documents the initial LFW experiment and definitions.

## 1. What FindKin predicts

FindKin ranks reference photos for a query. The experimental unit for **ranking**
is one enrolled query, with two genuine photos in the gallery. The experimental
unit for **acceptance** is one query, including queries whose identity is absent.
The application displays up to five distinct candidate identities for review.
It does not provide real-world identification. The research question is whether
training this compact CNN produces useful representations on identities that
were absent from training.

Three different ideas matter here.

- **Classification** trains a head to predict one of 120 training identities.
- **Retrieval** discards that head, embeds a query and looks for nearby gallery
  images. The numeric label is for evaluation, never an input feature.
- **Rejection** applies a cutoff to the largest cosine score. Unknowns help test
  whether selecting the largest of many scores still produces credible candidates.

## 2. What happens to a photo

The LFW source photos are funneled, aligned RGB images. The loader verifies
the selected file hash, converts to RGB, resizes bicubically and divides by
255. PyTorch sees channel-first floats of shape `B × 3 × 64 × 64`.
Gradio follows the same basic preprocessing. An input is treated as a face
crop. There is no detector that can locate a face in an arbitrary scene.

| Stage | Output per image | Purpose |
|---|---|---|
| RGB input | 3 × 64 × 64 | Pixel intensities in [0, 1] |
| Conv, BN, ReLU, pool | 32 × 32 × 32 | Learn local filters, then downsample |
| Conv, BN, ReLU, pool | 64 × 16 × 16 | Combine lower-level responses |
| Conv, BN, ReLU | 128 × 16 × 16 | Retain spatial feature maps |
| Global average pooling | 128 | Average each map's spatial response |
| Linear projection and L2 normalization | 128 | Produce a unit embedding |
| Training-only linear head | 120 logits | Learn identity discrimination |
| Inference search | One cosine per gallery image | Rank and optionally abstain |

A convolution computes a weighted sum in a 3 × 3 neighborhood, across all
input channels, and shares the weights across positions. One pixel of padding
with stride one preserves height and width. Max-pooling by two halves each
spatial dimension. Batch normalization normalizes channels using batch
statistics during training and running estimates during inference. ReLU keeps
positive responses. Global pooling reduces the head's parameter cost, while
averaging away where features occur. The embedding model has 110,208
parameters. The linear training head adds 15,480 and is discarded for search.
Use `eval()` to switch batch normalization to stored statistics and
`torch.inference_mode()` to skip gradient tracking.

## 3. Why the training loss can improve while retrieval stays poor

The Adam optimizer sees batches of 32. The model maps each training image to
a normalized vector `z`. The head computes logits from `16z`. Multiplying
by 16 increases the available logit scale. Cross-entropy is the negative log
softmax probability of the correct training class. Backpropagation propagates
the loss gradient through both head and CNN. Adam uses first and second
gradient moments for adaptive steps. Learning rate was 0.001 and the schedule
was fixed at three epochs. The selected seed's training loss fell from 5.102
to 4.415 and accuracy rose from 1.81% to 5.69%.

The head learns against training labels, while cosine retrieval compares
images of unseen identities. Cross-entropy can help make features
discriminative, but it does not directly optimize unseen-identity distances.
An embedding loss such as supervised contrastive or triplet objectives
would require sensible positive and negative sampling and another controlled
study. The observed training loss is evidence of optimization progress.
It says little by itself about generalization or whether more epochs would help.

## 4. How the split prevents the original evaluation error

The original zero occurred because 36 test queries had no relevant images
in the development gallery. Rank-1 could not succeed, even with a perfect scorer.
The old cutoff accepted all 36 unknowns. In the corrected protocol, training
identity groups stay separate from validation and test. Within a holdout
partition, the gallery and known probes share identities but use distinct
photographs. Validation and test unknowns are absent from both respective
galleries. One closed-set ranking metric cannot measure all of these behaviors.

LFW has 13,233 images in 5,749 directories. There are 4,069 singleton identities.
The audit found no corrupt or exact decoded duplicate images and removed three
near-duplicate candidates. The split fixes 720 training photos, 80 gallery and
80 enrolled query photos in each evaluation partition, and 100 unknown queries
in each. The final 80 shifted probes have different source views. Manifest
and image hashes bind inputs. Only the final evaluator can use the locked
companion and the separate user approval is still pending. The four other
robustness transforms are measured diagnostics on clean test probes.
LFW photos are cropped celebrity images and are not representative of field
search inputs. This setup is also distinct from LFW's official pairs benchmark.

## 5. How to compute the metrics by hand

For vectors `a` and `b`, cosine is their dot product divided by both L2 norms.
With normalized embeddings that simplifies to a dot product. For example
`(1,0) ⋅ (0.6,0.8) = 0.6`. A high score can occur for an impostor when
many candidates are searched or the embedding is poorly discriminative.

If relevant images are ranks 2 and 4, Rank-1 misses and Rank-5 hits.
AP is the mean of precision at those ranks, `((1/2) + (2/4))/2 = 0.5`.
mAP averages AP over enrolled queries. CMC at rank K is the fraction with a
genuine image by K. FAR divides accepted unknown queries by all unknown
queries. FRR divides rejected enrolled probes by all enrolled probes.
An accepted wrong enrolled match is a separate error. Accepted precision
divides correctly accepted queries by all accepted queries. An empty accepted
set makes accepted precision undefined. Pair ROC AUC ranks genuine against
impostor scores across image pairs and answers a separate verification
question from open-set top-candidate acceptance.

## 6. Why this cutoff and calibration do not make the app reliable

For each method, measure top candidate scores for validation known and
unknown queries sharing the same gallery. Among the cutoffs yielding at
most five unknown accepts out of 100, select the one that accepts the most
correct enrolled matches. Resolve equal objective values with the highest
cutoff. Freeze the selected threshold and hashes before loading clean test.
The CNN's 0.982151 cutoff gave validation 5/100 unknown accepts and 3/80
correct known accepts. Test gave 6/100 unknown accepts, 75/80 known rejections,
and five wrong accepted known queries. There were zero correct accepted
queries. With 100 independent unknown identities for this protocol,
each query changes FAR by one percentage point. The estimate also depends
on the gallery, images and identities.

The calibration target is candidate correctness. The fitted sigmoid maps
one top score to a score intended as a correctness probability. The old ECE
code skipped some inputs. The fixed ECE divides [0,1] into bins, then weights
the absolute difference between mean probability and empirical correctness
by each bin's share of queries. ECE fell from 0.9567 for diagnostic
`(cosine+1)/2` to 0.0468 for the validation-fitted map. However, fitted test
Brier loss was 0.01921, above the 0.01836 constant validation prevalence
control. Brier is the mean squared error between probability and outcome.
Low ECE on a low-prevalence test does not prove useful discrimination.
The UI uses a similarity score and an abstention message.

## 7. What the 15 runs establish

One fixed split is shared by reference, input resolution, embedding width,
flip and label-smoothing conditions. Three training seeds test sensitivity
to initialization and batch order. The reference and 64-dimensional
variant tied at 12.08% mean validation Rank-1. The reference won the
prespecified mAP tiebreak, and seed 42 was predeclared for clean test.
The final results were 3/80 trained Rank-1, 2/80 untrained and 2/80 RGB.
Both networks achieved 15/80 Rank-5. One additional hit is a limited
difference. Earlier synthetic tests put all three methods at 18/18,
showing that an easy proxy may hide whether training is beneficial.

Query-only darkening, blur, JPEG compression and occlusion remained at
3/80 Rank-1 but changed unknown FAR. That is a low floor, not evidence
of robustness. Grayscale on both sides gave 4/80 Rank-1 and 78% unknown
acceptance under the frozen RGB cutoff, showing how preprocessing shifts
score scale. This is a sensitivity check, not proof of a shortcut.
Grad-CAM differentiates the cosine to the top candidate with respect to
the final convolution maps. The normalized heatmaps indicate spatial
feature support. The five measured failure cases include an accepted
unknown and a correct candidate rejected just below threshold.

The reference costs about 1.00 ms of one-image CPU model forward time
on four threads, excluding resize, I/O and search. Smaller input (48px)
reduced latency to about 0.75 ms at the same low Rank-1. Dynamic INT8 for
the linear projection reduced stored state to 392.2 KiB, but was slower
and had worse unknown FAR. The packed weight is stored in the serialized
state. Counting only float tensors does not measure how many effective
quantized weights exist. Pareto dominance depends on which objectives
you include. A single clean accuracy number does not choose a deployment.

## 8. Repository map and how to trace a query

| Path | Role |
|---|---|
| `scripts/prepare_lfw.py` | Raw audit, duplicate screening, fixed identity assignment and companion sealing |
| `configs/lfw-*.json` | Study seed, quotas, input and model training settings |
| `findkin/data.py` | RGB tensors, manifest and source-hash checks |
| `findkin/models.py`, `findkin/train.py` | CNN, projection, supervised head, optimizer and saved artifacts |
| `findkin/retrieval.py`, `findkin/evaluate.py` | Matrix cosine, rank metrics and query membership-aware errors |
| `findkin/lfw_study.py` | Four ablations, seed aggregation, operating point and clean test |
| `findkin/calibration.py`, `findkin/lfw_visuals.py` | ECE and sigmoid diagnostics, plots and cosine-targeted CAM |
| `app.py`, `final_eval.py` | Local demo using a validation gallery and separately authorized final gate |
| `results/lfw/study/` | Metrics, cutoff, ablation data and failure-review evidence |

Walk a single query through resize, tensor shape, layers, normalization,
top-gallery index, identity membership (evaluation only) and cutoff status.
Then explain why the selected candidate can be wrong at cosine 0.99127.
For the viva, defend the split, the validation-only choices, the difference
between calibration and discrimination, and what the negative results rule out.
See the [executed notebook](../report/lfw-analysis.ipynb) and [IEEE report](../report/lfw-report.pdf).
