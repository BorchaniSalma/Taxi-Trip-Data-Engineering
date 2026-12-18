"""
Run the queries in sql_queries/queries.sql with DuckDB, directly on the
Parquet file: no database server or table loading needed.

Usage:
    python run_queries.py [path/to/yellow_tripdata.parquet]
"""
import argparse
import re
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent
DEFAULT_PARQUET = ROOT / 'data' / 'yellow_tripdata_2022-01.parquet'
QUERIES_FILE = ROOT / 'sql_queries' / 'queries.sql'


def load_queries(sql_file=QUERIES_FILE):
    """
    Split a SQL file into (title, query) pairs.

    The title is taken from the "-- Query N: ..." comment above each query.
    Other comments (such as the recorded results) are ignored.
    """
    queries = []
    title = None
    statement = []
    for line in Path(sql_file).read_text(encoding='utf-8').splitlines():
        stripped = line.strip()
        if stripped.startswith('--'):
            match = re.match(r'--\s*(Query \d+:.*)', stripped)
            if match:
                title = match.group(1)
            continue
        if stripped:
            statement.append(line)
        if stripped.endswith(';'):
            queries.append((title, '\n'.join(statement).rstrip(';')))
            title, statement = None, []
    return queries


def run_queries(parquet_file=DEFAULT_PARQUET, sql_file=QUERIES_FILE):
    """
    Run every query against the Parquet file.

    Returns:
        list: (title, column names, rows) for each query.
    """
    con = duckdb.connect()
    # Expose the file under the table name used in queries.sql. CREATE VIEW
    # cannot take a bound parameter, so quote the path as a SQL literal.
    path_literal = "'" + str(parquet_file).replace("'", "''") + "'"
    con.execute(
        f"CREATE VIEW yellow_tripdata AS SELECT * FROM read_parquet({path_literal})")
    results = []
    for title, query in load_queries(sql_file):
        cursor = con.execute(query)
        columns = [d[0] for d in cursor.description]
        results.append((title, columns, cursor.fetchall()))
    con.close()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('parquet', nargs='?', default=str(DEFAULT_PARQUET),
                        help='Parquet file (default: %(default)s)')
    args = parser.parse_args()

    for title, columns, rows in run_queries(args.parquet):
        print(f'\n{title}')
        print(' | '.join(columns))
        for row in rows:
            print(' | '.join(str(value) for value in row))


if __name__ == '__main__':
    main()
