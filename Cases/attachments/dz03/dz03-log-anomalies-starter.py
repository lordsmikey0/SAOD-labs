#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 3. Обнаружение аномалий в синтетических журналах ОС.

Из корня репозитория: python scripts/generate_data.py --variant N --only logs
Запуск: python dz03-log-anomalies-starter.py --variant N --log журнал.csv
Для итоговой оценки: --answers logs_answers.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from runpy import run_path

# Запись журнала: (timestamp, process, event_type, details)
Record = tuple[float, str, str, str]

WINDOW = 10.0  # ширина скользящего окна, секунд (фиксирована КИМ-03)

# ---------------------------------------------------------------------------
# 1. Хеш-таблица с цепочечным хешированием (переносится из ЛР 8)
# ---------------------------------------------------------------------------


ROOT = Path(__file__).resolve().parents[3]
LABS = ROOT / "M4-search-and-hashing" / "attachments"
LAB07 = run_path(str(LABS / "lab07" / "lab07-substring-search-starter.py"))
LAB08 = run_path(str(LABS / "lab08" / "lab08-hash-table-starter.py"))
GENERATOR = run_path(str(ROOT / "scripts" / "generate_data.py"))
DEFAULT_EVENT_TYPES = GENERATOR["_BURST_TYPES"]
SEQUENCES = GENERATOR["SIGNATURES"]
DEFAULT_THRESHOLD = 20
expect = LAB08["expect"]


def _hash_key(key: object, capacity: int) -> int:
    if isinstance(key, tuple) and all(isinstance(part, str) for part in key):
        return LAB08["poly_hash"](repr(key), capacity)
    return hash(key) % capacity


class HashTable(LAB08["HashTable"]):
    """Таблица ЛР 8 с адаптером ключей (процесс, тип события)."""

    def __init__(self, capacity: int = 8) -> None:
        if capacity <= 0:
            raise ValueError("Ёмкость должна быть положительной")
        super().__init__(capacity=capacity, hash_fn=_hash_key)

    @property
    def capacity(self) -> int:
        return len(self.buckets)

    @property
    def size(self) -> int:
        return len(self)

    @property
    def buckets(self) -> list[list[tuple[object, object]]]:
        return self._buckets

    def _index(self, key: object) -> int:
        return self._bucket_index(key)

    def items(self) -> list[tuple[object, object]]:
        """Все пары из цепочек, в том числе для независимой сверки с Counter."""
        return [pair for bucket in self.buckets for pair in bucket]


# ---------------------------------------------------------------------------
# 2. Этапы детектора аномалий
# ---------------------------------------------------------------------------


def parse_log(path: str) -> list[Record]:
    """Читает секунды или ISO-время и проверяет порядок событий."""
    records: list[Record] = []
    iso_start = None
    numeric = None
    with Path(path).open(encoding="utf-8-sig") as file:
        if file.readline().strip() != "timestamp;process;event_type;details":
            raise ValueError("Ожидается заголовок timestamp;process;event_type;details")
        for line_num, line in enumerate(file, start=2):
            try:
                stamp, process, event_type, details = line.rstrip("\r\n").split(";", 3)
                if numeric is None:
                    try:
                        float(stamp)
                    except ValueError:
                        numeric = False
                    else:
                        numeric = True
                if numeric:
                    timestamp = float(stamp)
                else:
                    date = datetime.fromisoformat(stamp)
                    if iso_start is None:
                        iso_start = date
                    timestamp = (date - iso_start).total_seconds()
                if not math.isfinite(timestamp) or (records and timestamp < records[-1][0]):
                    raise ValueError("ожидается конечное время в неубывающем порядке")
            except (TypeError, ValueError) as error:
                raise ValueError(f"{path}, строка {line_num}: {error}") from error
            records.append((timestamp, process, event_type, details))
    return records


def event_frequencies(records: list[Record]) -> HashTable:
    """Частоты пар (process, event_type) на хеш-таблице ЛР 8."""
    table = HashTable()
    for _, process, event_type, _ in records:
        key = (process, event_type)
        table.put(key, table.get(key, 0) + 1)
    return table


