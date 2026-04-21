import os
import random
import string
import json
from datetime import datetime
from pathlib import Path
from docx import Document
from fpdf import FPDF
from openpyxl import Workbook
from app.core.config import DATA_PATH
from app.core.logger import logger

EXPORTS_DIR = DATA_PATH / "exports"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

def generate_filename(ext: str) -> str:
    """Generates a filename like utopia_fileN_verM.ext"""
    # Simple random pattern as requested
    file_num = random.randint(1, 999)
    version = random.randint(1, 9)
    return f"utopia_file{file_num}_ver{version}.{ext}"

async def create_word_docx(content: str, title: str = "Utopia Document") -> str:
    """Generates a .docx file and returns the relative path."""
    try:
        filename = generate_filename("docx")
        filepath = EXPORTS_DIR / filename
        
        doc = Document()
        doc.add_heading(title, 0)
        
        # Split content by newlines to add as paragraphs
        for para in content.split('\n'):
            if para.strip():
                doc.add_paragraph(para.strip())
        
        doc.save(str(filepath))
        return filename
    except Exception as e:
        logger.error(f"[Creation] Word generation failed: {e}")
        return ""

async def create_pdf(content: str, title: str = "Utopia Report") -> str:
    """Generates a .pdf file and returns the relative path."""
    try:
        filename = generate_filename("pdf")
        filepath = EXPORTS_DIR / filename
        
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", 'B', 16)
        pdf.cell(0, 10, title, ln=True, align='C')
        pdf.ln(10)
        
        pdf.set_font("Arial", size=11)
        # Multi-cell for wrapping text
        pdf.multi_cell(0, 8, content)
        
        pdf.output(str(filepath))
        return filename
    except Exception as e:
        logger.error(f"[Creation] PDF generation failed: {e}")
        return ""

async def create_excel(data: list[list], title: str = "Utopia Sheet") -> str:
    """Generates a .xlsx file and returns the relative path."""
    try:
        filename = generate_filename("xlsx")
        filepath = EXPORTS_DIR / filename
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Utopia Data"
        
        for row in data:
            ws.append(row)
            
        wb.save(str(filepath))
        return filename
    except Exception as e:
        logger.error(f"[Creation] Excel generation failed: {e}")
        return ""

async def create_code_file(content: str, lang: str = "txt") -> str:
    """Generates a code/text file and returns the relative path."""
    try:
        # Use provided lang as extension
        filename = generate_filename(lang)
        filepath = EXPORTS_DIR / filename
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
            
        return filename
    except Exception as e:
        logger.error(f"[Creation] Code file generation failed: {e}")
        return ""
