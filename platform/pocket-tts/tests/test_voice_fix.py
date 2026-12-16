"""Run in the pinned image with VOICE_FIX set to files/voice_fix.py."""

import os
import threading
import unittest

from fastapi import HTTPException
from polyglot_tts.core import PolyglotCore


class FakeModel:
    def __init__(self):
        self.loaded = []

    def get_state_for_audio_prompt(self, voice):
        self.loaded.append(voice)
        return {"voice": voice}


class VoiceFixTest(unittest.TestCase):
    def test_requested_voice_is_loaded_once_and_unknown_voice_is_rejected(self):
        namespace = {"__name__": "voice_fix"}
        exec(os.environ["VOICE_FIX"], namespace)
        namespace["install_voice_fix"]()
        core = object.__new__(PolyglotCore)
        core._voice_lock = threading.Lock()
        core._model_locks_guard = threading.Lock()
        core._model_locks = {}
        core.voice_states = {"eponine": {"english": {"voice": "eponine"}}}
        model = FakeModel()
        core.models = {"english": model}

        self.assertEqual(core.get_voice_state("alba", "english"), {"voice": "alba"})
        self.assertEqual(core.get_voice_state("alba", "english"), {"voice": "alba"})
        self.assertEqual(model.loaded, ["alba"])
        with self.assertRaises(HTTPException) as error:
            core.get_voice_state("https://example.invalid/voice.wav", "english")
        self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
