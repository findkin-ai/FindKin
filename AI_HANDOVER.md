# AI Handover

## Local research workspace

- Added a React/Vite/TypeScript workspace with eight routes, FastAPI, and a
  shared ranking implementation with Gradio. The checksum-pinned seed-42
  CNN, cutoff and original development gallery power the search endpoints.
- Added local image validation, development-only previews, cosine-targeted
  Grad-CAM and controlled live perturbations. Analytics reads the saved LFW
  evidence directly. No new training or final evaluation was run.
- Added the Windows launcher, API integration tests, Edge browser smoke check,
  [technical guide](docs/findkin-web.md) and [instructor walkthrough](docs/findkin-demo-walkthrough.md).
- Verified `npm.cmd --prefix web run build`, Windows launcher startup on
  port 8000, and `python -B -m pytest -q -p no:cacheprovider` with 28 passing
  tests. The Gradio fallback constructed with the exact frozen bundle.
- The Edge smoke run exercised all eight pages, actual uploaded-image search,
  both gate outcomes, Grad-CAM, keyboard-controlled perturbations, measured
  analytics, gallery preview and 390 px navigation. It reported no browser
  console exceptions, failed HTTP responses or external page requests.
  [Desktop](docs/screenshots/findkin-dashboard.png),
  [analytics](docs/screenshots/findkin-analytics.png) and
  [mobile](docs/screenshots/findkin-mobile.png) were captured from localhost.
- The verified model SHA-256 is
  `9e76c89342ee49553e4c52212892c9527692c46e2fb08317fbede3bc25abc036`.
  FK-022 led its prepared query at cosine 0.8682 and passed the 0.8195
  gate. FK-003 led at 0.6502 and was rejected. These are local examples,
  separate from the saved evaluation metrics.
- AI assistance implemented and verified this interface, evidence wiring and
  documentation. The report and historical research artifacts are retained.

## Final compliance pass

- Verified the official PDF, all 15 original ablation configurations and
  checkpoints, and recomputed validation mean/sample SD. The tuning
  shortlist is distinct from the four official controlled ablations.
- Verified the original shift's source hashes and split separation and
  saved a predeclared paired protocol before scoring. Ran all four models
  once. The tuned model reached 23.75% paired clean Rank-1 and 12.5% shifted,
  versus 13.75% and 5.0% for trained CE. Every model rejected all 80 shifted
  probes, so macro-F1 was zero. No original clean or fresh final probes were rescored.
- Compared physical channel slimming and dynamic linear INT8 on original
  validation only. Slimming raised fixed-cutoff FAR from 4% to 88%; INT8
  saved storage but was slower. The tuned FP32 checkpoint stays frozen.
- Added real development stress, broader OOD, cross-fitted reliability,
  seven failure cases and cosine Grad-CAM, and compiled and executed the
  final report and notebook. [Current handoff](docs/lfw-compliance.md).


## LFW training and fresh final follow-up

- Verified gradients, optimizer updates, preprocessing and normalized
  embeddings. Longer training was helpful on original validation.
- Expanded training to 2,219 images from 260 identities after reserving
  fresh identities. Trained ten controlled follow-up runs across the
  reference, expansion, and four spatial objectives. Selected the seed-42
  spatial triplet run after comparing two-seed validation evidence.
- Froze the architecture, weights, preprocessing, validation cutoff and
  calibration. The student then approved the fresh final evaluation only.
  Scored the reserve once and saved its receipt. The original clean test
  and existing shifted test were not reopened.
- Fresh results are 25/100 Rank-1, 53/100 Rank-5 and 0.2887 mAP. The gate
  accepted 3/100 enrolled queries correctly, 7/100 enrolled queries
  incorrectly and 9/150 unknown queries. ECE was 0.09139. Fitted Brier
  loss was 0.09987 versus 0.09790 for constant prevalence.
- Current evidence, model configuration, and local demo commands are in
  [the follow-up workflow](docs/lfw-tuned.md). Phase-six report and notebook
  use new names to preserve the historical versions.


## LFW branch on 13 December 2026

