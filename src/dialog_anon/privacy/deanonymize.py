"""Deanonymize text using encrypted mapping."""

from __future__ import annotations

import json
from pathlib import Path

from .._crypto import get_fernet
from .._paths import clear_output


def deanonymize_file(
    input_path: Path,
    mapping_path: Path,
    output_path: Path | None = None,
    key_env: str = "PII_FERNET_KEY",
) -> Path:
    """Restore original values in anonymized text using encrypted mapping.

    Args:
        input_path: Path to anonymized .txt/.md file.
        mapping_path: Path to encrypted mapping file (*.mapping.enc.json).
        output_path: Deanonymized output path. Defaults to <input_stem>.clear<suffix>
        key_env: Environment variable containing Fernet key.

    Returns:
        Path to deanonymized file.

    Raises:
        FileNotFoundError: If input or mapping files don't exist.
        ValueError: If mapping uses unsupported algorithm.
    """
    input_path = input_path.expanduser().resolve()
    mapping_path = mapping_path.expanduser().resolve()

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if not mapping_path.exists():
        raise FileNotFoundError(f"Mapping file not found: {mapping_path}")

    output_path = output_path.expanduser().resolve() if output_path else clear_output(input_path)

    wrapper = json.loads(mapping_path.read_text(encoding="utf-8"))
    if wrapper.get("algorithm") != "fernet":
        raise ValueError("Unsupported mapping algorithm. Expected 'fernet'.")

    key_env = wrapper.get("key_env", key_env)
    fernet = get_fernet(key_env)

    decrypted = fernet.decrypt(wrapper["ciphertext"].encode("utf-8")).decode("utf-8")
    payload = json.loads(decrypted)
    mapping = payload.get("mapping", {})

    text = input_path.read_text(encoding="utf-8")

    # Replace longer placeholders first to avoid accidental partial replacement.
    for placeholder in sorted(mapping.keys(), key=len, reverse=True):
        text = text.replace(placeholder, mapping[placeholder]["value"])

    output_path.write_text(text, encoding="utf-8")

    return output_path
