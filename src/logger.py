"""Append transcription segments to a dated log file."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


class TranscriptionLogger:
    def __init__(self, output_dir: str) -> None:
        self.output_dir = Path(output_dir)

    def log(self, text: str) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y-%m-%d")
        log_file = self.output_dir / f"transcriptions_{date_str}.log"
        ts = datetime.now().strftime("%H:%M:%S")
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {text}\n")
