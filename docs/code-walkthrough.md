# How AFPrep processes an ECG recording

**Science fair code walkthrough · afprep 0.1.0 · AI-assisted development**

The project asks whether preserving information about irregular beats during RR correction helps forecast atrial fibrillation (AF). The current library supplies two building blocks for that experiment. The **audit** describes what each recording contains and when its reviewed rhythm label changes. The **beat reader** uses previously identified beats to calculate the elapsed time between them. You can run either independently. Running the audit does not automatically export a beat table.

## 1. What goes into the code?

Imagine two synchronized lists. The first is a sequence of voltage measurements from the ECG leads. The second describes events at particular positions in that sequence. A **sample index** is a zero-based position. A **sampling frequency** of 32 Hz means the device recorded 32 positions per second. An **annotation** associates a symbol and sometimes a text note with a position. Some annotations mark a beat, some mark a rhythm change, and some are comments. Treating every annotation as a beat would produce incorrect intervals.

| Local input | How the library uses it |
|---|---|
| WFDB header, e.g. `01.hea` | Reads recording length, sampling frequency, channel information and the signal-file reference. The Python API takes the common base path, e.g. `data/01`. |
| Signal file named by the header | The audit reads decoded voltage values to count missing samples per channel. |
| Reviewed annotations, e.g. `01.atr` | Both paths read this file. The audit examines symbols and rhythm notes. The beat reader selects observed beat symbols. |
| Optional `RECORDS` file | Specifies which recording names the audit should process. |
| Optional subject-mapping CSV | Supplies a researcher-verified link from a recording ID to a pseudonymous subject ID. Several recordings can belong to one subject. |

## 2. How the audit works

Follow the command from [cli.py](../src/afprep/cli.py) into [audit.py](../src/afprep/audit.py).

1. **Parse the command.** Installing the package creates the command `afprep`. Its entry function, `main()`, accepts the `audit` subcommand, input directory, required `--out` path and optional `--subject-map`. It calls `audit()`. An invalid value or file-access error produces an error message and a nonzero exit code. A successful run prints the report location.
2. **Select recordings.** `audit()` resolves the input and output paths and requires a fresh output directory outside the data directory. It reads record names from `RECORDS` if present. Otherwise it sorts the names of the local header files. It rejects an empty inventory, duplicates and entries that would direct it into another directory. Without a manifest, coverage is limited to the headers present.
3. **Read subject IDs when supplied.** `load_subject_map()` reads the columns `record_id` and `subject_id` as text, preserving IDs such as `01`. It strips surrounding spaces and rejects blank identifiers and duplicate recording keys. It accepts repeated subject IDs. The researcher verifies the mapping's origin. The code checks its structure and leaves unmatched subjects unknown.
4. **Measure the recording.** For each base path, `inspect_record()` reads the header and checks that the sample rate is finite and positive and that the recording contains samples. Duration in seconds equals sample count divided by sample rate. WFDB decodes the signal in blocks of up to 262,144 sample positions, limiting the amount of waveform data held at once. NumPy counts NaN and infinite values separately for each channel. A finite flatline or noisy segment can still have a missing count of zero.
5. **Read the annotations in time order.** The function pairs each sample position with its symbol and auxiliary note. It checks that positions stay within the record and never go backward. Several annotations can share one position. It counts every symbol, saves the positions of comment annotations marked `MISSB`, and reads rhythm labels from `+` annotations with a parenthesized-prefix note such as `(AFIB`. An empty or malformed rhythm note sets the current rhythm to unknown.
6. **Identify candidate onsets.** The code remembers the preceding rhythm label. On a change, it saves the sample index, time in seconds, new rhythm and a candidate flag. The flag is true only for an explicit change from `N` to `AFIB`. Starting the recording in AF, repeating the AF label or entering AF from another rhythm contributes zero candidates under this rule. The count therefore depends on this study choice. It does not establish that an episode meets a minimum duration or has enough preceding ECG for prediction.
7. **Write the inventory.** After all records have been inspected, the code writes three files in a temporary location, then renames the completed directory to the requested output. A missing file during inspection cannot leave an apparently complete report. The JSON includes the WFDB version, local source directory, subject-map path if supplied, and detailed per-record measurements. The CSV gives recording ID, subject ID, frequency, duration, candidate count and eligible-window count. The Markdown report summarizes totals. Eligibility is currently unassessed, represented as JSON `null` and an empty CSV field. Zero would imply that eligibility had been evaluated.

## 3. How the library calculates RR intervals

An RR interval measures elapsed time between successive identified beats. [beats.py](../src/afprep/beats.py) provides two ways to obtain the same row structure.

- **Already have beat positions?** Call `extract_rr()`. It checks the sampling frequency and requires nonnegative, strictly increasing integer positions. A duplicate would create a zero-length interval. For each position it calculates seconds from record start. Once it has seen a previous beat, it subtracts the two positions, converts the difference to milliseconds and attaches the interval to the **later** beat.
- **Have a local LTAFDB recording?** Call `read_reference_beats()`. It reads the header, checks that the requested cutoff is inside the record and selects reviewed beat symbols `N`, `V`, `A` and `Q` at or before that sample. It passes their positions to `extract_rr()`, labels the source `reference_atr` and copies each original symbol to its result row. The reader uses annotations prepared in advance. A real-time beat detector would have to locate beats from the available waveform itself.

**Worked example.** At 100 Hz each sample step lasts 10 milliseconds. The unit test uses these four synthetic positions:

