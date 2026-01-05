=========
# Inv-Accounting

Inv-Accounting is a Python tool for parsing bank and broker transaction PDFs
(starting with Swissquote) into structured data for investment accounting,
tax reporting, and downstream analysis.

The project is designed to be extensible via bank-specific templates and
auditable by design, with explicit links between derived data and original
source documents.

Development / local install
------------
pip install -e .[dev]

Quickstart
----------
asset_pipeline --input /path/to/pdfs --out /path/to/output --csv-only

Alternative Usage (from source)
----------
If you are running the project directly from the repository (without the installed CLI entry point), you can invoke the pipeline script:

python run_pipeline.py ingest \
  --folder in_folder \
  --out out_folder \
  --csv-only

Auditability
------------
- The original file path of each ingested PDF (“Ablage”) is persisted.
- All derived outputs remain traceable to their source documents.

Documentation
-------------
- Development & operations: docs/runbook.md
- Roadmap & planned features: docs/roadmap.md
- Generated repository docs: docs/generated/

Status
------
Active development (pre-1.0). APIs and CLI may evolve.