# asset_pipeline.py
# Parser + CSV/SQLite Pipeline für Swissquote-Belege (Dividende | Kapitalgewinn | Zins)
# - Robuste Namens-Erkennung
# - Nur noch unternehmensaktivitaet_typ (Dividende|Kapitalgewinn|Zins); kein 'typ'/'year'
# - Wechselkurs ("Wechselkurs XXX/YYY: <wert>") → fx_transaction_quote/value
# - Verrechnungssteuer: Rate (%) + dokumentierter CHF-Betrag (falls vorhanden)
# - Zusätzliche Erkennung für Zins-Belege: "Für die Zahlung verwendeter Zinssatz <Wert> <CCY>"

import os
import re
import sys
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Optional, Iterable, Tuple
import unicodedata

import pandas as pd
from dateutil.parser import parse as dtparse

# ---------- Config ----------
DEFAULT_CONFIG = {
    "db_path": "assets.sqlite3",
    "channel": "prod",
    "pdf_text_engine": "pdfplumber",   # "pypdf" (default) | "pdfplumber"
    "fx_source": "manual",
}

def load_config(path: Optional[str]) -> dict:
    cfg = DEFAULT_CONFIG.copy()
    if path and os.path.exists(path):
        import yaml
        with open(path, "r", encoding="utf-8") as f:
            file_cfg = yaml.safe_load(f) or {}
        cfg.update(file_cfg)
    if os.getenv("ASSET_DB_PATH"):
        cfg["db_path"] = os.getenv("ASSET_DB_PATH")
    if os.getenv("ASSET_CHANNEL"):
        cfg["channel"] = os.getenv("ASSET_CHANNEL")
    if os.getenv("ASSET_PDF_ENGINE"):
        cfg["pdf_text_engine"] = os.getenv("ASSET_PDF_ENGINE")
    return cfg

