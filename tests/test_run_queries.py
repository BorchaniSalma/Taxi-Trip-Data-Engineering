import duckdb
import pytest

from run_queries import load_queries, run_queries


@pytest.fixture
def trips_parquet(tmp_path):
    path = tmp_path / 'trips.parquet'
    duckdb.sql("""
        SELECT * FROM (VALUES
            (237, 236, 1.5, 2.0),
            (237, 141, 3.5, 1.0),
            (132, 236, 2.0, 0.0)
        ) AS t(PULocationID, DOLocationID, trip_distance, tip_amount)
    """).write_parquet(str(path))
    return path


def test_load_queries_reads_all_five():
    titles = [title for title, _ in load_queries()]
    assert len(titles) == 5
    assert titles[0].startswith('Query 1:')


def test_run_queries_on_parquet(trips_parquet):
    results = {title.split(':')[0]: rows
               for title, _, rows in run_queries(trips_parquet)}
    assert results['Query 1'] == [(3,)]
    assert results['Query 2'][0][0] == pytest.approx(7.0 / 3)
    assert results['Query 3'] == [(237, 2), (132, 1)]
    assert results['Query 4'] == [(236, 2), (141, 1)]
    assert float(results['Query 5'][0][0]) == pytest.approx(3.0)
