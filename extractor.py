from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup
import re


def format_timestamp(milliseconds):
    milliseconds = int(milliseconds or 0)
    total_seconds = milliseconds // 1000

    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    return f"{hours:02}:{minutes:02}:{seconds:02}"


def clean_text(text):
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_transcript(html):
    soup = BeautifulSoup(html, "html.parser")
    blocks = soup.select("#transcript-container p[data-index]")

    transcript = []

    for block in blocks:
        words = block.select('[data-speaker="false"]')
        if not words:
            continue

        speaker_el = block.select_one('[data-speaker="true"] button')
        speaker = speaker_el.get_text(strip=True) if speaker_el else "Não identificado"

        text_parts = []
        for word in words:
            piece = word.get_text(" ", strip=True)
            if piece:
                text_parts.append(piece)

        text = clean_text(" ".join(text_parts))

        if not text:
            continue

        transcript.append({
            "index": int(block.get("data-index", -1)),
            "timestamp_ms": int(block.get("data-time", 0)),
            "timestamp": format_timestamp(block.get("data-time", 0)),
            "speaker": speaker,
            "text": text,
        })

    return transcript


def sanitize_filename(name):
    name = name.strip()
    name = re.sub(r'[\\/*?:"<>|]', "-", name)
    name = re.sub(r"\s+", " ", name)
    return name[:120] if name else "transcricao"


def export_transcript(transcript, title="transcricao"):
    # Sempre na pasta do projeto (a mesma usada pelo
    # download), independente de onde o processo iniciou.
    output_dir = Path(__file__).resolve().parent / "transcricoes"
    output_dir.mkdir(exist_ok=True)

    safe_title = sanitize_filename(title)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    txt_path = output_dir / f"{safe_title}_{timestamp}.txt"
    md_path = output_dir / f"{safe_title}_{timestamp}.md"

    txt_lines = []
    md_lines = [f"# {title}", ""]

    for block in transcript:
        header = f'{block["timestamp"]} - {block["speaker"]}'
        txt_lines.append(header)
        txt_lines.append(block["text"])
        txt_lines.append("")

        md_lines.append(f'## {block["timestamp"]} — {block["speaker"]}')
        md_lines.append("")
        md_lines.append(block["text"])
        md_lines.append("")

    txt_path.write_text("\n".join(txt_lines), encoding="utf-8")
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    return txt_path, md_path