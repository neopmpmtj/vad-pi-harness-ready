"""Open the microphone and transcribe each phrase after silence."""

import signal
import sys
from dataclasses import dataclass

import numpy as np

from jev import classify
from jev.config import Config as JevConfig
from jev.warn_log import append_warning
from phrase_match import found
from record import Recorder
from transcribe import transcribe

from .onset import OnsetDetector
from .settings import Settings
from .voice import frame_rms, is_voiced

_log_warned = False


@dataclass(frozen=True)
class PhraseResult:
    """One finished phrase. The printed lines are driven from this value.

    skip is "short", "empty", or "transcribe" when the phrase stops early.
    sentence is the failure line for a transcription or classifier error.
    answer and confidence are set only when the single-request check ran.
    """

    count: int
    text: str | None = None
    matches: tuple[str, ...] = ()
    answer: str | None = None
    confidence: float | None = None
    skip: str | None = None
    sentence: str | None = None


def _request_stop(signum, frame) -> None:
    raise KeyboardInterrupt


def mic_frames(sample_rate: int, hop: int):
    import sounddevice as sd

    print("Listening on the default microphone. Ctrl+C to stop.")
    print("Stay quiet for a moment while the room noise is measured.")
    with sd.InputStream(
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
        blocksize=hop,
    ) as stream:
        while True:
            data = stream.read(hop)[0]
            yield np.asarray(data, dtype=np.float32).reshape(-1)


def main(settings: Settings) -> None:
    signal.signal(signal.SIGTERM, _request_stop)
    hop = int(settings.sample_rate * settings.hop_s)
    frame_n = int(settings.sample_rate * settings.frame_s)
    calibrate_frames = int(round(settings.calibration_s / settings.hop_s))
    buffer = np.zeros(frame_n, dtype=np.float32)
    filled = 0
    levels: list[float] = []
    detector = OnsetDetector(
        settings.consecutive,
        settings.release_consecutive,
        settings.gap_frames,
    )
    recorder = Recorder(settings.sample_rate)
    ready = False
    count = 0
    listening_for_voice = True
    silence_s = 0.0
    after_start_n = 0
    silence_n = 0
    gate = _load_gate()
    tracking = gate is not None and gate.active
    try:
        for block in mic_frames(settings.sample_rate, hop):
            buffer = np.roll(buffer, -hop)
            buffer[-hop:] = block
            filled += hop
            if filled < frame_n:
                continue
            level = frame_rms(buffer)
            if not ready:
                levels.append(level)
                if len(levels) < calibrate_frames:
                    continue
                noise = float(np.median(levels))
                level_floor = max(noise * settings.noise_multiplier, settings.min_level)
                ready = True
                print(f"Ready. Room level {noise:.4f}.")
                continue
            recorder.write(block)
            voiced = is_voiced(buffer, settings.sample_rate, level_floor, settings)
            if listening_for_voice:
                if detector.update(voiced):
                    count += 1
                    recorder.start()
                    listening_for_voice = False
                    silence_s = 0.0
                    after_start_n = 0
                    silence_n = 0
                continue
            if tracking:
                after_start_n += int(block.size)
            if voiced:
                silence_s = 0.0
                silence_n = 0
                continue
            silence_s += settings.hop_s
            if tracking:
                silence_n += int(block.size)
            if silence_s < settings.silence_s:
                continue
            content_s = None
            if tracking:
                content_s = (after_start_n - silence_n) / settings.sample_rate
            _phrase(recorder, settings.sample_rate, count, content_s, gate)
            listening_for_voice = True
            silence_s = 0.0
            after_start_n = 0
            silence_n = 0
            detector.reset()
    except KeyboardInterrupt:
        print("\nStopping...")


def _load_gate():
    try:
        from short_clip_gate import load_gate

        return load_gate()
    except Exception as exc:
        print(
            f"WARNING: short-clip gate unavailable ({exc}); transcription unchanged",
            file=sys.stderr,
        )
        return None


def _blank(text: str | None) -> bool:
    return text is None or not str(text).strip()


def _line(text: str) -> None:
    print(text, flush=True)


def _phrase(
    recorder: Recorder,
    sample_rate: int,
    count: int,
    content_s: float | None,
    gate,
) -> PhraseResult | None:
    """Own one phrase after silence: build the result, then print it."""
    audio = recorder.finish()
    if audio is None:
        return None
    result = _result(audio, sample_rate, count, content_s, gate)
    _print_result(result)
    _commit(result, gate, content_s, audio, sample_rate)
    return result


def _result(audio, sample_rate: int, count: int, content_s: float | None, gate) -> PhraseResult:
    active = gate is not None and gate.active
    if active and gate.rejects(content_s):
        return PhraseResult(count=count, skip="short")
    try:
        text = transcribe(audio, sample_rate)
    except Exception as exc:
        return PhraseResult(count=count, skip="transcribe", sentence=str(exc))
    if active and _blank(text):
        return PhraseResult(count=count, skip="empty")
    matches = tuple(found(text))
    if matches:
        return PhraseResult(count=count, text=text, matches=matches)
    answer, confidence, sentence = _decision(text)
    return PhraseResult(
        count=count,
        text=text,
        answer=answer,
        confidence=confidence,
        sentence=sentence,
    )


def _decision(text: str) -> tuple[str | None, float | None, str | None]:
    """Return the classifier answer, its confidence, or the failure sentence."""
    if _blank(text) or not JevConfig().listener_enabled:
        return None, None, None
    try:
        decision = classify(text)
    except RuntimeError as exc:
        return None, None, str(exc)
    return decision.answer, decision.confidence, None


def _print_result(result: PhraseResult) -> None:
    if result.skip == "short":
        _line(f"[{result.count}] No text detected")
        return
    if result.skip == "transcribe":
        _line(result.sentence or "")
        return
    if result.skip == "empty":
        _line(f"[{result.count}] Empty transcript")
        return
    _line(f"[{result.count}] {result.text}")
    _print_matches(result.matches)
    if result.matches:
        return
    if result.sentence is not None:
        _line(result.sentence)
        return
    if result.answer is None:
        return
    _line(result.answer)
    _line(f"confidence {result.confidence:.2f}")


def _commit(result: PhraseResult, gate, content_s: float | None, audio, sample_rate: int) -> None:
    """Write the gate row and the classifier warning after the lines are printed."""
    active = gate is not None and gate.active
    if result.skip == "short":
        gate.note("short", result.count, content_s, audio, sample_rate)
        return
    if result.skip == "empty":
        gate.note("empty", result.count, content_s, audio, sample_rate)
        return
    if result.skip == "transcribe":
        return
    if result.sentence is not None:
        _note_warning(result.count, result.sentence)
    if active:
        gate.note("sent", result.count, content_s, audio, sample_rate)


def _note_warning(count: int, sentence: str) -> None:
    global _log_warned
    try:
        append_warning(count, sentence)
    except Exception as exc:
        if _log_warned:
            return
        _log_warned = True
        print(f"WARNING: jev warning log unavailable ({exc})", file=sys.stderr)


def _print_matches(matches: tuple[str, ...]) -> None:
    if len(matches) == 1:
        _line(matches[0])
        return
    if len(matches) > 1:
        print(list(matches), flush=True)


if __name__ == "__main__":
    main(Settings())
