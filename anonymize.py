from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet
from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.predefined_recognizers import (
    CreditCardRecognizer,
    EmailRecognizer,
    IbanRecognizer,
    IpRecognizer,
    PhoneRecognizer,
    UrlRecognizer,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Anonymize PII in a text file using Presidio and write an encrypted mapping "
            "for later deanonymization."
        )
    )
    parser.add_argument("input_file", type=Path, help="Path to input .txt/.md file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Anonymized output path. Defaults to <input_stem>.anon<input_suffix>",
    )
    parser.add_argument(
        "-m",
        "--mapping-output",
        type=Path,
        help="Encrypted mapping path. Defaults to <input_stem>.mapping.enc.json",
    )
    parser.add_argument(
        "--key-env",
        default="PII_FERNET_KEY",
        help="Environment variable containing a Fernet key (default: PII_FERNET_KEY).",
    )
    parser.add_argument(
        "--language",
        default="en",
        help="Presidio language code (default: en).",
    )
    parser.add_argument(
        "--entities",
        nargs="+",
        help="Optional entity types to detect, e.g. PERSON EMAIL_ADDRESS PHONE_NUMBER IBAN_CODE.",
    )
    return parser.parse_args()


def get_fernet(key_env: str) -> Fernet:
    key = os.getenv(key_env)
    if not key:
        raise ValueError(
            f"Environment variable '{key_env}' is missing. "
            f"Generate one with: uv run python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    return Fernet(key.encode("utf-8"))


def default_anonymized_output(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.anon{input_path.suffix}")


def default_mapping_output(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.mapping.enc.json")


def select_non_overlapping(results: list) -> list:
    # Prefer higher-score and longer spans when overlaps exist (e.g. EMAIL over URL).
    ranked = sorted(results, key=lambda r: (-r.score, -(r.end - r.start), r.start))
    selected: list = []
    for result in ranked:
        overlaps = any(not (result.end <= keep.start or result.start >= keep.end) for keep in selected)
        if not overlaps:
            selected.append(result)
    return sorted(selected, key=lambda r: r.start)


def build_recognizers(language: str):
    person_patterns = [
        # First + last name, e.g. "Max Mustermann".
        Pattern(
            name="person_first_last_name",
            regex=r"(?-i:(?<![\w@-])[A-ZÄÖÜ][a-zäöüß]+(?:[-'][A-ZÄÖÜ][a-zäöüß]+)?\s+[A-ZÄÖÜ][a-zäöüß]+(?:[-'][A-ZÄÖÜ][a-zäöüß]+)?(?![\w@-]))",
            score=0.45,
        ),
        # Optional title + surname, e.g. "Frau Schmidt", "Dr. Schmidt".
        Pattern(
            name="person_title_lastname",
            regex=r"(?-i:(?<![\w@-])(?:Herr|Frau|Dr\.|Prof\.)\s+[A-ZÄÖÜ][a-zäöüß]+(?:[-'][A-ZÄÖÜ][a-zäöüß]+)?(?![\w@-]))",
            score=0.5,
        ),
    ]
    return [
        PatternRecognizer(
            supported_entity="PERSON",
            name="person_pattern_recognizer",
            patterns=person_patterns,
            supported_language=language,
        ),
        EmailRecognizer(supported_language=language),
        PhoneRecognizer(supported_language=language),
        IbanRecognizer(supported_language=language),
        CreditCardRecognizer(supported_language=language),
        IpRecognizer(supported_language=language),
        UrlRecognizer(supported_language=language),
    ]


def analyze_regex_only(text: str, language: str, entities: list[str] | None) -> list[RecognizerResult]:
    results: list[RecognizerResult] = []
    for recognizer in build_recognizers(language):
        recognizer_entities = [recognizer.supported_entities[0]]
        if entities is not None and not any(entity in entities for entity in recognizer_entities):
            continue
        results.extend(recognizer.analyze(text=text, entities=recognizer_entities, nlp_artifacts=None))
    return results


def anonymize_text(text: str, language: str, entities: list[str] | None) -> tuple[str, dict]:
    selected = select_non_overlapping(analyze_regex_only(text, language, entities))

    value_to_placeholder: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    mapping: dict[str, dict[str, str]] = {}

    chunks: list[str] = []
    cursor = 0

    for result in selected:
        original = text[result.start : result.end]
        entity = result.entity_type
        key = (entity, original)

        if key not in value_to_placeholder:
            counters[entity] = counters.get(entity, 0) + 1
            placeholder = f"<{entity}_{counters[entity]:03d}>"
            value_to_placeholder[key] = placeholder
            mapping[placeholder] = {
                "entity_type": entity,
                "value": original,
            }
        else:
            placeholder = value_to_placeholder[key]

        chunks.append(text[cursor : result.start])
        chunks.append(placeholder)
        cursor = result.end

    chunks.append(text[cursor:])
    anonymized_text = "".join(chunks)
    return anonymized_text, mapping


def main() -> None:
    args = parse_args()
    input_path = args.input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    output_path = args.output.expanduser().resolve() if args.output else default_anonymized_output(input_path)
    mapping_path = (
        args.mapping_output.expanduser().resolve() if args.mapping_output else default_mapping_output(input_path)
    )

    text = input_path.read_text(encoding="utf-8")
    anonymized_text, mapping = anonymize_text(text, args.language, args.entities)

    output_path.write_text(anonymized_text, encoding="utf-8")

    fernet = get_fernet(args.key_env)
    payload = {
        "version": 1,
        "source_file": str(input_path),
        "language": args.language,
        "mapping": mapping,
    }
    encrypted = fernet.encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")

    mapping_wrapper = {
        "algorithm": "fernet",
        "key_env": args.key_env,
        "ciphertext": encrypted,
    }
    mapping_path.write_text(json.dumps(mapping_wrapper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Anonymized text saved to: {output_path}")
    print(f"Encrypted mapping saved to: {mapping_path}")
    print(f"Detected entities: {len(mapping)} unique placeholders")


if __name__ == "__main__":
    main()
