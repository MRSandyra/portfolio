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
| **Data Engineering / Analytics Engineering** | Replay-safe data pipelines, governed transformations, data-quality checks, and analytical dashboards. | FulfillIQ reconciled local and AWS results across **98,665 orders**; PanganWatch migration matched **164,750 price** and **269,496 weather** records. [FulfillIQ](https://github.com/MRSandyra/fulfilliq) · [PanganWatch](https://github.com/MRSandyra/PanganWatch) · [Jakarta Air Quality Pipeline](./jakarta-air-quality-pipeline) · [Fraud Pipeline](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) |
| **Data Analyst / BI Analyst** | Auditable multi-source analysis, controlled comparisons, and reports that state assumptions and data limits. | Corporate travel data reconciles to **135,944 round trips** (synthetic dataset); the inequality report is reproducible from a documented **1,600-row sample**. [Corporate Travel Spend Analysis](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) · [Global Income Inequality](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) · [IndoStock Analyzer](./IndoStock%20Analyzer) |
| **Applied AI / ML** | Retrieval, text-to-SQL, recommendation, and time-aware ML projects with explicit evaluation. | NusaLens retrieval nDCG@10 improved **0.390 → 0.630**, while answer fact coverage remains **68.6% vs. the 80% target**; LoL prediction reached **0.784 ROC-AUC at 10 minutes** and **0.867 at 20 minutes**. [NusaLens](https://github.com/MRSandyra/NusaLens) · [League of Legends Analytics](./League%20of%20Legends%20Challenger%20Rank%20Analytics) · [Tokopedia Sentiment Analysis](./Sentiment%20Analysis%20Tokopedia) · [Anime Recommender](https://github.com/MRSandyra/anime-recommender) |

---

## Selected work

These projects show the range of my work: applied AI, cloud analytics, governed data platforms, and decision-focused dashboards. Click any image for the project source or case study.

<table>
  <tr>
    <td width="50%">
      <a href="https://github.com/MRSandyra/fulfilliq">
        <img src="https://raw.githubusercontent.com/MRSandyra/fulfilliq/main/docs/assets/dashboard-overview.png" alt="FulfillIQ delivery performance dashboard with order, eligibility, and late-delivery metrics" />
      </a>
      <br />
      <sub><b>FulfillIQ</b>: a delivery dashboard whose local and AWS results reconcile exactly.</sub>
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
        <img src="https://raw.githubusercontent.com/MRSandyra/NusaLens/main/reports/figures/11_ui_sql.png" alt="NusaLens answering an Indonesian public-data question and charting the result" />
      </a>
      <br />
      <sub><b>NusaLens</b>: an Indonesian-language assistant that shows its sources and generated SQL.</sub>
    </td>
  </tr>
</table>

### Data Engineering & Analytics Engineering

### FulfillIQ: cloud delivery performance dashboard

- **Problem:** Delivery metrics become hard to trust when local analysis, cloud processing, and dashboard definitions drift apart.
- **Built:** A one-row-per-order data model, replay-safe AWS pipeline, independent DuckDB reference, and browser dashboard that receives aggregate data only.
- **Evidence:** Local and AWS results matched across **98,665 orders** and **96,384 eligible deliveries**, producing the same **6.71% late-delivery rate**. All 987 placement batches and 964 outcome batches completed without full-run quarantine records.

[Source & case study](https://github.com/MRSandyra/fulfilliq) · [Dashboard preview](https://github.com/MRSandyra/fulfilliq/blob/main/docs/assets/dashboard-overview.png) · [Run locally](https://github.com/MRSandyra/fulfilliq#local-quick-start-with-synthetic-data)

**Stack:** Python · DuckDB · AWS · Terraform · React · TypeScript · Vite

---

### PanganWatch: governed food-price intelligence

- **Problem:** Provincial price rankings can mislead decision-makers when source coverage is incomplete or a migration silently changes the numbers.
- **Built:** A Databricks Lakehouse with Bronze, Silver, Gold, and governance layers, plus a separate local Airflow/dbt implementation for comparison.
- **Evidence:** The migration replay matched **164,750 price** and **269,496 weather** records without missing or unexpected rows. The analysis also exposed the real limitation: price coverage reaches **34 of 38 provinces** and **8 of 14 reference commodities**, so incomplete regions should not be ranked as if coverage were national.

[Source & case study](https://github.com/MRSandyra/PanganWatch) · [Key findings](https://github.com/MRSandyra/PanganWatch#2-key-findings) · [Run locally](https://github.com/MRSandyra/PanganWatch#6-quick-start)

**Stack:** Databricks · PySpark · Delta Lake · Airflow · dbt · PostgreSQL · Docker

---

### Applied AI & ML

#### NusaLens: AI assistant for Indonesian public data

- **Problem:** Public-policy questions often require both structured indicators and supporting documents, while a language model alone can produce plausible but unsupported answers.
- **Built:** A local assistant that routes Indonesian questions to SQL, document search, or both; every answer can expose its citations, SQL, and confidence.
- **Evidence:** Search quality improved from **0.390 to 0.630 nDCG@10**, SQL execution passed **35/35** cases, and the router passed **119/120**. The answer-writing layer remains below its release target (**68.6% vs 80% fact coverage**), so the project is presented as evaluated research rather than a production-ready policy tool. A lightweight offline smoke check reviews the stored evidence and failure states without Docker, Ollama, models, or datasets, while preserving the `NOT_MET` production gate.

[Source & case study](https://github.com/MRSandyra/NusaLens) · [UI preview](https://github.com/MRSandyra/NusaLens/blob/main/reports/figures/11_ui_sql.png) · [Offline review](https://github.com/MRSandyra/NusaLens#lightweight-offline-review)

**Stack:** Python · PostgreSQL · pgvector · Ollama · FastAPI · Streamlit · Docker

---

### Anime Recommender: explainable content-based discovery

- **Problem:** Genre filters alone do not capture the story, themes, and tone that make one title feel similar to another.
- **Built:** A FastAPI and Streamlit experience where viewers choose up to three familiar titles, search a catalog of **more than 27,000 anime**, and receive visual suggestions with plain-language reasons based on shared genres, themes, or story signals. A popularity-based fallback handles cases without a close content match.
- **Evidence:** A fresh clone can build and run a deterministic 12-title demo, while tests cover invalid, duplicate, unknown, empty, ranking, and fallback states. The recommender remains content-based: it stores no accounts, watch history, or personal ratings, and full-catalog quality depends on available descriptions and tags.

[Source](https://github.com/MRSandyra/anime-recommender) · [UI preview](https://github.com/MRSandyra/anime-recommender/blob/master/docs/screenshots/anime-recommender.png) · [Development guide](https://github.com/MRSandyra/anime-recommender/docs/DEVELOPMENT.md)

**Stack:** Python · TF-IDF · Qdrant · scikit-learn · FastAPI · Streamlit

---

## More projects

Each entry leads to the implementation and its reproducible evidence. **Preview** opens a screenshot; **Local app** means the interface is reproducible from source but is not publicly deployed.

### Data engineering

| Project | What it demonstrates | Explore |
|---|---|---|
| [Fraud & Transaction Risk Pipeline](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) | Contract-checked Kafka/Spark and Airflow/dbt paths feeding an investigation dashboard; analysis separates a rate spike from its true volume cause. | [Source](https://github.com/MRSandyra/fraud-transaction-risk-pipeline) · [Preview](https://github.com/MRSandyra/fraud-transaction-risk-pipeline/blob/main/docs/dashboard.png) |
| [Jakarta Air Quality Pipeline](./jakarta-air-quality-pipeline) | Hourly OpenAQ/BMKG pipeline whose quality checks found **25 of 27 nearby stations stale**, turning data quality into a maintenance priority. | [Case study / local app](./jakarta-air-quality-pipeline) |
| [Wikipedia Edit Stream Analytics](https://github.com/MRSandyra/wikipedia-edit-stream-analytics) | Explainable moderation queue using six transparent signals, a 0–100 score, and 60-second dashboard refreshes. | [Source / local app](https://github.com/MRSandyra/wikipedia-edit-stream-analytics) |

### Analytics & decision support

| Project | What it demonstrates | Explore |
|---|---|---|
| [Corporate Travel Spend Analysis](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) | Reconciles synthetic **271,888 flight legs**, **40,552 hotel stays**, and **1,340 users** into **135,944 round trips** for route- and cabin-controlled agency comparisons plus company and hotel analysis. | [Case study](./Capstone%20Project%20-%20Analisis%20Data%20Penerbangan) |
| [Global Income Inequality](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) | Reproducible Lorenz curves and grouped Gini analysis from a committed **1,600-row sample**, with survey-comparability limits made explicit. | [Case study](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients) · [Preview](./Global%20Income%20Inequality%20-%20Visualizing%20Lorenz%20Curves%20%26%20Gini%20Coefficients/report/assets/lorenz_idn_2019.png) |
| [IndoStock Analyzer](./IndoStock%20Analyzer) | Traceable exploratory indicators with source, freshness, failure, and coverage reporting, plus a browser-only dashboard that keeps imported reports local. | [Case study](./IndoStock%20Analyzer) · [Local dashboard](./IndoStock%20Analyzer/dashboard/index.html) |
| [Cybersecurity Anomaly Detection](./Cybersecurity%20Anomali%20Detection) | Security-hardened log triage for 11 suspicious request patterns, with isolated uploads, safe password resets, and a `public/`-only web root. | [Source / local app](./Cybersecurity%20Anomali%20Detection) |

### Machine learning & applied AI

| Project | What it demonstrates | Explore |
|---|---|---|
| [League of Legends Challenger Analytics](./League%20of%20Legends%20Challenger%20Rank%20Analytics) | Time-aware win prediction with a one-time future holdout: **0.784 ROC-AUC at 10 minutes** and **0.867 at 20 minutes**. | [Case study](./League%20of%20Legends%20Challenger%20Rank%20Analytics) · [Preview](./League%20of%20Legends%20Challenger%20Rank%20Analytics/reports/generated/portfolio-visuals/final_holdout_auc.svg) |
| [Tokopedia Sentiment Analysis](./Sentiment%20Analysis%20Tokopedia) | Three-class review triage across **65,543 reviews**; shows why 81.68% accuracy can still mean only **44.91% macro-F1** under heavy imbalance. | [Case study](./Sentiment%20Analysis%20Tokopedia) · [Preview](./Sentiment%20Analysis%20Tokopedia/docs/assets/benchmark-overview.svg) |
| [Chest X-ray Analysis Research Prototype](./lung-diagnosis) | Laravel/Flask prototype that returns scores for 11 labels from an X-ray and 13 symptom inputs; the reported **0.7586 validation AUC** is internal evidence, not an independent or clinical evaluation. | [Case study / local app](./lung-diagnosis) |
| [NusaLens](https://github.com/MRSandyra/NusaLens) | Indonesian-language assistant combining SQL and document retrieval, with a clearly documented answer-quality gate that remains unmet. | [Case study](https://github.com/MRSandyra/NusaLens) |

---

## Technical toolbox

- **Languages:** Python, SQL, TypeScript, PHP
- **Data & ML:** Pandas, NumPy, scikit-learn, TensorFlow, PyArrow, Sentence Transformers
- **Pipelines & platforms:** Airflow, dbt, Kafka, Spark, Databricks, AWS, Terraform
- **Storage & serving:** PostgreSQL, pgvector, Qdrant, DuckDB, ClickHouse, Delta Lake, FastAPI
- **Interfaces:** React, Streamlit, Superset, Metabase, Plotly, Matplotlib
- **Quality:** pytest, data contracts, holdout design, reconciliation, lineage, CI

---

## Contact

[Portfolio website](https://mrsandyra.netlify.app/) · [GitHub @MRSandyra](https://github.com/MRSandyra)
