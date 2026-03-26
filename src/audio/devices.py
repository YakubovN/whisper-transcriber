"""Enumerate WASAPI audio devices via sounddevice and pyaudiowpatch."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class AudioDevice:
    name: str
    index: int
    is_loopback: bool = False


def get_microphone_devices() -> List[AudioDevice]:
    """Return input (capture) devices available via sounddevice / WASAPI."""
    try:
        import sounddevice as sd

        devices: List[AudioDevice] = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                devices.append(AudioDevice(name=d["name"], index=i))
        return devices
    except Exception as e:
        return [AudioDevice(name=f"Ошибка перечисления: {e}", index=-1)]


def get_loopback_devices() -> List[AudioDevice]:
    """Return WASAPI loopback (render/speaker) devices via pyaudiowpatch."""
    try:
        import pyaudiowpatch as pyaudio  # type: ignore

        pa = pyaudio.PyAudio()
        devices: List[AudioDevice] = []
        try:
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_speakers = pa.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
            # collect all loopback devices
            for i in range(pa.get_device_count()):
                d = pa.get_device_info_by_index(i)
                if d.get("isLoopbackDevice", False):
                    devices.append(
                        AudioDevice(name=d["name"], index=i, is_loopback=True)
                    )
            # If no explicit loopback found, add the default output as loopback
            if not devices and default_speakers:
                devices.append(
                    AudioDevice(
                        name=default_speakers["name"] + " (loopback)",
                        index=default_speakers["index"],
                        is_loopback=True,
                    )
                )
        finally:
            pa.terminate()
        return devices
    except Exception as e:
        return [AudioDevice(name=f"Ошибка перечисления: {e}", index=-1, is_loopback=True)]


def get_default_microphone_name() -> str:
    try:
        import sounddevice as sd

        d = sd.query_devices(kind="input")
        return d["name"]
    except Exception:
        return ""


def get_default_loopback_name() -> str:
    devices = get_loopback_devices()
    if devices:
        return devices[0].name
    return ""
