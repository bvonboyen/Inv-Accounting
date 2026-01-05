# src/asset_pipeline/enricher.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

from datetime import datetime
import pandas as pd
from typing import Dict, Optional

def enrich_and_compute(parsed: Dict, fx_rate_from_db: Optional[float], ablage: str) -> Dict:
    """
    sCalculates fields with the following priorities:
    - FX: fx_transaction_value from the invoice > DB-FX > 1.0 for CHF.
    - VAT: The documented CHF amount (if present) > Rate * Amount.

    Args:
        parsed (Dict): The parsed transaction dictionary containing extracted data.
        fx_rate_from_db (Optional[float]): The FX rate from the database, if available.
        ablage (str): The storage location for the transaction.

    Returns:
        Dict: The enriched and computed row with additional fields.

    Raises:
        None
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
            #print("translate foreign tax")
            steuer_chf = steuer * fx
            #print(steuer, fx, steuer_chf)
            #print(wht_chf_doc)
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