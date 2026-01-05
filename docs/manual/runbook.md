===============
# Runbook — Inv-Accounting

This runbook documents how to develop, run, and operate Inv-Accounting.

Development Setup
-----------------
git clone https://github.com/bvonboyen/Inv-Accounting.git
cd Inv-Accounting
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]

Running the Pipeline
--------------------
asset_pipeline --input ./data/raw --out ./data/out --csv-only

Inputs
------
- Bank or broker transaction PDFs (currently Swissquote)

Outputs
-------
- CSV files
- SQLite databases
- Enriched intermediate artifacts

All outputs retain the original source file path (“Ablage”).

Tests
-----
pytest -q

Generated Documentation
-----------------------
python tools/gen_docs.py

Generated files live in docs/generated/ and must not be edited manually.

Release Checklist
-----------------
1. Update version in `pyproject.toml`
2. Run tests (`pytest`)
3. Regenerate generated docs (`python tools/gen_docs.py`)
4. Build package (`python -m build`)
5. Verify install & CLI in a clean environment
6. Tag and push release

