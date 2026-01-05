# src/asset_pipeline/ingestors.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import os
from typing import Iterable, Tuple
import pandas as pd
from datetime import datetime
from .enricher import enrich_and_compute
from .db_operations import db_init, db_connect, fx_lookup, next_scoped_id
from .file_processing import iter_parsed_rows

# BASE_COLUMNS = [
#     "isin", "name", "unternehmensaktivitaet_typ", "anzahl", "valuta",
#     "dividende", "waehrung", "verrechnungssteuer", "land", "fx_transaction_quote",
#     "fx_transaction_value", "verrechnungssteuer_chf", "nettoeinkommen",
#     "bruttoeinkommen_chf", "ablage", "us_qs_deklariert", "vereinfachte_deklaration",
#     "status", "steuerperiode"
# ]

BASE_COLUMNS = [
    "id", "isin", "name",
    "unternehmensaktivitaet_typ",
    "anzahl", "valuta", "dividende", "waehrung",
    "betrag", "verrechnungssteuer", "land",
    "steuer", "nettoeinkommen", "nettoeinkommen_chf",
    "verrechnungssteuer_chf", "bruttoeinkommen_chf",
    "ablage", "us_qs_deklariert", "vereinfachte_deklaration", "status", "steuerperiode",
    "fx_transaction_quote", "fx_transaction_value"
]

def ingest_csv_only(folder: str, out_csv: str, pdf_engine: str = "pypdf") -> None:
    """
    Ingests parsed transaction data from a folder of PDF files into CSV format.

    Args:
        folder (str): The path to the folder containing PDF transaction slips.
        out_csv (str): The output CSV file path.
        pdf_engine (str, optional): The PDF engine to use for extraction. Defaults to "pypdf".

    Returns:
        None
    """
    rows = []
    for path, pdata in iter_parsed_rows(folder, pdf_engine):
        ccy = (pdata.get("waehrung") or "CHF").upper()
        fx_from_db = 1.0 if ccy == "CHF" else None
        full = enrich_and_compute(pdata, fx_from_db, ablage=path)
        rows.append(full)
    # IDs pro Steuerperiode deterministisch
    rows.sort(key=lambda r: (r["steuerperiode"], r["valuta"], r.get("name") or "", r["ablage"]))
    current_year, running = None, 0
    for r in rows:
        if r["steuerperiode"] != current_year:
            current_year = r["steuerperiode"]
            running = 0
        running += 1
        r["id"] = running
    df = pd.DataFrame(rows, columns=BASE_COLUMNS)
    os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    print(f"[OK] Wrote CSV with {len(df)} rows → {out_csv}")

def ingest_to_db(folder: str, db_path: str, pdf_engine: str = "pypdf") -> None:
    """
    Ingests parsed transaction data from a folder of PDF files into an SQLite database.

    Args:
        folder (str): The path to the folder containing PDF transaction slips.
        db_path (str): The output SQLite database file path.
        pdf_engine (str, optional): The PDF engine to use for extraction. Defaults to "pypdf".

    Returns:
        None
    """
    from asset_pipeline.db_operations import db_init, db_connect
    from asset_pipeline.parsers import enrich_and_compute
    from asset_pipeline.file_processing import iter_parsed_rows

    db_init(db_path)
    con = db_connect(db_path)
    try:
        with con:
            for path, pdata in iter_parsed_rows(folder, pdf_engine):
                valuta = datetime.fromisoformat(pdata["valuta"]).date()
                ccy = (pdata.get("waehrung") or "CHF").upper()
                if ccy == "CHF":
                    fx_from_db = 1.0
                else:
                    fx_from_db = fx_lookup(con, valuta, ccy)
                row = enrich_and_compute(pdata, fx_from_db, ablage=path)
                sp = row["steuerperiode"]
                row["id"] = next_scoped_id(con, sp)
                cols = [c for c in BASE_COLUMNS if c != "id"]
                all_cols = ["id"] + cols
                vals = [row.get("id")] + [row.get(c) for c in cols]
                con.execute(
                    f"INSERT INTO transactions ({','.join(all_cols)}) VALUES ({','.join(['?']*len(all_cols))})",
                    vals
                )
        print("[OK] Ingest complete.")
    finally:
        con.close()

def export_db_to_csv(db_path: str, out_csv: str) -> None:
    """
    Exports transaction data from an SQLite database to a CSV file.
    Args:
        db_path (str): The path to the input SQLite database file.
        out_csv (str): The output CSV file path.

    Returns:
        None
    """
    from asset_pipeline.db_operations import db_connect
    con = db_connect(db_path)
    try:
        df = pd.read_sql_query("SELECT * FROM transactions ORDER BY steuerperiode, id", con)
        os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
        df.to_csv(out_csv, index=False, encoding="utf-8")
        print(f"[OK] Exported {len(df)} rows → {out_csv}")
    finally:
        con.close()