#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ЛР 6. Линейный, бинарный и интерполяционный поиск.

Каждая функция поиска работает с отсортированным по неубыванию массивом
и возвращает пару (индекс найденного элемента или -1, число сравнений ключей).

Запуск: python lab06-search-starter.py --variant N
"""
from __future__ import annotations

import argparse
import bisect
import random
import statistics
import sys
import time
import traceback
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Алгоритмы поиска (реализуются вручную, без in/index/bisect в основной части)
# ---------------------------------------------------------------------------


def linear_search(a: list[int], key: int) -> tuple[int, int]:
    """Линейный поиск первого вхождения key.

    Возвращает (индекс первого вхождения или -1, число сравнений ключей).
    Ожидаемая сложность:

    O(n) - худший случай
    O(1) - лучший случай, если необходимый элемент первый
    """

    comparisons: int = 0

    for i in range(len(a)):
        comparisons += 1
        if a[i] == key:
            return i, comparisons

    return -1, comparisons


def binary_search(a: list[int], key: int) -> tuple[int, int]:
    """Бинарный поиск key в отсортированном массиве.

    Возвращает (индекс любого вхождения или -1, число сравнений ключей).
    Аккуратно поддерживайте инвариант обеих границ lo и hi: искомый элемент,
    если он есть, всегда лежит в текущем отрезке; цикл обязан завершаться.
    Ожидаемая сложность:

    O(1) - лучший случай
    O(log n) - худший случай
    """

    lo: int = 0
    hi: int = len(a) - 1
    comparisons: int = 0

    while lo <= hi:
        # Ключ, если он присутствует, остался в отрезке [lo, hi].
        mid = (lo + hi) // 2

        comparisons += 1
        if a[mid] == key:
            return mid, comparisons

        comparisons += 1
        if a[mid] < key:
            lo = mid + 1
        else:
            hi = mid - 1

    return -1, comparisons


def interpolation_search(a: list[int], key: int) -> tuple[int, int]:
    """Интерполяционный поиск key в отсортированном массиве.

    Возвращает (индекс любого вхождения или -1, число сравнений ключей).
    Позиция зонда: mid = lo + (key - a[lo]) * (hi - lo) // (a[hi] - a[lo]).
    Обязательно защититься от деления на ноль при a[hi] == a[lo] и от выхода
    key за пределы [a[lo], a[hi]]. Средняя сложность на равномерных данных:

    O(1) - лучший случай
    O(log log n) - средний случай на равномерных данных
    O(n) - худший случай
    """

    comparisons: int = 0
    lo: int = 0
    hi: int = len(a) - 1

    while lo <= hi:
        comparisons += 1
        if key < a[lo]:
            return -1, comparisons

        comparisons += 1
        if key > a[hi]:
            return -1, comparisons

        comparisons += 1
        if a[lo] == a[hi]:
            return lo, comparisons

        # После проверок границ и знаменателя зонд лежит в [lo, hi].
        mid = lo + ((key - a[lo]) * (hi - lo)) // (a[hi] - a[lo])

        comparisons += 1
        if a[mid] == key:
            return mid, comparisons

        comparisons += 1
        if a[mid] < key:
            lo = mid + 1
        else:
            hi = mid - 1

    return -1, comparisons


# ---------------------------------------------------------------------------
# 2. Данные по варианту: два распределения, присутствующие/отсутствующие ключи
# ---------------------------------------------------------------------------


def make_dataset(n: int, distribution: str, rng: random.Random) -> list[int]:
    """Отсортированный массив n ключей: 'uniform' — равномерное распределение,
    'exponential' — неравномерное (экспоненциальное, значения сгущаются у нуля)."""
    if distribution == "uniform":
        return sorted(rng.randint(0, 10 * n) for _ in range(n))
    if distribution == "exponential":
        return sorted(int(rng.expovariate(1.0 / 1000.0)) for _ in range(n))
    raise ValueError(f"неизвестное распределение: {distribution!r}")


def pick_keys(a: list[int], rng: random.Random, count: int,
              present: bool) -> list[int]:
    """count ключей для серии поисков: присутствующие берутся из массива,
    отсутствующие подбираются вне множества его значений."""
    if present:
        return [a[rng.randrange(len(a))] for _ in range(count)]
    have = set(a)
    hi = (a[-1] if a else 0) + 2
    keys: list[int] = []
    while len(keys) < count:
        k = rng.randint(-hi, hi)
        if k not in have:
            keys.append(k)
    return keys


# ---------------------------------------------------------------------------
# 3. Репрезентативные тесты и инварианты (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------

ALGORITHMS = [
    ("linear", linear_search),
    ("binary", binary_search),
    ("interpolation", interpolation_search),
]


class SelfCheckError(Exception):
    """Нарушен контракт или инвариант реализации."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SelfCheckError(message)


