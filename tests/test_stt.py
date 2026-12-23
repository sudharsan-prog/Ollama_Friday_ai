"""
JARVIS - Test 7: Speech-to-Text

Uses the actual SpeechRecognizer class from app/stt.py
(faster-whisper based, supports Tamil / English / Tanglish)

Run from the project root:
    python tests/test_stt.py
"""

import sys
from pathlib import Path

# Make sure "app" is importable when running this file directly
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.stt import SpeechRecognizer


def main():
    print("=" * 50)
    print("JARVIS Test 7: Speech-to-Text")
    print("=" * 50)

    recognizer = SpeechRecognizer(
        model_name="small",   # tiny/base/small/medium/large
        record_seconds=5,
    )

    print("\nGet ready to speak (Tamil, English, or Tanglish)...")
    text = recognizer.listen_and_transcribe()

    print("\n" + "=" * 50)
    if text:
        print("✅ TEST 7 PASSED")
        print(f"Transcribed text: {text}")
    else:
        print("⚠️ No speech detected — try again, speak louder/closer to mic")
    print("=" * 50)


if __name__ == "__main__":
    main()
    