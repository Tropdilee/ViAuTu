"""Live audio input: microphone selection, live level measurement, recording to WAV, headphone monitoring.

The microphone is read as raw samples (QAudioSource). Every block is measured for the meter and,
while recording, written to a 16-bit WAV file. Monitoring passes the same samples to the default
output (QAudioSink): only use it with headphones, or the speakers feed back into the microphone.
"""

import time
import wave

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal


def block_levels(samples):
    """(peak dBFS, rms dBFS, clipped) of a block of float samples in -1..1."""
    if samples.size == 0:
        return -120.0, -120.0, False
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    db = lambda v: 20 * np.log10(max(v, 1e-6))   # noqa: E731
    return db(peak), db(rms), peak >= 0.999


def to_float(data, sample_format):
    """Raw bytes from QAudioSource -> float32 array in -1..1."""
    if sample_format == "int16":
        return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
    if sample_format == "int32":
        return np.frombuffer(data, dtype=np.int32).astype(np.float32) / 2147483648.0
    if sample_format == "uint8":
        return (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    return np.frombuffer(data, dtype=np.float32)


class WavWriter:
    """Writes float blocks as 16-bit PCM WAV."""

    def __init__(self, path, rate, channels):
        self.path, self.rate, self.channels = str(path), rate, channels
        self.w = wave.open(self.path, "wb")
        self.w.setnchannels(channels)
        self.w.setsampwidth(2)
        self.w.setframerate(rate)
        self.frames = 0

    def write(self, samples):
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
        self.w.writeframes(pcm.tobytes())
        self.frames += len(pcm) // self.channels

    def close(self):
        self.w.close()
        return self.frames / self.rate


class AudioRecorder(QObject):
    levels = pyqtSignal(float, float, bool)      # peak dBFS, rms dBFS, clipped
    error = pyqtSignal(str)
    recording = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.available = False
        try:
            from PyQt6.QtMultimedia import QAudioFormat, QAudioSink, QAudioSource, QMediaDevices
            self._QAudioFormat, self._QAudioSource, self._QAudioSink = QAudioFormat, QAudioSource, QAudioSink
            self._devices = QMediaDevices()
            self.available = True
        except Exception:
            self._devices = None
        self.source = self.io = self.sink = self.sink_io = None
        self.writer = None
        self.started = 0.0
        self.fmt_name, self.rate, self.channels = "int16", 48000, 1

    def devices(self):
        if not self.available:
            return []
        default = self._devices.defaultAudioInput()
        out = []
        for d in self._devices.audioInputs():
            out.append((bytes(d.id()).decode(errors="replace"), d.description(), d.id() == default.id()))
        return out

    def _device(self, device_id):
        for d in self._devices.audioInputs():
            if bytes(d.id()).decode(errors="replace") == device_id:
                return d
        return self._devices.defaultAudioInput()

    def start(self, device_id=None, channels=1, volume=1.0):
        """Starts listening (meter only). Recording is started separately with record()."""
        self.stop()
        if not self.available:
            self.error.emit("QtMultimedia")
            return False
        dev = self._device(device_id)
        if dev.isNull():
            self.error.emit("no-device")
            return False
        F = self._QAudioFormat
        fmt = F()
        fmt.setSampleRate(48000)
        fmt.setChannelCount(max(1, min(channels, dev.maximumChannelCount() or 1)))
        fmt.setSampleFormat(F.SampleFormat.Int16)
        if not dev.isFormatSupported(fmt):
            fmt = dev.preferredFormat()
        names = {F.SampleFormat.Int16: "int16", F.SampleFormat.Int32: "int32", F.SampleFormat.UInt8: "uint8",
                 F.SampleFormat.Float: "float"}
        self.fmt_name = names.get(fmt.sampleFormat(), "float")
        self.rate, self.channels = fmt.sampleRate(), fmt.channelCount()
        self.source = self._QAudioSource(dev, fmt)
        self.source.setVolume(volume)
        self.io = self.source.start()
        if self.io is None:
            self.error.emit("start")
            return False
        self.io.readyRead.connect(self._read)
        return True

    def set_volume(self, v):
        if self.source is not None:
            self.source.setVolume(max(0.0, min(v, 1.0)))

    def set_monitor(self, on):
        """Pass the input to the default output (headphones!)."""
        if self.sink is not None:
            self.sink.stop()
            self.sink = self.sink_io = None
        if on and self.source is not None:
            self.sink = self._QAudioSink(self._devices.defaultAudioOutput(), self.source.format())
            self.sink.setBufferSize(4096)
            self.sink_io = self.sink.start()

    def _read(self):
        data = bytes(self.io.readAll())
        if not data:
            return
        if self.sink_io is not None:
            self.sink_io.write(data)
        samples = to_float(data, self.fmt_name)
        self.levels.emit(*block_levels(samples))
        if self.writer is not None:
            self.writer.write(samples)

    def record(self, path):
        if self.source is None:
            return False
        self.writer = WavWriter(path, self.rate, self.channels)
        self.started = time.time()
        self.recording.emit(True)
        return True

    def elapsed(self):
        return time.time() - self.started if self.writer is not None else 0.0

    def stop_recording(self):
        """Closes the WAV file. Returns (path, seconds) or None."""
        if self.writer is None:
            return None
        w, self.writer = self.writer, None
        seconds = w.close()
        self.recording.emit(False)
        return w.path, seconds

    def stop(self):
        result = self.stop_recording()
        self.set_monitor(False)
        if self.source is not None:
            self.source.stop()
        self.source = self.io = None
        return result
