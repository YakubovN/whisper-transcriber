"""Entry point — Транскрибатор."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

# ── Ensure project root is on sys.path ──────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

import customtkinter as ctk  # type: ignore

from src.audio.capture import AudioCapture
from src.audio.hotplug import DeviceMonitor
from src.config import Config, load_config, save_config
from src.hotkey import HotkeyManager
from src.logger import TranscriptionLogger
from src.shortcut import create_desktop_shortcut
from src.transcriber import Transcriber
from src.tray import TrayApp
from src.ui.settings import SettingsWindow

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def _toast(title: str, message: str) -> None:
    """Send a Windows toast notification (non-blocking, best-effort)."""
    try:
        from winotify import Notification, audio  # type: ignore

        toast = Notification(
            app_id="Транскрибатор",
            title=title,
            msg=message,
            duration="short",
        )
        toast.set_audio(audio.Default, loop=False)
        toast.show()
    except Exception:
        pass


class App:
    def __init__(self) -> None:
        self.cfg: Config = load_config()
        self._capture: AudioCapture | None = None
        self._transcriber: Transcriber | None = None
        self._logger: TranscriptionLogger | None = None
        self._hotkey_mgr = HotkeyManager()
        self._settings_win: SettingsWindow | None = None
        self._device_monitor = DeviceMonitor(on_change=self._on_device_change)

        # Hidden root tk window — required for CTkToplevel to work
        self._root = ctk.CTk()
        self._root.withdraw()
        self._root.protocol("WM_DELETE_WINDOW", lambda: None)  # prevent close

        self._tray = TrayApp(
            on_start=self._on_start,
            on_pause=self._on_pause,
            on_stop=self._on_stop,
            on_settings=self._open_settings,
            on_quit=self._on_quit,
        )

    # ------------------------------------------------------------------ #
    #  Lifecycle                                                           #
    # ------------------------------------------------------------------ #

    def run(self) -> None:
        self._register_hotkey()

        # Desktop shortcut (Windows only, silent no-op on other OS)
        threading.Thread(target=create_desktop_shortcut, daemon=True).start()

        # Load model in background thread
        threading.Thread(target=self._init_transcriber, daemon=True).start()

        # Hot-plug monitor
        self._device_monitor.start()

        # Tray blocks — run it in its own thread so tk mainloop can run too
        tray_thread = threading.Thread(target=self._tray.run, daemon=True)
        tray_thread.start()

        self._root.mainloop()

    def _init_transcriber(self) -> None:
        self._logger = TranscriptionLogger(self.cfg.output_dir)
        self._transcriber = Transcriber(
            model_size=self.cfg.model_size,
            model_dir=self.cfg.model_dir,
            language=self.cfg.language,
            on_segment=self._on_segment,
            on_error=self._on_error,
        )
        ok = self._transcriber.load_model()
        if not ok:
            _toast(
                "Транскрибатор",
                "Модель не найдена. Откройте Настройки и убедитесь, что папка модели верна.\n"
                "Модель загрузится автоматически при первом запуске.",
            )

    # ------------------------------------------------------------------ #
    #  Tray callbacks                                                      #
    # ------------------------------------------------------------------ #

    def _on_start(self) -> None:
        if self._transcriber is None or not self._transcriber.is_loaded():
            _toast("Транскрибатор", "Модель ещё загружается, подождите...")
            self._tray.set_state("stopped")
            return

        self._capture = AudioCapture(
            source=self.cfg.audio_source,
            output_dir=self.cfg.output_dir,
            mic_device=self.cfg.microphone_device,
            sys_device=self.cfg.system_device,
            delay_ms=self.cfg.system_audio_delay_ms,
            on_chunk=self._on_audio_chunk,
            delete_wav=self.cfg.delete_wav,
        )
        self._capture.start()
        _toast("Транскрибатор", "Запись начата")

    def _on_pause(self) -> None:
        if self._capture:
            # toggle
            if hasattr(self._capture, "_paused") and self._capture._paused:
                self._capture.resume()
                _toast("Транскрибатор", "Запись возобновлена")
            else:
                self._capture.pause()
                _toast("Транскрибатор", "Запись на паузе")

    def _on_stop(self) -> None:
        if self._capture:
            self._capture.stop()
            self._capture = None
        _toast("Транскрибатор", "Запись остановлена")

    def _on_quit(self) -> None:
        self._on_stop()
        self._device_monitor.stop()
        self._hotkey_mgr.unregister()
        self._root.after(0, self._root.quit)

    # ------------------------------------------------------------------ #
    #  Hot-plug                                                            #
    # ------------------------------------------------------------------ #

    def _on_device_change(self) -> None:
        """Called from DeviceMonitor thread when audio devices change."""
        if self._settings_win is not None:
            try:
                self._settings_win.on_device_change()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    #  Settings                                                            #
    # ------------------------------------------------------------------ #

    def _open_settings(self) -> None:
        # Must run on main (tk) thread
        self._root.after(0, self._open_settings_tk)

    def _open_settings_tk(self) -> None:
        if self._settings_win is not None:
            try:
                self._settings_win.focus_force()
                return
            except Exception:
                self._settings_win = None

        self._settings_win = SettingsWindow(
            self._root,
            cfg=self.cfg,
            on_save=self._on_settings_saved,
        )
        self._settings_win.protocol(
            "WM_DELETE_WINDOW",
            lambda: (setattr(self, "_settings_win", None), self._settings_win and self._settings_win.destroy()),
        )

    def _on_settings_saved(self, new_cfg: Config) -> None:
        self._settings_win = None
        self.cfg = new_cfg

        # Restart transcriber with new settings
        self._on_stop()
        threading.Thread(target=self._init_transcriber, daemon=True).start()

        # Re-register hotkey
        self._register_hotkey()
        _toast("Транскрибатор", "Настройки сохранены")

    # ------------------------------------------------------------------ #
    #  Audio / Transcription                                               #
    # ------------------------------------------------------------------ #

    def _on_audio_chunk(self, wav_path: str) -> None:
        if self._transcriber and self._transcriber.is_loaded():
            self._transcriber.transcribe_async(wav_path, delete_after=self.cfg.delete_wav)
        else:
            # transcriber not ready — delete tmp file anyway
            import os
            try:
                os.remove(wav_path)
            except OSError:
                pass

    def _on_segment(self, text: str) -> None:
        if self._logger:
            self._logger.log(text)
        _toast("Транскрибатор", text[:128])

    def _on_error(self, msg: str) -> None:
        _toast("Транскрибатор — ошибка", msg)

    # ------------------------------------------------------------------ #
    #  Hotkey                                                              #
    # ------------------------------------------------------------------ #

    def _register_hotkey(self) -> None:
        self._hotkey_mgr.register(self.cfg.hotkey, self._toggle_recording)

    def _toggle_recording(self) -> None:
        if self._capture is None:
            self._on_start()
            self._tray.set_state("recording")
        else:
            self._on_stop()
            self._tray.set_state("stopped")


if __name__ == "__main__":
    App().run()
