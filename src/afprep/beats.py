"""RR extraction from an ordered stream of previously identified beats."""
from collections.abc import Iterable
from dataclasses import dataclass, replace
from math import isfinite
from operator import index
from pathlib import Path


@dataclass(frozen=True)
class Beat:
    record_id: str
    subject_id: str | None
    sample_index: int
    timestamp_s: float
    rr_ms: float | None
    source: str
    reference_beat_type: str | None = None
    quality_flag: str | None = None


def extract_rr(samples: Iterable[int], *, fs_hz: float, record_id: str,
               source: str, subject_id: str | None = None) -> list[Beat]:
    """Convert beat locations to RR intervals ending at each beat."""
    if not isfinite(fs_hz) or fs_hz <= 0:
        raise ValueError("Sampling frequency must be finite and positive")
    previous = None
    rows = []
    for value in samples:
        sample = index(value)
        if sample < 0 or (previous is not None and sample <= previous):
            raise ValueError("Beat samples must be nonnegative and strictly increasing")
        interval = None if previous is None else (sample - previous) * 1000 / fs_hz
        rows.append(Beat(record_id, subject_id, sample, sample / fs_hz, interval, source))
        previous = sample
    return rows


def read_reference_beats(base: Path, *, through_sample: int, subject_id: str | None = None) -> list[Beat]:
    """Read reviewed beat annotations up to an inclusive prediction cutoff."""
    import wfdb

    path = Path(base)
    header = wfdb.rdheader(str(path))
    if not 0 <= through_sample < header.sig_len:
        raise ValueError("Cutoff must be within the recording")
    # Observed beat types in the LTAFDB reference table. MISSB is a comment.
    beat_symbols = {"N", "V", "A", "Q"}
    ann = wfdb.rdann(str(path), "atr", sampto=max(1, through_sample))
    observed = [(sample, symbol) for sample, symbol in zip(ann.sample, ann.symbol, strict=True)
                if sample <= through_sample and symbol in beat_symbols]
    rows = extract_rr((sample for sample, _ in observed), fs_hz=header.fs,
                      record_id=path.name, subject_id=subject_id, source="reference_atr")
    return [replace(row, reference_beat_type=symbol)
            for row, (_, symbol) in zip(rows, observed, strict=True)]
