def extract_text_from_file(path): return open(path,'rb').read().decode('latin1','ignore')
def ocr_pdf(path): return "OCR text placeholder"
def download_pdf(url): 
    tmp="/mnt/data/tmp_dl.pdf"
    open(tmp,"wb").write(b"%PDF-1.4 placeholder")
    return tmp
