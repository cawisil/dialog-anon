from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path


SEGMENT_RE = re.compile(
    r"^\[(?P<start>\d+(?:\.\d+)?)s -> (?P<end>\d+(?:\.\d+)?)s\]\s*(?:\[(?P<speaker>[^\]]+)\]\s*)?(?P<text>.*)$"
)
PLACEHOLDER_RE = re.compile(r"<[A-Z_]+_\d+>")


@dataclass
class Segment:
    start: float
    end: float
    speaker: str
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a structured summary from an anonymized transcript (*.anon.txt)."
    )
    parser.add_argument("input_file", type=Path, help="Path to anonymized transcript (.txt).")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Summary output path (.md). Defaults to <input_stem>.summary.md or *.anon.summary.md",
    )
    parser.add_argument(
        "--language",
        default="de",
        choices=["de", "en"],
        help="Summary language (default: de).",
    )
    return parser.parse_args()


def default_summary_output(input_path: Path) -> Path:
    name = input_path.name
    if name.endswith(".anon.txt"):
        return input_path.with_name(name[:-4] + ".summary.md")
    return input_path.with_name(f"{input_path.stem}.summary.md")


def parse_segments(text: str) -> list[Segment]:
    segments: list[Segment] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = SEGMENT_RE.match(line)
        if not match:
            continue
        segment = Segment(
            start=float(match.group("start")),
            end=float(match.group("end")),
            speaker=match.group("speaker") or "UNKNOWN",
            text=match.group("text").strip(),
        )
        if segment.text:
            segments.append(segment)
    return segments


