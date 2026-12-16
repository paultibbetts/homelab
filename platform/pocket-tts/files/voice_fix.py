"""Load requested preset voices before Polyglot's HTTP fallback can mask them.

Compatibility fix for polyglot-tts 0.9.1; revisit on every image upgrade.
Only built-in voices are accepted, so HTTP cannot load paths or arbitrary URLs.
"""

from fastapi import HTTPException
from polyglot_tts.core import ALL_PRESET_VOICES, PolyglotCore


def install_voice_fix():
    original = PolyglotCore.get_voice_state

    def get_voice_state(core, voice, checkpoint):
        if voice not in ALL_PRESET_VOICES:
            raise HTTPException(status_code=400, detail="Unknown built-in voice")
        state = original(core, voice, checkpoint)
        if state is not None:
            return state
        model = core.models[checkpoint]
        with core.get_model_lock(model):
            state = original(core, voice, checkpoint)
            if state is None:
                state = model.get_state_for_audio_prompt(voice)
                if state is None:
                    raise HTTPException(status_code=503, detail="Voice could not be loaded")
                core.set_voice_state(voice, checkpoint, state)
        return state

    PolyglotCore.get_voice_state = get_voice_state


if __name__ == "__main__":
    install_voice_fix()
    from polyglot_tts.dispatcher import run_sync

    run_sync()
