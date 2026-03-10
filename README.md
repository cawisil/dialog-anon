# dialog-anon

**Local privacy-first pipeline:** audio/video → transcript → anonymize → summarize

A command-line tool for transcribing, anonymizing, and summarizing conversations while keeping all data local and private. Built to process sensitive audio content without sending anything to external APIs.

*Code base created using an agent workflow from Claude Code*

## Features

- **Transcription**: WhisperX with optional speaker diarization (dialogs)
- **Anonymization**: Regex-based + Presidio PII detection with reversible Fernet encryption
- **Summarization**: Structured markdown summaries with facts, decisions, actions, risks
- **Full pipeline**: One command to go from MP4/MP3 → anonymized transcript → summary
- **Optional deanonymization**: Recover original content locally with encryption key

## Quick Start

### 1. Setup

```bash
# Install dependencies (requires uv)
uv sync

# Create encryption key for anonymization
export PII_FERNET_KEY="$(./run.sh python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"

# For speaker diarization (optional), get a Hugging Face token:
# https://huggingface.co/settings/tokens
export HF_TOKEN="hf_..."
```

### 2. Run Full Pipeline

```bash
# MP4/MP3 → Transcript → Anonymized → Summary (all in one)
./run.sh dialog run media/meeting.mp4 --diarize --summary --deanonymize

# Output files:
# - media/meeting.txt                    (intermediate transcript)
# - media/meeting.anon.txt               (anonymized transcript)
# - media/meeting.mapping.enc.json       (encrypted mapping)
# - media/meeting.anon.summary.md        (anonymized summary)
# - media/meeting.anon.summary.clear.md  (deanonymized summary)
```

### 3. Individual Steps

```bash
# Step 1: Transcribe
./run.sh dialog transcribe media/meeting.mp3 --model-size large-v3 --diarize

# Step 2: Anonymize
./run.sh dialog anonymize media/meeting.txt --language en

# Step 3: Summarize (from anonymized transcript)
./run.sh dialog summarize media/meeting.anon.txt --language de

# Step 4: Deanonymize (optional, when you need to recover original names)
./run.sh dialog deanonymize media/meeting.anon.txt -m media/meeting.mapping.enc.json
```

## Commands

### `dialog run`

Full end-to-end pipeline.

```bash
./run.sh dialog run media/input.mp4 [OPTIONS]

Options:
  --diarize              Enable speaker diarization (requires HF_TOKEN)
  --min-speakers INT     Minimum speakers (default: auto-detect)
  --max-speakers INT     Maximum speakers (default: auto-detect)
  --summary              Generate structured summary (default: enabled)
  --deanonymize-summary  Also produce deanonymized summary
  --model-size STR       Whisper model: tiny, base, small, medium, large-v3 (default: large-v3)
  --device [cuda|cpu]    GPU or CPU (default: cuda)
```

### `dialog transcribe`

Transcribe audio with optional alignment and speaker diarization.

```bash
./run.sh dialog transcribe media/meeting.mp3 -o media/transcript.txt [OPTIONS]
```

### `dialog anonymize`

Detect and replace PII with placeholders, store encrypted mapping.

```bash
./run.sh dialog anonymize media/transcript.txt -o media/transcript.anon.txt [OPTIONS]

Options:
  -m, --mapping-output    Encrypted mapping file (default: *.mapping.enc.json)
  --language [de|en]      PII language (default: en)
  --entities TYPE ...     Specific entities: PERSON EMAIL_ADDRESS PHONE_NUMBER ...
```

### `dialog summarize`

Create structured summary from anonymized transcript using **rule-based extraction** (no LLM).

The summary is generated locally using keyword matching and regex patterns:
- **Executive Summary**: Top segments by length
- **Action Items**: Keywords like "soll", "muss", "wir werden"
- **Decisions**: Keywords like "beschlossen", "entschieden"
- **Risks**: Keywords like "risiko", "problem", "blocker"
- **Questions**: All lines containing "?"
- **Key Facts**: Verifiable statements from transcript

```bash
./run.sh dialog summarize media/transcript.anon.txt -o summary.md [OPTIONS]

Options:
  --language [de|en]  Output language (default: de)
```

### `dialog deanonymize`

