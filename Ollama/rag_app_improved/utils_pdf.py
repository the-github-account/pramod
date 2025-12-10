# utils_pdf.py - optional PDF converter using WeasyPrint
def try_convert_to_pdf(html: str):
    try:
        from weasyprint import HTML
        return HTML(string=html).write_pdf()
    except Exception:
        return None
