
# src/asset_pipeline/file_processing.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import os, sys
from typing import Iterable, Tuple
from datetime import datetime
from typing import Dict, Optional
from .parsers import route_and_parse
from .extractors import extract_text_from_pdf

def iter_parsed_rows(folder: str, pdf_engine: str) -> Iterable[Tuple[str, Dict]]:
    """
    Iterates through all PDF files in the given folder, extracts text using the specified PDF engine,
    and routes/parses the text using the route_and_parse function.

    Args:
        folder (str): The path to the folder containing the PDF files.
        pdf_engine (str): The name of the PDF extraction engine to use. Must be one of
            'pypdf' or 'pdfplumber'.

    Returns:
        Iterable[Tuple[str, Dict]]: An iterator yielding tuples containing the file path and the parsed data.

    Raises:
        ValueError: If an unknown pdf_engine is provided.
    """
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".pdf"):
            continue
        path = os.path.join(folder, fname)
        txt = extract_text_from_pdf(path, engine=pdf_engine)
        parsed = route_and_parse(txt)
        if not parsed:
            sys.stderr.write(f"[WARN] No template matched: %s\n" % fname)
            continue
        yield path, parsed.data