- Read the official three-page AI341 brief from the supplied OneDrive PDF. The
  assignment lists a 12-page IEEE report, notebook evidence, demo, individual
  viva, contribution disclosure, four ablations over three seeds and two
  efficiency strategies. The student confirmed the instructor verbally
  superseded the original AI boilerplate-only rule. The student approved
  the LFW held-out split, baseline and four ablations, and explicitly kept
  the final shift closed.
- Acquired the scikit-learn-pinned funneled LFW archive, verified SHA-256 and
  extracted originals under `data/raw/lfw/lfw_funneled`. Audited 13,233
  files, 5,749 identities, zero corrupt or exact decoded duplicates and
  three filtered near-duplicate candidates. Retained all historical
  checkpoints, results and CelebA assets. A recheck of the historical
  checkpoint hash matched.
- The approved split has 720 training images across 120 identities,
  80 gallery and 80 enrolled probes in each of validation and test, and
  100 unknown singleton probes per phase. The locked companion holds 80
  distinct probes. `configs/lfw-split-plan.json` records the split and
  shift transform. The dataset builders check path and byte provenance.
- Executed `python -m findkin.lfw_study --config configs/lfw-baseline.json
  --model-root outputs/lfw-study --output results/lfw/study --threads 4`.
  Fifteen runs include reference and four variants with seeds 42, 123 and
  2026. Model and threshold choices used validation. The reference won the
  mAP tiebreak. Clean Rank-1 was 3/80 for trained CNN versus 2/80 for each
  control. The frozen cutoff accepted 6/100 unknowns, five wrong enrolled
  queries and no correct enrolled queries. Held-out clean fitted ECE 0.04677
  did not imply useful probabilities. Constant prevalence Brier loss 0.01836
  was better than the fitted map's 0.01921.
- Recorded four query-only corruption checks, a grayscale control, five clean
  failures with cosine-targeted Grad-CAM, and dynamic INT8, input size and
  projection size trade-offs. No numeric LFW result is available for the
  sealed shifted split. The explicit unlock guard returned exit code 2 without
  reading the locked companion.
- Verified Gradio localhost upload on an authorized LFW validation query with
  the selected model and exact saved gallery. It returned five candidates and
  handled empty and malformed inputs. The suite reported 17 passed. The
  executed LFW notebook and compiled four-page IEEE report are in
  `report/`. The learning guide and reproduction commands are in `docs/`.
- Uroosh Maryam coordinated this branch. Emaan Fatima and Mazhar Guftar worked
  on separate runs. The report distinguishes their independent work and
  discloses AI contributions. Actual coursework submission and viva remain
  the students' responsibility.

## Real-data preparation on 13 December 2026

- Student selected held-out CelebA aligned-face retrieval with separate validation
  and test unknowns, then approved a three-epoch local CPU pilot and a 5% unknown
  validation FAR ceiling. Final shift evaluation requires separate approval.
- Verified CUHK's non-commercial research and redistribution terms and its
  request-only identity labels. Kaggle version 2 metadata listed 1,452,931,921
  bytes. The project drive had about 105.5 GiB free before acquisition.
- Checked the existing client and caches. Kaggle CLI 2.1.0 was present,
  KaggleHub absent, and no cached CelebA files were found. ForestPersons'
  cache contained metadata only. Its documented task is detection with
  boxes, pose and visibility. No ForestPersons or other alternate dataset
  was downloaded.
- Downloaded the attribute CSV with `kaggle datasets download jessicali9530/celeba-dataset -f list_attr_celeba.csv -p data/raw/celeba`. Downloaded and extracted the selected Kaggle image package with `kaggle datasets download jessicali9530/celeba-dataset -p data/raw/celeba/kaggle-v2 --unzip -q`. The folder has the aligned images and four original CSVs. Authorized identity annotations are still missing. Do not infer identity from image numbers or the publisher image partitions.
- Added a raw-manifest builder, an independent locked shift companion and
  SHA-256 provenance binding. Added explicit dataset configuration and the
  approved pilot runner with trained, untrained and corner-RGB controls.
  The runner fits cutoffs on validation and records them before clean test
  inference. No actual real-data split, training or final evaluation has run.
