import threading
import time

import numpy as np
import sounddevice as sd


class SirenDetector:
    """
    Lightweight microphone-based siren detector.

    The detector checks:
    1. Audio loudness using RMS.
    2. The percentage of spectral energy inside the siren frequency band.
    3. Several consecutive matching audio chunks before confirmation.

    This is suitable for a college/laptop demonstration. It is not intended
    to replace a certified emergency-vehicle acoustic recognition system.
    """

    def __init__(
        self,
        sample_rate=44100,
        block_size=2048,
        min_frequency=650,
        max_frequency=1800,
        rms_threshold=0.015,
        band_ratio_threshold=0.35,
        confirm_chunks=4,
        release_chunks=12,
        hold_seconds=1.5,
        input_device=None,
    ):
        self.sample_rate = sample_rate
        self.block_size = block_size

        self.min_frequency = min_frequency
        self.max_frequency = max_frequency

        self.rms_threshold = rms_threshold
        self.band_ratio_threshold = band_ratio_threshold

        self.confirm_chunks = confirm_chunks
        self.release_chunks = release_chunks
        self.hold_seconds = hold_seconds

        self.input_device = input_device

        self._lock = threading.Lock()
        self._stream = None

        self._running = False
        self._detected = False
        self._raw_match = False

        self._hit_count = 0
        self._miss_count = 0
        self._last_match_time = 0.0

        self._confidence = 0.0
        self._peak_frequency = 0.0
        self._rms = 0.0
        self._band_ratio = 0.0

        self._error = ""

    def _analyse_audio(self, samples):
        if samples.size == 0:
            return False, 0.0, 0.0, 0.0, 0.0

        samples = samples.astype(np.float32, copy=False)

        rms = float(np.sqrt(np.mean(np.square(samples))))

        window = np.hanning(samples.size)
        spectrum = np.abs(np.fft.rfft(samples * window))
        frequencies = np.fft.rfftfreq(
            samples.size,
            d=1.0 / self.sample_rate
        )

        power = np.square(spectrum)
        total_energy = float(np.sum(power)) + 1e-12

        band_mask = (
            (frequencies >= self.min_frequency)
            & (frequencies <= self.max_frequency)
        )

        if not np.any(band_mask):
            return False, rms, 0.0, 0.0, 0.0

        band_power = power[band_mask]
        band_energy = float(np.sum(band_power))
        band_ratio = band_energy / total_energy

        band_frequencies = frequencies[band_mask]
        peak_index = int(np.argmax(band_power))
        peak_frequency = float(band_frequencies[peak_index])

        raw_match = (
            rms >= self.rms_threshold
            and band_ratio >= self.band_ratio_threshold
        )

        rms_score = min(
            1.0,
            rms / max(self.rms_threshold * 2.0, 1e-9)
        )

        band_score = min(
            1.0,
            band_ratio / max(self.band_ratio_threshold * 1.5, 1e-9)
        )

        confidence = float((rms_score + band_score) / 2.0)

        return (
            raw_match,
            rms,
            band_ratio,
            peak_frequency,
            confidence
        )

    def _audio_callback(self, indata, frames, time_info, status):
        del frames
        del time_info

        if status:
            with self._lock:
                self._error = str(status)

        try:
            samples = np.asarray(indata[:, 0])

            (
                raw_match,
                rms,
                band_ratio,
                peak_frequency,
                confidence
            ) = self._analyse_audio(samples)

            now = time.monotonic()

            with self._lock:
                self._raw_match = raw_match
                self._rms = rms
                self._band_ratio = band_ratio
                self._peak_frequency = peak_frequency
                self._confidence = confidence

                if raw_match:
                    self._hit_count += 1
                    self._miss_count = 0
                    self._last_match_time = now

                    if self._hit_count >= self.confirm_chunks:
                        self._detected = True
                else:
                    self._hit_count = 0
                    self._miss_count += 1

                    hold_expired = (
                        now - self._last_match_time
                        > self.hold_seconds
                    )

                    if (
                        hold_expired
                        and self._miss_count >= self.release_chunks
                    ):
                        self._detected = False

        except Exception as error:
            with self._lock:
                self._error = f"Audio analysis error: {error}"

    def start(self):
        if self._running:
            return True

        try:
            self._stream = sd.InputStream(
                device=self.input_device,
                channels=1,
                samplerate=self.sample_rate,
                blocksize=self.block_size,
                dtype="float32",
                callback=self._audio_callback,
            )

            self._stream.start()

            with self._lock:
                self._running = True
                self._error = ""

            return True

        except Exception as error:
            with self._lock:
                self._running = False
                self._error = f"Cannot start microphone: {error}"

            return False

    def stop(self):
        stream = self._stream
        self._stream = None

        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

        with self._lock:
            self._running = False
            self._detected = False
            self._raw_match = False

    def get_status(self):
        with self._lock:
            return {
                "running": self._running,
                "detected": self._detected,
                "raw_match": self._raw_match,
                "confidence": round(self._confidence, 3),
                "peak_frequency": round(self._peak_frequency, 1),
                "rms": round(self._rms, 5),
                "band_ratio": round(self._band_ratio, 3),
                "error": self._error,
            }
