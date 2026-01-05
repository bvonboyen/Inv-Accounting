# src/asset_pipeline/extractors.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

# src/asset_pipeline/extractors.py

def extract_text_from_pdf(pdf_path, engine="pdfplumber"):
    """
    Extract text from a PDF using a specified engine.
    
    Args:
        pdf_path (str): The path to the PDF file.
        engine (str, optional): The extraction engine ('pdfplumber' or 'PyPDF2'). Default is 'pdfplumber'.
    
    Returns:
        str: The extracted text.
    """
    #print(engine)
    if engine == "pdfplumber":
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            text = ""
            for page in pdf.pages:
                text += page.extract_text()
        return clean_text(text)
    elif engine == "PyPDF2":
        import PyPDF2
        with open(pdf_path, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            text = ""
            for page_num in range(len(reader.pages)):
                text += reader.pages[page_num].extract_text()
        return clean_text(text)
    else:
        #print(engine)
        raise ValueError(f"Unsupported PDF extraction engine: {engine}")

def clean_text(text):
    """
    Clean extracted text by removing unnecessary whitespace and formatting.
    
    Args:
        text (str): The extracted text to be cleaned.
    
    Returns:
        str: The cleaned text.
    """
    cleaned_text = text
    #cleaned_text = text.replace('\n', ' ').replace('\t', ' ').strip()
    
    return cleaned_text