import os
import sqlite3
import uuid
import pandas as pd
from datetime import datetime


_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_DIR, 'fight_results.db')
RESULTS_CSV = os.path.join(_DIR, 'all_results.csv')


def get_connection():
    """Return a connection to the SQLite database."""
    return sqlite3.connect(DB_PATH)


def create_table():
    """Create the fight_results table, recreating it if the schema is out of date."""
    expected_columns = {
        'id', 'result_type', 'red_meter', 'blue_meter', 'pct_of_outcomes',
        'tko_threshold', 'punch_ko_threshold', 'bout_length', 'meter_max',
        'fight_allows_draw', 'time_added', 'fight_id',
    }
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fight_results (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                result_type         TEXT,
                red_meter           INTEGER,
                blue_meter          INTEGER,
                pct_of_outcomes     REAL,
                tko_threshold       INTEGER,
                punch_ko_threshold  INTEGER,
                bout_length         INTEGER,
                meter_max           INTEGER,
                fight_allows_draw   INTEGER,
                time_added          TEXT,
                fight_id            TEXT
            )
        """)
        # Drop and recreate if the live schema is missing any expected columns
        cursor = conn.execute("PRAGMA table_info(fight_results)")
        live_columns = {row[1] for row in cursor.fetchall()}
        if not expected_columns.issubset(live_columns):
            conn.execute("DROP TABLE fight_results")
            conn.execute("""
                CREATE TABLE fight_results (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    result_type         TEXT,
                    red_meter           INTEGER,
                    blue_meter          INTEGER,
                    pct_of_outcomes     REAL,
                    tko_threshold       INTEGER,
                    punch_ko_threshold  INTEGER,
                    bout_length         INTEGER,
                    meter_max           INTEGER,
                    time_added          TEXT,
                    fight_id            TEXT
                )
            """)

        # Add the deck option columns in place so existing results are kept.
        # Rows saved before these options existed used the defaults (off, 6 cards).
        cursor = conn.execute("PRAGMA table_info(fight_results)")
        live_columns = {row[1] for row in cursor.fetchall()}
        for column, default in (('all_ones_charge', 0), ('num_cancel_cards', 6)):
            if column not in live_columns:
                conn.execute(f"ALTER TABLE fight_results ADD COLUMN {column} INTEGER DEFAULT {default}")


def load_dataframe(df):
    """Load a fight results DataFrame into the fight_results table.

    Adds a time_added timestamp and a fight_id UUID shared across all rows
    in this load, making each batch identifiable.

    Args:
        df (pd.DataFrame): DataFrame with the fight results columns.
    """
    df = df.copy()
    df['time_added'] = datetime.now().isoformat()
    df['fight_id'] = str(uuid.uuid4())

    with get_connection() as conn:
        df.to_sql('fight_results', conn, if_exists='append', index=False)

    print(f"Loaded {len(df)} rows with fight_id={df['fight_id'].iloc[0]}")


def load_csv(csv_path=RESULTS_CSV):
    """Load a fight results CSV into the fight_results table.

    Adds a time_added timestamp and a fight_id UUID that is the same for
    every row in this load, making it easy to identify and remove a batch.

    Args:
        csv_path (str): Path to the CSV file to load. Defaults to all_results.csv in this folder.
    """
    df = pd.read_csv(csv_path)
    df['time_added'] = datetime.now().isoformat()
    df['fight_id'] = str(uuid.uuid4())

    with get_connection() as conn:
        df.to_sql('fight_results', conn, if_exists='append', index=False)

    print(f"Loaded {len(df)} rows with fight_id={df['fight_id'].iloc[0]}")


if __name__ == '__main__':
    create_table()
    load_csv()
