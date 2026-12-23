import numpy as np
import sounddevice as sd
from openwakeword.model import Model


class WakeWordDetector:
    """
    Listens continuously on the microphone in small chunks
    and detects the wake phrase "Hey JARVIS" using openWakeWord's
    pretrained model. Fully offline, no API key required.
    """

    def __init__(
        self,
        wakeword_model="hey_jarvis_v0.1",
        threshold=0.5,
        sample_rate=16000,
    ):
        self.sample_rate = sample_rate
        self.threshold = threshold

        # openWakeWord expects 80ms audio chunks at 16kHz = 1280 samples
        self.frame_size = 1280

        print()
        print("Loading wake word model...")

        self.model = Model(
            wakeword_models=[wakeword_model],
        )

        print("Wake word model loaded.")
        print()

    def listen_for_wake_word(self) -> bool:
        """
        Blocks until "Hey JARVIS" is detected.
        Returns True once triggered.
        """

        print("👂 Waiting for wake word: 'Hey JARVIS'...")

        with sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.frame_size,
        ) as stream:

            while True:

                audio_chunk, _ = stream.read(self.frame_size)
                audio_chunk = audio_chunk.flatten().astype(np.int16)

                prediction = self.model.predict(audio_chunk)

                for model_name, score in prediction.items():

                    if score > self.threshold:

                        print(
                            f"✅ Wake word detected! "
                            f"({model_name}: {score:.2f})"
                        )

                        # Reset internal buffers so the next
                        # detection isn't triggered by leftover audio
                        self.model.reset()

                        return True