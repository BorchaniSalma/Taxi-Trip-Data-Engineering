#!/usr/bin/env bash
# Download the NYC TLC yellow taxi trips for January 2022 (about 38 MB of
# Parquet) into data/, then convert it to the CSV read by the Beam pipeline.
set -euo pipefail

cd "$(dirname "$0")/.."

URL="https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2022-01.parquet"
PARQUET="data/yellow_tripdata_2022-01.parquet"
CSV="data/yellow_tripdata_2022-01.csv"

mkdir -p data

if [ -f "$PARQUET" ]; then
  echo "$PARQUET already exists, skipping download."
else
  echo "Downloading $URL"
  curl -fL --retry 3 -o "$PARQUET.part" "$URL"
  mv "$PARQUET.part" "$PARQUET"
fi

if [ -f "$CSV" ]; then
  echo "$CSV already exists, skipping conversion."
else
  python preprocess_data.py
fi
