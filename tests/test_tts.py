"""
JARVIS - Test 8: Text-to-Speech

Uses the actual TamilTTS class from app/tts.py
(Windows SAPI via pyttsx3, auto-detects Tamil voice if installed)

Run from the project root:
    python tests/test_tts.py
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.tts import get_tts


def main():
    print("=" * 50)
    print("JARVIS Test 8: Text-to-Speech")
    print("=" * 50)

    tts = get_tts()

    print("\nSpeaking English test line...")
    tts.speak("Hello, I am JARVIS. This is a text to speech test.")

    print("\nSpeaking Tamil test line...")
    tts.speak("வணக்கம், நான் ஜார்விஸ்.")

    print("\n" + "=" * 50)
    print("✅ TEST 8 COMPLETE")
    print("If you heard both lines spoken aloud, TTS is working.")
    print("If the Tamil line came out in an English/robotic accent,")
    print("that means no Tamil voice is installed yet (see chat notes).")
    print("=" * 50)


if __name__ == "__main__":
    main()