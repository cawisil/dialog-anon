from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path
from typing import Any

import whisperx
from whisperx.diarize import DiarizationPipeline, assign_word_speakers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Transcribe audio with WhisperX. "
            "Supports optional alignment and speaker diarization for dialogs."
        )
    )
    parser.add_argument("input_file", type=Path, help="Path to audio/video file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output transcript path (.txt or .md). Defaults to <input_stem>.txt",
    )
    parser.add_argument(
        "--model-size",
        default="large-v3",
        help="Whisper model size for WhisperX (default: large-v3).",
    )
    parser.add_argument(
        "--device",
        default="cuda",
        choices=["cuda", "cpu"],
        help="Inference device (default: cuda).",
    )
    parser.add_argument(
        "--compute-type",
        default="float16",
        help="Compute type for WhisperX (default: float16).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=16,
        help="WhisperX batch size (default: 16). Lower if VRAM is limited.",
    )
    parser.add_argument(
        "--no-align",
        action="store_true",
        help="Skip word-level alignment step.",
    )
    parser.add_argument(
        "--diarize",
        action="store_true",
        help="Enable speaker diarization (requires Hugging Face token).",
    )
    parser.add_argument(
        "--hf-token",
        help="Hugging Face token for diarization. If omitted, HF_TOKEN env var is used.",
    )
    parser.add_argument(
        "--hf-token-env",
        default="HF_TOKEN",
        help="Env var name for Hugging Face token (default: HF_TOKEN).",
    )
    parser.add_argument(
        "--min-speakers", type=int, help="Optional minimum number of speakers."
    )
    parser.add_argument(
        "--max-speakers", type=int, help="Optional maximum number of speakers."
    )
    return parser.parse_args()


def render_txt(segments: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))
        speaker = segment.get("speaker")
        speaker_prefix = f"[{speaker}] " if speaker else ""
        lines.append(f"[{start:.2f}s -> {end:.2f}s] {speaker_prefix}{text}")
    return "\n".join(lines)


def render_md(segments: list[dict[str, Any]], language: str) -> str:
    lines = [f"# Transcript ({language})", ""]
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))
        speaker = segment.get("speaker")
        speaker_text = f"**{speaker}**: " if speaker else ""
        lines.append(f"- `{start:.2f}s -> {end:.2f}s` {speaker_text}{text}")
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    input_file = args.input_file.expanduser().resolve()
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg was not found in PATH. Install ffmpeg first, e.g. on Ubuntu/Debian: "
            "`sudo apt update && sudo apt install -y ffmpeg`."
        )

    output_file = (
        args.output.expanduser().resolve()
        if args.output
        else input_file.with_suffix(".txt")
    )
    if output_file.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("Output file must end with .txt or .md")

    audio = whisperx.load_audio(str(input_file))
    model = whisperx.load_model(
        args.model_size, args.device, compute_type=args.compute_type
    )
    result: dict[str, Any] = model.transcribe(audio, batch_size=args.batch_size)

    language = str(result.get("language", "unknown"))
    print(f"Detected language: '{language}'")

    if not args.no_align and result.get("segments"):
        align_model, align_metadata = whisperx.load_align_model(
            language_code=language, device=args.device
        )
        result = whisperx.align(
            result["segments"],
            align_model,
            align_metadata,
            audio,
            args.device,
            return_char_alignments=False,
        )

    if args.diarize:
        hf_token = args.hf_token or os.getenv(args.hf_token_env)
        if not hf_token:
            raise ValueError(
                "Diarization requires a Hugging Face token. "
                "Set --hf-token or export the token in HF_TOKEN."
            )
        diarize_model = DiarizationPipeline(token=hf_token, device=args.device)
        diarize_segments = diarize_model(
            audio, min_speakers=args.min_speakers, max_speakers=args.max_speakers
        )
        result = assign_word_speakers(diarize_segments, result)

    segments = list(result.get("segments", []))
    for segment in segments:
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))
        text = str(segment.get("text", "")).strip()
        speaker = segment.get("speaker")
        speaker_prefix = f"[{speaker}] " if speaker else ""
        if text:
            print(f"[{start:.2f}s -> {end:.2f}s] {speaker_prefix}{text}")

    output_content = (
        render_md(segments, language)
        if output_file.suffix.lower() == ".md"
        else render_txt(segments)
    )
    output_file.write_text(output_content + "\n", encoding="utf-8")
    print(f"Transcript saved to: {output_file}")


if __name__ == "__main__":
    main()
