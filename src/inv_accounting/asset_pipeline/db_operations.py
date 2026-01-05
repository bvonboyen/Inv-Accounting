# src/asset_pipeline/db_operations.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import sqlite3
import pandas as pd
from datetime import date
from typing import Optional


DDL_TX = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER NOT NULL,
    steuerperiode INTEGER NOT NULL,  -- Jahr aus Valuta
    isin TEXT,
    name TEXT,
    unternehmensaktivitaet_typ TEXT,  -- "Dividende" | "Kapitalgewinn" | "Zins"
    anzahl REAL,
    valuta DATE,
    dividende REAL,                    -- Einheitsbetrag je Stück
    waehrung TEXT,
    betrag REAL,
    verrechnungssteuer REAL,         -- als Rate, z.B. 0.35
    land TEXT,
    steuer REAL,                      -- in Transaktionswährung
    nettoeinkommen REAL,
    nettoeinkommen_chf REAL,
    verrechnungssteuer_chf REAL,      -- dokumentiert oder berechnet
    bruttoeinkommen_chf REAL,
    fx_transaction_quote TEXT,        -- "USD/CHF" oder "CHF/USD"
    fx_transaction_value REAL,        -- CHF je 1 Einheit 'waehrung'
    ablage TEXT,
    us_qs_deklariert INTEGER,
    vereinfachte_deklaration INTEGER,
    PRIMARY KEY (steuerperiode, id)
);
"""

DDL_FX = """
CREATE TABLE IF NOT EXISTS fx_rates (
    date DATE NOT NULL,
    ccy TEXT NOT NULL,
    chf_per_unit REAL NOT NULL,
    PRIMARY KEY (date, ccy)
);
"""

def db_connect(db_path: str) -> sqlite3.Connection:
    """Connects to the SQLite database.

    Args:
        db_path: Path to the SQLite database file.
    Returns:
        A connection object to the database.
    """
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=ON;")
    return con

def db_init(db_path: str):
    """Initializes the database schema.

    Args:
        db_path: Path to the SQLite database file.
    """
    con = db_connect(db_path)
    with con:
        con.execute(DDL_TX)
        con.execute(DDL_FX)
    con.close()

def db_drop_transactions(con: sqlite3.Connection) -> None:
    """Drops the transactions table.

    Args:
        con: Connection object to the SQLite database.
    """
    with con:
        con.execute("DROP TABLE IF EXISTS transactions;")

def db_delete_steuerperiode(con: sqlite3.Connection, year: int) -> None:
    """Deletes transactions for a specific tax period.

    Args:
        con: Connection object to the SQLite database.
        year: Tax period to delete.
    """
    with con:
        con.execute("DELETE FROM transactions WHERE steuerperiode = ?", (year,))

def db_stats(con: sqlite3.Connection) -> pd.DataFrame:
    """Retrieves statistics for each tax period.

    Args:
        con: Connection object to the SQLite database.

    Returns:
        A DataFrame containing tax period stats.
    """
    try:
        q = """
        SELECT steuerperiode, COUNT(*) AS n, SUM(betrag) AS sum_betrag, SUM(steuer) AS sum_steuer
        FROM transactions
        GROUP BY steuerperiode
        ORDER BY steuerperiode
        """
        return pd.read_sql_query(q, con)
    finally:
        pass  # No need to close the connection here

def next_scoped_id(con: sqlite3.Connection, steuerperiode: int) -> int:
    """Gets the next scoped ID for a tax period.

    Args:
        con: Connection object to the SQLite database.
        steuerperiode: Tax period for which to get the next ID.

    Returns:
        The next ID for the given tax period.
    """
    cur = con.cursor()
    cur.execute("SELECT COALESCE(MAX(id),0) FROM transactions WHERE steuerperiode=?", (steuerperiode,))
    return (cur.fetchone()[0] or 0) + 1

# ---------- FX ----------
def fx_lookup(con: sqlite3.Connection, d: date, ccy: str) -> Optional[float]:
    """Looks up the exchange rate for a given currency and date.

    Args:
        con: Connection object to the SQLite database.
        d: Date for which to lookup the exchange rate.
        ccy: Currency code.

    Returns:
        The exchange rate or None if not found.
    """
    cur = con.cursor()
    cur.execute("""
        SELECT chf_per_unit FROM fx_rates
        WHERE ccy = ? AND date <= ?
        ORDER BY date DESC LIMIT 1
    """, (ccy, d.isoformat()))
    row = cur.fetchone()
    return row[0] if row else None