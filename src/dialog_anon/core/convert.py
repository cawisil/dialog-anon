"""Convert video to audio."""

from __future__ import annotations

from pathlib import Path

from moviepy import AudioFileClip


def mp4_to_mp3(input_file: Path) -> Path:
    """Extract audio from MP4 file and save as MP3.

    Args:
        input_file: Path to input .mp4 file.

    Returns:
        Path to output MP3 file.

    Raises:
        FileNotFoundError: If input file does not exist.
        ValueError: If input file is not .mp4.
    """
    input_path = input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if input_path.suffix.lower() != ".mp4":
        raise ValueError(f"Input file must be .mp4, got: {input_path.suffix}")

    output_path = input_path.with_suffix(".mp3")
    with AudioFileClip(str(input_path)) as clip:
        clip.write_audiofile(str(output_path), verbose=False, logger=None)

    return output_path
