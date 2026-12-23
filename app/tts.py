import asyncio
import io
import os
import re
import tempfile
import wave

import edge_tts
import pygame
import pyttsx3


class TamilTTS:
    """Offline neural Tamil text-to-speech using Piper."""

    def __init__(self):
        self.voice = None

        model_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "data",
            "voices",
            "ta_IN-google-medium.onnx",
        )
        config_path = model_path + ".json"

        if not os.path.isfile(model_path) or not os.path.isfile(config_path):
            raise RuntimeError(
                "Offline Tamil voice is missing. Expected "
                "data/voices/ta_IN-google-medium.onnx and .onnx.json"
            )

        try:
            from piper_tts.voice import PiperVoice

            self.voice = PiperVoice.load(model_path, config_path)
            print("Tamil neural voice loaded: Piper ta_IN-google-medium")
        except Exception as error:
            raise RuntimeError(f"Could not load Piper Tamil voice: {error}") from error

    def speak(self, text: str):
        if not text or not text.strip():
            return

        text = prepare_speech_text(text)
        if not text:
            return

        print(f"JARVIS speaking in Tamil: {text}")

        file_descriptor, temp_file = tempfile.mkstemp(suffix=".wav")
        os.close(file_descriptor)

        try:
            with wave.open(temp_file, "wb") as wav_file:
                self.voice.synthesize_wav(text, wav_file)

            _play_wav(temp_file)
        finally:
            try:
                os.unlink(temp_file)
            except Exception:
                pass

    def synthesize_wav_bytes(self, text: str) -> bytes:
        """Synthesize Tamil speech and return WAV bytes for web playback."""
        text = prepare_speech_text(text)
        if not text:
            return b""

        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, "wb") as wav_file:
            self.voice.synthesize_wav(text, wav_file)
        return wav_buffer.getvalue()

    def stop(self):
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass


_tts = None


def get_tts():
    global _tts
    if _tts is None:
        _tts = TamilTTS()
    return _tts


def prepare_speech_text(text: str) -> str:
    """Convert assistant text into natural, compact speech text."""
    if not text:
        return ""

    text = re.sub(r"```[^`]*```", "", text, flags=re.DOTALL)
    text = re.sub(r"[`*_#>\[\]]", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s*[-•]\s+", " ", text)
    text = re.sub(r"\n+", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


async def speak(text: str, language: str = "auto"):
    """Speak Friday using the selected language's voice."""
    if not text or not text.strip():
        return

    text = prepare_speech_text(text)
    if not text:
        return

    is_english = language == "en-IN" or (language == "auto" and not bool(re.search(r"[அ-ஹ]", text)))
    temp_file = None

    try:
        voice = "en-IN-NeerjaNeural" if is_english else os.getenv("TTS_VOICE", "ta-IN-PallaviNeural")
        file_descriptor, temp_file = tempfile.mkstemp(suffix=".mp3")
        os.close(file_descriptor)
        communicate = edge_tts.Communicate(text, voice=voice)
        await communicate.save(temp_file)
        await asyncio.to_thread(_play_mp3, temp_file)
        return
    except Exception as edge_error:
        print(f"Edge-TTS unavailable: {edge_error}")

    if not is_english:
        try:
            tts = get_tts()
            await asyncio.to_thread(tts.speak, text)
            return
        except Exception as piper_error:
            print(f"Piper Tamil TTS unavailable: {piper_error}")

    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 165)
        engine.setProperty("volume", 1.0)

        for candidate in engine.getProperty("voices"):
            candidate_text = (
                f"{candidate.name} {candidate.id} "
                f"{getattr(candidate, 'languages', '')}"
            ).lower()
            if is_english:
                if "zira" in candidate_text or "female" in candidate_text:
                    engine.setProperty("voice", candidate.id)
                    break
            elif "pallavi" in candidate_text or "tamil" in candidate_text:
                engine.setProperty("voice", candidate.id)
                break

        await asyncio.to_thread(engine.say, text)
        await asyncio.to_thread(engine.runAndWait)
    except Exception as fallback_error:
        print(f"Windows TTS fallback error: {fallback_error}")
    finally:
        if temp_file:
            try:
                os.unlink(temp_file)
            except Exception:
                pass


def synthesize_speech_bytes(text: str, language: str = "auto") -> bytes:
    """Synthesize speech as WAV bytes; prefer the female Tamil Edge voice."""
    text = prepare_speech_text(text)
    if not text:
        return b""

    # Female cloud voice, when internet is available.
    try:
        import io as _io
        import tempfile as _tempfile

        temp_file = _tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
        temp_file.close()

        async def _save_edge_audio():
            voice = "en-IN-NeerjaNeural" if language == "en-IN" else os.getenv("TTS_VOICE", "ta-IN-PallaviNeural")
            communicate = edge_tts.Communicate(text, voice=voice)
            await communicate.save(temp_file.name)

        asyncio.run(_save_edge_audio())
        with open(temp_file.name, "rb") as mp3_file:
            mp3_bytes = mp3_file.read()
        os.unlink(temp_file.name)
        return mp3_bytes
    except Exception as edge_error:
        print(f"Edge-TTS unavailable: {edge_error}")

    if language == "en-IN":
        return b""

    try:
        return get_tts().synthesize_wav_bytes(text)
    except Exception as piper_error:
        print(f"Piper Tamil TTS unavailable: {piper_error}")

    return b""


def _play_wav(file_path: str):
    pygame.mixer.init()
    pygame.mixer.music.load(file_path)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        pygame.time.wait(100)
    pygame.mixer.music.stop()


def _play_mp3(file_path: str):
    pygame.mixer.init()
    pygame.mixer.music.load(file_path)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        pygame.time.wait(100)
    pygame.mixer.music.stop()

# English and Tamil use separate voice branches; never mix the voices.