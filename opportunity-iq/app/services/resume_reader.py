"""
Resume Reader Service for Opportunity IQ.

Provides a deterministic service that extracts raw text from PDF resumes using PyPDF2.
Follows clean architecture principles with custom exception handling and logging.
"""

import logging
from pathlib import Path
from typing import List

try:
    import PyPDF2
except ImportError:
    try:
        import pypdf as PyPDF2
    except ImportError:
        PyPDF2 = None


logger = logging.getLogger(__name__)


class ResumeReaderError(Exception):
    """Base exception class for all resume reader service errors."""
    pass


class ResumeFileNotFoundError(ResumeReaderError):
    """Raised when the specified resume PDF file does not exist."""
    pass


class InvalidPDFError(ResumeReaderError):
    """Raised when the provided file path is not a PDF file."""
    pass


class CorruptedPDFError(ResumeReaderError):
    """Raised when the PDF file is corrupted or unreadable."""
    pass


class EmptyResumeError(ResumeReaderError):
    """Raised when the PDF file has no pages."""
    pass


class NoExtractableTextError(ResumeReaderError):
    """Raised when no text could be extracted from any page of the PDF."""
    pass


def _normalize_whitespace(text: str) -> str:
    """
    Normalize raw extracted text by stripping trailing whitespace from lines
    and collapsing multiple empty lines while preserving readability.

    Args:
        text: Raw text string extracted from PDF pages.

    Returns:
        Normalized text string with cleaned whitespace.
    """
    if not text:
        return ""

    lines = [line.rstrip() for line in text.splitlines()]

    cleaned_lines: List[str] = []
    previous_empty = False

    for line in lines:
        is_empty = len(line.strip()) == 0
        if is_empty:
            if not previous_empty:
                cleaned_lines.append("")
                previous_empty = True
        else:
            cleaned_lines.append(line)
            previous_empty = False

    return "\n".join(cleaned_lines).strip()


def read_resume(file_path: str | Path) -> str:
    """
    Read a PDF resume and return the extracted text.

    Args:
        file_path: Absolute or relative path to the PDF resume file.

    Returns:
        The extracted and normalized text from the PDF.

    Raises:
        ResumeFileNotFoundError: If the file does not exist.
        InvalidPDFError: If the file is not a PDF (.pdf suffix).
        CorruptedPDFError: If the PDF file is corrupted or cannot be parsed.
        EmptyResumeError: If the PDF contains zero pages.
        NoExtractableTextError: If no text could be extracted from any page.
        ResumeReaderError: For other unexpected reader errors.
    """
    path = Path(file_path).resolve()
    logger.info("Starting PDF resume read for file: %s", path.name)

    # Validate file existence
    if not path.exists() or not path.is_file():
        err_msg = f"Resume file does not exist at path: {path}"
        logger.error(err_msg)
        raise ResumeFileNotFoundError(err_msg)

    # Validate file extension
    if path.suffix.lower() != ".pdf":
        err_msg = f"File is not a PDF document (suffix: '{path.suffix}'): {path.name}"
        logger.error(err_msg)
        raise InvalidPDFError(err_msg)

    # Ensure PDF reader library is available
    if PyPDF2 is None:
        err_msg = "PyPDF2 dependency is not available in the environment."
        logger.error(err_msg)
        raise ResumeReaderError(err_msg)

    # Initialize PyPDF2 Reader
    try:
        reader_class = getattr(PyPDF2, "PdfReader", getattr(PyPDF2, "PdfFileReader", None))
        if reader_class is None:
            raise AttributeError("Neither PdfReader nor PdfFileReader found in PyPDF2 module.")

        reader = reader_class(str(path))
    except Exception as exc:
        err_msg = f"Failed to parse PDF file '{path.name}': {exc}"
        logger.error(err_msg)
        raise CorruptedPDFError(err_msg) from exc

    # Determine page count
    num_pages = len(reader.pages) if hasattr(reader, "pages") else getattr(reader, "numPages", 0)
    logger.info("Detected %d page(s) in PDF resume: %s", num_pages, path.name)

    if num_pages == 0:
        err_msg = f"PDF file '{path.name}' contains zero pages."
        logger.error(err_msg)
        raise EmptyResumeError(err_msg)

    # Extract text page by page
    extracted_page_texts: List[str] = []

    for idx, page in enumerate(reader.pages):
        try:
            page_text = page.extract_text()
            if page_text and page_text.strip():
                extracted_page_texts.append(page_text)
            else:
                logger.debug("Page %d of '%s' contains no extractable text.", idx + 1, path.name)
        except Exception as exc:
            logger.warning("Failed to extract text from page %d of '%s': %s", idx + 1, path.name, exc)

    if not extracted_page_texts:
        err_msg = f"No extractable text found across all {num_pages} page(s) in '{path.name}'."
        logger.error(err_msg)
        raise NoExtractableTextError(err_msg)

    # Combine and normalize text
    combined_raw = "\n\n".join(extracted_page_texts)
    normalized_text = _normalize_whitespace(combined_raw)

    if not normalized_text:
        err_msg = f"Normalized text for '{path.name}' is empty."
        logger.error(err_msg)
        raise NoExtractableTextError(err_msg)

    logger.info(
        "Successfully extracted %d characters from %d page(s) in '%s'.",
        len(normalized_text),
        len(extracted_page_texts),
        path.name,
    )

    return normalized_text
