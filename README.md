# RetailPulse

**Enterprise retail intelligence and KPI root-cause analytics on the Olist Brazilian e-commerce dataset.**

RetailPulse is a four-page analytics workbench for the Olist Brazilian e-commerce dataset. It moves beyond KPI monitoring to investigate *what changed, which segments contributed, and whether the movement is statistically supported*. The stack combines DuckDB and SQL modelling, same-weekday anomaly screening, additive and mix/rate decomposition, Shapley attribution for additive KPIs, paired day-level bootstrap inference for ratio KPIs, Simpson's-paradox checks, ranked drill-down, and deterministic explanations.

![CI](https://github.com/Aadhi-vamshi/retailpulse/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB)
![DuckDB](https://img.shields.io/badge/duckdb-2.0-FFF000)
![Streamlit](https://img.shields.io/badge/streamlit-1.68-FF4B4B)
![License](https://img.shields.io/badge/license-MIT-0F766E)

### Executive Overview

The overview opens on observed marketplace data. Its date-range control filters the six headline KPIs, revenue trend, monthly revenue, new-versus-returning revenue, anomaly table, and business summary. The screenshot shows one selected window (4 May–31 August 2018); the full dataset spans January 2017–August 2018.

![RetailPulse Executive Overview dashboard](docs/screenshots/executive.png)

---

## Committed data snapshot (real Olist data)

The figures below are the committed real-data artifact snapshot for **2017-01-05 to 2018-08-31** (604 days). The source-data quality and revenue reconciliation checks were recorded by the pipeline. The diagnostic ranking and inference code has since been revised; the raw Olist CSVs are not present in GitHub Actions, so the full data pipeline and incident benchmark have **not yet been regenerated against these latest code changes**. Treat the figures as the last committed dataset run, not as fresh output from the latest commit.

| Metric | Verified value |
|---|---:|
| Merchandise revenue (BRL, freight excluded) | **R$ 13,449,529.68** |
| Orders (all statuses) | **99,092** |
| Valid orders (not cancelled/unavailable) | **97,910** |
| Cancelled orders | **580** |
| Order items | **111,752** |
| Average order value | **R$ 137.37** |
| Cancellation rate | **0.59%** |
| Average delivery duration | **12.48 days** |
| Average review score | **4.09 / 5** |
| Late-delivery rate | **8.13%** |
| Same-weekday anomalies flagged | **123** (66 critical, 35 high, 22 medium) |
| Cube size | **68,009 rows / 0.90 MB Parquet** |
| Revenue reconciliation | **exact** (difference 4 × 10⁻⁶ BRL) |

Data-quality gates all pass: no duplicate keys, no required nulls, no orphan foreign keys, and the cube preserves both revenue and order count.

---

## Architecture

![Architecture](docs/architecture.png)

```
Raw Olist CSVs
      │
      ▼
DuckDB ingestion ──► sql/01_staging.sql      typed staging views
      │
      ▼
sql/02_daily_segment_cube.sql  ──► order_fact (1 row/order)
      │                              daily_segment_cube (date × dimension × segment)
      ▼
sql/03_kpi_tree.sql            ──► KPI tree + data-quality checks
      │
      ├──► baseline.py / anomaly.py      same-weekday robust-z screening
      ├──► decomposition.py              additive + centred mix/rate effects
      ├──► shapley.py                    exact Shapley over 16 coalitions
      ├──► significance.py               bootstrap / z-test / permutation + BH
      ├──► simpson.py                    Simpson's-paradox detection
      ├──► drilldown.py                  ranked segment contributors
      ├──► narrative.py                  deterministic, data-bound prose
      └──► incidents.py / evaluation.py  seeded benchmark + controls
      │
      ▼
Parquet artifacts + JSON reports ──► Streamlit app (4 pages)
```

### KPI tree

![KPI tree](docs/kpi_tree.png)

Revenue is merchandise value (`SUM(order_items.price)`, freight excluded). Its factorisation is `Valid Orders × Items per Valid Order × Average Item Price`; the item-per-order denominator is valid orders, while the Executive Overview's Orders card intentionally counts all statuses. Ratio KPIs are rebuilt from additive numerator/denominator totals. Each order is assigned one primary category, payment type, and seller (largest revenue contribution, deterministic tie-break) to prevent join fan-out and keep the cube additive.

---

## The four-page app

| Page | What it does |
|---|---|
| **Executive Overview** | KPI cards with period-over-period deltas, daily trend, anomaly timeline, and a narrative summary. |
| **Metric Autopsy** | Compare before/after windows for a selected KPI. Additive KPIs show a reconciled waterfall and Shapley attribution; ratio KPIs show mix/rate contributions. Both expose ranked segments, statistical support, Simpson checks where applicable, and a deterministic explanation. |
| **Incident Benchmark** | Nine seeded incident runs across three severities, scored for detection, top-1 and top-3 root-cause accuracy, plus four clean control windows. |
| **Methodology** | Formulas, assumptions, inclusion rules, and limitations. |

### Metric Autopsy

Choose a KPI, before/after date ranges, and the segment dimensions to inspect. The page reports the two totals, absolute and percentage change, statistical support, a ranked explanation, and a contribution waterfall for additive measures. The screenshot illustrates a revenue decline where the largest listed contribution is the boleto payment type; the page also makes clear when the change is not statistically supported.

![RetailPulse Metric Autopsy dashboard](docs/screenshots/autopsy.png)

### Incident Benchmark

The benchmark page is deliberately separated from observed reporting. Select one of three seeded synthetic incidents and a severity, inspect the known ground truth, then compare it with the engine's detection and ranked candidates. Summary cards show top-1, top-3, detection, and control-window false-positive rates.

![RetailPulse Incident Benchmark dashboard](docs/screenshots/benchmark.png)

### Methodology

The methodology view documents the source and grain, KPI formulas and inclusion rules, baseline and anomaly logic, decomposition, attribution, statistical validation, simulated incidents, and known assumptions. Its KPI table is generated from the same central definitions used by the application.

![RetailPulse Methodology dashboard](docs/screenshots/methodology.png)

---

## Methods that do the work

### 1. Same-weekday robust baseline

For each KPI and calendar day, the expected value is the mean of the **previous four same-weekday observations** (minimum three). The residual is scaled with a robust z-score:

```
z = (actual − expected) / (1.4826 × MAD)
```

A day is flagged when `|z| > 3`, with severity bands for critical/high/medium. This deliberately avoids a 7-day rolling mean that would smear weekday seasonality and mask short incidents.

**Why not STL?** STL was evaluated as an alternative. With 604 daily observations, sharp weekday seasonality and a Black-Friday spike, the explicit same-weekday baseline is easier to audit, needs no trend/seasonal tuning, and avoids decomposition leakage at the edges of short incident windows. The robust-z screen is therefore the production detector; STL is not used in the reported results.

### 2. Additive and mix/rate decomposition

For additive KPIs (revenue, orders), segment contributions sum exactly to the total change. For ratio KPIs, the change is split into:

- **mix effect** — the segment's changing share of activity, evaluated at the aggregate baseline rate `R0`;
- **rate effect** — the segment's changing rate at its new weight.

The aggregate formula and reconciliation are unchanged; only the per-segment mix term is centred on `R0`. This keeps the story readable without breaking the arithmetic.

### 3. Exact Shapley attribution

The four dimensions are players in a concentration game:

```
v(S) = Σ_cells |after_cell − before_cell| over the partition induced by S
```

All **16 coalitions** are evaluated through all **24 permutations**, yielding exact Shapley values. Raw values are then allocated to the signed total change, so the reported attribution reconciles to the observed KPI movement.

### 4. Significance and multiple testing

- Additive KPI comparisons use a percentile bootstrap over daily totals.
- Ratio KPI comparisons use a paired, day-level percentile bootstrap. Each matched date contributes its numerator and denominator together, preserving the ratio-of-sums definition and the weekday alignment of the expected baseline.
- The two-proportion z-test and permutation-test utilities remain available for independent binomial and mean-comparison use cases; the diagnostic path uses the paired ratio bootstrap for ratio KPIs.
- Small-sample warnings are surfaced in the UI rather than hidden. The interval is conditional on the constructed weekday baseline; it does not fully propagate uncertainty from estimating that baseline.

### 5. Simpson's paradox and drill-down

Segment-level direction is compared with the aggregate direction. When a segment improves while the total worsens (or vice versa), the app flags a Simpson reversal and shows the weighted contribution that explains it. Drill-down ranks candidates by a specificity-weighted score:

```
additive: |segment relative change| × sqrt(before weight)
ratio: |segment contribution / aggregate baseline rate| × sqrt(max(before weight, after weight))
minimum weight = 0.01
```

This stops tiny segments with noisy percentage swings from dominating the diagnosis.

### 6. Deterministic narrative

Narratives are generated from the computed numbers and significance flags — no LLM, no hallucinated causes. The same inputs always produce the same sentence, and the sentence cites the actual values.

---

## Incident benchmark: simulated, clearly labelled

Three incidents are injected into the **real** order fact with `numpy.random.default_rng(42)`:

| Incident | Mechanism | Window | KPI |
|---|---|---|---|
| Credit-card payment outage (SP) | demand removal | 2018-02-01 → 2018-02-07 | Revenue |
| Low-price `bed_bath_table` promotion | mix shift (duplicated real orders) | 2018-07-01 → 2018-07-10 | Average order value |
| SP logistics failure | service failure | 2018-06-01 → 2018-06-05 | Cancellation rate |

Each is run at **10%, 20% and 40%** severity. The expected frame is weekday-matched (previous four weeks), not a scaled 28-day block.

| Incident | Severity | Affected orders | Detected | Top-1 | Top-3 | Direction |
|---|---:|---:|---:|---:|---:|---:|
| Payment outage | 10% | 49 | No | No | **Yes** | Yes |
| Payment outage | 20% | 98 | No | **Yes** | **Yes** | Yes |
| Payment outage | 40% | 196 | **Yes** | **Yes** | **Yes** | Yes |
| Mix shift | 10% | 14 | No | No | No | Yes |
| Mix shift | 20% | 28 | No | No | No | Yes |
| Mix shift | 40% | 56 | No | No | No | Yes |
| Logistics failure | 10% | 57 | No | **Yes** | **Yes** | Yes |
| Logistics failure | 20% | 57 | **Yes** | **Yes** | **Yes** | Yes |
| Logistics failure | 40% | 57 | **Yes** | **Yes** | **Yes** | Yes |

**Last committed benchmark snapshot:** top-1 **55.6%**, top-3 **66.7%**, detection **33.3%**, precision **0.60**, recall **0.333**, false-positive rate **50%** (2 of 4 clean control windows flagged). These are historical artifact values; rerun `python -m retailpulse.pipeline` with the nine raw CSVs to refresh them after the latest diagnostic changes.

These numbers are deliberately reported without polish:

- **Top-1/top-3 attribution is useful even when significance is not reached.** Direction is correct in all nine runs.
- **Detection is power-limited.** Seven-day windows with a minimum of three baseline observations often cannot clear a corrected significance threshold at 10% severity — especially for a mix shift that moves AOV by only 5–6%.
- **Two control windows flag.** January and July 2018 have genuine marketplace volatility; the screen is sensitive, and the benchmark exposes that rather than hiding it.
- **The mix-shift incident is the hardest.** Duplicating low-price orders changes composition, not unit price, and the ten-day window is short relative to normal category variation. The engine gets the direction right but does not rank the category first.

This is the honest result of running the same diagnostic code used in the app, not a hand-tuned demo.

---

## Data provenance

- **Dataset:** [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle `olistbr/brazilian-ecommerce`).
- **Mirror used for this build:** public Hugging Face mirror [`bulutttt/olist-raw-data`](https://huggingface.co/datasets/bulutttt/olist-raw-data) (Kaggle CLI credentials were unavailable).
- **Raw files:** nine CSVs, ~120 MB, verified by schema and row count at ingestion.
- **Raw data is never committed.** Only derived, small artifacts are committed so the app and CI are reproducible without the 120 MB download.
- **Currency:** Brazilian Real (BRL). No silent currency conversion.
- **Revenue definition:** merchandise `order_items.price`, freight excluded. Cancelled/unavailable orders contribute zero revenue but remain in order counts.

Ingestion validates file presence, column sets, row counts, duplicate keys, required nulls, referential integrity and revenue reconciliation. Results are written to `data/processed/data_quality.json`.

---

## Repository layout

```
retailpulse/
├── app/
│   ├── streamlit_app.py          # single entry point + sidebar navigation
│   ├── components.py             # shared UI primitives, formatting, Plotly theme
│   └── views/                    # executive, autopsy, benchmark, methodology
├── src/retailpulse/
│   ├── config.py                 # paths, dimensions, KPI metadata
│   ├── schema.py                 # expected source schemas
│   ├── ingest.py                 # CSV validation + DuckDB loading
│   ├── cube.py                   # Parquet export
│   ├── baseline.py               # same-weekday baseline
│   ├── anomaly.py                # robust-z screening + severity
│   ├── decomposition.py          # additive and mix/rate effects
│   ├── shapley.py                # exact Shapley attribution
│   ├── significance.py           # z-test, bootstrap, permutation, BH
│   ├── simpson.py                # Simpson reversal detection
│   ├── drilldown.py              # ranked segment contributors
│   ├── narrative.py              # deterministic explanation text
│   ├── incidents.py              # seeded incident injectors
│   ├── evaluation.py             # weekday-matched benchmark + controls
│   ├── autopsy.py                # app-facing diagnostic engine
│   ├── ranking.py                # specificity-weighted candidate score
│   └── pipeline.py               # end-to-end orchestrator
├── sql/
│   ├── 01_staging.sql
│   ├── 02_daily_segment_cube.sql
│   └── 03_kpi_tree.sql
├── tests/                        # pytest regression and integration tests
├── docs/                         # architecture, KPI tree, PDF, screenshots
├── data/
│   ├── raw/                      # git-ignored Olist CSVs
│   ├── processed/                # committed Parquet + JSON artifacts
│   └── incidents/                # committed ground truth
├── .github/workflows/ci.yml      # lint, test, Docker build + health smoke test
├── Dockerfile
├── compose.yml
├── Makefile
├── requirements.txt
└── requirements-dev.txt
```

---

## Quickstart

### 1. Environment

Requires **Python 3.12+** (tested on 3.13.15; the Docker image uses 3.13).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt   # installs the package editable + test/docs deps
```

On macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

### 2. Add the raw data

Download the nine Olist CSVs and place them in `data/raw/`:

```
olist_customers_dataset.csv
olist_geolocation_dataset.csv
olist_order_items_dataset.csv
olist_order_payments_dataset.csv
olist_order_reviews_dataset.csv
olist_orders_dataset.csv
olist_products_dataset.csv
olist_sellers_dataset.csv
product_category_name_translation.csv
```

### 3. Rebuild everything

```powershell
python -m retailpulse.pipeline
```

This runs five stages: ingestion + SQL modelling + quality checks → Parquet export → baseline/anomaly detection → incident ground truth → incident benchmark. Expected runtime is well under a minute on a laptop.

### 4. Launch the app

```powershell
python -m streamlit run app/streamlit_app.py
```

Open <http://localhost:8501>. Deep links are supported, e.g. `/?page=Metric%20Autopsy`.

### Make targets

```bash
make install        # venv + dependencies
make pipeline       # rebuild artifacts
make test           # pytest
make lint           # ruff
make app            # streamlit
make docs           # diagrams + executive PDF
make docker-build   # build image
make docker-run     # run on :8501
```

---

## Docker

The image is self-contained: it copies the small processed artifacts and incident ground truth, so no raw data is needed at runtime.

```bash
docker build -t retailpulse:1.0.0 .
docker run --rm -p 8501:8501 --name retailpulse retailpulse:1.0.0
curl http://localhost:8501/_stcore/health
```

Or with Compose:

```bash
docker compose up --build
```

The container exposes a `HEALTHCHECK` against `/_stcore/health`. CI builds the image and runs the same health smoke test.

**Verified locally:** the image builds on `python:3.13-slim` (1.28 GB), reports `(healthy)` on `docker ps`, returns `ok` from `/_stcore/health`, and renders the full Executive Overview with the committed artifacts. The earlier Python 3.11 base was rejected by `numpy==2.5.5` / `scipy==1.18.1` (both require Python ≥ 3.12); the image, CI and `requires-python` were corrected to match.

---

## Streamlit Community Cloud

1. Push this repository to GitHub (public).
2. In Streamlit Community Cloud, choose **New app** → repository `Aadhi-vamshi/retailpulse` → branch `main` → main file `app/streamlit_app.py`.
3. Deploy. No secrets are required; the app reads committed artifacts from `data/processed/`.

> **Local verification note:** deployment requires interactive OAuth/account access that was not available in this headless environment, so the public Cloud URL was **not** created here. The repository is structured for one-click deployment.

---

## Quality gates

| Gate | Command | Status |
|---|---|---|
| Unit tests | `python -m pytest -q` | Run in GitHub Actions; see the latest CI run |
| Lint | `ruff check src app tests` | Run in GitHub Actions; see the latest CI run |
| Byte-compile | `python -m compileall -q src app docs` | **passed** |
| Data quality | pipeline output | **all checks true** |
| Revenue reconciliation | pipeline output | **difference 4 × 10⁻⁶ BRL** |
| Docker image | `docker build` + health check | **built, healthy, rendered** (1.28 GB) |
| CI (lint, tests, Docker) | GitHub Actions | The latest commit's run is authoritative; the original `main` run passed, and this improvement branch is being revalidated |
| Cloud deploy | Streamlit Cloud | **not created (auth required)** |

The test suite covers baseline construction, additive/mix-rate decomposition, Shapley efficiency and empty-dimension handling, significance and BH correction, Simpson detection, incident injection determinism, ranking, drill-down, narrative determinism, benchmark scoring, and the autopsy engine.

---

## Verification status: verified vs simulated

**Previously verified from the committed real-data pipeline run (not regenerated on the latest commit)**

- Row counts, schema validation, duplicate/null/orphan checks.
- Revenue and order-count reconciliation between `order_fact` and the cube.
- All KPI values in the snapshot table.
- Anomaly counts and severities.
- Shapley efficiency and decomposition identities (unit-tested).
- The test suite and Ruff result reported by GitHub Actions for the current source branch.
- Screenshots in `docs/screenshots/` are committed visual references captured from the running app; they have not been recaptured after the latest customer-definition text correction.
- Docker image build and container health check are covered by CI; the latest successful CI run verifies the image starts and answers the Streamlit health endpoint. It does not verify a full interactive page render.
- GitHub Actions CI: see the latest run linked from the badge; this validates lint, byte-compilation, tests, image build, and health smoke test, not a fresh Olist pipeline run.

**Simulated (clearly labelled in the app and artifacts)**

- The three incidents and their severities. They are perturbations of real orders, not observed business events.
- Benchmark detection/top-1/top-3/precision/recall/false-positive figures.
- The control-window outcomes.

**Not verified in this environment**

- A fresh end-to-end Olist ingestion, cube build, anomaly calculation, and incident benchmark after the latest diagnostic changes (the raw CSVs are not committed).
- Recaptured dashboard screenshots and regenerated executive PDF after the latest definition changes.
- Streamlit Community Cloud deployment (interactive OAuth/account access unavailable). The repository is deployment-ready, but no public Cloud URL was created.

No test, download, push, deployment or benchmark result in this README is fabricated. Where a step could not be completed, it is stated as such.

---

## Limitations

- **Short windows limit power.** Seven-day incident windows and a four-observation baseline make 10% effects hard to distinguish from noise after multiple-testing correction.
- **Primary-dimension attribution is a modelling choice.** Assigning each order to its largest-revenue category/payment/seller keeps the cube additive but can hide secondary effects within multi-category orders.
- **Ratio bootstrap uncertainty is conditional on the weekday-matched expected frame.** It resamples aligned daily numerator/denominator pairs but does not re-estimate the four-week baseline inside each bootstrap replicate.
- **Review data has reused `review_id`s.** The cube keeps the latest review per order; 789 reused IDs were observed in the raw data.
- **No causal claims.** The platform finds associations, decompositions and statistically screened movements. It does not identify causal effects without an experiment or a stronger design.
- **The benchmark is small.** Nine runs and four controls are enough to expose failure modes, not enough to estimate production accuracy.

---

## License

Code is released under the MIT License. The Olist dataset remains subject to its original Kaggle terms; raw CSVs are not redistributed here.