def unique_preserve(values: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


def to_executive_summary(segments: list[Segment]) -> list[str]:
    bullets: list[str] = []
    for segment in segments:
        text = segment.text
        if len(text) > 190:
            text = text[:187].rstrip() + "..."
        bullets.append(text)
        if len(bullets) >= 5:
            break
    if not bullets:
        return ["Keine belastbaren Inhalte im Transkript erkannt."]
    return bullets


def extract_action_items(segments: list[Segment]) -> list[tuple[str, str, str]]:
    keywords = ["soll", "muss", "bitte", "wir werden", "ich werde", "next step", "nächste"]
    items: list[tuple[str, str, str]] = []
    for segment in segments:
        lower = segment.text.lower()
        if any(keyword in lower for keyword in keywords):
            evidence = f"[{segment.start:.2f}s -> {segment.end:.2f}s]"
            items.append((segment.speaker, segment.text, evidence))
    return items[:8]


def extract_decisions(segments: list[Segment]) -> list[str]:
    keywords = ["beschlossen", "entschieden", "wir entscheiden", "einigen", "festgelegt"]
    decisions: list[str] = []
    for segment in segments:
        lower = segment.text.lower()
        if any(keyword in lower for keyword in keywords):
            decisions.append(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}")
    return decisions[:6]


def extract_risks(segments: list[Segment], lang: str) -> list[str]:
    keywords = ["risiko", "unsicherheit", "problem", "blocker", "verwirrung", "unklar"]
    risks: list[str] = []
    for segment in segments:
        lower = segment.text.lower()
        if any(keyword in lower for keyword in keywords):
            if lang == "de":
                risks.append(
                    f"Potenzielles Risiko: \"{segment.text}\" (Impact: unklar, Trigger: weitere Eskalation des Themas)."
                )
            else:
                risks.append(
                    f"Potential risk: \"{segment.text}\" (impact: unclear, trigger: topic escalation)."
                )
    return risks[:6]


def extract_questions(segments: list[Segment]) -> list[str]:
    questions = [segment.text for segment in segments if "?" in segment.text]
    return questions[:8]


def extract_facts(segments: list[Segment]) -> list[str]:
    return unique_preserve([segment.text for segment in segments])[:8]


def render_summary(segments: list[Segment], language: str) -> str:
    speakers = unique_preserve([segment.speaker for segment in segments if segment.speaker != "UNKNOWN"])
    placeholders = unique_preserve(
        [placeholder for segment in segments for placeholder in PLACEHOLDER_RE.findall(segment.text)]
    )

    executive = to_executive_summary(segments)
    decisions = extract_decisions(segments)
    actions = extract_action_items(segments)
    risks = extract_risks(segments, language)
    questions = extract_questions(segments)
    facts = extract_facts(segments)

    if language == "de":
        none_stated = "None stated."
        no_actions = "Keine expliziten Aufgaben erkannt."
        no_risks = "Keine expliziten Risiken genannt."
        no_questions = "Keine offenen Fragen erkannt."
        handoff = (
            "Nächster Schritt: Auf Basis dieser anonymisierten Zusammenfassung konkrete To-dos priorisieren "
            "und fehlende Informationen gezielt nachfordern."
        )
        assumptions = [
            "Annahme: Sprecherrollen sind nur über SPEAKER-Labels unterscheidbar.",
            "Annahme: Falls kein Fälligkeitsdatum genannt wird, ist der Termin unbekannt.",
        ]
    else:
        none_stated = "None stated."
        no_actions = "No explicit action items detected."
        no_risks = "No explicit risks stated."
        no_questions = "No open questions detected."
        handoff = (
            "Next step: prioritize concrete follow-up actions from this anonymized summary and request missing data."
        )
        assumptions = [
            "Assumption: speaker roles are only identifiable through SPEAKER labels.",
            "Assumption: if no due date is mentioned, timeline is unknown.",
        ]

    lines: list[str] = []
    lines.append("## Executive Summary")
    for bullet in executive[:6]:
        lines.append(f"- {bullet}")
    lines.append("")

    lines.append("## Participants")
    lines.append("| Entity | Role | Goals | Open Questions |")
    lines.append("|---|---|---|---|")
    for speaker in speakers:
        lines.append(f"| `{speaker}` | not stated | not stated | not stated |")
    for placeholder in placeholders:
        lines.append(f"| `{placeholder}` | anonymized entity | not stated | not stated |")
    if not speakers and not placeholders:
        lines.append("| `unknown` | not stated | not stated | not stated |")
    lines.append("")

    lines.append("## Timeline")
    if segments:
        for segment in segments[:15]:
            lines.append(f"- [{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}")
    else:
        lines.append("- [unknown -> unknown] No parseable timeline entries.")
    lines.append("")

    lines.append("## Decisions")
    if decisions:
        for decision in decisions:
            lines.append(f"- {decision}")
    else:
        lines.append(f"- {none_stated}")
    lines.append("")

    lines.append("## Action Items")
    lines.append("| Owner | Task | Due | Status | Evidence |")
    lines.append("|---|---|---|---|---|")
    if actions:
        for owner, task, evidence in actions:
            lines.append(f"| `{owner}` | {task} | not stated | open | {evidence} |")
    else:
        lines.append(f"| not stated | {no_actions} | not stated | not stated | not stated |")
    lines.append("")

    lines.append("## Risks and Blockers")
    if risks:
        for risk in risks:
            lines.append(f"- {risk}")
    else:
        lines.append(f"- {no_risks}")
    lines.append("")

    lines.append("## Open Questions")
    if questions:
        for question in questions:
            lines.append(f"- {question}")
    else:
        lines.append(f"- {no_questions}")
    lines.append("")

    lines.append("## Key Facts (Verifiable)")
    for fact in facts[:8]:
        lines.append(f"- {fact}")
    if not facts:
        lines.append("- No verifiable facts extracted.")
    lines.append("")

    lines.append("## Assumptions")
    for assumption in assumptions:
        lines.append(f"- {assumption}")
    lines.append("")

    lines.append("## Handoff Context for Next LLM Step")
    lines.append(handoff)
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    input_path = args.input_file.expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    output_path = args.output.expanduser().resolve() if args.output else default_summary_output(input_path)
    if output_path.suffix.lower() != ".md":
        raise ValueError("Summary output must end with .md")

    content = input_path.read_text(encoding="utf-8")
    segments = parse_segments(content)
    summary = render_summary(segments, args.language)
    output_path.write_text(summary, encoding="utf-8")
    print(f"Summary saved to: {output_path}")


if __name__ == "__main__":
    main()
