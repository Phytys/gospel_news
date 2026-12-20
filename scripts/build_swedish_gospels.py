"""Reproduce the offline public-domain Svenska 1917 reading index from GetBible v2."""

import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

OUT = Path(__file__).resolve().parents[1] / "apps/api/config/sv1917.json"
BASE = "https://api.getbible.net/v2/swedish"
BOOKS = ("Matthew", "Mark", "Luke", "John")


def build_index() -> dict[str, str]:
    result = {}
    for number, name in enumerate(BOOKS, 40):
        request = Request(f"{BASE}/{number}.json", headers={"User-Agent": "GospelLens/1.0"})
        with urlopen(request, timeout=30) as response:
            book = json.load(response)
        if book["translation"] != "Swedish (1917)" or book["nr"] != number:
            raise ValueError(f"Unexpected edition for {name}")
        for chapter in book["chapters"]:
            for verse in chapter["verses"]:
                key = f'{name} {verse["chapter"]}:{verse["verse"]}'
                # Endnotes follow the final verse. A note marker alone marks an omission.
                text = re.split(r"\s+\[1\] ", verse["text"].strip(), maxsplit=1)[0]
                text = re.sub(r"\[\d+\]", "", text)
                # These references have different verse boundaries from the WEB.
                if text.strip() and key not in {"Luke 17:36", "Luke 20:23"}:
                    result[key] = " ".join(text.split())
    if len(result) != 3764:
        raise ValueError("Edition changed. Review verse coverage before rebuilding.")
    return result


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_index(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
