"""Offline decoding of bounded, mono 16 kHz PCM. Audio stays in RAM."""
import base64
import binascii
import os
from pathlib import Path
import threading

from .providers import InputError


class Recognizer:
    def __init__(self):
        self.model = None
        self.lock = threading.Lock()

    def load(self):
        directory = os.environ.get("JARVIS_WHISPER_DIR", "")
        path = Path(directory)
        if not directory or not path.is_absolute() or not all(
            (path / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json")
        ):
            raise InputError("Set JARVIS_WHISPER_DIR to a complete local faster-whisper model and restart.")
        try:
            from faster_whisper import WhisperModel
        except (ImportError, OSError):
            raise InputError("Install the optional voice dependencies in the application environment.") from None
        return WhisperModel(str(path), device="cpu", compute_type="int8",
                            cpu_threads=2, local_files_only=True)

    def decode(self, audio, language):
        if language not in ("en", "de") or not isinstance(audio, str):
            raise InputError("Choose English or German and enable microphone input.")
        try:
            raw = base64.b64decode(audio, validate=True)
        except (ValueError, binascii.Error):
            raise InputError("Invalid microphone samples.") from None
        if not 2 <= len(raw) <= 16000 * 2 * 12 or len(raw) % 2:
            raise InputError("A recording must contain at most twelve seconds of mono audio.")
        if not self.lock.acquire(blocking=False):
            raise InputError("Voice recognition is busy.")
        try:
            if self.model is None:
                self.model = self.load()
            import numpy as np
            audio_data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            segments, _ = self.model.transcribe(audio_data, language=language, beam_size=1,
                                                condition_on_previous_text=False, without_timestamps=True)
            return " ".join(s.text.strip() for s in segments).strip()
        except InputError:
            raise
        except Exception:
            raise InputError("Local transcription failed. Check dependencies and the model directory.") from None
        finally:
            self.lock.release()