- Ran `python -m scripts.audit_celeba_download --root data/raw/celeba/kaggle-v2 --source-version 2 --output results/celeba-acquisition-2026-12-13.json --workers 12`. All 202,599 RGB JPEGs decoded at 178×218. The 202,599 attribute rows join exactly to the images and the mirror partition CSV has no coverage mismatch or repeated image IDs. Found 131 extra byte-identical files. They remain in the raw package and are blocked from co-occurring in the selected manifest by its decoded-pixel check. Identity-based duplicate and class-distribution analysis awaits the authorized identity file.
- A 16-image real-data preprocessing smoke produced `[16, 3, 64, 64]` tensors and finite unit-norm `[16, 128]` embeddings using random model weights for shape verification. No model outputs or identity claims were saved.
- `python -m pytest -q -p no:cacheprovider` reported 17 passed with four upstream deprecation warnings. Fixture tests exercised training, validation-score export, real-mode Gradio ranking, checkpoint-manifest binding, altered source bytes, and mismatch rejection before shifted scoring. Compiled 31 Python sources. A historical synthetic CLI run succeeded and the historical model, gallery and old final output hashes matched prior records.
- Hardware remains CPU-only in the installed Torch runtime. The driver shows
  an RTX 4050 with 6 GiB VRAM; no large packages or CUDA runtime were installed.
  See [the real-data workflow](docs/real_data.md) for the exact recovery steps.
- AI assistance covered acquisition, integrity tools, implementation, fixture
  tests and documentation. The student chose the research protocol and approved
  the pilot settings.

## Independent review on 13 December 2026

- The official AI341 brief and grading rubric were absent from the workspace. The student confirmed that the instructor permits full AI assistance and expects viva understanding. The course-specific grading review is pending the rubric. `docs/requirements.md` is the project's stakeholder specification.
- No Git metadata was available in this directory or its parents. `PROJECT_AUDIT.md` was also absent. Reviewed the available requirements, handover, plan, model card, report, viva, configurations, checkpoint/gallery artifacts, experimental outputs, model, datasets, training, evaluation, retrieval, calibration, robustness and Gradio entry points.
- On pinned Gradio 5.29.1 and installed PyTorch 2.14.1+cpu, the original application built a Blocks interface and the original suite reported 8 passed. All 27 original Python sources compiled in memory. An RTX 4050 with 6141 MiB VRAM is visible to the NVIDIA driver, but the installed PyTorch build has no CUDA. Detected approximately 23.7 GiB RAM and 105.5 GiB available on D:.
- Reproduced the original CLI with `python -m findkin.cli evaluate --model outputs/findkin_embedding.pt`. It accepted all 36 probes at 0.5, returned Rank-1/5/10 of 0.0 and no two-class candidate ROC/AP. Train, validation and test had 204/48/36 images of 17/4/3 distinct identities. The test identities (0, 3, 20) were absent from the recomputed train+validation gallery. This was an unknown-query rejection test with a 100% false acceptance rate, and provided no measurement of rank on enrolled queries.
- The saved 24-row gallery is a different artifact from the CLI's recomputed 252-row gallery. The saved gallery contains one sample per synthetic identity with near-unit vectors and no source view IDs. The historical model's training IDs are unrecorded. The historical checkpoint had Rank-1 and mAP 1.0 on a diagnostic 18-gallery/18-query partition with distinct source indices, but background RGB alone and grayscale CNN input also reached Rank-1 1.0. None of these figures establishes unseen-identity generalization for that checkpoint.
- The generated 288 samples had zero exact image duplicates and 12 views per identity. Same-identity mean pixel absolute difference had median 0.0341, versus 0.3243 between identities. Same-identity maximum corner-color distance was 0.00755 against a minimum of 0.05834 across identities. Generator geometry is shared across identities, and the metadata's pose, scene and occlusion labels are not rendered as such.
- The previous training calibration path could query the exact same 48 validation images found in its gallery. The previous ECE bins skipped 0 and left interior gaps. Three incorrect predictions at 0.73 returned ECE 0 instead of 0.73. Historical tables and report figures remain preserved as historical evidence.
- Changed `findkin/data.py`, `evaluate.py`, `retrieval.py`, `cli.py` and `config.py` to separate enrolled ranking and unknown rejection, define metric denominators, expose example rankings and record training membership. Changed `train.py` to use a train-only classification head, distinct validation gallery/probe samples, validation retrieval history and fresh output directories. Corrected `calibration.py` bin assignment and checked calibration fit inputs. Added `findkin/pilot.py` for the approved three-seed comparison and controls. Validation and pilot results are recorded below as they finish.