| Sample | Time from start (s) | Calculation | RR ending here (ms) |
|---:|---:|---|---:|
| 10 | 0.10 | First observed beat | Missing |
| 110 | 1.10 | (110 − 10) × 10 | 1000 |
| 170 | 1.70 | (170 − 110) × 10 | 600 |
| 310 | 3.10 | (310 − 170) × 10 | 1400 |

Adding a later beat cannot change those four values because each difference uses only the current and previous positions. The short and long intervals remain visible. The function makes no inference about what caused them.

Each result is a frozen Python `Beat` object. It holds `record_id`, optional `subject_id`, `sample_index`, `timestamp_s`, `rr_ms`, `source`, optional `reference_beat_type` and optional `quality_flag`. Freezing protects the fields of each row from reassignment. The caller receives a list. The current functions leave quality unknown. Keeping the recording and sample index allows a researcher to trace a value back to its origin.

## 4. Trace one recording through both paths

The integration test writes a **synthetic four-second recording** with 128 samples at 32 Hz. The voltage values form a numerical ramp with one missing sample. This simple construction makes the expected audit results easy to check by hand.

| Sample | Synthetic annotation | Effect |
|---:|---|---|
| 0 | Rhythm becomes AF | The audit records the initial state. There is no observed transition into AF here. |
| 10 | Beat labeled N | First reference beat. RR is missing. |
| 12 | Comment MISSB | The audit records an expected but unobserved beat marker. It contributes no beat to the RR calculation. |
| 15 | Beat labeled V | The second RR is (15 − 10) × 1000 / 32 = **156.25 ms**. |
| 32 | Rhythm becomes normal | The audit records the change at 1 second. |
| 64 | Rhythm becomes AF | The audit counts one candidate onset at 2 seconds. |
| 96 | AF label repeated | The audit counts the symbol. The rhythm has stayed the same. |

With a prediction cutoff at sample 15, the beat reader returns two rows. The transition at 64 appears in the full-record audit. That distinction matters when building future experiments: the onset is available to a researcher constructing an outcome label, while a prediction made at sample 15 must use only information available by sample 15.

## 5. What the eight automated tests check

| Test | Evidence |
|---|---|
| `test_rr_ends_at_current_beat` | Checks the four hand-calculated RR values, final timestamp, unchanged input list, and unchanged earlier rows after appending a beat. |
| `test_invalid_time_base` (four cases) | Separately checks rejection of a duplicate position, negative position, zero sampling rate and NaN sampling rate. Pytest counts each case. |
| `test_local_audit` | Writes real WFDB-format files containing synthetic values. Checks cutoff behavior, original beat codes, RR, duration, missingness, symbol counts, onset time, output files, refusal to overwrite the report, and byte-for-byte preservation of the audit inputs. |
| `test_incomplete_manifest_leaves_no_report` | Lists a recording whose files are absent, checks for the expected failure and verifies that no output report was published. |
| `test_subject_map_preserves_record_ids` | Checks leading zeros, two records mapped to one subject, and rejection of a conflicting second entry for a record. |

Local verification during preparation of this guide produced **8 passed and 9 dependency deprecation warnings**. The warnings came from WFDB calling pandas APIs. Record your Colab results separately because its package versions may differ. These tests exercise software behavior on known inputs. Forecast accuracy, robustness to real artifacts and performance on unseen patients remain open research questions. [Audit tests](../tests/test_audit.py) · [RR tests](../tests/test_beats.py)

## 6. Reproduce the checks in Google Colab

Start with a copy of this project accessible to your notebook. The example assumes its root is `/content/Science-Fair-2627`. Adjust the first line to match your copy. Run each block in its own cell.

```python
%cd /content/Science-Fair-2627
%pip install -e . pytest
```

The editable install makes the package under `src/` importable. Record the environment and run the tests with the notebook's Python interpreter:

```python
import sys
import subprocess
from importlib.metadata import version

print(sys.version)
for package in ("afprep", "wfdb", "numpy", "pandas", "pytest"):
    print(package, version(package))
subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
```

Then run the worked example. Compare each printed row to the table in section 3:

```python
from afprep.beats import extract_rr

rows = extract_rr([10, 110, 170, 310], fs_hz=100,
                  record_id="example", source="synthetic")
for row in rows:
    print(row.sample_index, row.timestamp_s, row.rr_ms)
```

When you have local research data in the runtime, use the following cell with your actual paths. Choose a fresh report directory for each run. The synthetic tests above work without a dataset download.

```python
from pathlib import Path
from afprep.audit import audit

audit(Path("/content/data/ltafdb"), Path("/content/reports/audit-001"))
print(Path("/content/reports/audit-001/report.md").read_text())
```

## 7. Which parts belong to this project?

[pyproject.toml](../pyproject.toml) declares version 0.1.0, Python 3.11 or newer, the NumPy and WFDB dependencies, the setuptools build system, and how the installed command finds `main()`. [The package initializer](../src/afprep/__init__.py) supplies a description. [requirements-tested.txt](../requirements-tested.txt) records pinned versions from the local test environment. The editable-install example resolves compatible dependencies in the active runtime. [The ignore file](../.gitignore) lists raw data, reports and environment files for Git to skip when they are untracked. The [README](../README.md) documents setup and usage.

For your fair development log, credit Codex with AI-assisted implementation of the package scaffold, audit, RR extraction and synthetic tests, and preparation of this walkthrough. WFDB supplies signal and annotation readers and the test-file writers. NumPy supplies array operations. Pytest runs the checks. The project's own code defines the inventory, candidate-onset rule, beat selection, RR rows and test expectations. Record the date, code revision if available, cells you personally ran, results you observed and any changes or interpretations you made. The planned correction algorithm, preserved-event representation, patient splits, model training and forecasting comparisons are later research milestones.
