# cli.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import argparse
import sys

from inv_accounting.config import load_config
from inv_accounting.asset_pipeline.ingestors import (
    ingest_csv_only,
    ingest_to_db,
    export_db_to_csv,
)
from inv_accounting.asset_pipeline.db_operations import (
    db_init,
    db_drop_transactions,
    db_delete_steuerperiode,
    db_stats,
)


def create_parser():
    """Create and return an argument parser for the CLI."""
    parser = argparse.ArgumentParser(description="Asset PDF → CSV/SQLite pipeline")
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    # ingest
    #TODO: test all other than ingest --folder --out --csv-only
    p_ing = subparsers.add_parser("ingest", help="PDFs parsen und in DB oder CSV schreiben")
    p_ing.add_argument("--folder", required=True, help="Ordner mit PDFs")
    p_ing.add_argument("--config", help="YAML-Config (optional)")
    p_ing.add_argument("--csv-only", action="store_true", help="Nur CSV (keine DB)")
    p_ing.add_argument("--out", help="Pfad zur Output-CSV (erforderlich bei --csv-only)")
    p_ing.add_argument("--pdf-engine", choices=["pypdf", "pdfplumber"], help="PDF-Text-Engine überschreiben")

    # db: init
    #TODO: test database init
    p_init = subparsers.add_parser("db-init", help="DB-Tabellen erstellen")
    p_init.add_argument("--config", help="YAML-Config (optional)")

    # db: drop table
    #TODO: test drop table
    p_drop = subparsers.add_parser("db-drop", help="DROP TABLE transactions")
    p_drop.add_argument("--config", help="YAML-Config (optional)")

    # db: delete by Steuerperiode
    #TODO: test database delete
    p_del = subparsers.add_parser("db-delete", help="DELETE rows für eine Steuerperiode")
    p_del.add_argument("--year", type=int, required=True)
    p_del.add_argument("--config", help="YAML-Config (optional)")

    # db: stats
    #TODO: test database stats
    p_stats = subparsers.add_parser("db-stats", help="Anzahl/Summen je Steuerperiode")
    p_stats.add_argument("--config", help="YAML-Config (optional)")

    # db: export CSV
    #TODO: test database export
    p_x = subparsers.add_parser("export", help="transactions als CSV exportieren")
    p_x.add_argument("--out", required=True)
    p_x.add_argument("--config", help="YAML-Config (optional)")

    return parser

def handle_ingest(args, cfg, pdf_engine):
    """Handle the 'ingest' subcommand."""
    if args.csv_only:
        if not args.out:
            raise argparse.ArgumentError(None, "--csv-only requires --out <csv_path>")
        ingest_csv_only(args.folder, args.out, pdf_engine=pdf_engine)
    else:
        ingest_to_db(args.folder, cfg["db_path"], pdf_engine=pdf_engine)

def handle_db_init(cfg):
    """Handle the 'db-init' subcommand."""
    db_init(cfg["db_path"])
    print(f"[OK] DB initialized at {cfg['db_path']}")

def handle_db_drop(cfg):
    """Handle the 'db-drop' subcommand."""
    db_drop_transactions(cfg["db_path"])
    print(f"[OK] Dropped table 'transactions' in {cfg['db_path']}")

def handle_db_delete(args, cfg):
    """Handle the 'db-delete' subcommand."""
    db_delete_steuerperiode(cfg["db_path"], args.year)
    print(f"[OK] Deleted rows for Steuerperiode={args.year} in {cfg['db_path']}")

def handle_db_stats(cfg):
    """Handle the 'db-stats' subcommand."""
    try:
        df = db_stats(cfg["db_path"])
    except Exception as e:
        print(f"[ERR] {e}")
        sys.exit(1)
    if df.empty:
        print("(no rows)")
    else:
        print(df.to_string(index=False))

def handle_export(args, cfg):
    """Handle the 'export' subcommand."""
    export_db_to_csv(cfg["db_path"], args.out)

def main():
    """Main function to execute the CLI."""
    parser = create_parser()
    args = parser.parse_args()

    cfg = load_config(getattr(args, "config", None))
    pdf_engine = args.pdf_engine or cfg["pdf_text_engine"]

    if args.cmd == "ingest":
        handle_ingest(args, cfg, pdf_engine)
    elif args.cmd == "db-init":
        handle_db_init(cfg)
    elif args.cmd == "db-drop":
        handle_db_drop(cfg)
    elif args.cmd == "db-delete":
        handle_db_delete(args, cfg)
    elif args.cmd == "db-stats":
        handle_db_stats(cfg)
    elif args.cmd == "export":
        handle_export(args, cfg)

if __name__ == "__main__":
    main()