"""Shared path conventions."""

from __future__ import annotations

from pathlib import Path


def anon_output(src: Path) -> Path:
    """Anonymized transcript: <stem>.anon<suffix>"""
    return src.with_name(f"{src.stem}.anon{src.suffix}")


def mapping_output(src: Path) -> Path:
    """Encrypted mapping: <stem>.mapping.enc.json"""
    return src.with_name(f"{src.stem}.mapping.enc.json")


def summary_output(anon: Path) -> Path:
    """Summary output: handles both plain and .anon prefixes."""
    name = anon.name
    if name.endswith(".anon.txt"):
        return anon.with_name(name[:-4] + ".summary.md")
    return anon.with_name(f"{anon.stem}.summary.md")


def clear_output(src: Path) -> Path:
    """Deanonymized: <stem>.clear<suffix>"""
    return src.with_name(f"{src.stem}.clear{src.suffix}")


def transcript_output(src: Path) -> Path:
    """Transcript: <stem>.txt"""
    return src.with_suffix(".txt")