def burst_windows(records: list[Record], event_type: str,
                  window: float, threshold: int) -> list[tuple[float, float, int]]:
    """Окна [t, t + window) с числом событий нужного типа больше порога."""
    if not math.isfinite(window) or window <= 0 or threshold < 0:
        raise ValueError("Ширина окна должна быть положительной, порог — неотрицательным")
    times = [t for t, _, event, _ in records if event == event_type]
    left = right = 0
    result = []
    for start in times:
        end = start + window
        # Все строки с равным timestamp принадлежат каждому окну с этим началом.
        while times[left] < start:
            left += 1
        while right < len(times) and times[right] < end:
            right += 1
        count = right - left
        if count > threshold:
            result.append((start, end, count))
    return result


def find_all(text: str, pattern: str) -> list[int]:
    """КМП из ЛР 7, включая перекрытия. Пустая сигнатура игнорируется."""
    return LAB07["kmp_search"](text, pattern)[0]


def find_signatures(records: list[Record],
                    signatures: list[str]) -> list[tuple[int, str, int]]:
    """Вхождения (номер строки с нуля, сигнатура, позиция в details)."""
    return [(line, signature, offset)
            for line, (_, _, _, details) in enumerate(records)
            for signature in signatures
            for offset in find_all(details, signature)]


def find_sequences(records: list[Record]) -> list[tuple[str, list[int]]]:
    """Завершённые цепочки из публичной спецификации генератора."""
    result = []
    for start, (_, process, event_type, _) in enumerate(records):
        for signature in SEQUENCES:
            steps = signature["steps"]
            if event_type != steps[0][0] or start + len(steps) > len(records):
                continue
            indices = list(range(start, start + len(steps)))
            for index, (expected_type, fragment) in zip(indices, steps):
                _, actual_process, actual_type, details = records[index]
                if (process != actual_process or expected_type != actual_type
                        or not find_all(details, fragment)):
                    break
            else:
                result.append((signature["name"], indices))
    return result


def _answer_groups(path: str) -> dict[str, set[int]]:
    answers = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        "bursts": {i for burst in answers["bursts"]
                   for i in range(burst["start_index"], burst["end_index"] + 1)},
        "signatures": {i for signature in answers["signatures"] for i in signature["indices"]},
    }


def load_answer_positions(path: str) -> set[int]:
    """Номера строк с внедрениями из JSON генератора."""
    return set.union(*_answer_groups(path).values())


def detector_metrics(found_lines: set[int],
                     answer_lines: set[int]) -> tuple[float, float]:
    """Precision и recall с нулём при пустом знаменателе."""
    tp = len(found_lines & answer_lines)
    return (tp / len(found_lines) if found_lines else 0.0,
            tp / len(answer_lines) if answer_lines else 0.0)


# ---------------------------------------------------------------------------
# 3. Наивные эталоны для сверки (шаг 3 методики верификации)
# ---------------------------------------------------------------------------


def _naive_substring_positions(text: str, pattern: str) -> list[int]:
    """Эталон для поиска сигнатур: все вхождения через str.find (с перекрытиями)."""
    if not pattern:
        return []
    positions: list[int] = []
    start = 0
    while True:
        i = text.find(pattern, start)
        if i == -1:
            return positions
        positions.append(i)
        start = i + 1


def _naive_burst_windows(records: list[Record], event_type: str,
                         window: float, threshold: int) -> list[tuple[float, float, int]]:
    """Наивный эталон окон: двойной цикл O(k²) — только для сверки на малых данных."""
    times = [t for (t, _p, e, _d) in records if e == event_type]
    result: list[tuple[float, float, int]] = []
    for t0 in times:
        cnt = sum(1 for t in times if t0 <= t < t0 + window)
        if cnt > threshold:
            result.append((t0, t0 + window, cnt))
    return result


