from __future__ import annotations

import os
import platform
import subprocess
import sys
import time
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import psutil
import sounddevice as sd
import speech_recognition as sr


BASE_DIR = Path(__file__).resolve().parent
MAIN_PATH = BASE_DIR / "main.py"
WAKE_PHRASES = ("hey jarvis", "ok jarvis", "jarvis")
SAMPLE_RATE = 16000
WINDOW_SECONDS = 4.0
MIN_SILENCE_SECONDS = 1.0
WAKE_SCORE_THRESHOLD = 0.72
_JARVIS_LAUNCHED = False


def _pythonw_executable() -> Path:
    interpreter = Path(sys.executable)
    pythonw = interpreter.with_name("pythonw.exe")
    if pythonw.exists():
        return pythonw
    return interpreter


def _main_is_running() -> bool:
    current_pid = os.getpid()
    target_name = MAIN_PATH.name.lower()

    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            if proc.info["pid"] == current_pid:
                continue
            cmdline = proc.info.get("cmdline") or []
            if any(target_name in str(part).lower() for part in cmdline):
                return True
        except Exception:
            continue
    return False


def _launch_main() -> None:
    global _JARVIS_LAUNCHED

    if _JARVIS_LAUNCHED:
        return
    if _main_is_running():
        print("[Wake] Main already running.")
        _JARVIS_LAUNCHED = True
        return

    python_exe = _pythonw_executable()
    kwargs = {
        "cwd": str(BASE_DIR),
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }
    try:
        subprocess.Popen([str(python_exe), str(MAIN_PATH)], **kwargs)
        _JARVIS_LAUNCHED = True
        print("[Wake] Launched main.py")
    except Exception as e:
        print(f"[Wake] Launch failed: {e}")


def _normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _wake_detected(text: str) -> bool:
    normalized = _normalize_text(text)
    if not normalized:
        return False

    compact = normalized.replace(" ", "")
    if "jarvis" in compact:
        return True

    for phrase in WAKE_PHRASES:
        if phrase in normalized:
            return True
        phrase_compact = phrase.replace(" ", "")
        ratio = SequenceMatcher(None, compact, phrase_compact).ratio()
        if ratio >= WAKE_SCORE_THRESHOLD:
            return True
    return False


def _listen_once(recognizer: sr.Recognizer) -> str:
    frames = int(SAMPLE_RATE * WINDOW_SECONDS)
    audio = sd.rec(frames, samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    sd.wait()
    raw_audio = np.asarray(audio).tobytes()
    audio_data = sr.AudioData(raw_audio, SAMPLE_RATE, 2)
    return recognizer.recognize_google(audio_data, language="en-US")


def main() -> None:
    recognizer = sr.Recognizer()
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = MIN_SILENCE_SECONDS

    print("[Wake] Listening for wake phrase...")
    while True:
        try:
            text = _listen_once(recognizer).strip()
            if not text:
                continue

            print(f"[Wake] Heard: {text}")
            if _wake_detected(text):
                _launch_main()
                time.sleep(15)

        except sr.UnknownValueError:
            continue
        except sr.RequestError as e:
            print(f"[Wake] Speech service error: {e}")
            time.sleep(3)
        except Exception as e:
            print(f"[Wake] Error: {e}")
            time.sleep(2)


if __name__ == "__main__":
    main()