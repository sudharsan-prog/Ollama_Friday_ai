import os
import tempfile
import wave
from pathlib import Path

import sounddevice as sd
from faster_whisper import WhisperModel


class SpeechRecognizer:
    """
    Local speech-to-text engine using faster-whisper.

    Supports:
    - Tamil
    - English
    - Tanglish
    - Automatic language detection
    """

    def __init__(
        self,
        model_name="small",
        sample_rate=16000,
        record_seconds=8,
    ):
        self.sample_rate = sample_rate
        self.record_seconds = record_seconds

        print()
        print("Loading local Whisper model...")
        print(f"Model: {model_name}")
        print()

        self.model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
        )

        print("Whisper model loaded successfully.")
        print()

    # ---------------------------------------------------------
    # RECORD MICROPHONE
    # ---------------------------------------------------------

    def _record_audio(self) -> Path:

        print("🎤 Listening...")

        try:

            audio = sd.rec(
                int(
                    self.record_seconds
                    * self.sample_rate
                ),
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
            )

            sd.wait()

        except Exception as error:

            raise RuntimeError(
                f"Microphone error: {error}"
            ) from error

        # Create temporary WAV file
        file_descriptor, filename = tempfile.mkstemp(
            suffix=".wav"
        )

        os.close(file_descriptor)

        audio_path = Path(filename)

        with wave.open(
            str(audio_path),
            "wb",
        ) as wav_file:

            wav_file.setnchannels(1)

            wav_file.setsampwidth(2)

            wav_file.setframerate(
                self.sample_rate
            )

            wav_file.writeframes(
                audio.tobytes()
            )

        return audio_path

    # ---------------------------------------------------------
    # SPEECH → TEXT
    # ---------------------------------------------------------

    def listen_and_transcribe(self) -> str:

        audio_path = self._record_audio()

        try:

            segments, info = self.model.transcribe(

                str(audio_path),

                # Automatic language detection allows Tamil, English,
                # and Roman-script Tamil (Tanglish) to be mixed naturally.
                language=None,

                # Whisper benefits from a Tanglish/Tamil vocabulary hint.
                initial_prompt=(
                    "தமிழ், English மற்றும் Tanglish பேச்சு. "
                    "எப்படி, என்ன, வணக்கம், ஜார்விஸ், இன்னைக்கு, ப்ளீஸ்."
                ),

                # Detect silence
                vad_filter=True,

                # Better recognition
                beam_size=5,

                # Avoid unnecessary hallucinations
                condition_on_previous_text=False,
            )

            detected_language = (
                info.language
                if info
                else "unknown"
            )

            print(
                f"🌐 Detected language: "
                f"{detected_language}"
            )

            text_parts = []

            for segment in segments:

                text = segment.text.strip()

                if text:

                    text_parts.append(text)

            final_text = " ".join(
                text_parts
            ).strip()

            if final_text:

                print(
                    f"👤 You: {final_text}"
                )

            else:

                print(
                    "⚠️ No speech detected."
                )

            return final_text

        except Exception as error:

            raise RuntimeError(
                f"Speech recognition failed: {error}"
            ) from error

        finally:

            # Always delete temporary audio
            try:

                audio_path.unlink(
                    missing_ok=True
                )

            except Exception:

                pass