# ---------------------------------------------------------------------------
# 4. Репрезентативные тесты и инварианты (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Инварианты таблицы и сравнение трёх этапов с независимыми эталонами."""
    table = HashTable()
    expect(table.get(("p", "e")) is None, "чтение отсутствующего ключа")
    rng = random.Random(0)
    reference = {}
    for _ in range(500):
        key = (f"proc{rng.randrange(10)}", f"ev{rng.randrange(5)}")
        value = rng.randrange(100)
        table.put(key, value)
        reference[key] = value
    expect(table.capacity > 8, "расширение таблицы")
    expect(table.size == len(table.items()) == len(reference), "число ключей")
    expect(dict(table.items()) == reference, "500 обновлений против dict")
    expect(all(table._index(k) == i for i, bucket in enumerate(table.buckets)
               for k, _ in bucket), "каждый ключ в своём бакете")

    for _ in range(100):
        records = [(float(t), f"p{rng.randrange(4)}", rng.choice(("x", "y")), "абаба")
                   for t in sorted(rng.randrange(50) for _ in range(rng.randrange(40)))]
        expect(dict(event_frequencies(records).items())
               == Counter((p, e) for _, p, e, _ in records), "частоты против Counter")
        threshold = rng.randrange(6)
        expect(burst_windows(records, "x", WINDOW, threshold)
               == _naive_burst_windows(records, "x", WINDOW, threshold),
               "окна против квадратичного эталона")
    expect(event_frequencies([]).items() == [], "частоты пустого журнала")
    expect(burst_windows([], "x", WINDOW, 0) == [], "окна пустого журнала")
    expect(find_signatures([(0.0, "p", "e", "абаба")], ["аба"])
           == [(0, "аба", 0), (0, "аба", 2)], "перекрывающиеся вхождения")
    for _ in range(300):
        text = "".join(rng.choices("абc", k=rng.randrange(40)))
        pattern = "".join(rng.choices("абc", k=rng.randrange(7)))
        expect(find_all(text, pattern) == _naive_substring_positions(text, pattern),
               f"КМП против str.find: {text!r}, {pattern!r}")
    expect(detector_metrics({1, 2, 3}, {2, 3, 4}) == (2 / 3, 2 / 3), "общие строки")
    expect(detector_metrics(set(), {1}) == (0.0, 0.0), "метрики пустого ответа")
    print("self_check: OK (500 обновлений, 100 журналов, 300 пар строк)")
# ---------------------------------------------------------------------------
# 5. Бенчмарк этапов детектора (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

REPEATS = 5


def bench(fn, *args) -> float:
    """Медиана времени выполнения fn(*args) по REPEATS запускам, с прогревом."""
    fn(*args)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        fn(*args)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def _windows_by_type(records: list[Record], event_types: tuple[str, ...],
                     threshold: int) -> dict[str, list[tuple[float, float, int]]]:
    return {event_type: burst_windows(records, event_type, WINDOW, threshold)
            for event_type in event_types}


def burst_positions(records: list[Record], windows: dict) -> set[int]:
    """Строки нужного типа в объединении окон, без повторного обхода перекрытий."""
    cursors = dict.fromkeys(windows, 0)
    found = set()
    for index, (time_s, _, event_type, _) in enumerate(records):
        if event_type not in windows:
            continue
        intervals = windows[event_type]
        cursor = cursors[event_type]
        while cursor < len(intervals) and intervals[cursor][1] <= time_s:
            cursor += 1
        cursors[event_type] = cursor
        if cursor < len(intervals) and intervals[cursor][0] <= time_s:
            found.add(index)
    return found


