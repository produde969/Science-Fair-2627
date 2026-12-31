"""Read-only inventory of a local LTAFDB-format WFDB directory."""

from collections import Counter
import csv
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import wfdb


def inspect_record(base: Path) -> dict:
    """Measure signal missingness and summarize reference annotations."""
    header = wfdb.rdheader(str(base))
    fs = float(header.fs)
    if not math.isfinite(fs) or fs <= 0 or header.sig_len <= 0:
        raise ValueError(f"Invalid time base in {base.name}")
    missing = np.zeros(header.n_sig, dtype=np.int64)
    for start in range(0, header.sig_len, 262144):
        end = min(start + 262144, header.sig_len)
        chunk = wfdb.rdrecord(str(base), sampfrom=start, sampto=end).p_signal
        missing += (~np.isfinite(chunk)).sum(axis=0)

    ann = wfdb.rdann(str(base), "atr")
    transitions = []
    missed_beat_markers = []
    previous = None
    last_sample = -1
    for sample, symbol, note in zip(ann.sample, ann.symbol, ann.aux_note, strict=True):
        index = int(sample)
        if not 0 <= index < header.sig_len or index < last_sample:
            raise ValueError(f"Invalid annotation sample in {base.name}: {index}")
        last_sample = index
        if symbol == '"' and note.strip("\x00 ") == "MISSB":
            missed_beat_markers.append(index)
        if symbol != "+":
            continue
        label = note.strip("\x00 ")
        rhythm = label[1:].strip() if label.startswith("(") else None
        rhythm = rhythm or None
        # Count only an explicit transition from normal rhythm. Initial AF
        # and ambiguous preceding labels do not establish a forecast onset.
        if rhythm != previous:
            transitions.append(dict(sample_index=index, timestamp_s=index / fs,
                                    rhythm=rhythm, candidate_onset=previous == "N" and rhythm == "AFIB"))
        previous = rhythm

    return dict(record_id=base.name, subject_id=None, fs_hz=fs,
                sample_count=header.sig_len, duration_s=header.sig_len / fs,
                channels=header.sig_name, missing_samples_by_channel=missing.tolist(),
                missed_beat_marker_samples=missed_beat_markers,
                annotation_symbols=dict(Counter(ann.symbol)), rhythm_transitions=transitions,
                candidate_onsets=sum(t["candidate_onset"] for t in transitions),
                eligible_windows=None)


def load_subject_map(path: Path) -> dict[str, str]:
    """Read a researcher-verified mapping of local record IDs to pseudonyms."""
    mapping = {}
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"record_id", "subject_id"} <= set(reader.fieldnames or []):
            raise ValueError("Mapping CSV needs record_id and subject_id columns")
        for row in reader:
            record = (row["record_id"] or "").strip()
            subject = (row["subject_id"] or "").strip()
            if not record or not subject or record in mapping:
                raise ValueError(f"Missing or duplicate mapping at row {reader.line_num}")
            mapping[record] = subject
    return mapping


def audit(directory: Path, output: Path, subject_map: Path | None = None) -> None:
    """Publish a complete report in a fresh directory after all records pass."""
    directory = directory.resolve()
    output = output.resolve()
    if output == directory or directory in output.parents or output.exists():
        raise ValueError("Choose a new output directory outside the input directory")
    manifest = directory / "RECORDS"
    if manifest.is_file():
        names = [line.strip() for line in manifest.read_text().splitlines() if line.strip()]
    else:
        names = sorted(path.stem for path in directory.glob("*.hea"))
    if not names or len(set(names)) != len(names):
        raise ValueError("Expected a nonempty inventory of unique record names")
    if any(name in {".", ".."} or Path(name).name != name for name in names):
        raise ValueError("Expected flat LTAFDB record names")
    mapping = load_subject_map(subject_map) if subject_map else {}
    records = [inspect_record(directory / name) for name in names]
    for record in records:
        record["subject_id"] = mapping.get(record["record_id"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "report"
        stage.mkdir()
        payload = dict(adapter="ltafdb", annotation_extension="atr", wfdb_version=wfdb.__version__,
                       subject_mapping_source=str(subject_map.resolve()) if subject_map else None,
                       source_directory=str(directory), records=records)
        (stage / "audit.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
        with (stage / "records.csv").open("w", newline="") as stream:
            fields = ["record_id", "subject_id", "fs_hz", "duration_s", "candidate_onsets", "eligible_windows"]
            writer = csv.DictWriter(stream, fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)
        count = sum(record["candidate_onsets"] for record in records)
        (stage / "report.md").write_text(
            f"# ECG inventory\n\nReviewed {len(records)} local records and found {count} "
            "candidate normal-to-AF transitions. "
            f'Subject mappings supplied for {sum(r["subject_id"] is not None for r in records)} records. '
            "Window eligibility awaits review. Channel missingness counts nonfinite decoded samples.\n")
        stage.rename(output)
