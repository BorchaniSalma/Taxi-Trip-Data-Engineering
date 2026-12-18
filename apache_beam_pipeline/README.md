# Apache Beam pipeline

The pipeline reads `data/yellow_tripdata_2022-01.csv`, then:

1. filters out trips shorter than 0.1 miles;
2. computes the total fare of each trip (fare amount + tip amount);
3. averages the total fare per pickup location and the trip distance per dropoff location (`Mean.PerKey`);
4. writes the results in bulk to the Elasticsearch index `nyc_taxi_trip_data`, with stable document ids (`pickup-<id>`, `dropoff-<id>`).

| File | Purpose |
|---|---|
| `pipeline.py` | Transforms (`build_pipeline`) and the bulk writer (`WriteToElasticsearch`) |
| `create_index.py` | Waits for Elasticsearch, then creates the index and its mapping |

## Run

From the repository root, after `./scripts/download_data.sh`:

```bash
docker compose -f docker/docker-compose.yml up --build
```

| Environment variable | Default | Docker Compose value |
|---|---|---|
| `ES_HOST` | `http://localhost:9200` | `http://elasticsearch:9200` |
| `INPUT_FILE` | `/app/data/yellow_tripdata_2022-01.csv` | same, with `data/` mounted at `/app/data` |

See the [main README](../README.md) for the full setup.
