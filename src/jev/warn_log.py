"""Append one listener warning. The standalone command does not call this."""

from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).with_name("jev.log")


def append_warning(utterance_n: int, sentence: str) -> None:
    """Write one failure line. The line has no transcript text."""
    when = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = " ".join(str(sentence).split())
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{when} [{utterance_n}] {text}\n")
