# src/asset_pipeline/parsers.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import re
from dataclasses import dataclass
from typing import Dict, Optional
from datetime import date
import unicodedata
import pandas as pd
import sqlite3
from dateutil.parser import parse as dtparse

@dataclass
class Parsed:
    """
    Represents parsed transaction data.

    Args:
        data (Dict): A dictionary containing the parsed data fields.

    Returns:
        None

    Raises:
        ValueError: If any required field is missing or has an invalid format.
    """

    data: Dict

# Regular expression pattern for matching numbers with optional ' or , as thousands separators
_NUM_RE = r"[0-9][0-9'., ]*"
# Regular expression to identify reserved prefixes that should not be used in parsing
RESERVED_PREFIXES = re.compile(
    r"^(Anzahl|Nominal|Valutadatum|Ausf[üu]hrungsdatum|Dividende|Kapitalgewinn|Zins|Betrag|Total|ISIN|NKN|Kontonummer|Titel|Für die Zahlung verwendeter Zinssatz)\b",
    re.IGNORECASE,
)

def _clean_amount(s: str) -> float:
    """
    Cleans the given string to a clean float representing an amount.

    Args:
        s (str): The string representation of an amount.

    Returns:
        float: The cleaned float value.
    """
    s = s.replace("'", "").replace(" ", "")
    if re.search(r",\d{1,4}$", s) and s.count(".") <= 1:
        s = s.replace(".", "").replace(",", ".")
    return float(re.sub(r"[^0-9.\-]", "", s))

def _land_from_isin(isin: Optional[str]) -> Optional[str]:
    """Extracts the country code from an ISIN.

    Args:
        isin (Optional[str]): An International Securities Identification Number.

    Returns:
        Optional[str]: The two-letter country code extracted from the ISIN, or None if the input is invalid.

    Raises:
        ValueError: If the input is not a valid ISIN.
    """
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
            if re.match(r"^(ISIN|NKN)\b", ln, re.IGNORECASE):
                break
            if RESERVED_PREFIXES.match(ln):
                continue
            m = re.search(rf"(.+?)\s+({_NUM_RE})$", ln)
            if m:
                left = m.group(1).strip()
                if left:
                    return re.sub(r"\s{2,}", " ", left)
            return re.sub(r"\s{2,}", " ", ln)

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
    """
    Extracts the quantity from a given text.

    Args:
        txt (str): The input text to extract the quantity from.

    Returns:
        Optional[float]: The extracted quantity as a float, or None if no quantity is found.
    """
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
    if "Swissquote Bank AG" not in full_text or "TRANSAKTIONSBELEG" not in full_text:
        return None

    if not (("Dividende" in full_text) or ("Kapitalgewinn" in full_text) or ("Zins" in full_text) or ("Zinssatz" in full_text)):
        return None

    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    txt = "\n".join(lines)

    # --- NEW: detect reversal status (appears as 'STORNIERUNG' or 'REVERSED') ---
    is_reversed = (
        re.search(r"\bSTORNIERUNG\b", txt, re.IGNORECASE) is not None
        or "REVERSED" in txt.upper()
        or re.search(r"\bStornierung\b", txt) is not None
    )

    # ---------------------------------------------------------------------------
    m_isin = re.search(r"\bISIN[:\s]+([A-Z]{2}[A-Z0-9]{9}\d)\b", txt)
    name = _extract_name(lines)
    qty = _extract_qty(txt)

    if not name or not qty:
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
        m_zinssatz = re.search(
            rf"Für\s+die\s+Zahlung\s+verwendeter\s+Zinssatz\s+({_NUM_RE})\s+([A-Z]{{3}})\b",
            txt,
            re.IGNORECASE,
        )
        if not m_zinssatz: 
            # second try, as normalization and generalization didn't work
            m_zinssatz = re.search(
                rf"FÃ¼r\s+die\s+Zahlung\s+verwendeter\s+Zinssatz\s+({_NUM_RE})\s+([A-Z]{{3}})\b",
                txt,
                re.IGNORECASE,
            )
        if m_zinssatz:
            aktiv_typ = "Zins"
            einheit = _clean_amount(m_zinssatz.group(1))
            if einheit > 1.0 :
                print("Suspicious rate: check division by 100, if ok")
                einheit = einheit / 100 
            waehrung = m_zinssatz.group(2).upper()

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
    #print(wht_rate)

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
        "unternehmensaktivitaet_typ": aktiv_typ,  # einziges Typ-Feld
        "anzahl": float(qty),
        "valuta": valuta.isoformat(),
        "dividende": einheit,                     # Einheitsbetrag je Stück
        "waehrung": waehrung,
        "verrechnungssteuer": wht_rate,
        "land": land,
        "fx_transaction_quote": fx_tx_quote,
        "fx_transaction_value": fx_tx_value,
        "verrechnungssteuer_chf": wht_amt_chf,
    }

    if is_reversed:
        data["status"] = "reversed"

    return Parsed(data=data)

TEMPLATES = [
    parse_swissquote,
]

def route_and_parse(full_text: str) -> Optional[Parsed]:
    """
    Routes the given full text to one of the provided parsing templates and returns the parsed result.

    Args:
        full_text (str): The full text to parse.

    Returns:
        Optional[Parsed]: The parsed result if a matching template is found, otherwise None.

    Raises:
        None
    """
    for tpl in TEMPLATES:
        parsed = tpl(full_text)
        if parsed:
            return parsed
    return None