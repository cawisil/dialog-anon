"""Full pipeline orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .core import mp4_to_mp3, transcribe
from .privacy import anonymize_file, deanonymize_file
from .summary import summarize_file


@dataclass
class PipelineResult:
    """Result of a pipeline run."""

    transcript: Path
    anonymized: Path
    mapping: Path
    summary: Path | None = None
    summary_clear: Path | None = None


def run_pipeline(
    input_file: Path,
    transcript_output: Path | None = None,
    anon_output: Path | None = None,
    mapping_output: Path | None = None,
    generate_summary: bool = True,
    summary_output: Path | None = None,
    summary_language: str = "de",
    deanonymize_summary: bool = False,
    summary_clear_output: Path | None = None,
    # WhisperX options
    model_size: str = "large-v3",
    device: str = "cuda",
    compute_type: str = "float16",
    batch_size: int = 16,
    no_align: bool = False,
    diarize: bool = False,
    hf_token: str | None = None,
    hf_token_env: str = "HF_TOKEN",
    min_speakers: int | None = None,
    max_speakers: int | None = None,
    # Anonymization options
    pii_key_env: str = "PII_FERNET_KEY",
    pii_language: str = "en",
    entities: list[str] | None = None,
) -> PipelineResult:
    """Run full pipeline: mp4/mp3 -> transcript -> anonymized transcript -> optional summary.

    Args:
        input_file: Path to input .mp4 or .mp3 file.
        transcript_output: Path for intermediate transcript (.txt/.md). Defaults to <input_stem>.txt
        anon_output: Path for anonymized transcript. Defaults to <transcript_stem>.anon<suffix>
        mapping_output: Path for encrypted mapping. Defaults to <transcript_stem>.mapping.enc.json
        generate_summary: Generate structured summary (default: True).
        summary_output: Path for anonymized summary (.md). Defaults to <anon_stem>.summary.md
        summary_language: Summary language de or en (default: de).
        deanonymize_summary: Deanonymize generated summary (default: False).
        summary_clear_output: Path for deanonymized summary (.md).
        model_size: Whisper model size (default: large-v3).
        device: Inference device cuda or cpu (default: cuda).
        compute_type: Compute type for WhisperX (default: float16).
        batch_size: Batch size for transcription (default: 16).
        no_align: Skip word-level alignment.
        diarize: Enable speaker diarization (requires HF token).
        hf_token: Hugging Face token for diarization.
        hf_token_env: Environment variable name for HF token (default: HF_TOKEN).
        min_speakers: Optional minimum number of speakers.
        max_speakers: Optional maximum number of speakers.
        pii_key_env: Environment variable containing Fernet key (default: PII_FERNET_KEY).
        pii_language: Presidio language code (default: en).
        entities: Optional entity types to detect.

    Returns:
        PipelineResult with paths to all generated files.

    Raises:
        FileNotFoundError: If input file doesn't exist.
        ValueError: If input file is not .mp4 or .mp3.
    """
    input_path = input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    suffix = input_path.suffix.lower()
    if suffix == ".mp4":
        audio_file = mp4_to_mp3(input_path)
    elif suffix == ".mp3":
        audio_file = input_path
    else:
        raise ValueError("Input file must be .mp4 or .mp3")

    # Transcribe
    transcript_path = (
        transcript_output.expanduser().resolve() if transcript_output else input_path.with_suffix(".txt")
    )
    if transcript_path.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("Transcript output must end with .txt or .md")

    transcript_path = transcribe(
        audio_file,
        output_file=transcript_path,
        model_size=model_size,
        device=device,
        compute_type=compute_type,
        batch_size=batch_size,
        no_align=no_align,
        diarize=diarize,
        hf_token=hf_token,
        hf_token_env=hf_token_env,
        min_speakers=min_speakers,
        max_speakers=max_speakers,
    )

    # Anonymize
    anon_path = anon_output.expanduser().resolve() if anon_output else transcript_path.with_name(
        f"{transcript_path.stem}.anon{transcript_path.suffix}"
    )
    mapping_path = (
        mapping_output.expanduser().resolve()
        if mapping_output
        else transcript_path.with_name(f"{transcript_path.stem}.mapping.enc.json")
    )

    anon_path, mapping_path = anonymize_file(
        transcript_path,
        output_path=anon_path,
        mapping_path=mapping_path,
        key_env=pii_key_env,
        language=pii_language,
        entities=entities,
    )

    # Optional summary
    summary_path = None
    summary_clear_path = None

    if generate_summary:
        summary_path = (
            summary_output.expanduser().resolve()
            if summary_output
            else anon_path.with_name(
                f"{anon_path.name[:-4]}.summary.md" if anon_path.name.endswith(".txt") else f"{anon_path.stem}.summary.md"
            )
        )
        summary_path = summarize_file(
            anon_path,
            output_path=summary_path,
            language=summary_language,
        )

        if deanonymize_summary:
            summary_clear_path = (
                summary_clear_output.expanduser().resolve()
                if summary_clear_output
                else summary_path.with_name(f"{summary_path.stem}.clear{summary_path.suffix}")
            )
            summary_clear_path = deanonymize_file(
                summary_path,
                mapping_path=mapping_path,
                output_path=summary_clear_path,
                key_env=pii_key_env,
            )

    return PipelineResult(
        transcript=transcript_path,
        anonymized=anon_path,
        mapping=mapping_path,
        summary=summary_path,
        summary_clear=summary_clear_path,
    )
