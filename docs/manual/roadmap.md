================
# Roadmap — Inv-Accounting

This document describes planned features and intended scope.
Items listed here may evolve and are not necessarily implemented yet.

Bank & Broker Templates
-----------------------
Potential templates include Interactive Brokers (IBKR), UBS,
Credit Suisse, and PostFinance.

Each template should extract:
- ISIN
- Titel / Name
- Stück / Anzahl
- Valuta / Zahlungstag
- Dividende je Aktie (Betrag und Währung)
- Verrechnungssteuer / Withholding tax rate and country
- Typ (Dividende vs. Kapitalgewinn)

Testing
-------
- Unit tests with anonymized sample PDFs per bank
- Regression coverage for template changes

FX Rates
--------
- ESTV yearly average rates (tax reporting)
- Daily SNB FX rates (payment-day conversion)
- Fallback to yearly averages if daily data is missing

Auditability Enhancements
-------------------------
- Optional PDF text snapshots
- SHA-256 hashes for duplicate detection
- Explicit linkage between parsed values and source documents

Validation
----------
- Cross-check extracted amounts against PDF totals (if present)
- Enforce tax rates as rates, not amounts
- Flag inconsistencies instead of silently correcting them

Reporting
---------
- Annual dividend income reports (per ISIN, per currency, CHF totals)
- Country-level tax summaries (e.g. CH, US)
- XLSX and PDF outputs

CLI Extensions
--------------
asset ingest <folder>
asset fx load --source estv --year 2024
asset report --year 2024 --format xlsx,pdf

Quality of Life
---------------
- Logging of unmatched PDFs with text excerpts
- Configurable template hints via config.yaml

Packaging & Distribution
------------------------
- Make `pip install inv-accounting` work for external users
- Ensure the installed CLI (`asset_pipeline`) works in a fresh environment
- Add a minimal release workflow (build, tag, publish)

Refactor: Simplify `inv_accounting.asset_pipeline`
--------------------------------------------------
- Flatten and simplify module layout (clear separation of parse / enrich / io / cli)
- Ensure stable imports and entry points (avoid deep internal paths)
- Reduce coupling between pipeline orchestration and parsing templates
- Keep generated docs (repo index / file index / TODOs) aligned with the new structure
