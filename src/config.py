from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

CONFIG_PATH = Path(__file__).parent.parent / "config.json"


@dataclass
class Config:
    output_dir: str = field(
        default_factory=lambda: str(
            Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "Transcribator"
        )
    )
    model_size: str = "medium"
    model_dir: str = field(
        default_factory=lambda: str(
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            / "Transcribator"
            / "models"
        )
    )
    language: str = "авто"
    hotkey: str = "ctrl+e"
    system_audio_delay_ms: int = 800
    audio_source: str = "Микрофон + системный звук"
    microphone_device: str = ""
    system_device: str = ""
    autostart: bool = True
    delete_wav: bool = True


def load_config() -> Config:
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                data = json.load(f)
            # merge — keeps new fields with defaults if missing
            cfg = Config()
            for k, v in data.items():
                if hasattr(cfg, k):
                    setattr(cfg, k, v)
            return cfg
        except Exception:
            pass
    return Config()


def save_config(cfg: Config) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, ensure_ascii=False, indent=2)
