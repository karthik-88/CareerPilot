from io import BytesIO

from pypdf import PdfReader

MAX_RESUME_PAGES = 50
MAX_EXTRACTED_TEXT_CHARS = 500_000


class ResumeParsingError(ValueError):
    """A PDF cannot be safely parsed as a text-based resume."""


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    if not pdf_bytes:
        raise ResumeParsingError("The uploaded PDF is empty.")

    try:
        reader = PdfReader(BytesIO(pdf_bytes), strict=True)
        if reader.is_encrypted:
            raise ResumeParsingError("Encrypted PDFs are not supported.")
        if len(reader.pages) > MAX_RESUME_PAGES:
            raise ResumeParsingError(
                f"PDFs with more than {MAX_RESUME_PAGES} pages are not supported."
            )

        pages = []
        text_length = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            text_length += len(page_text)
            if text_length > MAX_EXTRACTED_TEXT_CHARS:
                raise ResumeParsingError(
                    "The PDF contains too much text to analyze safely."
                )
            pages.append(page_text)
        text = "\n".join(pages).strip()
    except ResumeParsingError:
        raise
    except Exception as error:
        raise ResumeParsingError(
            "The uploaded file is not a readable PDF."
        ) from error

    if not text:
        raise ResumeParsingError(
            "The PDF contains no extractable text."
        )

    return text
