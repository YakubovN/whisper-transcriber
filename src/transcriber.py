"""faster-whisper wrapper with Silero VAD."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Optional


class Transcriber:
    """Loads faster-whisper model and transcribes WAV files in a background thread."""

    def __init__(
        self,
        model_size: str,
        model_dir: str,
        language: str,
        on_segment: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.model_size = model_size
        self.model_dir = model_dir
        # normalise language
        lang = language.strip().lower()
        self.language: Optional[str] = None if lang in ("авто", "auto", "") else lang
        self.on_segment = on_segment
        self.on_error = on_error
        self._model = None
        self._lock = threading.Lock()

    def load_model(self) -> bool:
        """Load model (blocking). Returns True on success."""
        try:
            from faster_whisper import WhisperModel  # type: ignore

            Path(self.model_dir).mkdir(parents=True, exist_ok=True)
            self._model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type="int8",
                download_root=self.model_dir,
            )
            return True
        except Exception as e:
            self.on_error(f"Ошибка загрузки модели: {e}")
            return False

    def transcribe_async(self, wav_path: str, delete_after: bool = True) -> None:
        """Submit wav file for transcription in a daemon thread."""
        t = threading.Thread(
            target=self._transcribe,
            args=(wav_path, delete_after),
            daemon=True,
        )
        t.start()

    def _transcribe(self, wav_path: str, delete_after: bool) -> None:
        if self._model is None:
            return
        try:
            with self._lock:
                segments, info = self._model.transcribe(
                    wav_path,
                    language=self.language,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 500},
                )
                for seg in segments:
                    text = seg.text.strip()
                    if text:
                        self.on_segment(text)
        except Exception as e:
            self.on_error(f"Ошибка транскрипции: {e}")
        finally:
            if delete_after:
                try:
                    os.remove(wav_path)
                except OSError:
                    pass

    def is_loaded(self) -> bool:
        return self._model is not None
