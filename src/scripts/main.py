import os
import json
import logging
from pathlib import Path
import pdfplumber
from pdf2image import convert_from_path
import pytesseract
import fitz  # PyMuPDF
import camelot

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

class PDFHybridExtractor:
    """
    Pipeline híbrido:
    1. Tenta extrair texto via pdfplumber (editável)
    2. Se não houver texto, aplica OCR (pytesseract)
    3. (Opcional) fallback via VLM OCR
    """

    def __init__(self, lang="por", dpi=300, output_folder="./outputs_json", use_vlm=False):
        self.lang = lang
        self.dpi = dpi
        self.use_vlm = use_vlm
        self.output_folder = Path(output_folder)
        self.output_folder.mkdir(parents=True, exist_ok=True)

    # -----------------------------------------------------------
    def extract_page_text_pdfplumber(self, page) -> str:
        """Tenta extrair texto direto do PDF (caso editável)."""
        text = page.extract_text() or ""
        return text.strip()

    # -----------------------------------------------------------
    def extract_page_text_ocr(self, img):
        """Aplica OCR local com pytesseract."""
        text = pytesseract.image_to_string(img, lang=self.lang)
        return text.strip()

    # -----------------------------------------------------------
    def read_pdf(self, pdf_path: str) -> dict:
        """Executa o pipeline de extração por página."""
        logging.info(f"Processando: {pdf_path}")
        all_pages = []

        # Extrair texto via pdfplumber (tentativa primária)
        with pdfplumber.open(pdf_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                text = self.extract_page_text_pdfplumber(page)

                if len(text) < 10:  # pouco texto → OCR
                    logging.warning(f"Página {page_idx + 1}: texto insuficiente, aplicando OCR...")
                    images = convert_from_path(pdf_path, dpi=self.dpi, first_page=page_idx + 1, last_page=page_idx + 1)
                    text = self.extract_page_text_ocr(images[0])

                all_pages.append({
                    "page": page_idx + 1,
                    "text": text,
                    "method": "pdfplumber" if len(text) >= 10 else "ocr"
                })

        # Extrair metadados e tabelas
        metadata = self.extract_metadata(pdf_path)
        tables = self.extract_tables(pdf_path)

        result = {
            "path": pdf_path,
            "metadata": metadata,
            "pages": all_pages,
            "tables": tables
        }

        # Salvar JSON
        out_path = self.output_folder / f"{Path(pdf_path).stem}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        logging.info(f"✅ Arquivo JSON salvo: {out_path}")
        return result

    # -----------------------------------------------------------
    def extract_metadata(self, pdf_path: str):
        """Metadados básicos."""
        with fitz.open(pdf_path) as doc:
            meta = doc.metadata or {}
            meta["n_pages"] = doc.page_count
        return meta

    # -----------------------------------------------------------
    def extract_tables(self, pdf_path: str):
        """Tenta extrair tabelas (Camelot)."""
        try:
            tables = camelot.read_pdf(pdf_path, pages="all", flavor="stream")
            return [t.df.to_dict() for t in tables]
        except Exception as e:
            logging.warning(f"Tabelas não extraídas: {e}")
            return []


# ------------------------------------------------------------------
if __name__ == "__main__":
    input_folder = "./data/Documentos Lei Maria da Penha"
    reader = PDFHybridExtractor(lang="por")

    for file in os.listdir(input_folder):
        if not file.lower().endswith(".pdf"):
            continue
        pdf_path = os.path.join(input_folder, file)
        reader.read_pdf(pdf_path)