def check_search_result(a: list[int], key: int, first_index: int) -> None:
    for name, fn in ALGORITHMS:
        idx, count = fn(a, key)
        where = f"{name}: a={a}, key={key}"
        if first_index == -1 or name == "linear":
            expect(idx == first_index, f"{where}: индекс {idx}, ожидался {first_index}")
        else:
            expect(0 <= idx < len(a) and a[idx] == key,
                   f"{where}: индекс {idx} не указывает на ключ")

        if name == "linear":
            expected_count = len(a) if first_index == -1 else first_index + 1
            expect(count == expected_count, f"{where}: неверный счётчик {count}")
        elif not a:
            expect(count == 0, f"{where}: в пустом массиве выполнено {count} сравнений")
        else:
            max_count = 2 * len(a).bit_length() if name == "binary" else 5 * len(a)
            expect(1 <= count <= max_count, f"{where}: неверный счётчик {count}")


def check_edge_cases() -> None:
    cases = (
        ([], 1, -1),
        ([7], 7, 0),
        ([7], 3, -1),
        ([7], 9, -1),
        ([-3, 7], -3, 0),
        ([-3, 7], 7, 1),
        ([-3, 7], 0, -1),
        ([7, 7, 7], 7, 0),
        ([7, 7, 7], 8, -1),
        ([1, 3, 3, 5, 8, 13, 21], 1, 0),
        ([1, 3, 3, 5, 8, 13, 21], 3, 1),
        ([1, 3, 3, 5, 8, 13, 21], 21, 6),
        ([1, 3, 3, 5, 8, 13, 21], 4, -1),
    )
    for a, key, first_index in cases:
        check_search_result(a, key, first_index)


def check_bounds_and_counts() -> None:
    a = [0, 10, 20, 30, 40, 50, 60]
    for key in range(-1, 62):
        i = bisect.bisect_left(a, key)
        check_search_result(a, key, i if i < len(a) and a[i] == key else -1)

    expect(binary_search(a, 0) == (0, 5), "binary: сужение правой границы")
    expect(binary_search(a, 60) == (6, 5), "binary: сужение левой границы")
    expect(binary_search(a, 35) == (-1, 6), "binary: исчерпание отрезка")
    expect(interpolation_search(a, -1) == (-1, 1), "interpolation: ниже диапазона")
    expect(interpolation_search(a, 61) == (-1, 2), "interpolation: выше диапазона")
    expect(interpolation_search([7, 7, 7], 7) == (0, 3),
           "interpolation: совпадающие границы")
    expect(interpolation_search(a, 30) == (3, 4), "interpolation: точный зонд")
    expect(interpolation_search(a, 35) == (-1, 6), "interpolation: сужение отрезка")