# ---------- DB ----------
DDL_TX = """
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER NOT NULL,
  steuerperiode INTEGER NOT NULL,        -- Jahr aus Valuta
  isin TEXT,
  name TEXT,
  unternehmensaktivitaet_typ TEXT,       -- "Dividende" | "Kapitalgewinn" | "Zins"
  anzahl REAL,
  valuta DATE,
  dividende REAL,                        -- Einheitsbetrag je Stück
  waehrung TEXT,
  betrag REAL,
  verrechnungssteuer REAL,               -- als Rate, z.B. 0.35
  land TEXT,
  steuer REAL,                           -- in Transaktionswährung
  nettoeinkommen REAL,
  nettoeinkommen_chf REAL,
  verrechnungssteuer_chf REAL,           -- dokumentiert oder berechnet
  bruttoeinkommen_chf REAL,
  fx_transaction_quote TEXT,             -- "USD/CHF" oder "CHF/USD"
  fx_transaction_value REAL,             -- CHF je 1 Einheit 'waehrung'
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
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=ON;")
    return con

def db_init(db_path: str):
    con = db_connect(db_path)
    with con:
        con.execute(DDL_TX)
        con.execute(DDL_FX)
    con.close()

def db_drop_transactions(db_path: str):
    con = db_connect(db_path)
    with con:
        con.execute("DROP TABLE IF EXISTS transactions;")
    con.close()

def db_delete_steuerperiode(db_path: str, year: int):
    con = db_connect(db_path)
    with con:
        con.execute("DELETE FROM transactions WHERE steuerperiode = ?", (year,))
    con.close()

def db_stats(db_path: str) -> pd.DataFrame:
    con = db_connect(db_path)
    try:
        q = """
        SELECT steuerperiode, COUNT(*) AS n, SUM(betrag) AS sum_betrag, SUM(steuer) AS sum_steuer
        FROM transactions
        GROUP BY steuerperiode
        ORDER BY steuerperiode
        """
        return pd.read_sql_query(q, con)
    finally:
        con.close()

def next_scoped_id(con: sqlite3.Connection, steuerperiode: int) -> int:
    cur = con.cursor()
    cur.execute("SELECT COALESCE(MAX(id),0) FROM transactions WHERE steuerperiode=?", (steuerperiode,))
    return (cur.fetchone()[0] or 0) + 1

# ---------- FX ----------
def fx_lookup(con: sqlite3.Connection, d: date, ccy: str) -> Optional[float]:
    cur = con.cursor()
    cur.execute("""
        SELECT chf_per_unit FROM fx_rates
        WHERE ccy = ? AND date <= ?
        ORDER BY date DESC LIMIT 1
    """, (ccy, d.isoformat()))
    row = cur.fetchone()
    return row[0] if row else None

# ---------- PDF text ----------
def extract_text_from_pdf(pdf_path: str, engine: str = "pypdf") -> str:
    engine = (engine or "pypdf").lower()
    if engine == "pdfplumber":
        try:
            import pdfplumber  # type: ignore
        except Exception:
            engine = "pypdf"  # fallback
        else:
            pages = []
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    pages.append(page.extract_text() or "")
            return "\n".join(pages)
    from pypdf import PdfReader  # type: ignore
    reader = PdfReader(pdf_path)
    return "\n".join([page.extract_text() or "" for page in reader.pages])

# ---------- Parsing templates ----------
@dataclass
class Parsed:
    data: Dict

_NUM_RE = r"[0-9][0-9'., ]*"
RESERVED_PREFIXES = re.compile(
    r"^(Anzahl|Nominal|Valutadatum|Ausf[üu]hrungsdatum|Dividende|Kapitalgewinn|Zins|Betrag|Total|ISIN|NKN|Kontonummer|Titel|Für die Zahlung verwendeter Zinssatz)\b",
    re.IGNORECASE,
)

def _clean_amount(s: str) -> float:
    s = s.replace("'", "").replace(" ", "")
    if re.search(r",\d{1,4}$", s) and s.count(".") <= 1:
        s = s.replace(".", "").replace(",", ".")
    return float(re.sub(r"[^0-9.\-]", "", s))

def _land_from_isin(isin: Optional[str]) -> Optional[str]:
    if not isin or len(isin) < 2:
        return None
    return isin[:2].upper()

def _normalize_fx_from_quote(pair: str, raw_value: float, business_quote: bool = False) -> Optional[float]:
    """
    Normalisiert Swissquote-Wechselkurs zu CHF pro 1 Einheit der Transaktionswährung.
    Regel: endet das Paar auf '/CHF' -> 1/value. Beginnt mit 'CHF/' -> Wert direkt.
    """
    if business_quote: 
        if not pair:
            return None
        p = pair.replace(" ", "").upper()
        if p.endswith("/CHF"):
            return raw_value
        if p.startswith("CHF/"):
            return 1.0 / raw_value if raw_value not in (None, 0) else None
        return raw_value
    else:
        if not pair:
            return None
        p = pair.replace(" ", "").upper()
        if p.endswith("/CHF"):
            return 1.0 / raw_value if raw_value not in (None, 0) else None
        if p.startswith("CHF/"):
            return raw_value
        return raw_value

def _extract_name(lines) -> Optional[str]:
    """
    Name aus Zeile direkt nach 'Bezeichnung Anzahl'.
    - Wenn Zeile mit Zahl endet → Zahl entfernen, Rest ist Name.
    - Wenn nicht → gesamte Zeile als Name.
    Fallback: längste brauchbare Zeile zwischen ISIN und NKN.
    """
    # 1) Zeile nach Header
    idx = None
    for i, ln in enumerate(lines):
        if re.search(r"\bBezeich(n|h)ung\s+Anzahl\b", ln, re.IGNORECASE):
            idx = i
            break
    if idx is not None:
        for j in range(idx + 1, min(idx + 8, len(lines))):
            ln = lines[j].strip()
            if not ln:
                continue
            # Beende, wenn ISIN/NKN folgt
            if re.match(r"^(ISIN|NKN)\b", ln, re.IGNORECASE):
                break
            # ignorier offensichtliche Metazeilen
            if RESERVED_PREFIXES.match(ln):
                continue
            m = re.search(rf"(.+?)\s+({_NUM_RE})$", ln)
            if m:
                left = m.group(1).strip()
                if left:
                    return re.sub(r"\s{2,}", " ", left)
            # keine Zahl am Ende → nimm die ganze Zeile als Name
            return re.sub(r"\s{2,}", " ", ln)

    # 2) Fallback: zwischen ISIN und NKN
    start = end = None
    for i, ln in enumerate(lines):
        if start is None and re.match(r"^ISIN\b", ln, re.IGNORECASE):
            start = i
        elif start is not None and re.match(r"^NKN\b", ln, re.IGNORECASE):
            end = i
            break
    if start is not None and end is not None and end > start:
        candidates = []
        for ln in lines[start+1:end]:
            s = ln.strip()
            if not s or RESERVED_PREFIXES.match(s):
                continue
            if re.match(r"^(CHF|USD|EUR)\b", s, re.IGNORECASE):
                continue
            candidates.append(s)
        if candidates:
            return max(candidates, key=lambda x: len(x))
    return None

def _extract_qty(txt: str) -> Optional[float]:
    m_qty = re.search(rf"\bAnzahl\s+({_NUM_RE})\b", txt, re.IGNORECASE)
    if m_qty:
        return _clean_amount(m_qty.group(1))
    m_nom = re.search(rf"\bNominal\s+({_NUM_RE})\b", txt, re.IGNORECASE)
    if m_nom:
        return _clean_amount(m_nom.group(1))
    return None

def parse_swissquote(full_text: str) -> Optional[Parsed]:
    """
    Swissquote 'TRANSAKTIONSBELEG' für Dividende | Kapitalgewinn | Zins.
    Erkennt:
      - Name (Zeile nach 'Bezeichnung Anzahl'; Fallback zwischen ISIN und NKN)
      - Menge: aus Name-Zeile (wenn vorhanden) ODER 'Anzahl <N>'/ 'Nominal <N>'
      - ISIN, Valuta
      - Einheitswert:
           a) '<Aktivität> <Wert> <CCY>' mit Aktivität ∈ {Dividende, Kapitalgewinn, Zins}
           b) 'Für die Zahlung verwendeter Zinssatz <Wert> <CCY>' (Alternative für Zins)
      - optional 'Wechselkurs XXX/YYY: <wert>'
      - Verrechnungssteuer: Rate (%) + optional dokumentierter CHF-Betrag
    """
    if ("Swissquote Bank AG" not in full_text and "TRANSAKTIONSBELEG" not in full_text):
        return None
    if not (("Dividende" in full_text) or ("Kapitalgewinn" in full_text) or ("Zins" in full_text) or ("Zinssatz" in full_text)):
        return None

    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    txt = "\n".join(lines)

    # --- NEW: detect reversal status (appears as 'STORNIERUNG' or 'REVERSED') ---
    # Be tolerant: 'REVERSED' may be glued to numbers (e.g., '0.89135REVERSED'), so don't require word boundaries.
    is_reversed = (
        re.search(r"\bSTORNIERUNG\b", txt, re.IGNORECASE) is not None
        or "REVERSED" in txt.upper()
        or re.search(r"\bStornierung\b", txt) is not None
    )
    # ---------------------------------------------------------------------------

    # ISIN
    m_isin = re.search(r"\bISIN[:\s]+([A-Z]{2}[A-Z0-9]{9}\d)\b", txt)

    # Name
    name = _extract_name(lines)

    # Menge
    qty = None
    if name:
        for ln in lines:
            if name in ln:
                m = re.search(rf"{re.escape(name)}\s+({_NUM_RE})$", ln)
                if m:
                    qty = _clean_amount(m.group(1))
                    break
    if qty is None:
        qty = _extract_qty(txt)
    if name is None or qty is None:
        return None

    # Valuta
    m_val = re.search(r"\bValutadatum\s+([0-9.\-/ ]{8,12})\b", txt, re.IGNORECASE)
    if not m_val:
        return None
    valuta = dtparse(m_val.group(1), dayfirst=True).date()

    # Aktivität + Einheitsbetrag + Währung
    m_kind = re.search(
        rf"\b(Dividende|Kapitalgewinn|Zins)\s+({_NUM_RE})\s+([A-Z]{{3}})\b",
        txt,
        re.IGNORECASE,
    )
    aktiv_typ = einheit = waehrung = None
    if m_kind:
        aktiv_typ = m_kind.group(1).capitalize()
        einheit = _clean_amount(m_kind.group(2))
        waehrung = m_kind.group(3).upper()
    else:
        # Alternative Schreibweise für Zins:
        #norm_txt = unicodedata.normalize('NFC', txt.encode('latin1').decode('utf8'))
        # index =450
        # snippet = txt[max(0, index-100):index+100]
        # print("Surrounding text:", repr(snippet))

        m_zinssatz = re.search(
            rf"Für\s+die\s+Zahlung\s+verwendeter\s+Zinssatz\s+({_NUM_RE})\s+([A-Z]{{3}})\b",
            txt,
            re.IGNORECASE,
        )
        if not m_zinssatz: 
            #second try, as normalization and generalization didn't work
            m_zinssatz = re.search(
                rf"FÃ¼r\s+die\s+Zahlung\s+verwendeter\s+Zinssatz\s+({_NUM_RE})\s+([A-Z]{{3}})\b",
                txt,
                re.IGNORECASE,
            )
        if m_zinssatz:
            aktiv_typ = "Zins"
            #print(m_zinssatz.group(1))
            einheit = _clean_amount(m_zinssatz.group(1))
            if einheit > 1.0 :
                print("Suspicious rate: check division by 100, if ok")
                einheit = einheit / 100 
                
            waehrung = m_zinssatz.group(2).upper()
        
        else:
            return None

    # Wechselkurs (optional)
    m_wk = re.search(
        r"Wechselkurs\s+([A-Z]{3}\s*/\s*[A-Z]{3})\s*:\s*([0-9'., ]+)",
        txt,
        re.IGNORECASE,
    )
    fx_tx_quote = None
    fx_tx_value = None
    if m_wk:
        fx_tx_quote = m_wk.group(1).upper().replace(" ", "")
        raw_val = _clean_amount(m_wk.group(2))
        business_quote = True
        fx_tx_value = _normalize_fx_from_quote(fx_tx_quote, raw_val, business_quote)

    # Verrechnungssteuer
    m_wht_pct = re.search(r"(Quellen|Verrechnungs)steuer\s+([0-9]{1,2}(?:[.,]\d+)?)\s*%", txt, re.IGNORECASE)
    wht_rate = _clean_amount(m_wht_pct.group(2))/100.0 if m_wht_pct else 0.0
    print(wht_rate)
    m_wht_amt = re.search(r"(Quellen|Verrechnungs)steuer[^\n]*?\b([A-Z]{3})\s+([0-9'., ]+)", txt, re.IGNORECASE)
    wht_amt_chf = None
    if m_wht_amt:
        cur = m_wht_amt.group(2).upper()
        amt = _clean_amount(m_wht_amt.group(3))
        if cur == "CHF":
            wht_amt_chf = amt

    isin = m_isin.group(1) if m_isin else None
    land = _land_from_isin(isin)

    data = {
        "isin": isin,
        "name": name,
        "unternehmensaktivitaet_typ": aktiv_typ,     # einziges Typ-Feld
        "anzahl": float(qty),
        "valuta": valuta.isoformat(),
        "dividende": einheit,                        # Einheitsbetrag je Stück
        "waehrung": waehrung,
        "verrechnungssteuer": wht_rate,
        "land": land,
        "fx_transaction_quote": fx_tx_quote,
        "fx_transaction_value": fx_tx_value,
        "verrechnungssteuer_chf": wht_amt_chf,
    }
    # --- NEW: expose status field when reversal detected ---
    if is_reversed:
        data["status"] = "reversed"
    # -------------------------------------------------------
    
    return Parsed(data=data)

TEMPLATES = [
    parse_swissquote,
]

def route_and_parse(full_text: str) -> Optional[Parsed]:
    for tpl in TEMPLATES:
        parsed = tpl(full_text)
        if parsed:
            return parsed
    return None

# ---------- Compute ----------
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

def enrich_and_compute(parsed: Dict, fx_rate_from_db: Optional[float], ablage: str) -> Dict:
    """
    Berechnet Felder. Prioritäten:
      - FX: fx_transaction_value (Beleg) > DB-FX > 1.0 bei CHF.
      - Verrechnungssteuer: dokumentierter CHF-Betrag (falls vorhanden) > Rate*Betrag.
    """
    valuta = datetime.fromisoformat(parsed["valuta"]).date()
    steuerperiode = valuta.year

    # Brutto in Transaktionswährung
    betrag = (parsed.get("anzahl") or 0.0) * (parsed.get("dividende") or 0.0)

    # FX bestimmen
    ccy = (parsed.get("waehrung") or "CHF").upper()
    if ccy == "CHF":
        fx = 1.0
    else:
        fx = parsed.get("fx_transaction_value") or fx_rate_from_db

    # Steuer in Transaktionswährung
    rate = parsed.get("verrechnungssteuer") or 0.0
    steuer_est = rate * betrag
    steuer = steuer_est

    wht_chf_doc = parsed.get("verrechnungssteuer_chf")
    if wht_chf_doc is not None:
        if ccy == "CHF":
            steuer = wht_chf_doc
        #elif fx:
            #steuer = steuer / fx

    netto = betrag - steuer

    # CHF-Werte
    brutto_chf = steuer_chf = netto_chf = None
    if fx:
        brutto_chf = betrag * fx
        if wht_chf_doc is not None:
            steuer_chf = wht_chf_doc
        else:
            print("translate foreign tax")
            steuer_chf = steuer * fx
            print(steuer, fx, steuer_chf)
            print(wht_chf_doc)
        netto_chf = brutto_chf - (steuer_chf or 0.0)

    row = {
        **parsed,
        "steuerperiode": steuerperiode,
        "betrag": betrag,
        "steuer": steuer,
        "nettoeinkommen": netto,
        "bruttoeinkommen_chf": brutto_chf,
        "verrechnungssteuer_chf": steuer_chf,# if steuer_chf is not None else wht_chf_doc,
        "nettoeinkommen_chf": netto_chf,
        "ablage": ablage,
        "us_qs_deklariert": None,
        "vereinfachte_deklaration": None,
    }
    return row

# ---------- Ingest core ----------
def extract_text_from_pdf_file(path: str, engine: str) -> str:
    return extract_text_from_pdf(path, engine=engine)

def iter_parsed_rows(folder: str, pdf_engine: str) -> Iterable[Tuple[str, Dict]]:
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".pdf"):
            continue
        path = os.path.join(folder, fname)
        txt = extract_text_from_pdf_file(path, engine=pdf_engine)
        parsed = route_and_parse(txt)
        if not parsed:
            sys.stderr.write(f"[WARN] No template matched: %s\n" % fname)
            continue
        yield path, parsed.data

def ingest_csv_only(folder: str, out_csv: str, pdf_engine: str = "pypdf"):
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

def ingest_to_db(folder: str, db_path: str, pdf_engine: str = "pypdf"):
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

def export_db_to_csv(db_path: str, out_csv: str):
    con = db_connect(db_path)
    try:
        df = pd.read_sql_query("SELECT * FROM transactions ORDER BY steuerperiode, id", con)
        os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
        df.to_csv(out_csv, index=False, encoding="utf-8")
        print(f"[OK] Exported {len(df)} rows → {out_csv}")
    finally:
        con.close()

# ---------- CLI ----------
def main():
    import argparse
    p = argparse.ArgumentParser(description="Asset PDF → CSV/SQLite pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    # ingest
    p_ing = sub.add_parser("ingest", help="PDFs parsen und in DB oder CSV schreiben")
    p_ing.add_argument("--folder", required=True, help="Ordner mit PDFs")
    p_ing.add_argument("--config", help="YAML-Config (optional)")
    p_ing.add_argument("--csv-only", action="store_true", help="Nur CSV (keine DB)")
    p_ing.add_argument("--out", help="Pfad zur Output-CSV (erforderlich bei --csv-only)")
    p_ing.add_argument("--pdf-engine", choices=["pypdf", "pdfplumber"], help="PDF-Text-Engine überschreiben")

    # db: init
    p_init = sub.add_parser("db-init", help="DB-Tabellen erstellen")
    p_init.add_argument("--config", help="YAML-Config (optional)")

    # db: drop table
    p_drop = sub.add_parser("db-drop", help="DROP TABLE transactions")
    p_drop.add_argument("--config", help="YAML-Config (optional)")

    # db: delete by Steuerperiode
    p_del = sub.add_parser("db-delete", help="DELETE rows für eine Steuerperiode")
    p_del.add_argument("--year", type=int, required=True)
    p_del.add_argument("--config", help="YAML-Config (optional)")

    # db: stats
    p_stats = sub.add_parser("db-stats", help="Anzahl/Summen je Steuerperiode")
    p_stats.add_argument("--config", help="YAML-Config (optional)")

    # db: export CSV
    p_x = sub.add_parser("export", help="transactions als CSV exportieren")
    p_x.add_argument("--out", required=True)
    p_x.add_argument("--config", help="YAML-Config (optional)")

    args = p.parse_args()
    cfg = load_config(getattr(args, "config", None))
    db_path = cfg["db_path"]
    pdf_engine = args.pdf_engine or cfg["pdf_text_engine"]

    if args.cmd == "ingest":
        if args.csv_only:
            if not args.out:
                p.error("--csv-only requires --out <csv_path>")
            ingest_csv_only(args.folder, args.out, pdf_engine=pdf_engine)
        else:
            ingest_to_db(args.folder, db_path, pdf_engine=pdf_engine)

    elif args.cmd == "db-init":
        db_init(db_path)
        print(f"[OK] DB initialized at {db_path}")

    elif args.cmd == "db-drop":
        db_drop_transactions(db_path)
        print(f"[OK] Dropped table 'transactions' in {db_path}")

    elif args.cmd == "db-delete":
        db_delete_steuerperiode(db_path, args.year)
        print(f"[OK] Deleted rows for Steuerperiode={args.year} in {db_path}")

    elif args.cmd == "db-stats":
        try:
            df = db_stats(db_path)
        except Exception as e:
            print(f"[ERR] {e}")
            sys.exit(1)
        if df.empty:
            print("(no rows)")
        else:
            print(df.to_string(index=False))

    elif args.cmd == "export":
        export_db_to_csv(db_path, args.out)

if __name__ == "__main__":
    main()
