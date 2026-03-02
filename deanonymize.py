from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Restore original values in anonymized text using an encrypted mapping file."
    )
    parser.add_argument("input_file", type=Path, help="Path to anonymized .txt/.md file.")
    parser.add_argument(
        "-m",
        "--mapping-file",
        type=Path,
        required=True,
        help="Path to encrypted mapping file (*.mapping.enc.json).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Deanonymized output path. Defaults to <input_stem>.clear<input_suffix>",
    )
    parser.add_argument(
        "--key-env",
        default="PII_FERNET_KEY",
        help="Environment variable containing a Fernet key (default: PII_FERNET_KEY).",
    )
    return parser.parse_args()


def get_fernet(key_env: str) -> Fernet:
    key = os.getenv(key_env)
    if not key:
        raise ValueError(
            f"Environment variable '{key_env}' is missing. "
            f"Use the same key that was used during anonymization."
        )
    return Fernet(key.encode("utf-8"))


def default_output(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.clear{input_path.suffix}")


def main() -> None:
    args = parse_args()
    input_path = args.input_file.expanduser().resolve()
    mapping_path = args.mapping_file.expanduser().resolve()

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if not mapping_path.exists():
        raise FileNotFoundError(f"Mapping file not found: {mapping_path}")

    output_path = args.output.expanduser().resolve() if args.output else default_output(input_path)

    wrapper = json.loads(mapping_path.read_text(encoding="utf-8"))
    if wrapper.get("algorithm") != "fernet":
        raise ValueError("Unsupported mapping algorithm. Expected 'fernet'.")

    key_env = wrapper.get("key_env", args.key_env)
    fernet = get_fernet(key_env)

    decrypted = fernet.decrypt(wrapper["ciphertext"].encode("utf-8")).decode("utf-8")
    payload = json.loads(decrypted)
    mapping = payload.get("mapping", {})

    text = input_path.read_text(encoding="utf-8")

    # Replace longer placeholders first to avoid accidental partial replacement.
    for placeholder in sorted(mapping.keys(), key=len, reverse=True):
        text = text.replace(placeholder, mapping[placeholder]["value"])

    output_path.write_text(text, encoding="utf-8")
    print(f"Deanonymized text saved to: {output_path}")


if __name__ == "__main__":
    main()
