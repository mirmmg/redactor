import os
from typing import Tuple, Optional

from config.settings import MAX_FILE_SIZE_MB, SUPPORTED_EXTENSIONS


def validate_uploaded_file(
    file_name: str,
    file_bytes: bytes,
) -> Tuple[bool, Optional[str]]:
    _, ext = os.path.splitext(file_name)
    ext = ext.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return False, f"Unsupported file format '{ext}'. Supported: PDF, DOCX, PNG, JPG, TIFF, BMP."

    size_mb = len(file_bytes) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        return False, f"File too large ({size_mb:.1f} MB). Maximum size is {MAX_FILE_SIZE_MB} MB."

    return True, None


def get_file_type(file_name: str) -> str:
    _, ext = os.path.splitext(file_name)
    return ext.lower().lstrip(".")
