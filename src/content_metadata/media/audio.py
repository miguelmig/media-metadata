from __future__ import annotations

import io
import logging
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from av.error import FFmpegError

log = logging.getLogger(__name__)

WHISPER_SAMPLE_RATE = 16000


def load_audio(path: Path, sample_rate: int = WHISPER_SAMPLE_RATE) -> np.ndarray:
    """Decode the first audio stream to mono float32 PCM at ``sample_rate``.

    We decode ourselves rather than via faster-whisper so the PyAV version is not coupled to
    faster-whisper's internal decoder. Corrupt packets are skipped, not fatal: real-world files
    (especially Ogg) often contain a few.
    """
    resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
    chunks: list[np.ndarray] = []
    bad_packets = 0
    with av.open(str(path)) as container:
        stream = container.streams.audio[0]
        for packet in container.demux(stream):
            try:
                frames = packet.decode()
            except FFmpegError:
                bad_packets += 1
                continue
            for frame in frames:
                for out in resampler.resample(frame):  # type: ignore[arg-type]
                    chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if bad_packets:
        log.warning("Skipped %d undecodable audio packet(s) in %s", bad_packets, path.name)
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def encode_mp3(
    samples: np.ndarray, sample_rate: int = WHISPER_SAMPLE_RATE, bitrate: int = 32_000
) -> bytes:
    """Mono float32 PCM -> MP3 bytes. Compact enough to inline in an LLM request (~4 KB/s)."""
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=sample_rate, layout="mono")
        stream.bit_rate = bitrate
        frame_size = 1152
        pcm = np.ascontiguousarray(samples, dtype=np.float32)
        for start in range(0, len(pcm), frame_size):
            chunk = pcm[start : start + frame_size].reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(chunk, format="flt", layout="mono")
            frame.sample_rate = sample_rate
            frame.pts = start
            frame.time_base = Fraction(1, sample_rate)
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()
