"""Command-line interface with subcommands."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import transcribe
from .pipeline import run_pipeline
from .privacy import anonymize_file, deanonymize_file
from .summary import summarize_file


def create_parser() -> argparse.ArgumentParser:
    """Create the root argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        description="Local privacy-first pipeline: audio/video → transcript → anonymize → summarize.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version="dialog-anon 0.1.0")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Subcommand: transcribe
    transcribe_parser = subparsers.add_parser(
        "transcribe",
        help="Transcribe audio with WhisperX.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    transcribe_parser.add_argument(
        "input_file", type=Path, help="Path to audio/video file."
    )
    transcribe_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output transcript path (.txt or .md). Defaults to <input_stem>.txt",
    )
    transcribe_parser.add_argument(
        "--model-size",
        default="large-v3",
        help="Whisper model size for WhisperX (default: large-v3).",
    )
    transcribe_parser.add_argument(
        "--device",
        default="cuda",
        choices=["cuda", "cpu"],
        help="Inference device (default: cuda).",
    )
    transcribe_parser.add_argument(
        "--compute-type",
        default="float16",
        help="Compute type for WhisperX (default: float16).",
    )
    transcribe_parser.add_argument(
        "--batch-size",
        type=int,
        default=16,
        help="WhisperX batch size (default: 16). Lower if VRAM is limited.",
    )
    transcribe_parser.add_argument(
        "--no-align",
        action="store_true",
        help="Skip word-level alignment step.",
    )
    transcribe_parser.add_argument(
        "--diarize",
        action="store_true",
        help="Enable speaker diarization (requires Hugging Face token).",
    )
    transcribe_parser.add_argument(
        "--hf-token",
        help="Hugging Face token for diarization. If omitted, HF_TOKEN env var is used.",
    )
    transcribe_parser.add_argument(
        "--hf-token-env",
        default="HF_TOKEN",
        help="Env var name for Hugging Face token (default: HF_TOKEN).",
    )
    transcribe_parser.add_argument(
        "--min-speakers", type=int, help="Optional minimum number of speakers."
    )
    transcribe_parser.add_argument(
        "--max-speakers", type=int, help="Optional maximum number of speakers."
    )
    transcribe_parser.set_defaults(func=cmd_transcribe)

    # Subcommand: anonymize
    anon_parser = subparsers.add_parser(
        "anonymize",
        help="Anonymize PII in text.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    anon_parser.add_argument(
        "input_file", type=Path, help="Path to input .txt/.md file."
    )
    anon_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Anonymized output path. Defaults to <input_stem>.anon<input_suffix>",
    )
    anon_parser.add_argument(
        "-m",
        "--mapping-output",
        type=Path,
        help="Encrypted mapping path. Defaults to <input_stem>.mapping.enc.json",
    )
    anon_parser.add_argument(
        "--key-env",
        default="PII_FERNET_KEY",
        help="Environment variable containing a Fernet key (default: PII_FERNET_KEY).",
    )
    anon_parser.add_argument(
        "--language",
        default="en",
        help="Presidio language code (default: en).",
    )
    anon_parser.add_argument(
        "--entities",
        nargs="+",
        help="Optional entity types to detect, e.g. PERSON EMAIL_ADDRESS PHONE_NUMBER IBAN_CODE.",
    )
    anon_parser.set_defaults(func=cmd_anonymize)

    # Subcommand: deanonymize
    deanon_parser = subparsers.add_parser(
        "deanonymize",
        help="Restore original values from anonymized text.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    deanon_parser.add_argument(
        "input_file", type=Path, help="Path to anonymized .txt/.md file."
    )
    deanon_parser.add_argument(
        "-m",
        "--mapping-file",
        type=Path,
        required=True,
        help="Path to encrypted mapping file (*.mapping.enc.json).",
    )
    deanon_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Deanonymized output path. Defaults to <input_stem>.clear<input_suffix>",
    )
    deanon_parser.add_argument(
        "--key-env",
        default="PII_FERNET_KEY",
        help="Environment variable containing a Fernet key (default: PII_FERNET_KEY).",
    )
    deanon_parser.set_defaults(func=cmd_deanonymize)

    # Subcommand: summarize
    summary_parser = subparsers.add_parser(
        "summarize",
        help="Create structured summary from anonymized transcript.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    summary_parser.add_argument(
        "input_file", type=Path, help="Path to anonymized transcript (.txt)."
    )
    summary_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Summary output path (.md). Defaults to <input_stem>.summary.md",
    )
    summary_parser.add_argument(
        "--language",
        default="de",
        choices=["de", "en"],
        help="Summary language (default: de).",
    )
    summary_parser.set_defaults(func=cmd_summarize)

    # Subcommand: run (full pipeline)
    run_parser = subparsers.add_parser(
        "run",
        help="Full pipeline: mp4/mp3 → transcript → anonymize → optional summary.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    run_parser.add_argument(
        "input_file", type=Path, help="Path to input .mp4 or .mp3 file."
    )
    run_parser.add_argument(
        "--transcript-output",
        type=Path,
        help="Path for intermediate transcript (.txt/.md). Defaults to <input_stem>.txt",
    )
    run_parser.add_argument(
        "--anon-output",
        type=Path,
        help="Path for anonymized transcript. Defaults to <transcript_stem>.anon<suffix>",
    )
    run_parser.add_argument(
        "--mapping-output",
        type=Path,
        help="Path for encrypted mapping. Defaults to <transcript_stem>.mapping.enc.json",
    )
    run_parser.add_argument(
        "--summary",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Generate a structured summary (default: true).",
    )
    run_parser.add_argument(
        "--summary-output",
        type=Path,
        help="Path for anonymized summary (.md). Defaults to <anon_stem>.summary.md",
    )
    run_parser.add_argument(
        "--summary-language",
        default="de",
        choices=["de", "en"],
        help="Summary language (default: de).",
    )
    run_parser.add_argument(
        "--deanonymize-summary",
        action="store_true",
        help="Deanonymize generated summary into *.clear.md using mapping.",
    )
    run_parser.add_argument(
        "--summary-clear-output",
        type=Path,
        help="Path for deanonymized summary output (.md). Defaults to <summary_stem>.clear.md",
    )
    # WhisperX options
    run_parser.add_argument(
        "--model-size",
        default="large-v3",
        help="Whisper model size (default: large-v3).",
    )
    run_parser.add_argument(
        "--device",
        default="cuda",
        choices=["cuda", "cpu"],
        help="Device (default: cuda).",
    )
    run_parser.add_argument(
        "--compute-type", default="float16", help="Compute type (default: float16)."
    )
    run_parser.add_argument(
        "--batch-size", type=int, default=16, help="Batch size (default: 16)."
    )
    run_parser.add_argument(
        "--no-align", action="store_true", help="Skip word-level alignment."
    )
    run_parser.add_argument(
        "--diarize", action="store_true", help="Enable speaker diarization."
    )
    run_parser.add_argument(
        "--hf-token", help="Hugging Face token. If omitted, HF_TOKEN env var is used."
    )
    run_parser.add_argument(
        "--hf-token-env",
        default="HF_TOKEN",
        help="Env var name for Hugging Face token (default: HF_TOKEN).",
    )
    run_parser.add_argument(
        "--min-speakers", type=int, help="Optional minimum number of speakers."
    )
    run_parser.add_argument(
        "--max-speakers", type=int, help="Optional maximum number of speakers."
    )
    # Anonymization options
    run_parser.add_argument(
        "--key-env",
        default="PII_FERNET_KEY",
        help="Environment variable containing Fernet key (default: PII_FERNET_KEY).",
    )
    run_parser.add_argument(
        "--pii-language",
        default="en",
        help="Presidio language code (default: en).",
    )
    run_parser.add_argument(
        "--entities",
        nargs="+",
        help="Optional entity types to detect.",
    )
    run_parser.set_defaults(func=cmd_run)

    return parser