def run_benchmarks(records: list[Record], event_types: tuple[str, ...] = DEFAULT_EVENT_TYPES,
                   threshold: int = DEFAULT_THRESHOLD, signatures: list[str] | None = None,
                   out_dir: Path | None = None) -> None:
    """Измеряет частоты, окна и сигнатуры на префиксах одного журнала."""
    signature_search = find_sequences if signatures is None else (
        lambda prefix: find_signatures(prefix, signatures))
    sizes = [n for n in (1_000, 3_000, 10_000, 30_000) if n < len(records)]
    if records:
        sizes.append(len(records))
    rows = []
    for n in sizes:
        prefix = records[:n]
        row = dict(n=n, frequencies_s=bench(event_frequencies, prefix),
                   windows_s=bench(_windows_by_type, prefix, event_types, threshold),
                   signatures_s=bench(signature_search, prefix))
        rows.append(row)
        print(f"n={n}: частоты={row['frequencies_s']:.6f} с, "
              f"окна={row['windows_s']:.6f} с, сигнатуры={row['signatures_s']:.6f} с")
    if not rows or out_dir is None:
        return
    with (out_dir / "experiment.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.5, 4.5), layout="constrained")
    for key, label in (("frequencies_s", "Частоты"), ("windows_s", "Окна"),
                       ("signatures_s", "Сигнатуры")):
        ax.loglog(sizes, [row[key] for row in rows], marker="o", label=label)
    first, last = sizes[0], sizes[-1]
    scale = rows[0]["windows_s"] / first
    ax.loglog([first, last], [first * scale, last * scale], ":", label="Линейный рост")
    ax.set(xlabel="Количество строк", ylabel="Медиана времени, с")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend()
    fig.savefig(out_dir / "stage_times.png", dpi=150)
    plt.close(fig)


def _score(found: set[int], expected: set[int]) -> dict:
    precision, recall = detector_metrics(found, expected)
    return dict(tp=len(found & expected), fp=len(found - expected),
                fn=len(expected - found), precision=precision, recall=recall,
                false_positive_rows=sorted(found - expected),
                false_negative_rows=sorted(expected - found))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    ap.add_argument("--log", help="путь к CSV-журналу (generate_data.py --only logs)")
    ap.add_argument("--answers", help="путь к JSON с позициями аномалий")
    ap.add_argument("--event-type", action="append", help="контролируемый тип (повторяемый)")
    ap.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD, help="порог всплеска")
    ap.add_argument("--signature", action="append", help="отдельная подстрока (повторяемая)")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent,
                    help="каталог результатов")
    args = ap.parse_args()
    if args.threshold < 0 or (args.answers and not args.log):
        ap.error("Нужен неотрицательный порог, а для --answers также нужен --log")
    self_check()
    if not args.log:
        return

    log_path = Path(args.log)
    manifest_path = log_path.with_name("manifest.json")
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["variant"] != args.variant:
            ap.error("Журнал сгенерирован для другого варианта")
    records = parse_log(args.log)
    event_types = tuple(dict.fromkeys(args.event_type or DEFAULT_EVENT_TYPES))
    counts = event_frequencies(records)
    expected_counts = Counter((p, e) for _, p, e, _ in records)
    expect(dict(counts.items()) == expected_counts, "частоты полного журнала против Counter")
    windows = _windows_by_type(records, event_types, args.threshold)
    burst_rows = burst_positions(records, windows)
    if args.signature is None:
        hits = find_sequences(records)
        signature_rows = {i for _, indices in hits for i in indices}
    else:
        hits = find_signatures(records, args.signature)
        signature_rows = {i for i, _, _ in hits}

    print(f"Вариант {args.variant}, строк {len(records)}, пар процесс/тип {counts.size}")
    print(f"Окон {sum(map(len, windows.values()))}, строк всплесков {len(burst_rows)}, "
          f"совпадений сигнатур {len(hits)}, строк с сигнатурами {len(signature_rows)}")
    args.out.mkdir(parents=True, exist_ok=True)
    run_benchmarks(records, event_types, args.threshold, args.signature, args.out)

    results = dict(variant=args.variant, seed=30 + args.variant, rows=len(records),
                   repeats=REPEATS, window_seconds=WINDOW, threshold=args.threshold,
                   input_sha256={log_path.name: hashlib.sha256(log_path.read_bytes()).hexdigest()},
                   frequencies=[(*key, value) for key, value in sorted(counts.items())],
                   windows_seconds_from_start=windows, burst_rows=sorted(burst_rows),
                   signature_hits=hits, signature_rows=sorted(signature_rows))
    if args.answers:
        # Разметка читается после детекции и замеров, только для итоговой оценки.
        groups = _answer_groups(args.answers)
        found = {"bursts": burst_rows, "signatures": signature_rows,
                 "all": burst_rows | signature_rows}
        groups["all"] = groups["bursts"] | groups["signatures"]
        results["metrics"] = {name: _score(lines, groups[name]) for name, lines in found.items()}
        answer_path = Path(args.answers)
        results["input_sha256"][answer_path.name] = hashlib.sha256(answer_path.read_bytes()).hexdigest()
        for name, score in results["metrics"].items():
            print(f"{name}: TP={score['tp']}, FP={score['fp']}, FN={score['fn']}, "
                  f"precision={score['precision']:.6f}, recall={score['recall']:.6f}")
    (args.out / "detections.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
