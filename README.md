# NYC Taxi Trip Data Engineering

**A batch data pipeline on 2.4 million NYC taxi trips.** An Apache Beam job cleans the trips, aggregates them per location and bulk-loads the results into Elasticsearch, all in Docker Compose. SQL analytics run with DuckDB directly on the Parquet file.

[![CI](https://github.com/BorchaniSalma/Taxi-Trip-Data-Engineering/actions/workflows/ci.yml/badge.svg)](https://github.com/BorchaniSalma/Taxi-Trip-Data-Engineering/actions/workflows/ci.yml)
[![Secret scan](https://github.com/BorchaniSalma/Taxi-Trip-Data-Engineering/actions/workflows/gitleaks.yml/badge.svg)](https://github.com/BorchaniSalma/Taxi-Trip-Data-Engineering/actions/workflows/gitleaks.yml)
[![codecov](https://codecov.io/gh/BorchaniSalma/Taxi-Trip-Data-Engineering/branch/main/graph/badge.svg)](https://codecov.io/gh/BorchaniSalma/Taxi-Trip-Data-Engineering)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)

## Contents

1. [Architecture](#architecture)
2. [Features](#features)
3. [Tech stack](#tech-stack)
4. [Results](#results)
5. [How to run](#how-to-run)
6. [Project structure](#project-structure)
7. [What I'd do next](#what-id-do-next)

## Architecture

```mermaid
flowchart LR
    tlc[("NYC TLC<br/>yellow_tripdata_2022-01.parquet")] -->|scripts/download_data.sh| parquet[("data/*.parquet")]
    parquet -->|preprocess_data.py| csv[("data/*.csv")]
    parquet -->|run_queries.py| duck["DuckDB<br/>SQL analytics"]

    subgraph compose["Docker Compose"]
        beam["Apache Beam pipeline<br/>parse → filter → total fare<br/>→ averages per location"]
        es[("Elasticsearch 7.17<br/>index nyc_taxi_trip_data")]
    end

    csv -->|mounted read-only| beam
    beam -->|bulk API| es
    es -->|read_index.py| out([results])
```

## Features

- **Apache Beam pipeline** ([`apache_beam_pipeline/pipeline.py`](apache_beam_pipeline/pipeline.py)):
  1. Parses the CSV and filters out trips shorter than 0.1 miles.
  2. Computes each trip's total fare (fare + tip).
  3. Averages the total fare per **pickup** location and the trip distance per **dropoff** location, with Beam's `Mean.PerKey` combiner.
- **Elasticsearch loading:**
  - Documents are batched (`BatchElements`) and written with the **bulk API**, one request per batch.
  - Stable document ids (`pickup-<id>`, `dropoff-<id>`) make re-runs idempotent.
  - The index and its mapping are created by [`create_index.py`](apache_beam_pipeline/create_index.py), which also waits until Elasticsearch is up.
- **SQL analytics without a database server:** [`run_queries.py`](run_queries.py) exposes the Parquet file as a table in DuckDB and runs [`sql_queries/queries.sql`](sql_queries/queries.sql).
- **Reproducible setup:**
  - A script downloads the official TLC data.
  - Docker Compose runs Elasticsearch and the pipeline, and the dataset is mounted rather than baked into the image.
  - The Elasticsearch host is configurable with `ES_HOST`.
- **Tested:** Beam `TestPipeline` unit tests for every transform, a test of the bulk writer with Elasticsearch mocked, and DuckDB query tests. CI runs them with coverage (Codecov) after a ruff lint and format check.
- **Secure, reproducible setup:** dependencies locked with uv (`requirements.txt` for the Docker image is exported from `uv.lock`), pre-commit hooks, gitleaks secret scanning, Dependabot updates and a dev container.

## Tech stack

| Area | Tools |
|---|---|
| Processing | Apache Beam (Python SDK, DirectRunner) |
| Storage and search | Elasticsearch 7.17 |
| SQL analytics | DuckDB, SQL |
| Data preparation | pandas, PyArrow |
| Infrastructure | Docker, Docker Compose |
| Quality | uv, ruff, pre-commit, pytest + coverage, Beam `TestPipeline`, Codecov, gitleaks, Dependabot, GitHub Actions |

Dataset: [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), yellow taxis, January 2022.

## Results

The results of `queries.sql` on January 2022, as recorded in the file:

| Query | Result |
|---|---|
| Total trips | 2,463,931 |
| Average trip distance | 5.37 miles |
| Total tips | $5,878,189.20 |

| Top pickup locations (ID: trips) | Top drop-off locations (ID: trips) |
|---|---|
| 237: 121,630 | 236: 123,470 |
| 236: 120,814 | 237: 106,355 |
| 132: 103,485 | 141: 78,341 |
| 161: 88,237 | 239: 75,050 |
| 186: 80,580 | 161: 74,707 |

The location IDs are TLC taxi zones.

<!-- TODO(Salma): add a screenshot of the Elasticsearch results, e.g. the output of `python read_index.py`
or a Kibana view of the nyc_taxi_trip_data index, saved as docs/elasticsearch-results.png:
![Per-location averages in Elasticsearch](docs/elasticsearch-results.png) -->

## How to run

**Requirements:**
- Docker with Docker Compose
- Python 3.11
- Bash: Linux, macOS, or Git Bash/WSL on Windows

1. **Clone and install** the local tools with [uv](https://docs.astral.sh/uv/) (or open the folder in VS Code and choose **Reopen in Container**):

   ```bash
   git clone https://github.com/BorchaniSalma/Taxi-Trip-Data-Engineering.git
   cd Taxi-Trip-Data-Engineering
   uv sync                       # creates .venv from uv.lock
   source .venv/bin/activate     # Windows: .venv\Scripts\activate
   pre-commit install            # ruff, uv-lock and gitleaks before each commit
   ```

2. **Download the data.** This fetches the Parquet file (about 38 MB) and converts it to CSV in `data/`:

   ```bash
   ./scripts/download_data.sh
   ```

3. **Run the SQL queries** with DuckDB:

   ```bash
   python run_queries.py
   ```

4. **Run the Beam pipeline** and Elasticsearch:

   ```bash
   docker compose -f docker/docker-compose.yml up --build
   ```

   The `beam` container creates the index, processes the trips and exits. Elasticsearch keeps running.

5. **Read the results** from Elasticsearch on `localhost:9200`:

   ```bash
   python read_index.py
   ```

   To query another Elasticsearch instance, set `ES_HOST`, for example `ES_HOST=http://myhost:9200`.

6. **Run the tests:**

   ```bash
   pytest -q --cov
   ```

## Project structure

```
.
├── apache_beam_pipeline/
│   ├── pipeline.py          Beam transforms and bulk writer
│   └── create_index.py      Creates the Elasticsearch index and mapping
├── pyproject.toml, uv.lock  Dependencies (uv), pytest, coverage and ruff settings
├── docker/
│   ├── Dockerfile           Pipeline image (dataset mounted, not copied)
│   └── docker-compose.yml   Elasticsearch + pipeline
├── scripts/
│   └── download_data.sh     Downloads the TLC data and converts it to CSV
├── sql_queries/
│   └── queries.sql          Analytics queries and recorded results
├── preprocess_data.py       Parquet → CSV
├── run_queries.py           Runs queries.sql with DuckDB
├── read_index.py            Prints the documents in the index
└── tests/                   pytest + Beam TestPipeline tests
```

## What I'd do next

- **Streaming:** read trips from Kafka or Pub/Sub, with windowed aggregations in Beam.
- **Cloud:** run on Google Cloud Dataflow, with the infrastructure in Terraform.
- **Lakehouse:** write to Apache Iceberg or BigQuery and model the data with dbt.
- **Orchestration:** schedule the pipeline with Airflow or Dagster, with data-quality checks.
- **Visualization:** add Kibana to the Compose stack for dashboards on the index.

## License

[MIT](LICENSE) © Salma Borchani
