"""Transcribe audio with WhisperX."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import whisperx
from whisperx.diarize import DiarizationPipeline, assign_word_speakers


def render_txt(segments: list[dict[str, Any]]) -> str:
    """Render segments as plain text with timestamps and speakers."""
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
    """Render segments as markdown with bullet points."""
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


def transcribe(
    input_file: Path,
    output_file: Path | None = None,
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
) -> Path:
    """Transcribe audio with optional alignment and speaker diarization.

    Args:
        input_file: Path to audio/video file.
        output_file: Output transcript path (.txt or .md). Defaults to <input_stem>.txt
        model_size: Whisper model size (default: large-v3).
        device: Inference device 'cuda' or 'cpu' (default: cuda).
        compute_type: Compute type for WhisperX (default: float16).
        batch_size: Batch size for transcription (default: 16).
        no_align: Skip word-level alignment.
        diarize: Enable speaker diarization (requires HF token).
        hf_token: Hugging Face token for diarization.
        hf_token_env: Environment variable name for HF token (default: HF_TOKEN).
        min_speakers: Optional minimum number of speakers.
        max_speakers: Optional maximum number of speakers.

    Returns:
        Path to output transcript file.

    Raises:
        FileNotFoundError: If input file does not exist.
        RuntimeError: If ffmpeg is not available.
        ValueError: If diarize is enabled but no token provided.
        ValueError: If output file suffix is not .txt or .md
    """
    input_path = input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg was not found in PATH. Install ffmpeg first, e.g. on Ubuntu/Debian: "
            "`sudo apt update && sudo apt install -y ffmpeg`."
        )

    output_path = (
        output_file.expanduser().resolve() if output_file else input_path.with_suffix(".txt")
    )
    if output_path.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("Output file must end with .txt or .md")

    audio = whisperx.load_audio(str(input_path))
    model = whisperx.load_model(model_size, device, compute_type=compute_type)
    result: dict[str, Any] = model.transcribe(audio, batch_size=batch_size)

    language = str(result.get("language", "unknown"))

    if not no_align and result.get("segments"):
        align_model, align_metadata = whisperx.load_align_model(
            language_code=language, device=device
        )
        result = whisperx.align(
            result["segments"],
            align_model,
            align_metadata,
            audio,
            device,
            return_char_alignments=False,
        )

    if diarize:
        hf_token = hf_token or os.getenv(hf_token_env)
        if not hf_token:
            raise ValueError(
                "Diarization requires a Hugging Face token. "
                "Set --hf-token or export the token in HF_TOKEN."
            )
        diarize_model = DiarizationPipeline(token=hf_token, device=device)
        diarize_segments = diarize_model(
            audio, min_speakers=min_speakers, max_speakers=max_speakers
        )
        result = assign_word_speakers(diarize_segments, result)

    segments = list(result.get("segments", []))

    output_content = (
        render_md(segments, language)
        if output_path.suffix.lower() == ".md"
        else render_txt(segments)
    )
    output_path.write_text(output_content + "\n", encoding="utf-8")

    return output_path
