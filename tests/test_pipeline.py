from unittest import mock

import apache_beam as beam
import pipeline
from apache_beam.testing.test_pipeline import TestPipeline
from apache_beam.testing.util import assert_that, equal_to
from pipeline import CalculateTotalFare, FilterShortTrips, ParseCSV, WriteToElasticsearch, build_pipeline, doc_id


def csv_line(pu, do, distance, fare, tip):
    """One CSV line in the column order of the 2022 yellow taxi data."""
    return f"1,2022-01-01 00:00:00,2022-01-01 00:10:00,1,{distance},1,N,{pu},{do},1,{fare},0.5,0.5,{tip},0,0.3,0,2.5,0"


def test_parse_csv_maps_columns():
    with TestPipeline() as p:
        rows = (
            p
            | beam.Create([csv_line(237, 236, 1.5, 10, 2)])
            | beam.ParDo(ParseCSV())
            | beam.Map(lambda r: (r["pu_location_id"], r["do_location_id"], r["trip_distance"], r["tip_amount"]))
        )
        assert_that(rows, equal_to([("237", "236", "1.5", "2")]))


def test_filter_short_trips():
    trips = [
        {"trip_distance": "0.05"},
        {"trip_distance": "0.1"},
        {"trip_distance": "2.0"},
        {"trip_distance": "not a number"},
    ]
    with TestPipeline() as p:
        kept = p | beam.Create(trips) | beam.ParDo(FilterShortTrips()) | beam.Map(lambda r: r["trip_distance"])
        assert_that(kept, equal_to(["0.1", "2.0"]))


def test_calculate_total_fare():
    with TestPipeline() as p:
        totals = (
            p
            | beam.Create([{"fare_amount": "10.5", "tip_amount": "2"}])
            | beam.ParDo(CalculateTotalFare())
            | beam.Map(lambda r: r["total_fare_amount"])
        )
        assert_that(totals, equal_to([12.5]))


def test_build_pipeline_averages_per_location():
    lines = [
        csv_line(pu=1, do=2, distance=1.0, fare=10, tip=2),  # total 12
        csv_line(pu=1, do=3, distance=3.0, fare=20, tip=0),  # total 20
        csv_line(pu=4, do=2, distance=2.0, fare=5, tip=1),  # total 6
        csv_line(pu=9, do=9, distance=0.05, fare=99, tip=0),  # too short
    ]
    with TestPipeline() as p:
        pickup, dropoff = build_pipeline(p | beam.Create(lines))
        assert_that(
            pickup,
            equal_to(
                [
                    {"pickup_location_id": 1, "average_total_fare": 16.0},
                    {"pickup_location_id": 4, "average_total_fare": 6.0},
                ]
            ),
            label="pickup",
        )
        assert_that(
            dropoff,
            equal_to(
                [
                    {"dropoff_location_id": 2, "average_trip_distance": 1.5},
                    {"dropoff_location_id": 3, "average_trip_distance": 3.0},
                ]
            ),
            label="dropoff",
        )


def test_doc_id_is_stable():
    assert doc_id({"pickup_location_id": 7, "average_total_fare": 1.0}) == "pickup-7"
    assert doc_id({"dropoff_location_id": 7, "average_trip_distance": 1.0}) == "dropoff-7"


def test_write_to_elasticsearch_sends_one_bulk_request_per_batch():
    batch = [
        {"pickup_location_id": 1, "average_total_fare": 16.0},
        {"dropoff_location_id": 2, "average_trip_distance": 1.5},
    ]
    writer = WriteToElasticsearch("test_index", es_host="http://es:9200")
    with (
        mock.patch.object(pipeline, "Elasticsearch"),
        mock.patch.object(pipeline.helpers, "bulk", return_value=(2, [])) as bulk,
    ):
        writer.setup()
        assert list(writer.process(batch)) == [2]

    bulk.assert_called_once()
    actions = bulk.call_args.args[1]
    assert [a["_id"] for a in actions] == ["pickup-1", "dropoff-2"]
    assert {a["_index"] for a in actions} == {"test_index"}