## Executed pilots and final verification

The student approved three three-epoch CPU pilots and no real datasets were
accessed. Ran `python -B -m findkin.pilot --output results/audit-2026-12-13
--epochs 3 --threads 4` using the installed standard Windows Python 3.13.7.
The runner saved models, galleries, configurations, identity membership,
history and metrics in a new directory. Training took 10.15, 7.53 and 7.38 seconds
for seeds 42, 123 and 2026, including data and validation work. The measured
prototype contains 110,208 parameters and took 2.92 to 3.49 ms per single 128px
forward pass on CPU, excluding app overhead. GPU inference remains unverified
because the installed Torch is CPU-only.

| Seed | Clean trained Rank-1 | Clean untrained Rank-1 | Corner RGB Rank-1 | Dimmed trained Rank-1 | Pair cutoff test FRR |
|---|---:|---:|---:|---:|---:|
| 42 | 18/18 | 18/18 | 18/18 | 6/18 | 25/108 |
| 123 | 18/18 | 18/18 | 18/18 | 12/18 | 2/108 |
| 2026 | 18/18 | 18/18 | 18/18 | 6/18 | 0/108 |

- Each pilot had mAP 1.0 on the clean gallery and Rank-5/10 of 1.0. Pair
  ROC AUC and average precision rounded to 1.0. The validation-fitted pair
  cutoffs each accepted 0/216 test impostor pairs. The measurements and
  plot are in `results/audit-2026-12-13/metrics.json` and `pilot.png`.
- The fixed 0.5 application cutoff accepted 36/36 unknown test probes for
  each pilot's exact saved 204-image UI gallery. The mean top scores for
  seeds 42, 123 and 2026 were 0.89468, 0.82479 and 0.86780. This leaves
  candidate rejection unresolved. Pair thresholds are exploratory and
  were never applied in the app.
- CLI validation ran both protocols against the historical and seed-42
  checkpoints. Seed-42 retrieval showed training identity overlap of
  zero. The historic unknown run showed zero relevant candidates and a
  mean top score of 0.97790. The 64-dimensional checkpoint completed the
  headless workflow. A sample historical query with index 41 and identity 3
  retrieved gallery index 46 with cosine 1.0000. An unknown historical
  query with index 248 and identity 20 was accepted as identity 2 at 0.96137.
- `python -m pytest -q -p no:cacheprovider` reported 13 passed, with three
  upstream deprecation warnings. Five focused regressions cover paired
  enrollment, rank/AP and rejection denominators, ECE endpoints, existing
  training output protection, and cache dimensions/labels. The earlier
  comparison was 8 passed. All 28 Python source files compiled in memory.
  A baseline help smoke, the explicitly simulated calibration example,
  and the Grad-CAM script with a 64-dimensional checkpoint succeeded.
- The local Gradio app returned HTTP 200, produced a synthetic sample,
  accepted it as an upload, returned five ranked candidates, and handled
  empty and invalid inputs. A cutoff of 1.0 exercised the reject state.
  Browser inspection at 1280px and 500px covered the desktop and stacked
  layouts. The demo uses unique candidate IDs and an uncalibrated score.
- Original historical model, gallery and locked-output hashes matched the
  hashes recorded before changes for all seven checked files. New runs
  wrote only to the separately named pilot root. The legacy report
  and final shifted guards rejected the invalid runs without saving.
  No TeX compiler was available to build the PDF.