def cmd_transcribe(args: argparse.Namespace) -> None:
    """Handle 'transcribe' subcommand."""
    try:
        result = transcribe(
            args.input_file,
            output_file=args.output,
            model_size=args.model_size,
            device=args.device,
            compute_type=args.compute_type,
            batch_size=args.batch_size,
            no_align=args.no_align,
            diarize=args.diarize,
            hf_token=args.hf_token,
            hf_token_env=args.hf_token_env,
            min_speakers=args.min_speakers,
            max_speakers=args.max_speakers,
        )
        print(f"✓ Transcript saved to: {result}")
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_anonymize(args: argparse.Namespace) -> None:
    """Handle 'anonymize' subcommand."""
    try:
        anon_path, mapping_path = anonymize_file(
            args.input_file,
            output_path=args.output,
            mapping_path=args.mapping_output,
            key_env=args.key_env,
            language=args.language,
            entities=args.entities,
        )
        print(f"✓ Anonymized text saved to: {anon_path}")
        print(f"✓ Encrypted mapping saved to: {mapping_path}")
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_deanonymize(args: argparse.Namespace) -> None:
    """Handle 'deanonymize' subcommand."""
    try:
        result = deanonymize_file(
            args.input_file,
            args.mapping_file,
            output_path=args.output,
            key_env=args.key_env,
        )
        print(f"✓ Deanonymized text saved to: {result}")
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_summarize(args: argparse.Namespace) -> None:
    """Handle 'summarize' subcommand."""
    try:
        result = summarize_file(
            args.input_file,
            output_path=args.output,
            language=args.language,
        )
        print(f"✓ Summary saved to: {result}")
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_run(args: argparse.Namespace) -> None:
    """Handle 'run' subcommand (full pipeline)."""
    try:
        result = run_pipeline(
            args.input_file,
            transcript_output=args.transcript_output,
            anon_output=args.anon_output,
            mapping_output=args.mapping_output,
            generate_summary=args.summary,
            summary_output=args.summary_output,
            summary_language=args.summary_language,
            deanonymize_summary=args.deanonymize_summary,
            summary_clear_output=args.summary_clear_output,
            model_size=args.model_size,
            device=args.device,
            compute_type=args.compute_type,
            batch_size=args.batch_size,
            no_align=args.no_align,
            diarize=args.diarize,
            hf_token=args.hf_token,
            hf_token_env=args.hf_token_env,
            min_speakers=args.min_speakers,
            max_speakers=args.max_speakers,
            pii_key_env=args.key_env,
            pii_language=args.pii_language,
            entities=args.entities,
        )
        print(f"✓ Pipeline completed")
        print(f"  Transcript: {result.transcript}")
        print(f"  Anonymized: {result.anonymized}")
        print(f"  Mapping: {result.mapping}")
        if result.summary:
            print(f"  Summary: {result.summary}")
        if result.summary_clear:
            print(f"  Summary (clear): {result.summary_clear}")
    except Exception as e:
        print(f"✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