Restore original values using encrypted mapping.

```bash
./run.sh dialog deanonymize media/transcript.anon.txt -m media/transcript.mapping.enc.json -o media/transcript.clear.txt
```

## Privacy Workflow: Send to External LLM

If you want a second LLM to write a better summary but can't send original names:

```bash
# 1. Run local pipeline only up to anonymized transcript
./run.sh dialog run media/meeting.mp3 --diarize --no-summary

# 2. Send ONLY:
#    - media/meeting.anon.txt (anonymized transcript)
#    - AGENTS.md (system prompt for external LLM)
#    to your external LLM service (Claude, ChatGPT, etc.)

# 3. Save returned summary as:
#    media/meeting.anon.summary.md

# 4. Optional: deanonymize summary locally
./run.sh dialog deanonymize media/meeting.anon.summary.md -m media/meeting.mapping.enc.json -o media/meeting.anon.summary.clear.md

# Keep media/meeting.mapping.enc.json and PII_FERNET_KEY locally (never share)
```

## Architecture

```
src/dialog_anon/
├── core/              # Audio processing
│   ├── convert.py     # MP4 → MP3
│   └── transcribe.py  # Audio → Transcript (WhisperX)
├── privacy/           # Text anonymization
│   ├── anonymize.py   # PII detection + Fernet encryption
│   └── deanonymize.py # Reverse with encrypted mapping
├── summary/           # Summarization
│   └── summarize.py   # Transcript → Structured markdown
├── pipeline.py        # Orchestrate all steps
├── _crypto.py         # Shared Fernet utilities
├── _paths.py          # Shared path conventions
└── _cli.py            # CLI with subcommands
```

## Configuration

### Environment Variables

```bash
# Required for anonymization (generate once, keep safe)
export PII_FERNET_KEY="..."

# Required for speaker diarization
export HF_TOKEN="hf_..."

# Optional (defaults shown)
export PII_LANGUAGE="en"         # Language for Presidio
export SUMMARY_LANGUAGE="de"     # Summary language
```

### Encryption Key

Generate and store safely:

```bash
# Generate
PII_FERNET_KEY=$(./run.sh python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')

# Save to .env (not committed)
echo "PII_FERNET_KEY=$PII_FERNET_KEY" >> .env
source .env
```

**⚠️ Important**: Without the key, encrypted mappings cannot be deanonymized. Keep it safe.

## Notes

- **Offline operation**: All data stays on your machine. No external APIs required for core pipeline.
  - Transcription: WhisperX (local model)
  - Anonymization: Regex + Presidio (local)
  - Summarization: Rule-based extraction (local, no LLM)
  - Optional: Speaker diarization via Hugging Face models (downloaded locally, free)
- **No LLM dependency**: The built-in summary is rule-based (keyword matching + regex). For AI-powered summaries, optionally send the anonymized transcript to external LLMs (Claude, ChatGPT, etc.) — see "Privacy Workflow" above.
- **PII Detection**: Currently regex-based (good baseline, not full NER quality). Covers German/English names, emails, phones, IBANs, credit cards, URLs, IPs.
- **Diarization**: Requires Hugging Face token and access to pyannote speaker diarization models. Free to download.
- **WhisperX Models**: First run downloads model (~6GB for large-v3). Cached locally.
- **Performance**: GPU recommended for transcription (~6min per hour on NVIDIA GPU, ~30min on CPU).

## Troubleshooting

**Q: `ffmpeg not found`**
```bash
# Ubuntu/Debian
sudo apt update && sudo apt install -y ffmpeg

# macOS
brew install ffmpeg
```

**Q: CUDA out of memory**
```bash
./run.sh dialog transcribe file.mp3 --device cpu      # Use CPU instead
./run.sh dialog transcribe file.mp3 --batch-size 8    # Reduce batch size
./run.sh dialog transcribe file.mp3 --compute-type float32  # Use float32
```

**Q: Diarization fails with "No module named pyannote"**
- Make sure HF_TOKEN is set and valid
- First diarization run downloads pyannote models (~500MB)

**Q: Decryption failed (wrong key)**
- Use the same `PII_FERNET_KEY` that created the mapping
- If lost, encrypted mappings cannot be recovered

## License

MIT
