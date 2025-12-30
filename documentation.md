5) TODO() list (next steps)

Parse coverage

 Add template per bank/broker (e.g., Swissquote, IBKR, UBS, CS, PostFinance), including:

ISIN, Titel/Name

Stück/Anzahl

Valuta/Zahlungstag

Dividende je Aktie (Betrag + Währung)

Verrechnungssteuer/Withholding-Tax rate and Land

Typ (Dividende vs. Kapitalgewinn)

 Add unit tests with 2–3 anonymized sample PDFs per bank.

Official FX rates

 Decide source & granularity:

CH ESTV/FTA “Kursliste” (yearly average for taxes) and/or daily SNB rates (for accurate payment day conversion).

 Implement downloader + loader:

load_fx_estv(year) → inserts into fx_rates as (date=YYYY-12-31, ccy, chf_per_unit) or daily grid if available.

load_fx_daily_snb(start, end) → daily CHF per CCY.

 Add fallback rule: if daily missing, use yearly official average for tax report.

Auditability

 Keep ablage as file path; store PDF text snapshot (optional transaction_text table) for traceability.

 Hash each PDF (SHA256) to detect duplicates.

Validation

 Cross-check: betrag ≈ sum of “Brutto” lines” in the PDF (if present).

 Ensure verrechnungssteuer is a rate (0.35) not an amount.

Reports

 Annual dividend income report:

per ISIN, per Währung, totals in CHF (both at day-rate and at official yearly tax rate where required).

show Brutto, Steuer (split by CH 35% vs. foreign WHT), Netto, FX used.

 Country summary (CH vs. US, etc.) for tax forms.

 “US QS deklariert” and “Vereinfachte Deklaration” flags summarized.

 Output to XLSX and PDF (styled).
(Pandas + xlsxwriter; and a simple reportlab/WeasyPrint PDF.)

CLI polish

 asset ingest <folder>

 asset fx load --source estv --year 2024

 asset report --year 2024 --format xlsx,pdf

Quality of life

 Log unmatched PDFs with sample text fragments to speed up template authoring.

 Config file (config.yaml) listing per-bank template hints.