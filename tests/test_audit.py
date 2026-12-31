import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import wfdb
import pytest

from afprep.audit import audit, load_subject_map
from afprep.beats import read_reference_beats


def test_local_audit(tmp_path: Path) -> None:
    data = tmp_path / "synthetic"
    data.mkdir()
    wave = np.arange(128, dtype=float).reshape(-1, 1)
    wave[8] = np.nan
    wfdb.wrsamp("01", fs=32, units=["mV"], sig_name=["ECG"], p_signal=wave,
                fmt=["16"], write_dir=str(data))
    wfdb.wrann("01", "atr", sample=np.array([0, 10, 12, 15, 32, 64, 96]),
               symbol=["+", "N", '"', "V", "+", "+", "+"],
               aux_note=["(AFIB", "", "MISSB", "", "(N", "(AFIB", "(AFIB"], write_dir=str(data))

    beats = read_reference_beats(data / "01", through_sample=15)
    assert [beat.sample_index for beat in beats] == [10, 15]
    assert read_reference_beats(data / "01", through_sample=0) == []
    assert [row.reference_beat_type for row in beats] == ["N", "V"]
    assert beats[1].rr_ms == 156.25
    assert read_reference_beats(data / "01", through_sample=10) == beats[:1]
    originals = {path: path.read_bytes() for path in data.iterdir()}
    out = tmp_path / "result"
    cmd = [sys.executable, "-m", "afprep.cli", "audit", str(data), "--out", str(out)]
    subprocess.run(cmd, check=True)
    record, = json.loads((out / "audit.json").read_text())["records"]
    assert record["duration_s"] == 4
    assert record["subject_id"] is None and record["eligible_windows"] is None
    assert record["missing_samples_by_channel"] == [1]
    assert record["candidate_onsets"] == 1
    assert record["rhythm_transitions"][-1]["timestamp_s"] == 2
    assert record["missed_beat_marker_samples"] == [12]
    assert record["annotation_symbols"] == {'"': 1, "+": 4, "N": 1, "V": 1}
    assert (out / "records.csv").is_file() and (out / "report.md").is_file()
    assert subprocess.run(cmd).returncode != 0
    assert originals == {path: path.read_bytes() for path in data.iterdir()}


def test_incomplete_manifest_leaves_no_report(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "RECORDS").write_text("01\n")
    with pytest.raises(FileNotFoundError):
        audit(data, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_subject_map_preserves_record_ids(tmp_path: Path) -> None:
    path = tmp_path / "mapping.csv"
    path.write_text("record_id,subject_id\n01,p1\n02,p1\n")
    assert load_subject_map(path) == {"01": "p1", "02": "p1"}
    with path.open("a") as stream:
        stream.write("01,p2\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_subject_map(path)