def check_against_reference(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(300):
        a = sorted(rng.randint(-5, 60) for _ in range(rng.randint(0, 40)))
        key = rng.randint(-5, 65)
        j = bisect.bisect_left(a, key)
        present = j < len(a) and a[j] == key
        expect(present == (key in a), f"bisect_left и in расходятся: a={a}, key={key}")
        check_search_result(a, key, a.index(key) if present else -1)


def self_check(seed: int) -> None:
    checks = (
        ("граничные случаи", check_edge_cases),
        ("инварианты границ и счётчики сравнений", check_bounds_and_counts),
        ("сверка с эталонами in/list.index/bisect", lambda: check_against_reference(seed)),
    )
    failed = 0
    print("self_check:")
    for name, check in checks:
        try:
            check()
        except SelfCheckError as err:
            print(f"  {name}: ОШИБКА — {err}")
            failed += 1
        except Exception:
            print(f"  {name}: ИСКЛЮЧЕНИЕ")
            traceback.print_exc(file=sys.stdout)
            failed += 1
        else:
            print(f"  {name}: OK")
    if failed:
        raise SystemExit(f"self_check: не пройдено разделов — {failed}; "
                         "замеры выполняются только после всех проверок.")
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 4. Бенчмарк: сравнения и время от n (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

SIZES = [1_000, 3_000, 10_000, 30_000, 100_000]
REPEATS = 5      # число повторов серии замеров (берётся медиана)
N_KEYS = 200     # число ключей в одной серии поисков
DISTRIBUTIONS = {"uniform": "Равномерное", "exponential": "Экспоненциальное"}
KEY_LABELS = {True: "есть", False: "нет"}
BenchmarkResults = dict[str, dict[bool, dict[str, list[tuple[int, float, float]]]]]


def bench(fn, a: list[int], keys: list[int]) -> float:
    """Медиана времени одной серии поисков по REPEATS запускам, с прогревом."""
    for k in keys:  # прогрев — не учитывается
        fn(a, k)
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        for k in keys:
            fn(a, k)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def mean_comparisons(fn, a: list[int], keys: list[int]) -> float:
    """Среднее число сравнений ключей на один поиск."""
    return statistics.mean(fn(a, k)[1] for k in keys)


def run_benchmarks(seed: int) -> BenchmarkResults:
    rng = random.Random(seed)
    results: BenchmarkResults = {
        distribution: {present: {name: [] for name, _ in ALGORITHMS} for present in KEY_LABELS}
        for distribution in DISTRIBUTIONS
    }
    for distribution in DISTRIBUTIONS:
        print(f"\nРаспределение: {distribution}")
        for n in SIZES:
            a = make_dataset(n, distribution, rng)
            for present, label in KEY_LABELS.items():
                keys = pick_keys(a, rng, N_KEYS, present)
                for name, fn in ALGORITHMS:
                    comparisons = mean_comparisons(fn, a, keys)
                    elapsed = bench(fn, a, keys)
                    results[distribution][present][name].append((n, comparisons, elapsed))
                    print(f"  n={n:>7}  ключ {label:<4}  {name:<13}"
                          f"  сравнений={comparisons:>10.1f}  t={elapsed:.6f} c")
    return results


def run_worst_case() -> None:
    print("\nКрайний выброс: сравнения за один поиск")
    print(f"{'n':>8} {'binary':>10} {'interpolation':>15}")
    for n in SIZES:
        a = list(range(n - 1)) + [n * n]
        key = n - 2
        print(f"{n:>8} {binary_search(a, key)[1]:>10} {interpolation_search(a, key)[1]:>15}")


# ---------------------------------------------------------------------------
# 5. Графики
# ---------------------------------------------------------------------------


def plot_results(results: BenchmarkResults, out_dir: Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib не установлен")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = (
        ("comparisons", 1, "Среднее число сравнений за поиск"),
        ("time", 2, f"Время {N_KEYS} поисков, с"),
    )

    for distribution, title in DISTRIBUTIONS.items():
        for metric, column, ylabel in metrics:
            fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), sharey=True)
            for ax, (present, label) in zip(axes, KEY_LABELS.items()):
                for name, points in results[distribution][present].items():
                    ns = [point[0] for point in points]
                    values = [point[column] for point in points]
                    ax.plot(ns, values, marker="o", label=name)
                ax.set_xscale("log")
                ax.set_yscale("log")
                ax.set_xlabel("Количество ключей n")
                ax.set_title(f"Ключ {label}")
                ax.grid(True, which="both", linewidth=0.3)
                ax.legend()

            axes[0].set_ylabel(ylabel)
            fig.suptitle(f"{title} распределение")
            fig.tight_layout()
            path = out_dir / f"lab06_{distribution}_{metric}.png"
            fig.savefig(path, dpi=150)
            plt.close(fig)
            print(f"График сохранён: {path.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    args = ap.parse_args()
    seed = 30 + args.variant
    random.seed(seed)
    self_check(seed)
    results = run_benchmarks(seed)
    run_worst_case()
    plot_results(results, Path(__file__).resolve().parent / "graphs")


if __name__ == "__main__":
    main()
