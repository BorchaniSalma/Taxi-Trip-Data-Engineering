import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions
from elasticsearch import Elasticsearch, helpers
import logging
import os

# Elasticsearch address: http://elasticsearch:9200 inside Docker Compose
ES_HOST = os.environ.get('ES_HOST', 'http://localhost:9200')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Define the headers for the CSV file
headers = [
    "vendor_id", "pickup_datetime", "dropoff_datetime", "passenger_count",
    "trip_distance", "rate_code", "store_and_fwd_flag", "pu_location_id",
    "do_location_id", "payment_type", "fare_amount", "extra", "mta_tax",
    "tip_amount", "tolls_amount", "improvement_surcharge", "total_amount",
    "congestion_surcharge", "airport_fee"
]


class ParseCSV(beam.DoFn):
    """
    A DoFn to parse each line of CSV into a dictionary.
    """

    def process(self, element):
        import csv
        from io import StringIO

        reader = csv.DictReader(StringIO(element), fieldnames=headers)

        for row in reader:
            if row:
                yield row
            else:
                logger.error(f"Failed to parse row: {element}")


class FilterShortTrips(beam.DoFn):
    """
    A DoFn to filter out trips with a distance less than 0.1 miles.
    """

    def process(self, element):
        if element:
            try:
                trip_distance = float(element.get('trip_distance', 0))
                if trip_distance >= 0.1:
                    yield element
            except Exception as e:
                logger.error(f"Error processing row: {element}, Error: {e}")
        else:
            logger.error(f"Received None element: {element}")


class CalculateTotalFare(beam.DoFn):
    """
    A DoFn to calculate the total fare amount by adding fare_amount and tip_amount.
    """

    def process(self, element):
        if element:
            try:
                fare_amount = float(element.get('fare_amount', 0))
                tip_amount = float(element.get('tip_amount', 0))
                # Beam DoFns must not modify their input: emit a new dict
                yield {**element, 'total_fare_amount': fare_amount + tip_amount}
            except Exception as e:
                logger.error(f"Error calculating fare: {element}, Error: {e}")
        else:
            logger.error(f"Received None element: {element}")


def doc_id(doc):
    """
    Stable document id, so that re-running the pipeline overwrites documents
    instead of adding duplicates.
    """
    if 'pickup_location_id' in doc:
        return f"pickup-{doc['pickup_location_id']}"
    return f"dropoff-{doc['dropoff_location_id']}"


class WriteToElasticsearch(beam.DoFn):
    """
    A DoFn that writes batches of documents with the Elasticsearch bulk API
    (one request per batch instead of one per document).
    """

    def __init__(self, es_index, es_host=ES_HOST):
        self.es_index = es_index
        self.es_host = es_host
        self.es = None

    def setup(self):
        self.es = Elasticsearch([self.es_host])

    def process(self, batch):
        actions = [
            {'_index': self.es_index, '_id': doc_id(doc), '_source': doc}
            for doc in batch if doc
        ]
        if not actions:
            return
        indexed, errors = helpers.bulk(self.es, actions, raise_on_error=False)
        if errors:
            logger.error(f"{len(errors)} documents failed to index: {errors[:3]}")
        yield indexed

    def teardown(self):
        if self.es is not None:
            self.es.close()


def to_pickup_doc(location_and_average):
    """Turn (pickup location, average total fare) into an index document."""
    location_id, average_total_fare = location_and_average
    return {'pickup_location_id': int(location_id),
            'average_total_fare': average_total_fare}


def to_dropoff_doc(location_and_average):
    """Turn (dropoff location, average distance) into an index document."""
    location_id, average_trip_distance = location_and_average
    return {'dropoff_location_id': int(location_id),
            'average_trip_distance': average_trip_distance}


def build_pipeline(lines):
    """
    Apply the transformations to CSV lines (without the header).

    Args:
        lines (PCollection[str]): Raw CSV lines.

    Returns:
        tuple: (pickup documents, dropoff documents) PCollections.
    """
    # Parse CSV, drop empty rows, filter short trips, add the total fare
    trips = (
        lines
        | 'Parse CSV' >> beam.ParDo(ParseCSV())
        | 'Filter None Rows' >> beam.Filter(lambda x: x is not None)
        | 'Filter Short Trips' >> beam.ParDo(FilterShortTrips())
        | 'Calculate Total Fare' >> beam.ParDo(CalculateTotalFare())
    )

    # Average total fare per pickup location. Mean.PerKey combines values
    # incrementally instead of holding every trip of a location in memory
    # like GroupByKey does.
    pickup_location_fare = (
        trips
        | 'Key Fare by Pickup Location' >> beam.Map(
            lambda x: (x['pu_location_id'], x['total_fare_amount']))
        | 'Average Fare per Pickup Location' >> beam.combiners.Mean.PerKey()
        | 'To Pickup Documents' >> beam.Map(to_pickup_doc)
    )

    # Average trip distance per dropoff location
    dropoff_location_distance = (
        trips
        | 'Key Distance by Dropoff Location' >> beam.Map(
            lambda x: (x['do_location_id'], float(x['trip_distance'])))
        | 'Average Distance per Dropoff Location' >> beam.combiners.Mean.PerKey()
        | 'To Dropoff Documents' >> beam.Map(to_dropoff_doc)
    )

    return pickup_location_fare, dropoff_location_distance


def run_pipeline(input_file, es_index):
    """
    Run the Apache Beam pipeline to process NYC taxi trip data and write results to Elasticsearch.

    Args:
        input_file (str): Path to the input CSV file.
        es_index (str): Name of the Elasticsearch index to write data to.
    """
    options = PipelineOptions()
    with beam.Pipeline(options=options) as p:
        lines = p | 'Read CSV' >> beam.io.ReadFromText(input_file, skip_header_lines=1)
        pickup_location_fare, dropoff_location_distance = build_pipeline(lines)

        # Write results to Elasticsearch
        (
            pickup_location_fare
            | 'Batch Pickup Documents' >> beam.BatchElements(max_batch_size=500)
            | 'Write Pickup Fare to Elasticsearch' >> beam.ParDo(WriteToElasticsearch(es_index))
        )

        (
            dropoff_location_distance
            | 'Batch Dropoff Documents' >> beam.BatchElements(max_batch_size=500)
            | 'Write Dropoff Distance to Elasticsearch' >> beam.ParDo(WriteToElasticsearch(es_index))
        )


if __name__ == "__main__":
    input_file = os.environ.get("INPUT_FILE", "/app/data/yellow_tripdata_2022-01.csv")
    es_index = 'nyc_taxi_trip_data'  # Elasticsearch index name
    logger.info("Starting pipeline")
    run_pipeline(input_file, es_index)
    logger.info("Pipeline finished")
