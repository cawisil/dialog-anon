# fast-wisper-tts

## Current workflow

1. `mp4_to_mp3.py`: MP4 -> MP3
2. `mp3_to_txt.py`: MP3 -> transcript (`.txt` or `.md`) with WhisperX
3. `anonymize.py`: transcript -> anonymized text + encrypted mapping
4. `deanonymize.py`: anonymized text + encrypted mapping -> clear text
5. `summarize_anon.py`: anonymized transcript -> structured summary (`*.anon.summary.md`)
6. `pipeline.py`: full flow `mp4/mp3 -> transcript -> anonymized transcript -> summary` (+ optional deanonymized summary)

## Usage

```bash
# 1) Convert video to audio
./run.sh python mp4_to_mp3.py media/example.mp4

# 2) Transcribe audio with WhisperX
./run.sh python mp3_to_txt.py media/example.mp3 -o media/example.txt

# Optional: better timings with alignment (default on)
./run.sh python mp3_to_txt.py media/example.mp3 --model-size large-v3

# Optional: speaker diarization (dialogs)
export HF_TOKEN="<your_huggingface_token>"
./run.sh python mp3_to_txt.py media/example.mp3 --diarize --min-speakers 2 --max-speakers 4

# 3) Set encryption key for reversible anonymization
export PII_FERNET_KEY="$(./run.sh python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"

# 4) Anonymize transcript
./run.sh python anonymize.py media/example.txt

# 5) Deanonymize when needed
./run.sh python deanonymize.py media/example.anon.txt -m media/example.mapping.enc.json

# 6) One-shot pipeline: mp4/mp3 -> anonymized transcript
./run.sh python pipeline.py media/example.mp4 --diarize --min-speakers 2 --max-speakers 4

# 7) Full pipeline incl. summary + optional deanonymized summary
./run.sh python pipeline.py media/example.mp3 --summary --deanonymize-summary
```

## External LLM Workflow (Recommended for Privacy)

Use this when the summary should be written by an external LLM:

```bash
# 1) Run local pipeline only up to anonymized transcript
./run.sh python pipeline.py media/example.mp3 --diarize --min-speakers 2 --max-speakers 4 --no-summary

# 2) Send only media/example.anon.txt (plus AGENTS.md instructions) to external LLM
#    Save returned summary as media/example.anon.summary.md

# 3) Optional: deanonymize summary locally
./run.sh python deanonymize.py media/example.anon.summary.md -m media/example.mapping.enc.json -o media/example.anon.summary.clear.md
```

Data boundary:
- External LLM gets only anonymized content (`*.anon.txt`) and instructions (`AGENTS.md`).
- Keep `*.mapping.enc.json` and `PII_FERNET_KEY` local.

## Notes

- Keep `PII_FERNET_KEY` safe; deanonymization requires the same key.
- Do not commit mapping files with sensitive data context.
- `PERSON` detection is currently offline regex-based (good baseline, but not full NER quality).
- WhisperX diarization needs a Hugging Face token and access to pyannote diarization models.
