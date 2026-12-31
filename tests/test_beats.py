import pytest

from afprep.beats import extract_rr


def test_rr_ends_at_current_beat():
    samples = [10, 110, 170, 310]
    args = dict(fs_hz=100, record_id="fixture", source="synthetic")
    rows = extract_rr(samples, **args)
    assert [row.rr_ms for row in rows] == [None, 1000, 600, 1400]
    assert rows[-1].timestamp_s == 3.1
    assert rows == extract_rr([*samples, 510], **args)[:-1]
    assert samples == [10, 110, 170, 310]


@pytest.mark.parametrize("samples,fs", [([10, 10], 128), ([-1], 128), ([0], 0), ([0], float("nan"))])
def test_invalid_time_base(samples, fs):
    with pytest.raises(ValueError):
        extract_rr(samples, fs_hz=fs, record_id="fixture", source="synthetic")
