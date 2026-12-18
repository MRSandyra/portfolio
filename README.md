<div align="center">

# Rizky Sandyra: Data & AI Portfolio

**I build reliable data products that turn complex information into decisions people can act on.**

Data & ML Engineering · Analytics Engineering · Applied AI

[**View portfolio website ↗**](https://mrsandyra.netlify.app/) · [GitHub](https://github.com/MRSandyra)

</div>

---

## Explore by role

The same portfolio supports several role paths. This overview summarizes the work and its evidence; project pages contain the methods, implementation details, and limitations.

| Role path | What I built | Evidence and starting projects |
|---|---|---|
| **Data Engineering / Analytics Engineering** | Replay-safe data pipelines, governed transformations, data-quality checks, and dashboards connected to operational workflows. | FulfillIQ reconciled historical local and AWS results across **98,665 orders** and now adds a local operator workspace; PanganWatch migration matched **164,750 price** and **269,496 weather** records. [FulfillIQ](https://github.com/MRSandyra/fulfilliq) · [PanganWatch](https://github.com/MRSandyra/PanganWatch) · [SeismoScope](https://github.com/MRSandyra/seismoscope) · [Jakarta Air Quality Pipeline](./jakarta-air-quality-pipeline) · [Fraud Pipeline](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) |
| **Data Analyst / BI Analyst** | Auditable multi-source analysis, controlled comparisons, and reports that state assumptions and data limits. | Corporate travel data reconciles to **135,944 round trips** (synthetic dataset); the inequality report is reproducible from a documented **1,600-row sample**. [Corporate Travel Spend Analysis](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) · [Global Income Inequality](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) · [IndoStock Analyzer](./IndoStock%20Analyzer) |
| **Applied AI / ML** | Retrieval, text-to-SQL, recommendation, and controlled, time-aware ML experiments. | NusaLens source-backed fact coverage reached **97.1% and 100% on AI-created simulated question sets**, with human user validation pending; LoL v3 reached **0.803 ROC-AUC at 10 minutes** and **0.878 at 20 minutes**, with small paired gains on a shared future-Europe cohort. [NusaLens](https://github.com/MRSandyra/NusaLens) · [League of Legends Analytics](./League%20of%20Legends%20Challenger%20Rank%20Analytics) · [Tokopedia Sentiment Analysis](./Sentiment%20Analysis%20Tokopedia) · [Anime Recommender](https://github.com/MRSandyra/anime-recommender) |

---

## Selected work

These projects show the range of my work: applied AI, controlled ML experiments, cloud analytics, governed data platforms, interactive geospatial exploration, and decision-focused dashboards. Click any image for the project source or case study.

<table>
  <tr>
    <td width="50%">
      <a href="https://github.com/MRSandyra/fulfilliq">
        <img src="https://raw.githubusercontent.com/MRSandyra/fulfilliq/main/docs/assets/dashboard-overview.png" alt="Historical FulfillIQ dashboard showing Olist order volume, eligible deliveries, and delay patterns" />
      </a>
      <br />
      <sub><b>FulfillIQ</b>: historical delivery analytics plus a local workspace for operator follow-up. Image shows the historical dashboard.</sub>
    </td>
    <td width="50%">
      <a href="https://github.com/MRSandyra/fraud-transaction-risk-pipeline">
        <img src="https://raw.githubusercontent.com/MRSandyra/fraud-transaction-risk-pipeline/main/docs/dashboard.png" alt="Fraud monitoring dashboard with fraud rate, alert, and event-volume views" />
      </a>
      <br />
      <sub><b>Fraud monitoring pipeline</b>: streaming and batch data paths feeding an investigation dashboard.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <a href="./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients">
        <img src="./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients/report/assets/lorenz_idn_2019.png" alt="Lorenz curve for Indonesia in 2019" />
      </a>
      <br />
      <sub><b>Income inequality analysis</b>: reproducible Lorenz curves with clear comparison limits.</sub>
    </td>
    <td width="50%">
      <a href="https://github.com/MRSandyra/NusaLens">
        <img src="https://raw.githubusercontent.com/MRSandyra/NusaLens/main/reports/figures/20_ui_sql_chart.png" alt="NusaLens displaying an Indonesian public-data answer with a chart and supporting sources" />
      </a>
      <br />
      <sub><b>NusaLens</b>: a local research assistant for students, researchers, and policy analysts, with answers linked to their sources.</sub>
    </td>
  </tr>
</table>

### Data Engineering & Analytics Engineering

### FulfillIQ: delivery analytics & local operator workflow

- **Problem:** Teams need trustworthy delivery metrics and a reliable record of who is following up on delayed orders.
- **Built:** Historical AWS/DuckDB analytics plus a local workspace for order-file imports, explained attention priorities, operator assignments, handling statuses, and saved notes/history. Conflicting edits are detected before one operator overwrites another's work; failed imports retain the previous valid state.
- **Historical evidence:** An earlier AWS run matched local results across **98,665 Olist orders** and **96,384 eligible deliveries**, producing the same **6.71% late-delivery rate**. These figures describe Brazilian orders from 2016–2018.
- **Local evidence:** Recorded verification on **14 December 2026** reports **63 Python and 19 interface tests passing**, including data handling, competing edits, and backup/restore checks. Earlier synthetic capacity checks exercised **10,000 orders** and **five simulated operators**; real-store outcomes remain unmeasured.
- **Scope:** The operator workflow is a prototype for one configured store on one computer, using a provisional order-file format. Real-store testing and pilot requirements remain open; operational ML is disabled.

[Source & case study](https://github.com/MRSandyra/fulfilliq) · [Operator workspace preview](https://github.com/MRSandyra/fulfilliq/blob/main/docs/evidence/2026-12-13-local-implementation/ops-desktop.jpg) · [Local verification](https://github.com/MRSandyra/fulfilliq/blob/main/docs/evidence/2026-12-14-restoration/report.md) · [Run locally](https://github.com/MRSandyra/fulfilliq/blob/main/docs/local-operations-runbook.md)

**Stack:** Python · SQL · DuckDB · SQLite · AWS · Terraform · React · TypeScript · Vite

---

### PanganWatch: governed food-price intelligence

- **Problem:** Provincial price rankings can mislead decision-makers when source coverage is incomplete or a migration silently changes the numbers.
- **Built:** A Databricks Lakehouse with Bronze, Silver, Gold, and governance layers, plus a separate local Airflow/dbt implementation for comparison.
- **Evidence:** The migration replay matched **164,750 price** and **269,496 weather** records without missing or unexpected rows. The analysis also exposed the real limitation: price coverage reaches **34 of 38 provinces** and **8 of 14 reference commodities**, so incomplete regions should not be ranked as if coverage were national.

[Source & case study](https://github.com/MRSandyra/PanganWatch) · [Key findings](https://github.com/MRSandyra/PanganWatch#2-key-findings) · [Run locally](https://github.com/MRSandyra/PanganWatch#6-quick-start)

**Stack:** Databricks · PySpark · Delta Lake · Airflow · dbt · PostgreSQL · Docker

---

### SeismoScope: earthquake exploration from source to 3D

[![SeismoScope globe, earthquake list, and source details using the saved USGS demo](https://raw.githubusercontent.com/MRSandyra/seismoscope/main/docs/evidence/screenshots/overview-1440.png)](https://github.com/MRSandyra/seismoscope)

- **Problem:** A map alone makes it difficult to compare earthquake depths, follow an event sequence, and distinguish source revisions from changes in the underlying activity.
- **Built:** A USGS ingestion pipeline with duplicate-safe imports, observed-version history, and PostgreSQL/PostGIS storage, connected to a read-only FastAPI service and an Indonesian-language React/Three.js workspace. Linked globe, depth, and cross-section views share event selection; replay preserves a fixed set of records and versions. Separate demo and live modes include a 2D fallback, keyboard controls, and mobile layouts.
- **Evidence:** The saved demo contains **20 real USGS records** captured on **15 December 2026**. Recorded local verification reports **47 backend, 19 frontend, and 7 browser tests passing**, including offline demo checks. A separate **50,000-row synthetic database** benchmark recorded **314.14 ms API p95** under warmed, repeated-query conditions.
- **Scope:** Local exploration and learning for Indonesia and the surrounding region; source history includes only versions the app observed. Public deployment and hardware-GPU performance remain unverified; the app does not predict earthquakes.

[Source & case study](https://github.com/MRSandyra/seismoscope) · [Demo walkthrough](https://github.com/MRSandyra/seismoscope/blob/main/docs/demo-script.md) · [Verification & limits](https://github.com/MRSandyra/seismoscope/blob/main/docs/acceptance.md) · [Performance evidence](https://github.com/MRSandyra/seismoscope/blob/main/docs/performance.md) · [Run locally](https://github.com/MRSandyra/seismoscope#try-it-locally)

**Stack:** Python · PostgreSQL · PostGIS · FastAPI · React · TypeScript · Three.js · Docker · Playwright

---

### Applied AI & ML

#### League of Legends Analytics: controlled data-augmentation experiment

- **Problem:** More training matches may improve win prediction, but comparisons across different test cohorts cannot isolate the effect of the added data.
- **Built:** Cutoff-aware features at 10 and 20 minutes, chronological validation, and a v3 experiment comparing the original **2,000 Americas matches** with the same data plus **1,229 verified additions**, using the same pipeline and shared future-Europe evaluation cases.
- **Evidence:** ROC-AUC moved **0.799308 → 0.802644** at 10 minutes and **0.873998 → 0.878161** at 20 minutes. The primary paired 10-minute gain is **+0.003336**, with a **95% interval of [+0.000615, +0.006002]**. The gain is conditional on the fitted models and tested cohort; accuracy improvement is not established. Historical v1 and v3 scores use different holdouts.
- **Reproducible review:** A one-command **12-match synthetic demo** exercises the pipeline without API credentials or real match downloads. An offline page presents frozen real results without retraining models or rescoring real holdouts. Initial dependency installation may require network access.

[Source & case study](./League%20of%20Legends%20Challenger%20Rank%20Analytics) · [Paired evaluation](./League%20of%20Legends%20Challenger%20Rank%20Analytics/reports/training-v3/upgrade-report.md) · [Offline review page](./League%20of%20Legends%20Challenger%20Rank%20Analytics/docs/portfolio/index.html) · [Run demo](./League%20of%20Legends%20Challenger%20Rank%20Analytics#try-the-demo)

**Stack:** Python · pandas · scikit-learn · PyArrow · joblib · PowerShell · GitHub Actions

---

#### NusaLens: AI assistant for Indonesian public data

- **Problem:** Students, researchers, and policy analysts need to combine public indicators with explanatory documents, check countries and years, and retain sources for their research.
- **Built:** A local Indonesian-language assistant that combines World Bank figures and indexed Indonesian Wikipedia articles. It exposes supporting sources, flags partially answered questions, and abstains when evidence is insufficient.
- **Evidence:** On two simulated sets of **120 and 40 questions**, source-backed fact coverage reached **68/70 points (97.1%)** and **24/24 (100%)**; all **72 numerical checks** matched. The sets were created and reviewed by AI assistants, so these results still require validation with human participants.
- **Local readiness:** The repository reports **236 passing tests**, all 30 requests completing within 30 seconds in a five-user concurrency check, and 60 successful requests during a ten-minute run. Human user sessions and checks in the target hosting environment remain pending before public service.

[Source & case study](https://github.com/MRSandyra/NusaLens) · [UI preview](https://github.com/MRSandyra/NusaLens/blob/main/reports/figures/20_ui_sql_chart.png) · [Latest evaluation](https://github.com/MRSandyra/NusaLens/blob/main/reports/22_local_operations.md) · [Run locally](https://github.com/MRSandyra/NusaLens#mencoba-nusalens)

**Stack:** Python · PostgreSQL · pgvector · Ollama · FastAPI · Streamlit · Docker

---

### Anime Recommender: explainable content-based discovery

- **Problem:** Genre filters alone do not capture the story, themes, and tone that make one title feel similar to another.
- **Built:** A FastAPI and Streamlit experience where viewers choose up to three familiar titles, search a catalog of **more than 27,000 anime**, and receive visual suggestions with plain-language reasons based on shared genres, themes, or story signals. A popularity-based fallback handles cases without a close content match.
- **Evidence:** A fresh clone can build and run a deterministic 12-title demo, with tests for validation, ranking, and fallback states. Offline evaluation reports Precision@K, Recall@K, NDCG@K, coverage, and diversity using **genre overlap as a relevance proxy**; these metrics do not measure observed viewer satisfaction.

[Source](https://github.com/MRSandyra/anime-recommender) · [UI preview](https://github.com/MRSandyra/anime-recommender/blob/master/docs/screenshots/anime-recommender.png) · [Development & evaluation guide](https://github.com/MRSandyra/anime-recommender/blob/master/docs/DEVELOPMENT.md)

**Stack:** Python · TF-IDF · Qdrant · scikit-learn · FastAPI · Streamlit

---

## More projects

Each entry leads to the implementation and its reproducible evidence. **Preview** opens a screenshot; **Local app** means the interface is reproducible from source but is not publicly deployed.

### Data engineering

| Project | What it demonstrates | Explore |
|---|---|---|
| [SeismoScope](https://github.com/MRSandyra/seismoscope) | USGS ingestion with duplicate-safe imports and observed-version history, linked 3D globe/depth views, and fixed-record replay. Includes a **20-event real-data demo** and recorded local backend, frontend, and browser verification. | [Source / local app](https://github.com/MRSandyra/seismoscope) · [Preview](https://github.com/MRSandyra/seismoscope/blob/main/docs/evidence/screenshots/overview-1440.png) · [Demo guide](https://github.com/MRSandyra/seismoscope/blob/main/docs/demo-script.md) |
| [Fraud & Transaction Risk Pipeline](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) | PaySim demonstration with contract-checked Kafka/Spark and Airflow/dbt paths; investigates volume-driven fraud-rate spikes and a misleading NULL merchant bucket. | [Source](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) · [Preview](https://github.com/MRSandyra/fraud-transaction-risk-pipeline/blob/main/docs/dashboard.png) |
| [Jakarta Air Quality Pipeline](./jakarta-air-quality-pipeline) | Hourly OpenAQ/BMKG pipeline whose quality checks found **25 of 27 nearby stations stale**, turning data quality into a maintenance priority. | [Case study / local app](./jakarta-air-quality-pipeline) |
| [Wikipedia Edit Stream Analytics](https://github.com/MRSandyra/wikipedia-edit-stream-analytics) | Explainable moderation queue with six rules, a 0–100 score, and a triage-quality evaluator. The bundled 20-row evaluation uses synthetic labels; live detection quality needs human-reviewed edits. | [Source / local app](https://github.com/MRSandyra/wikipedia-edit-stream-analytics) · [Evaluation guide](https://github.com/MRSandyra/wikipedia-edit-stream-analytics#evaluating-detection-and-review-recommendations) |

### Analytics & decision support

| Project | What it demonstrates | Explore |
|---|---|---|
| [Corporate Travel Spend Analysis](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) | Reconciles synthetic **271,888 flight legs**, **40,552 hotel stays**, and **1,340 users** into **135,944 round trips** for route- and cabin-controlled agency comparisons plus company and hotel analysis. | [Case study](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) |
| [Global Income Inequality](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) | Reproducible Lorenz curves and grouped Gini analysis from a committed **1,600-row sample**, with survey-comparability limits made explicit. | [Case study](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) · [Preview](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients/report/assets/lorenz_idn_2019.png) |
| [IndoStock Analyzer](./IndoStock%20Analyzer) | Traceable exploratory indicators with source, freshness, and failure reporting. The browser-only dashboard distinguishes report coverage from the ticker-universe snapshot, keeps imported reports local, and makes the absence of validated trading-strategy evidence explicit. | [Case study](./IndoStock%20Analyzer) · [Local dashboard](./IndoStock%20Analyzer/dashboard/index.html) |
| [Cybersecurity Anomaly Detection](./Cybersecurity%20Anomali%20Detection) | Security-hardened log triage for 11 suspicious request patterns, with isolated uploads, safe password resets, and a `public/`-only web root. | [Source / local app](./Cybersecurity%20Anomali%20Detection) |

### Machine learning & applied AI

| Project | What it demonstrates | Explore |
|---|---|---|
| [League of Legends Challenger Analytics](./League%20of%20Legends%20Challenger%20Rank%20Analytics) | V3 controlled data augmentation: **0.803 ROC-AUC at 10 minutes** and **0.878 at 20 minutes**, with small paired gains on a shared future-Europe cohort; includes a synthetic demo and frozen-result review. | [Case study](./League%20of%20Legends%20Challenger%20Rank%20Analytics) · [Paired-gain preview](./League%20of%20Legends%20Challenger%20Rank%20Analytics/reports/generated/portfolio-visuals/v3_paired_auc_gain.svg) · [Run demo](./League%20of%20Legends%20Challenger%20Rank%20Analytics#try-the-demo) |
| [Tokopedia Sentiment Analysis](./Sentiment%20Analysis%20Tokopedia) | Three-class review triage across **65,543 reviews**; shows why 81.68% accuracy can still mean only **44.91% macro-F1** under heavy imbalance. | [Case study](./Sentiment%20Analysis%20Tokopedia) · [Preview](./Sentiment%20Analysis%20Tokopedia/docs/assets/benchmark-overview.svg) |
| [Chest X-ray Web and Model Integration Prototype](./lung-diagnosis) | Connects Laravel uploads and 13 symptom inputs to a Flask/DenseNet-169 service returning scores for 11 labels, with private image storage, authenticated access, and token-protected inference. Clinical performance remains unvalidated. | [Case study / local app](./lung-diagnosis) |
| [NusaLens](https://github.com/MRSandyra/NusaLens) | Local research assistant combining public figures and document context, with source inspection and partial-answer flags; simulated evaluation and local operations passed, with human validation and public hosting checks pending. | [Case study](https://github.com/MRSandyra/NusaLens) |

---

## Technical toolbox

- **Languages:** Python, SQL, TypeScript, PHP
- **Data & ML:** Pandas, NumPy, scikit-learn, TensorFlow, PyArrow, Sentence Transformers
- **Pipelines & platforms:** Airflow, dbt, Kafka, Spark, Databricks, AWS, Terraform
- **Storage & serving:** PostgreSQL, PostGIS, pgvector, Qdrant, DuckDB, SQLite, ClickHouse, Delta Lake, FastAPI
- **Interfaces:** React, Three.js, Streamlit, Superset, Metabase, Plotly, Matplotlib
- **Quality:** pytest, Playwright, data contracts, holdout design, reconciliation, lineage, CI

---

## Contact

[Portfolio website](https://mrsandyra.netlify.app/) · [GitHub @MRSandyra](https://github.com/MRSandyra)