- Updated files in this pass include the runtime and evaluation sources
  `app.py`, `final_eval.py`, `findkin/{cli,config,data,demo,evaluate,models,
  retrieval,train,calibration,experiments,report_experiments,pilot}.py`.
  Script changes cover `scripts/{build_celeba_subset,run_ablations,run_efficiency,
  run_gradcam,run_rejection_calibration,train_baselines}.py`. Added regression
  coverage in `tests/test_pipeline.py` and restricted setuptools package
  discovery to FindKin in `pyproject.toml`.
- Also updated `README.md`, `MODEL_CARD.md`, `VIVA.md`, `REPORT_OUTLINE.md`,
  `report/report.tex`, `report/results_section_map.md` and this plan/handover.
  The report map reviews the locally documented stakeholder criteria.
  The official rubric remains unavailable.
- The remaining technical limitation is benchmark validity. The three
  pilots establish a correct synthetic pipeline and useful negative
  controls. They do not show a clean advantage from training.
  A future student-led study can vary geometry independently of color
  and define an open-set calibration protocol with sufficient held-out
  identities. Select a threshold on validation for the intended gallery
  size and verify it once on separate test identities. Real datasets,
  a competing training objective and a final submission remain
  independent decisions.
- AI assisted with code, diagnostics, pilot execution, regression testing,
  UI and documentation. The student supplied the instructor update on AI
  use and approved the three runs. Review the evidence and viva reasoning
  before submission.

## Historical handover from the previous development pass


## Improvements completed
- Added deterministic seed handling for CPU/CUDA and disabled nondeterministic cuDNN benchmarking.
- Replaced the synthetic view-level split behavior with an identity-disjoint train/validation/test split.
- Added reusable rank metrics: Recall@1/5/10, Rank-1 accuracy, and mean average precision.
- Added genuine-versus-impostor similarity metrics: ROC AUC and average precision.
- Added validation-only Youden cosine-threshold selection and validation-fitted threshold support.
- Improved checkpoint loading so model and gallery embedding dimensions are inferred from sibling `config.json`.
- Improved CLI evaluation to report rank, rejection, false-acceptance, false-rejection, ROC-AUC, and AP fields.
- Improved training so the saved gallery is the configured CelebA gallery or the train+validation synthetic set.
- Added validation-based cosine-threshold fitting and saving in `findkin/train.py`.
- Reworked `app.py` into a professional Gradio Blocks interface with upload validation, top-K cards, abstention status, loading behavior provided by Gradio, and explicit limitation warnings.
- Added tests for identity split disjointness, rank metrics, open-set similarity metrics, and threshold fitting.
- Updated README and model-card caveats for view leakage and identity-disjoint evaluation.

## Files modified
- `findkin/data.py`
- `findkin/train.py`
- `findkin/evaluate.py`
- `findkin/demo.py`
- `findkin/cli.py`
- `findkin/retrieval.py`
- `findkin/report_experiments.py`
- `app.py`
- `tests/test_pipeline.py`
- `README.md`
- `MODEL_CARD.md`
- `AI_HANDOVER.md`
- `IMPROVEMENT_PLAN.md`

## Before-and-after behavior
- **Before:** `stratified_identity_split` placed different views of the same identities in train, validation, and test. The synthetic benchmark could therefore leak identity information.
- **After:** identities are assigned to exactly one partition. The implementation now prevents identity overlap in future runs.
- **Before:** CLI evaluation returned only top-1 accuracy and rejection basics.
- **After:** CLI evaluation can return rank metrics, mean AP, false acceptance/rejection, and open-set AUC/AP when both classes are present.
- **Before:** threshold usage varied among 0.5 defaults and a median/1.0 threshold in the report suite.
- **After:** a shared validation-only Youden threshold utility exists and training saves the fitted threshold. External calls still accept an explicit threshold for reproducibility.
- **Before:** the application used a plain textbox and could imply a verified identity.
- **After:** the app uses ranked result cards and prominent “potential match / no reliable match” warnings and states that it is an educational synthetic-data prototype.
- **Before:** an embedding-dimension mismatch could occur when using 64-dimensional ablation checkpoints.
- **After:** CLI/demo/evaluator infer the sibling config and load checkpoints at the correct dimension.

