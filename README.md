# FindKin

## Local research workspace

From this directory, install the frontend dependencies once with
`npm.cmd --prefix web ci`. Start the React and FastAPI app with

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/start-findkin.ps1
```

Open **http://127.0.0.1:8000**. The app uses the verified spatial-triplet model,
its frozen cutoff, and the authorized original validation gallery. See the
[setup and troubleshooting guide](docs/findkin-web.md) for the Gradio fallback
and the [four-minute instructor walkthrough](docs/findkin-demo-walkthrough.md).

## Final AI341 submission

[IEEE PDF](report/lfw-compliance-report.pdf) · [Executed notebook](report/lfw-compliance-analysis.ipynb) ·
[Requirement audit](report/AI341_REQUIREMENTS.md) · [Submission and exact demo commands](docs/lfw-compliance.md)

The original shifted test was scored once. Tuned Rank-1 fell from 23.75%
on the same unshifted probe photos to 12.5% after the fixed shift. All four
methods rejected all 80 shifted probes. The tuned FP32 model remains the
demo reference.


## Current LFW follow-up

[Updated IEEE PDF](report/lfw-tuned-report.pdf) · [Executed follow-up notebook](report/lfw-tuned-analysis.ipynb) ·
[Selected-model demo and evidence](docs/lfw-tuned.md)

The triplet-trained spatial CNN reached **25/100 Rank-1**, **3/100 correct
enrolled accepts**, and **9/150 unknown accepts** on the one-time fresh
evaluation. This run left the original shifted cohort sealed. The subsequent
compliance pass separately scored that cohort once.

## Historical initial LFW branch

The current AI341 experiment uses funneled LFW with held-out identities.
The model scored 3/80 clean Rank-1 versus 2/80 for both controls. The
validation-fitted gate falsely accepted 6/100 unknown test queries and
correctly accepted zero known queries. This is a local research demo.
The separately locked shift is closed.

- [IEEE report](report/lfw-report.pdf) and [assignment evidence checklist](report/AI341_REQUIREMENTS.md)
- [Executed LFW notebook](report/lfw-analysis.ipynb) and [learning guide](docs/FINDKIN_LEARNING_GUIDE.md)
- [LFW workflow and measured results](docs/lfw.md)

## Preliminary synthetic and CelebA records

FindKin is an AI341 educational image-retrieval prototype. A custom PyTorch CNN
maps a query image to a normalized embedding, ranks an enrolled gallery by
cosine similarity and displays candidates in a local Gradio interface. The
preliminary experiments in this section use generated images.

## Setup and quick demonstration

Run commands from the project directory with a standard 64-bit CPython
interpreter. The Python on this machine that ran the audit was
`$env:LOCALAPPDATA\Programs\Python\Python313\python.exe`. The MSYS2 Python on PATH
does not have the required packages. A clean installation can use
`python -m venv .venv` followed by
`& .\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
The requirements file lists the original pins. The audit used the already installed
Python 3.13.7, PyTorch 2.14.1+cpu, NumPy 2.2.0, Gradio 5.29.1 and pytest 9.0.3.
Fresh installation of the original pins was outside the verification pass.

```powershell
$FindKinPython = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
& $FindKinPython -m pytest -q -p no:cacheprovider
$FindKinRun = "results/audit-2026-12-13/seed-42"
& $FindKinPython app.py --model "$FindKinRun/findkin_embedding.pt" --gallery "$FindKinRun/gallery.npz"
```

Open `http://127.0.0.1:7860`, select **Load synthetic example**, then **Find
candidates**. The interface shows the highest-scoring gallery image for each
of up to five distinct identities. Gallery caches store vectors and labels.
Keep each checkpoint, gallery and sibling configuration together. To use the
historical checkpoint and gallery, launch `python app.py` without arguments.
If the port is in use, add `--port 7861`. The headless fallback prints scored
examples with query and gallery indices.

```powershell
& $FindKinPython -m findkin.demo --model "$FindKinRun/findkin_embedding.pt"
```

## Reproduce the synthetic experiment

The synthetic loader generates views in memory. The default configuration
uses 24 identities, 12 generated views each, 128×128 RGB input, a 128-dimensional
embedding and a batch size of 32. The split groups all views of an identity into
train, validation or test. The validation and test partitions each use alternating
views for enrollment and the remaining views for queries. The CLI accepts
`--seed`, `--epochs`, `--device` and a fresh `--output` directory for training.
The checkpoint's sibling `config.json` records data, model and split settings
and the identities used for training.

```powershell
& $FindKinPython -m findkin.pilot --epochs 3 --threads 4 --output results/reproduction-local
& $FindKinPython -m findkin.cli train --seed 42 --epochs 3 --output outputs/local-run-42
& $FindKinPython -m findkin.cli evaluate --model "$FindKinRun/findkin_embedding.pt" --examples 3
& $FindKinPython -m findkin.cli evaluate --model "$FindKinRun/findkin_embedding.pt" --protocol unknown
```

The default retrieval protocol measures ranking only for queries with a relevant
gallery item. The unknown protocol measures false acceptance when no relevant
item exists. It is normal for that protocol to report rank metrics as `null`.
Ranks refer to gallery images in the CLI. The demo groups results by identity.
The default 0.5 demo cutoff is a cosine cutoff. It accepted all 36 unknown
queries in the historical CLI check and in each of the three pilot checks
using the exact Gradio gallery cache. The cutoffs in the pilot JSON
were selected using validation image pairs and apply only to the pair-level test.
There is no validated probability of match for the interactive prototype.

## Real-dataset experiments

The CelebA aligned images and attribute CSV are acquired. The authorized CUHK
identity annotations are still required to build a retrieval benchmark. See
[the real-data workflow](docs/real_data.md) for split preparation, the approved
CPU pilot, validation cutoff fitting, and the hash-locked shifted test. Real-data
configuration errors stop the run.

## Verified and historical evidence

- The [pilot metrics](results/audit-2026-12-13/metrics.json) and
  [training and robustness plot](results/audit-2026-12-13/pilot.png) record the
  three approved runs. Every test population contained three identities and
  18 queries. On clean images the trained CNN, randomly initialized CNN and
  background-only RGB baseline all obtained 18/18 Rank-1 per seed. Trained mAP was
  1.0 in each run. Darkening queries to 55% of their original brightness reduced
  Rank-1 to 6/18, 12/18 and 6/18. These results show an easy clean benchmark and
  sensitivity to illumination. They establish no real-world person-matching claims.
- Existing `outputs/` checkpoints and legacy files in `results/tables/`,
  `results/figures/` and `results/final_eval.json` are historical. Training identity
  membership was unrecorded for the historical checkpoints and the report
  protocol suffered gallery and calibration defects. The archived report
  entry points direct users to the audited pilot.
- The optional CelebA and ForestPersons loaders are scaffolds for authorized
  local data. The audit used no real data and did not run a locked shifted test.
  The real shifted entry point requires a CelebA checkpoint with provenance
  and a matching validation operating point.

See [AI_HANDOVER.md](AI_HANDOVER.md) for the audit trail and [VIVA.md](VIVA.md)
for demonstration steps and technical questions.
