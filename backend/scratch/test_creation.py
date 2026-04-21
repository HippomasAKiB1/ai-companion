import asyncio
from app.services.creation import create_word_docx, create_pdf, create_code_file
import os

async def test_creation():
    print("Testing DOCX...")
    d = await create_word_docx("Hello Utopia", "Test Title")
    print(f"DOCX created: {d}")
    
    print("Testing PDF...")
    p = await create_pdf("Hello Utopia in PDF", "PDF Title")
    print(f"PDF created: {p}")
    
    print("Testing Code...")
    c = await create_code_file("print('hello')", "py")
    print(f"Code created: {c}")
    
    # Check if files exist in exports
    from app.core.config import DATA_PATH
    exp = DATA_PATH / "exports"
    print(f"Files in {exp}: {os.listdir(exp)}")

if __name__ == "__main__":
    asyncio.run(test_creation())