## Bugs discovered and resolved
- Identity leakage in the original stratified split.
- `train.py` used the validation set for synthetic gallery creation instead of train+validation.
- Existing 64-dimensional checkpoints required explicit dimension handling.
- The report suite used `np.median(top_scores)` or 1.0-like thresholds instead of an open-set validation threshold.
- Gallery and app threshold/config handling were inconsistent.
- The CLI evaluation did not report false acceptance/rejection or rank metrics.

## Actual test results
- Baseline tests before changes: `5 passed`.
- Updated test suite after changes: `8 passed`.
- Python compile check: `app.py`, `final_eval.py`, `findkin`, `scripts`, and `tests` compile without reported syntax errors.
- CLI smoke test with the existing 128-dimensional checkpoint and the corrected identity-disjoint split: returned:
  - top-1 accuracy `0.0`
  - recall@1/5/10 `0.0`
  - no valid two-class ROC/AP pair because the old checkpoint/probe setup did not produce both classes
- This result is evidence that the stored checkpoint should not be used to claim unseen-identity generalization. The exact result must be re-run with a freshly trained identity-disjoint model before reporting conclusions.

## Remaining weaknesses
- The synthetic data encodes identity mainly through a per-identity color hue and simple face-like geometry. It is a shortcut-prone proxy, not a person or face dataset.
- Stored CSV/JSON/PNG evidence predates the identity-disjoint split correction and may be overly optimistic. Preserve it, but do not present it as final evidence.
- The current custom CNN is shallow and is trained with cross entropy on a classifier. ArcFace, circle loss, triplet or supervised contrastive loss require a new controlled training run and student approval.
- Confidence calibration is not implemented end-to-end for every entry point. Similarity is not a probability.
- The zero ECE in stored robustness/calibration outputs can result from tiny/synthetic bins or an imperfect calibration implementation, not proof of perfect confidence.
- A real CelebA or ForestPersons run is unavailable unless authorized local data and a valid manifest exist.
- Grad-CAM currently targets one embedding dimension and may not establish a causal shortcut explanation.
- The app loads CPU PyTorch and can be slower on large uploads or low-resource machines.

## Recommended experiments
1. Rerun a small identity-disjoint training experiment with seeds 42 and 123 only after the student approves training cost.
2. Compare custom CNN versus a frozen/pretrained ResNet baseline using identical partitions and seeds.
3. Compare cross entropy, label smoothing, and supervised contrastive loss.
4. Evaluate rank-1/5/10, MAP, ROC-AUC, PR-AUC, genuine/impostor distributions, and threshold sweep.
5. Generate learning curves from actual epoch history.
6. Report a threshold only from validation pairs; evaluate the threshold once on held-out test identities.
7. Add genuine/impostor calibration with binning and enough real validation examples.
8. If real data becomes available, run only the locked shifted split once.

## Decisions requiring student approval
- Which synthetic training run should replace stored evidence if identity-disjoint retraining is approved.
- Whether to use pretrained ResNet weights or a no-pretrained baseline.
- Whether to add supervised contrastive/triplet training.
- Whether calibration and threshold methods should be cross-validated.
- Whether real CelebA or ForestPersons evidence is authorized and available.
- Which final model checkpoint can be designated for demonstration.
- Which deadline-date metrics may be reported, with no post-unblinding criterion changes.

## AI assistance disclosure
AI assistance was used for engineering cleanup, test scaffolding, split correction, evaluation utilities,
and application interface improvements. The student remains responsible for all architectural decisions,
experimental choices, executed model runs, and academic claims.

## Next steps
1. Approve and execute the smallest identity-disjoint training rerun.
2. Replace stale synthetic evidence only after actual execution.
3. Add actual confusion, ROC, PR, threshold, and learning-curve plots.
4. Select one final checkpoint and one reproducible demo command.
5. Rehearse the viva using only claims supported by executed outputs.
