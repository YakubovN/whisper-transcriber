"""Audio capture: microphone (sounddevice) + WASAPI loopback (pyaudiowpatch)."""
from __future__ import annotations

import queue
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Callable, Optional

import numpy as np

SAMPLE_RATE = 16000
CHANNELS = 1
DTYPE = "int16"
CHUNK_SECONDS = 30  # записываем блоками по 30 с


class AudioCapture:
    """Captures audio from mic, loopback, or both; writes WAV chunks."""

    def __init__(
        self,
        source: str,           # "Микрофон" / "Системный звук" / "Микрофон + системный звук"
        output_dir: str,
        mic_device: str,
        sys_device: str,
        delay_ms: int,
        on_chunk: Callable[[str], None],  # вызывается с путём к готовому WAV
        delete_wav: bool = True,
    ) -> None:
        self.source = source
        self.output_dir = Path(output_dir)
        self.mic_device = mic_device
        self.sys_device = sys_device
        self.delay_ms = delay_ms
        self.on_chunk = on_chunk
        self.delete_wav = delete_wav

        self._running = False
        self._paused = False
        self._threads: list[threading.Thread] = []
        self._mic_buf: queue.Queue[np.ndarray] = queue.Queue()
        self._sys_buf: queue.Queue[np.ndarray] = queue.Queue()

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        self._running = True
        self._paused = False
        self.output_dir.mkdir(parents=True, exist_ok=True)

        if self.source in ("Микрофон", "Микрофон + системный звук"):
            t = threading.Thread(target=self._mic_loop, daemon=True)
            self._threads.append(t)
            t.start()

        if self.source in ("Системный звук", "Микрофон + системный звук"):
            t = threading.Thread(target=self._sys_loop, daemon=True)
            self._threads.append(t)
            t.start()

        mixer = threading.Thread(target=self._mixer_loop, daemon=True)
        self._threads.append(mixer)
        mixer.start()

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def stop(self) -> None:
        self._running = False

    # ------------------------------------------------------------------ #
    #  Mic loop                                                            #
    # ------------------------------------------------------------------ #

    def _mic_loop(self) -> None:
        import sounddevice as sd

        device_index: Optional[int] = None
        if self.mic_device:
            for i, d in enumerate(sd.query_devices()):
                if d["name"] == self.mic_device and d["max_input_channels"] > 0:
                    device_index = i
                    if d["hostapi"] != 0:  # пропускаем MME (hostapi=0), предпочитаем WASAPI/DirectSound
                        break

        def callback(indata, frames, time_info, status):
            if self._running and not self._paused:
                mono = indata[:, 0].copy()
                self._mic_buf.put(mono)

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            device=device_index,
            callback=callback,
        ):
            while self._running:
                time.sleep(0.1)

    # ------------------------------------------------------------------ #
    #  System (loopback) loop                                             #
    # ------------------------------------------------------------------ #

    def _sys_loop(self) -> None:
        try:
            import pyaudiowpatch as pyaudio  # type: ignore
        except ImportError:
            return

        pa = pyaudio.PyAudio()
        try:
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            device_index: Optional[int] = None

            if self.sys_device:
                for i in range(pa.get_device_count()):
                    d = pa.get_device_info_by_index(i)
                    if d["name"] == self.sys_device or self.sys_device in d["name"]:
                        device_index = i
                        break

            if device_index is None:
                # find first loopback
                for i in range(pa.get_device_count()):
                    d = pa.get_device_info_by_index(i)
                    if d.get("isLoopbackDevice", False):
                        device_index = i
                        break
                if device_index is None:
                    default_out = wasapi_info["defaultOutputDevice"]
                    device_index = default_out

            dev_info = pa.get_device_info_by_index(device_index)
            rate = int(dev_info["defaultSampleRate"])
            ch = dev_info.get("maxInputChannels", 1) or 1

            stream = pa.open(
                format=pyaudio.paInt16,
                channels=ch,
                rate=rate,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=512,
            )

            while self._running:
                if self._paused:
                    time.sleep(0.05)
                    continue
                try:
                    raw = stream.read(512, exception_on_overflow=False)
                except Exception:
                    time.sleep(0.01)
                    continue
                data = np.frombuffer(raw, dtype=np.int16)
                # mix to mono, resample to 16k if needed
                if ch > 1:
                    data = data.reshape(-1, ch).mean(axis=1).astype(np.int16)
                if rate != SAMPLE_RATE:
                    data = _resample(data, rate, SAMPLE_RATE)
                # convert to float32 [-1, 1]
                self._sys_buf.put(data.astype(np.float32) / 32768.0)

            stream.stop_stream()
            stream.close()
        finally:
            pa.terminate()

    # ------------------------------------------------------------------ #
    #  Mixer: assembles CHUNK_SECONDS WAVs and calls on_chunk             #
    # ------------------------------------------------------------------ #

    def _mixer_loop(self) -> None:
        chunk_samples = SAMPLE_RATE * CHUNK_SECONDS
        mic_accum: list[np.ndarray] = []
        sys_accum: list[np.ndarray] = []
        mic_len = 0
        sys_len = 0

        delay_samples = int(self.delay_ms * SAMPLE_RATE / 1000)

        while self._running:
            time.sleep(0.05)
            if self._paused:
                continue

            # drain queues
            while not self._mic_buf.empty():
                chunk = self._mic_buf.get_nowait()
                mic_accum.append(chunk)
                mic_len += len(chunk)
            while not self._sys_buf.empty():
                chunk = self._sys_buf.get_nowait()
                sys_accum.append(chunk)
                sys_len += len(chunk)

            # check if we have enough from whichever sources are active
            use_mic = self.source in ("Микрофон", "Микрофон + системный звук")
            use_sys = self.source in ("Системный звук", "Микрофон + системный звук")

            mic_ready = (mic_len >= chunk_samples) if use_mic else True
            sys_ready = (sys_len >= chunk_samples) if use_sys else True

            if not (mic_ready and sys_ready):
                continue

            # build arrays
            final: Optional[np.ndarray] = None

            if use_mic and use_sys:
                mic_arr = np.concatenate(mic_accum)[:chunk_samples]
                sys_arr = np.concatenate(sys_accum)[:chunk_samples]
                # compensate delay: shift sys_arr by delay_samples
                if delay_samples > 0:
                    sys_arr = np.pad(sys_arr, (delay_samples, 0))[:chunk_samples]
                length = min(len(mic_arr), len(sys_arr))
                final = np.clip(mic_arr[:length] + sys_arr[:length], -1.0, 1.0)
                mic_accum, mic_len = _trim(mic_accum, chunk_samples)
                sys_accum, sys_len = _trim(sys_accum, chunk_samples)
            elif use_mic:
                final = np.concatenate(mic_accum)[:chunk_samples]
                mic_accum, mic_len = _trim(mic_accum, chunk_samples)
            elif use_sys:
                final = np.concatenate(sys_accum)[:chunk_samples]
                sys_accum, sys_len = _trim(sys_accum, chunk_samples)

            if final is not None and len(final) > 0:
                wav_path = self.output_dir / f"_tmp_{uuid.uuid4().hex}.wav"
                _write_wav(wav_path, final)
                self.on_chunk(str(wav_path))

        # flush remainder on stop
        use_mic = self.source in ("Микрофон", "Микрофон + системный звук")
        use_sys = self.source in ("Системный звук", "Микрофон + системный звук")

        # drain remaining
        while not self._mic_buf.empty():
            mic_accum.append(self._mic_buf.get_nowait())
        while not self._sys_buf.empty():
            sys_accum.append(self._sys_buf.get_nowait())

        pieces: list[np.ndarray] = []
        if use_mic and mic_accum:
            pieces.append(np.concatenate(mic_accum))
        if use_sys and sys_accum:
            pieces.append(np.concatenate(sys_accum))

        if pieces:
            final = pieces[0] if len(pieces) == 1 else np.clip(pieces[0] + pieces[1], -1.0, 1.0)
            if len(final) > SAMPLE_RATE:  # at least 1 second
                wav_path = self.output_dir / f"_tmp_{uuid.uuid4().hex}.wav"
                _write_wav(wav_path, final)
                self.on_chunk(str(wav_path))


# ------------------------------------------------------------------ #
#  Helpers                                                            #
# ------------------------------------------------------------------ #

def _trim(
    accum: list[np.ndarray], consumed: int
) -> tuple[list[np.ndarray], int]:
    arr = np.concatenate(accum)[consumed:]
    if len(arr) == 0:
        return [], 0
    return [arr], len(arr)


def _write_wav(path: Path, data: np.ndarray) -> None:
    pcm = (data * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def _resample(data: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    """Simple linear resample."""
    if from_rate == to_rate:
        return data
    ratio = to_rate / from_rate
    new_len = int(len(data) * ratio)
    indices = np.linspace(0, len(data) - 1, new_len)
    return np.interp(indices, np.arange(len(data)), data).astype(np.int16)
