import json
from pathlib import Path
from runpy import run_path

import pytest


DZ03 = run_path(str(Path(__file__).with_name("dz03-log-anomalies-starter.py")))


@pytest.mark.parametrize(("timestamps", "seconds"), [
    (["1.5", "1.5", "3"], [1.5, 1.5, 3.0]),
    (["2026-03-01T08:00:00", "2026-03-01T08:00:00", "2026-03-01T08:00:01.500000"],
     [0.0, 0.0, 1.5]),
])
def test_log_timestamps(tmp_path, timestamps, seconds):
    log = tmp_path / "log.csv"
    log.write_text("timestamp;process;event_type;details\n"
                   + "".join(f"{stamp};p;e;сообщение\n" for stamp in timestamps),
                   encoding="utf-8")
    assert DZ03["parse_log"](str(log)) == [(t, "p", "e", "сообщение") for t in seconds]


def test_rejects_unsorted_log(tmp_path):
    log = tmp_path / "log.csv"
    log.write_text("timestamp;process;event_type;details\n2;p;e;x\n1;p;e;y\n")
    with pytest.raises(ValueError, match="строка 3"):
        DZ03["parse_log"](str(log))


def test_burst_boundary_equal_times_and_other_event():
    rows = [(0.0, "p", "x", ""), (0.0, "q", "x", ""), (1.0, "p", "y", ""),
            (9.0, "p", "x", ""), (10.0, "p", "x", "")]
    windows = DZ03["burst_windows"](rows, "x", 10.0, 2)
    assert windows == [(0.0, 10.0, 3), (0.0, 10.0, 3)]
    assert DZ03["burst_positions"](rows, {"x": windows}) == {0, 1, 3}


def test_detects_only_complete_sequence_from_same_process():
    signature = DZ03["SEQUENCES"][0]
    rows = [(float(i), "p", event, text)
            for i, (event, text) in enumerate(signature["steps"])]
    assert DZ03["find_sequences"](rows) == [(signature["name"], list(range(len(rows))))]
    assert DZ03["find_sequences"](rows[:-1]) == []
    timestamp, _, event, text = rows[-1]
    rows[-1] = (timestamp, "other", event, text)
    assert DZ03["find_sequences"](rows) == []


def test_loads_bursts_as_inclusive_ranges(tmp_path):
    path = tmp_path / "answers.json"
    answers = {"bursts": [{"start_index": 1, "end_index": 3}], "signatures": [{"indices": [8, 9]}]}
    path.write_text(json.dumps(answers), encoding="utf-8")
    assert DZ03["load_answer_positions"](str(path)) == {1, 2, 3, 8, 9}
