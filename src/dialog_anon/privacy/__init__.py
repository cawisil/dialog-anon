"""Privacy: anonymize & deanonymize text with reversible Fernet encryption."""

from .anonymize import anonymize_file
from .deanonymize import deanonymize_file

__all__ = ["anonymize_file", "deanonymize_file"]
