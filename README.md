# afprep

A Python 3.11+ research package for studying whether information retained during RR correction helps forecast atrial fibrillation. For research use only.

## First processing milestone

Read locally supplied LTAFDB records with WFDB. Inventory recording duration, sampling frequency, missing signal, beat symbols, rhythm transitions and candidate AF onsets before selecting experimental windows. Track the dataset version, license and subject mapping source. Leave unknown subjects and unassessed eligibility missing.

## Proposed beat table

| Field | Meaning |
|---|---|
| record_id | Source recording, retained for traceability |
| subject_id | Nullable identifier from a verified mapping |
| sample_index | Zero-based sample position in the source recording |
| timestamp_s | Seconds from record start, derived from sample index and sampling frequency |
| rr_ms | Interval ending at this beat in milliseconds, missing for the first beat |
| source | Reference annotation or automatic detector and its version |
| quality_flag | Documented quality observation, nullable |
| reference_beat_type | Optional original annotation symbol |

Store rhythm transitions separately for outcome construction. Preserve original waveform files. Link correction events to input and output beat indices so insertions and deletions remain traceable. Compute a signed corrected-minus-raw interval only for aligned intervals.

## Development record

Initial scaffold establishes package metadata and a proposed data contract. Dataset access, subject mapping, correction algorithm and window eligibility are pending review.

## Run the local audit

From the repository root, with Python 3.11 or later:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
python -m pytest -q
afprep audit /path/to/local/ltafdb --out reports/audit-001
```

Supply a directory containing WFDB headers, signals and reviewed `.atr` files. If present, the RECORDS manifest defines the inventory. Otherwise the command inventories local headers. Each run needs a fresh output directory outside the input. JSON retains channel-level missingness, all annotation symbol counts and rhythm transitions. CSV gives one summary row per recording. Missing samples here mean nonfinite decoded values. Flatlines and noise need separate quality criteria.

The audit uses a conservative candidate definition of an explicit normal-to-AF rhythm change. An initial AF label cannot establish a new onset. A candidate does not establish sufficient preceding observation, minimum episode duration or eligible follow-up. Unknown subject IDs and pending eligibility remain null. The audit performs no model fitting.

The intended source is [PhysioNet LTAFDB version 1.0.0](https://physionet.org/content/ltafdb/1.0.0/), distributed under the Open Data Commons Attribution License v1.0. The database credits George Moody and Steven Swiryn and requests attribution to MEDICALgorithmics for the reviewed atr annotations. Local input provenance must be verified by the researcher.

## Student review

AI-assisted implementation authorized by the student. This increment adds the local audit reader, command and synthetic integration tests. Review the inventory and subject mapping before choosing eligibility criteria, prediction horizons, window lengths, correction baseline or patient splits.

For already identified beats, `afprep.beats.extract_rr` accepts strictly increasing integer sample positions, the measured sampling frequency in Hz, recording ID and detector or annotation source. It returns immutable beat rows with timestamps in seconds and intervals in milliseconds. Supply beat positions only. Rhythm markers and artifact annotations are separate observations.

To extract reference RR intervals for a local recording through an inclusive sample cutoff:

```python
from pathlib import Path
from afprep.beats import read_reference_beats

beats = read_reference_beats(Path("data/ltafdb/00"), through_sample=1280)
for beat in beats[:3]:
    print(beat.sample_index, beat.timestamp_s, beat.rr_ms)
```

This reference mode uses retrospectively reviewed annotations. Treat it as an idealized input when designing the later automatic-detection comparison.

An optional `--subject-map mapping.csv` supplies researcher-verified pseudonymous mappings with columns `record_id,subject_id`. Preserve leading zeros in record IDs. Unmapped records retain a missing subject ID. Keep this file alongside the local data.

The reference adapter accepts the four observed beat codes listed in the [LTAFDB beat table](https://physionet.org/content/ltafdb/1.0.0/tables.shtml). It preserves the original beat code on each row. The audit records MISSB comment positions separately because these mark expected beats that were unobserved.
