"""Settings window — customtkinter dark theme."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Callable, Optional

import customtkinter as ctk  # type: ignore

from src.audio.devices import get_loopback_devices, get_microphone_devices
from src.autostart import disable_autostart, enable_autostart
from src.config import Config, save_config

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

MODELS = ["tiny", "base", "small", "medium", "large-v2", "large-v3"]
SOURCES = ["Микрофон", "Системный звук", "Микрофон + системный звук"]


class SettingsWindow(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        cfg: Config,
        on_save: Callable[[Config], None],
    ) -> None:
        super().__init__(master)
        self.cfg = cfg
        self.on_save = on_save

        self.title("Настройки — Транскрибатор")
        self.resizable(False, False)
        self.grab_set()
        self.focus_force()

        self._hotkey_capture_mode = False
        self._build_ui()
        self._populate(cfg)

    # ------------------------------------------------------------------ #
    #  Layout                                                              #
    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        pad = {"padx": 12, "pady": 6}
        self.grid_columnconfigure(1, weight=1)

        row = 0

        # --- Output dir ---
        ctk.CTkLabel(self, text="Папка вывода").grid(row=row, column=0, sticky="w", **pad)
        self._output_dir = ctk.CTkEntry(self, width=280)
        self._output_dir.grid(row=row, column=1, sticky="ew", **pad)
        ctk.CTkButton(self, text="Обзор", width=70, command=self._browse_output).grid(
            row=row, column=2, **pad
        )
        row += 1

        # --- Model ---
        ctk.CTkLabel(self, text="Модель Whisper").grid(row=row, column=0, sticky="w", **pad)
        self._model = ctk.CTkComboBox(self, values=MODELS, width=280)
        self._model.grid(row=row, column=1, sticky="ew", **pad)
        row += 1

        # --- Model dir ---
        ctk.CTkLabel(self, text="Папка модели").grid(row=row, column=0, sticky="w", **pad)
        self._model_dir = ctk.CTkEntry(self, width=280)
        self._model_dir.grid(row=row, column=1, sticky="ew", **pad)
        ctk.CTkButton(self, text="Обзор", width=70, command=self._browse_model_dir).grid(
            row=row, column=2, **pad
        )
        row += 1

        # --- Language ---
        ctk.CTkLabel(self, text="Язык распознавания").grid(row=row, column=0, sticky="w", **pad)
        self._language = ctk.CTkEntry(self, width=280, placeholder_text="авто (например: ru, en)")
        self._language.grid(row=row, column=1, sticky="ew", **pad)
        row += 1

        # --- Hotkey ---
        ctk.CTkLabel(self, text="Глобальная горячая клавиша").grid(
            row=row, column=0, sticky="w", **pad
        )
        self._hotkey = ctk.CTkEntry(self, width=280)
        self._hotkey.grid(row=row, column=1, sticky="ew", **pad)
        self._hotkey.bind("<FocusIn>", self._hotkey_focus_in)
        self._hotkey.bind("<FocusOut>", self._hotkey_focus_out)
        self._hotkey.bind("<KeyPress>", self._hotkey_keypress)
        row += 1

        # --- Delay ---
        ctk.CTkLabel(self, text="Компенсация задержки системного звука (мс)").grid(
            row=row, column=0, sticky="w", **pad
        )
        self._delay_var = tk.IntVar(value=800)
        delay_frame = ctk.CTkFrame(self, fg_color="transparent")
        delay_frame.grid(row=row, column=1, sticky="w", **pad)
        self._delay_spin = tk.Spinbox(
            delay_frame,
            from_=0,
            to=5000,
            increment=50,
            textvariable=self._delay_var,
            width=8,
            bg="#2b2b2b",
            fg="white",
            buttonbackground="#444",
            relief="flat",
            font=("Segoe UI", 12),
        )
        self._delay_spin.pack(side="left")
        row += 1

        # --- Audio source ---
        ctk.CTkLabel(self, text="Источник аудио").grid(row=row, column=0, sticky="w", **pad)
        self._source = ctk.CTkComboBox(self, values=SOURCES, width=280)
        self._source.grid(row=row, column=1, sticky="ew", **pad)
        row += 1

        # --- Microphone ---
        ctk.CTkLabel(self, text="Микрофон").grid(row=row, column=0, sticky="w", **pad)
        self._mic = ctk.CTkComboBox(self, values=[""], width=280)
        self._mic.grid(row=row, column=1, sticky="ew", **pad)
        ctk.CTkButton(
            self, text="Обновить", width=70, command=self._refresh_mics
        ).grid(row=row, column=2, **pad)
        row += 1

        # --- System device ---
        ctk.CTkLabel(self, text="Системное устройство").grid(row=row, column=0, sticky="w", **pad)
        self._sys_dev = ctk.CTkComboBox(self, values=[""], width=280)
        self._sys_dev.grid(row=row, column=1, sticky="ew", **pad)
        ctk.CTkButton(
            self, text="Обновить", width=70, command=self._refresh_sys
        ).grid(row=row, column=2, **pad)
        row += 1

        # --- Autostart ---
        self._autostart_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            self,
            text="Запускать при старте Windows",
            variable=self._autostart_var,
        ).grid(row=row, column=0, columnspan=3, sticky="w", **pad)
        row += 1

        # --- Delete WAV ---
        self._delete_wav_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            self,
            text="Удалять временный WAV после расшифровки",
            variable=self._delete_wav_var,
        ).grid(row=row, column=0, columnspan=3, sticky="w", **pad)
        row += 1

        # --- Buttons ---
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=row, column=0, columnspan=3, sticky="e", padx=12, pady=12)
        ctk.CTkButton(btn_frame, text="Отмена", width=90, fg_color="gray40",
                      command=self.destroy).pack(side="left", padx=6)
        ctk.CTkButton(btn_frame, text="Сохранить", width=90,
                      command=self._save).pack(side="left")

    # ------------------------------------------------------------------ #
    #  Populate                                                            #
    # ------------------------------------------------------------------ #

    def _populate(self, cfg: Config) -> None:
        self._output_dir.delete(0, "end")
        self._output_dir.insert(0, cfg.output_dir)

        self._model.set(cfg.model_size)

        self._model_dir.delete(0, "end")
        self._model_dir.insert(0, cfg.model_dir)

        self._language.delete(0, "end")
        self._language.insert(0, cfg.language)

        self._hotkey.delete(0, "end")
        self._hotkey.insert(0, cfg.hotkey)

        self._delay_var.set(cfg.system_audio_delay_ms)
        self._source.set(cfg.audio_source)

        self._refresh_mics(select=cfg.microphone_device)
        self._refresh_sys(select=cfg.system_device)

        self._autostart_var.set(cfg.autostart)
        self._delete_wav_var.set(cfg.delete_wav)

    # ------------------------------------------------------------------ #
    #  Device refresh                                                      #
    # ------------------------------------------------------------------ #

    def _refresh_mics(self, select: str = "") -> None:
        devs = get_microphone_devices()
        names = [d.name for d in devs] or ["(нет устройств)"]
        self._mic.configure(values=names)
        target = select or (names[0] if names else "")
        if target in names:
            self._mic.set(target)
        elif names:
            self._mic.set(names[0])

    def _refresh_sys(self, select: str = "") -> None:
        devs = get_loopback_devices()
        names = [d.name for d in devs] or ["(нет устройств)"]
        self._sys_dev.configure(values=names)
        target = select or (names[0] if names else "")
        if target in names:
            self._sys_dev.set(target)
        elif names:
            self._sys_dev.set(names[0])

    # ------------------------------------------------------------------ #
    #  Hot-plug: called from DeviceMonitor thread on device change        #
    # ------------------------------------------------------------------ #

    def on_device_change(self) -> None:
        """Thread-safe: schedule dropdown refresh on the tkinter main thread."""
        try:
            self.after(0, self._refresh_devices_hotplug)
        except Exception:
            pass

    def _refresh_devices_hotplug(self) -> None:
        """Refresh both dropdowns, keeping the current selection if still present."""
        current_mic = self._mic.get()
        current_sys = self._sys_dev.get()
        self._refresh_mics(select=current_mic)
        self._refresh_sys(select=current_sys)
        # brief visual hint
        self._hotplug_hint()

    def _hotplug_hint(self) -> None:
        """Flash a small label for 2 s to let the user know the list was updated."""
        try:
            if hasattr(self, "_hotplug_label") and self._hotplug_label.winfo_exists():
                return
            self._hotplug_label = ctk.CTkLabel(
                self, text="⟳ Список устройств обновлён", text_color="gray60"
            )
            self._hotplug_label.grid(
                row=100, column=0, columnspan=3, pady=(0, 4)
            )
            self.after(2000, self._hotplug_label.destroy)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    #  Hotkey capture                                                      #
    # ------------------------------------------------------------------ #

    def _hotkey_focus_in(self, event) -> None:
        self._hotkey_capture_mode = True
        self._hotkey.delete(0, "end")
        self._hotkey.insert(0, "Нажмите комбинацию...")
        self._pressed_keys: set[str] = set()

    def _hotkey_focus_out(self, event) -> None:
        self._hotkey_capture_mode = False
        if self._hotkey.get() == "Нажмите комбинацию...":
            self._hotkey.delete(0, "end")
            self._hotkey.insert(0, self.cfg.hotkey)

    def _hotkey_keypress(self, event) -> bool:
        if not self._hotkey_capture_mode:
            return True  # allow normal input
        parts: list[str] = []
        if event.state & 0x4:
            parts.append("ctrl")
        if event.state & 0x1:
            parts.append("shift")
        if event.state & 0x20000:
            parts.append("alt")
        key = event.keysym.lower()
        if key not in ("control_l", "control_r", "shift_l", "shift_r",
                        "alt_l", "alt_r", "super_l", "super_r"):
            parts.append(key)
        combo = "+".join(parts)
        if combo:
            self._hotkey.delete(0, "end")
            self._hotkey.insert(0, combo)
        return "break"

    # ------------------------------------------------------------------ #
    #  Browse                                                              #
    # ------------------------------------------------------------------ #

    def _browse_output(self) -> None:
        d = filedialog.askdirectory(initialdir=self._output_dir.get() or "/")
        if d:
            self._output_dir.delete(0, "end")
            self._output_dir.insert(0, d)

    def _browse_model_dir(self) -> None:
        d = filedialog.askdirectory(initialdir=self._model_dir.get() or "/")
        if d:
            self._model_dir.delete(0, "end")
            self._model_dir.insert(0, d)

    # ------------------------------------------------------------------ #
    #  Save                                                                #
    # ------------------------------------------------------------------ #

    def _save(self) -> None:
        output_dir = self._output_dir.get().strip()
        model_dir = self._model_dir.get().strip()

        # create dirs if needed
        for d in (output_dir, model_dir):
            try:
                Path(d).mkdir(parents=True, exist_ok=True)
            except Exception as e:
                self._show_error(f"Не удалось создать папку:\n{d}\n\n{e}")
                return

        new_cfg = Config(
            output_dir=output_dir,
            model_size=self._model.get(),
            model_dir=model_dir,
            language=self._language.get().strip() or "авто",
            hotkey=self._hotkey.get().strip(),
            system_audio_delay_ms=self._delay_var.get(),
            audio_source=self._source.get(),
            microphone_device=self._mic.get(),
            system_device=self._sys_dev.get(),
            autostart=bool(self._autostart_var.get()),
            delete_wav=bool(self._delete_wav_var.get()),
        )
        save_config(new_cfg)

        if new_cfg.autostart:
            enable_autostart()
        else:
            disable_autostart()

        self.on_save(new_cfg)
        self.destroy()

    def _show_error(self, msg: str) -> None:
        win = ctk.CTkToplevel(self)
        win.title("Ошибка")
        win.grab_set()
        ctk.CTkLabel(win, text=msg, wraplength=300).pack(padx=20, pady=20)
        ctk.CTkButton(win, text="OK", command=win.destroy).pack(pady=(0, 12))
