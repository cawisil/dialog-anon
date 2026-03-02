from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from mp4_to_mp3 import mp4_to_mp3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run full pipeline: mp4/mp3 -> transcript -> anonymized transcript."
    )
    parser.add_argument("input_file", type=Path, help="Path to input .mp4 or .mp3 file.")
    parser.add_argument(
        "--transcript-output",
        type=Path,
        help="Path for intermediate transcript (.txt/.md). Defaults to <input_stem>.txt",
    )
    parser.add_argument(
        "--anon-output",
        type=Path,
        help="Path for anonymized transcript. Defaults to <transcript_stem>.anon<suffix>",
    )
    parser.add_argument(
        "--mapping-output",
        type=Path,
        help="Path for encrypted mapping. Defaults to <transcript_stem>.mapping.enc.json",
    )
    parser.add_argument(
        "--summary",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Generate a structured summary from anonymized transcript (default: true).",
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        help="Path for anonymized summary (.md). Defaults to <anon_stem>.summary.md",
    )
    parser.add_argument(
        "--summary-language",
        default="de",
        choices=["de", "en"],
        help="Summary language (default: de).",
    )
    parser.add_argument(
        "--deanonymize-summary",
        action="store_true",
        help="Deanonymize generated summary into *.clear.md using mapping.",
    )
    parser.add_argument(
        "--summary-clear-output",
        type=Path,
        help="Path for deanonymized summary output (.md). Defaults to <summary_stem>.clear.md",
    )

    # WhisperX options
    parser.add_argument("--model-size", default="large-v3")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    parser.add_argument("--compute-type", default="float16")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--no-align", action="store_true")
    parser.add_argument("--diarize", action="store_true")
    parser.add_argument("--hf-token")
    parser.add_argument("--hf-token-env", default="HF_TOKEN")
    parser.add_argument("--min-speakers", type=int)
    parser.add_argument("--max-speakers", type=int)

    # Anonymization options
    parser.add_argument("--key-env", default="PII_FERNET_KEY")
    parser.add_argument("--pii-language", default="en")
    parser.add_argument("--entities", nargs="+")

    return parser.parse_args()


def run_cmd(cmd: list[str]) -> None:
    print(f"> {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def default_anonymized_output(transcript_path: Path) -> Path:
    return transcript_path.with_name(f"{transcript_path.stem}.anon{transcript_path.suffix}")


def default_mapping_output(transcript_path: Path) -> Path:
    return transcript_path.with_name(f"{transcript_path.stem}.mapping.enc.json")


def default_summary_output(anon_path: Path) -> Path:
    name = anon_path.name
    if name.endswith(".anon.txt"):
        return anon_path.with_name(name[:-4] + ".summary.md")
    return anon_path.with_name(f"{anon_path.stem}.summary.md")


def default_summary_clear_output(summary_path: Path) -> Path:
    return summary_path.with_name(f"{summary_path.stem}.clear{summary_path.suffix}")


def main() -> None:
    args = parse_args()
    input_file = args.input_file.expanduser().resolve()
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")

    suffix = input_file.suffix.lower()
    if suffix == ".mp4":
        audio_file = mp4_to_mp3(input_file)
        print(f"MP3 created: {audio_file}")
    elif suffix == ".mp3":
        audio_file = input_file
    else:
        raise ValueError("Input file must be .mp4 or .mp3")

    transcript_output = (
        args.transcript_output.expanduser().resolve()
        if args.transcript_output
        else input_file.with_suffix(".txt")
    )
    if transcript_output.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("Transcript output must end with .txt or .md")

    anon_output = (
        args.anon_output.expanduser().resolve()
        if args.anon_output
        else default_anonymized_output(transcript_output)
    )
    mapping_output = (
        args.mapping_output.expanduser().resolve()
        if args.mapping_output
        else default_mapping_output(transcript_output)
    )
    summary_output = (
        args.summary_output.expanduser().resolve()
        if args.summary_output
        else default_summary_output(anon_output)
    )
    summary_clear_output = (
        args.summary_clear_output.expanduser().resolve()
        if args.summary_clear_output
        else default_summary_clear_output(summary_output)
    )

    project_dir = Path(__file__).resolve().parent
    mp3_to_txt_script = str(project_dir / "mp3_to_txt.py")
    anonymize_script = str(project_dir / "anonymize.py")
    summarize_script = str(project_dir / "summarize_anon.py")
    deanonymize_script = str(project_dir / "deanonymize.py")

    transcribe_cmd = [
        sys.executable,
        mp3_to_txt_script,
        str(audio_file),
        "-o",
        str(transcript_output),
        "--model-size",
        args.model_size,
        "--device",
        args.device,
        "--compute-type",
        args.compute_type,
        "--batch-size",
        str(args.batch_size),
        "--hf-token-env",
        args.hf_token_env,
    ]
    if args.no_align:
        transcribe_cmd.append("--no-align")
    if args.diarize:
        transcribe_cmd.append("--diarize")
    if args.hf_token:
        transcribe_cmd.extend(["--hf-token", args.hf_token])
    if args.min_speakers is not None:
        transcribe_cmd.extend(["--min-speakers", str(args.min_speakers)])
    if args.max_speakers is not None:
        transcribe_cmd.extend(["--max-speakers", str(args.max_speakers)])

    run_cmd(transcribe_cmd)

    anonymize_cmd = [
        sys.executable,
        anonymize_script,
        str(transcript_output),
        "-o",
        str(anon_output),
        "-m",
        str(mapping_output),
        "--key-env",
        args.key_env,
        "--language",
        args.pii_language,
    ]
    if args.entities:
        anonymize_cmd.extend(["--entities", *args.entities])

    run_cmd(anonymize_cmd)

    if args.summary:
        summarize_cmd = [
            sys.executable,
            summarize_script,
            str(anon_output),
            "-o",
            str(summary_output),
            "--language",
            args.summary_language,
        ]
        run_cmd(summarize_cmd)

        if args.deanonymize_summary:
            deanonymize_cmd = [
                sys.executable,
                deanonymize_script,
                str(summary_output),
                "-m",
                str(mapping_output),
                "-o",
                str(summary_clear_output),
                "--key-env",
                args.key_env,
            ]
            run_cmd(deanonymize_cmd)

    print(f"Pipeline done. Anonymized transcript: {anon_output}")
    print(f"Encrypted mapping: {mapping_output}")
    print(f"Intermediate transcript: {transcript_output}")
    if args.summary:
        print(f"Anonymized summary: {summary_output}")
    if args.summary and args.deanonymize_summary:
        print(f"Deanonymized summary: {summary_clear_output}")


if __name__ == "__main__":
    main()
