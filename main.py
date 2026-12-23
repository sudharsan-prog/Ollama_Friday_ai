import argparse
import asyncio
import os
from pathlib import Path
from app.wake_word import WakeWordDetector
from dotenv import load_dotenv

from app.agent import JarvisAgent
from app.memory import MemoryStore
from app.stt import SpeechRecognizer
from app.tts import speak


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


def run_text_mode(agent):

    print()
    print("=" * 55)
    print("        FRIDAY TAMIL - TEXT MODE")
    print("=" * 55)
    print("Type 'exit' to stop.")
    print()

    while True:

        try:

            user_input = input("You: ").strip()

            if not user_input:
                continue

            if user_input.lower() in {
                "exit",
                "quit",
                "bye",
            }:

                print("JARVIS: Goodbye!")
                break

            response = agent.handle(
                user_input
            )

            print(
                f"JARVIS: {response}"
            )

            print()

        except KeyboardInterrupt:

            print()
            print("JARVIS: Goodbye!")
            break

        except Exception as error:

            print(
                f"JARVIS ERROR: {error}"
            )


def run_voice_mode(agent, recognizer, wake_detector):

    print()
    print("=" * 55)
    print("        FRIDAY TAMIL - VOICE MODE")
    print("=" * 55)
    print("Say 'Hey JARVIS' to activate.")
    print("Press Ctrl+C to stop.")
    print()

    while True:

        try:

            # Wait for wake word before listening for a command
            wake_detector.listen_for_wake_word()

            user_text = (
                recognizer.listen_and_transcribe()
            )

            if not user_text:
                continue

            print(
                f"👤 You: {user_text}"
            )

            response = agent.handle(
                user_text
            )

            print(
                f"🤖 JARVIS: {response}"
            )

            asyncio.run(
                speak(response, language="en-IN")
            )

        except KeyboardInterrupt:

            print()
            print("FRIDAY: Voice mode stopped.")
            break

        except Exception as error:

            print(
                f"VOICE ERROR: {error}"
            )


def main():

    parser = argparse.ArgumentParser(
        description="JARVIS Tamil AI Assistant"
    )

    parser.add_argument(
        "--text",
        action="store_true",
        help="Run in text mode",
    )

    parser.add_argument(
        "--voice",
        action="store_true",
        help="Run in voice mode",
    )

    args = parser.parse_args()

    memory_path = (
        BASE_DIR
        / "data"
        / "memory.json"
    )

    memory = MemoryStore(
        memory_path
    )

    print()
    print("Starting JARVIS...")

    agent = JarvisAgent(
        memory
    )

    if args.text:

        run_text_mode(
            agent
        )

        return

    if args.voice:

        recognizer = SpeechRecognizer(
            model_name=os.getenv(
                "WHISPER_MODEL",
                "small",
            ),
            sample_rate=int(
                os.getenv(
                    "SAMPLE_RATE",
                    "16000",
                )
            ),
            record_seconds=int(
                os.getenv(
                    "RECORD_SECONDS",
                    "8",
                )
            ),
        )

        wake_detector = WakeWordDetector()

        run_voice_mode(
            agent,
            recognizer,
            wake_detector
        )

        return

    print()
    print("JARVIS is ready.")
    print()
    print("Run one of these:")
    print()
    print("Text:")
    print("  .\\.venv\\Scripts\\python.exe main.py --text")
    print()
    print("Voice:")
    print("  .\\.venv\\Scripts\\python.exe main.py --voice")
    print()


if __name__ == "__main__":
    main()
