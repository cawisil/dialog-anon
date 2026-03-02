from __future__ import annotations

import argparse
from pathlib import Path

from moviepy import AudioFileClip


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract audio from an MP4 file and save it as MP3."
    )
    parser.add_argument("input_file", type=Path, help="Path to the input .mp4 file.")
    return parser.parse_args()


def mp4_to_mp3(input_file: Path) -> Path:
    input_path = input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if input_path.suffix.lower() != ".mp4":
        raise ValueError(f"Input file must be .mp4, got: {input_path.suffix}")

    output_path = input_path.with_suffix(".mp3")
    with AudioFileClip(str(input_path)) as clip:
        clip.write_audiofile(str(output_path))

    return output_path


def main() -> None:
    args = parse_args()
    output_file = mp4_to_mp3(args.input_file)
    print(f"MP3 saved to: {output_file}")


if __name__ == "__main__":
    main()
