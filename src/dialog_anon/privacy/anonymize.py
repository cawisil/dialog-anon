"""Anonymize PII in text using Presidio."""

from __future__ import annotations

import json
from pathlib import Path

from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.predefined_recognizers import (
    CreditCardRecognizer,
    EmailRecognizer,
    IbanRecognizer,
    IpRecognizer,
    PhoneRecognizer,
    UrlRecognizer,
)

from .._crypto import get_fernet
from .._paths import anon_output, mapping_output


def build_recognizers(language: str):
    """Build Presidio recognizers with custom patterns for German names."""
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
    """Analyze text using regex-based recognizers only."""
    results: list[RecognizerResult] = []
    for recognizer in build_recognizers(language):
        recognizer_entities = [recognizer.supported_entities[0]]
        if entities is not None and not any(entity in entities for entity in recognizer_entities):
            continue
        results.extend(recognizer.analyze(text=text, entities=recognizer_entities, nlp_artifacts=None))
    return results


def select_non_overlapping(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Remove overlapping detections, preferring higher-score and longer spans."""
    ranked = sorted(results, key=lambda r: (-r.score, -(r.end - r.start), r.start))
    selected: list[RecognizerResult] = []
    for result in ranked:
        overlaps = any(not (result.end <= keep.start or result.start >= keep.end) for keep in selected)
        if not overlaps:
            selected.append(result)
    return sorted(selected, key=lambda r: r.start)


def anonymize_text(text: str, language: str, entities: list[str] | None) -> tuple[str, dict]:
    """Anonymize PII in text and return anonymized text with mapping.

    Args:
        text: Input text to anonymize.
        language: Language code for Presidio (default: en).
        entities: Optional entity types to detect.

    Returns:
        Tuple of (anonymized_text, mapping_dict)
    """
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


def anonymize_file(
    input_path: Path,
    output_path: Path | None = None,
    mapping_path: Path | None = None,
    key_env: str = "PII_FERNET_KEY",
    language: str = "en",
    entities: list[str] | None = None,
) -> tuple[Path, Path]:
    """Anonymize a file and save encrypted mapping.

    Args:
        input_path: Path to input .txt/.md file.
        output_path: Anonymized output path. Defaults to <input_stem>.anon<suffix>
        mapping_path: Encrypted mapping path. Defaults to <input_stem>.mapping.enc.json
        key_env: Environment variable containing Fernet key.
        language: Presidio language code.
        entities: Optional entity types to detect.

    Returns:
        Tuple of (anonymized_file_path, mapping_file_path)
    """
    input_path = input_path.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    output_path = output_path.expanduser().resolve() if output_path else anon_output(input_path)
    mapping_path = mapping_path.expanduser().resolve() if mapping_path else mapping_output(input_path)

    text = input_path.read_text(encoding="utf-8")
    anonymized_text, mapping = anonymize_text(text, language, entities)

    output_path.write_text(anonymized_text, encoding="utf-8")

    fernet = get_fernet(key_env)
    payload = {
        "version": 1,
        "source_file": str(input_path),
        "language": language,
        "mapping": mapping,
    }
    encrypted = fernet.encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")

    mapping_wrapper = {
        "algorithm": "fernet",
        "key_env": key_env,
        "ciphertext": encrypted,
    }
    mapping_path.write_text(json.dumps(mapping_wrapper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return output_path, mapping_path
