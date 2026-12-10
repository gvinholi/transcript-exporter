
from extractor import extract_transcript
from bs4 import BeautifulSoup


def process_transcript(html: str):
    soup = BeautifulSoup(html, "html.parser")

    expected_indexes = {
        int(block["data-index"])
        for block in soup.select(
            "#transcript-container p[data-index]"
        )
    }

    transcript = extract_transcript(html)

    collected_indexes = {
        block["index"]
        for block in transcript
    }

    missing_indexes = sorted(
        expected_indexes - collected_indexes
    )

    total = len(expected_indexes)
    collected = len(expected_indexes & collected_indexes)

    progress = round(
        collected / total * 100, 2
    ) if total else 0

    return {
        "success": total > 0 and not missing_indexes,
        "total_blocks": total,
        "collected_blocks": collected,
        "missing_blocks": len(missing_indexes),
        "missing_indexes": missing_indexes,
        "progress": progress,
        "transcript": transcript
    }
