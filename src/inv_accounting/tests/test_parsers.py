import pytest
from inv_accounting.asset_pipeline.parsers import parse_swissquote


@pytest.mark.smoke
def test_parse_swissquote():
    sample_text = """Swissquote Bank AG
TRANSAKTIONSBELEG für Dividende

Bezeichnung Anzahl
XYZ Aktien

Anzahl 10.000

ISIN: CH0234567890
Valutadatum 31.12.2023

Dividende 0.10 EUR

Wechselkurs EUR/CHF: 0.9500
Verrechnungssteuer 35 %
Verrechnungssteuer CHF 0.33
"""

    result = parse_swissquote(sample_text)

    assert result is not None
    assert result.data["isin"] == "CH0234567890"
    assert result.data["name"] == "XYZ Aktien"
    assert result.data["unternehmensaktivitaet_typ"] == "Dividende"
    assert result.data["anzahl"] == 10.0
    assert result.data["valuta"] == "2023-12-31"
    assert result.data["dividende"] == 0.10
    assert result.data["waehrung"] == "EUR"




