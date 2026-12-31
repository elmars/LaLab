"""Turns whatever a browser records into the one format the service accepts."""

import array
import io
import subprocess
import tempfile
import wave

MAX_BYTES = 4 * 1024 * 1024
MAX_SECONDS = 15
RATE = 16_000
SILENCE = 300  # loudest 20 ms, on a scale up to 32767
CONTAINERS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,ogg,wav"


class AudioError(Exception):
    """This is not a recording."""


def to_wav16k(raw: bytes) -> bytes:
    if not 0 < len(raw) <= MAX_BYTES:
        raise AudioError("empty or too large")
    # A file rather than a pipe, because some recordings carry their index at the end.
    with tempfile.NamedTemporaryFile(prefix="lalab-") as file:
        file.write(raw)
        file.flush()
        command = [
            "ffmpeg", "-nostdin", "-v", "error",
            # Playlists and the like could make ffmpeg open other files or addresses.
            "-protocol_whitelist", "file,pipe", "-format_whitelist", CONTAINERS,
            "-i", file.name, "-map", "0:a:0", "-t", str(MAX_SECONDS),
            "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1",
        ]  # fmt: skip
        try:
            done = subprocess.run(command, capture_output=True, timeout=10, check=True)  # noqa: S603
        except (subprocess.SubprocessError, OSError) as error:
            raise AudioError("cannot be read") from error
    if not done.stdout:
        raise AudioError("no sound track")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(done.stdout)
    return buffer.getvalue()


def _samples(wav: bytes) -> array.array[int]:
    with wave.open(io.BytesIO(wav)) as reader:
        return array.array("h", reader.readframes(reader.getnframes()))


def seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as reader:
        return reader.getnframes() / reader.getframerate()


def is_silent(wav: bytes) -> bool:
    samples, size = _samples(wav), RATE // 50
    windows = (samples[i : i + size] for i in range(0, len(samples), size))
    return max((sum(map(abs, w)) / len(w) for w in windows), default=0) < SILENCE
