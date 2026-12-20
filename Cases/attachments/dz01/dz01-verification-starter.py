#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 1. Верификация ИИ-сгенерированной сортировки — стартовая заготовка.

Заготовка — это каркас, а не решение: заполните все TODO самостоятельно
в соответствии с КИМ-01 (Cases) и методикой верификации по шагам 1–4
(docs/ai-verification.md). Сейчас проверяется исправленная копия
dz01-ai-code-fixed.py; исходный код лежит рядом, в dz01-ai-code.py.

Запуск: python dz01-verification-starter.py --variant N
"""
from __future__ import annotations

import argparse
import importlib.util
import random
import statistics
import time
from pathlib import Path
from collections import Counter

# ---------------------------------------------------------------------------
# 0. Загрузка проверяемого кода
# ---------------------------------------------------------------------------
# Имя файла содержит дефисы, поэтому обычный import не подходит —
# модуль загружается по пути через importlib.

AI_CODE_PATH = Path(__file__).with_name("dz01-ai-code-fixed.py")


def load_quicksort():
    """Загружает функцию quicksort из файла, указанного в AI_CODE_PATH."""
    spec = importlib.util.spec_from_file_location("dz01_ai_code", AI_CODE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.quicksort


fixed_quicksort = load_quicksort()

# ---------------------------------------------------------------------------
# 1. Шаг 1 методики: инварианты сортировки
# ---------------------------------------------------------------------------


def is_sorted(a: list[int]) -> bool:
    """Инвариант 1: последовательность упорядочена по неубыванию."""
    for i in range(len(a) - 1):
        if a[i] > a[i + 1]:
            return False
    return True


def same_multiset(a: list[int], b: list[int]) -> bool:
    """Инвариант 2: b — перестановка a (мультимножества элементов совпадают)."""
    return Counter(a) == Counter(b)


def check_invariants(original: list[int], result: list[int]) -> list[str]:
    """Возвращает список нарушенных инвариантов (пустой список — нарушений нет)."""
    # TODO: проверить оба инварианта и вернуть понятные сообщения о нарушениях
    output: list[str] = []

    checks = [
        ("Порядок элементов", lambda: is_sorted(result)),
        ("Сохранение элементов", lambda: same_multiset(original, result))
    ]

    for name, check in checks:
        if not check():
            output.append(f"{name}: нарушение")

    return output




# ---------------------------------------------------------------------------
# 2. Шаг 2 методики: репрезентативные тесты
# ---------------------------------------------------------------------------


def representative_cases(rng: random.Random) -> list[tuple[str, list[int]]]:
    """Именованные тестовые входы по классам методики.

    Обязательные классы: граничные (пустой, один, два элемента);
    вырожденные (все элементы равны, уже отсортированный, обратно
    отсортированный); типовые случайные с дубликатами и отрицательными
    числами (генерируются через rng — seed по варианту).
    """
    cases = [
        ("пустой", []),
        ("один элемент", [5]),
        ("два элемента", [2, 1]),
        ("все одинаковые", [3, 3, 3, 3]),
        ("отсортированный", [1, 2, 3, 4, 5]),
        ("обратный", [5, 4, 3, 2, 1]),
        ("два одинаковых", [2, 2]),
        ("случайный", [rng.randint(-10, 10) for _ in range(20)])
    ]

    return cases


def run_representative_tests(rng: random.Random) -> None:
    """Прогоняет quicksort по всем классам входов и печатает нарушения инвариантов."""
    cases = representative_cases(rng)

    for name, data in cases:
        result = quicksort(data)
        errors = check_invariants(data, result)

        if errors:
            print(f"{name}: ОШИБКА — {', '.join(errors)}")
        else:
            print(f"{name}: OK")


# ---------------------------------------------------------------------------
# 3. Шаг 3 методики: сравнение с эталоном sorted()
# ---------------------------------------------------------------------------


def compare_with_reference(rng: random.Random, runs: int = 300) -> None:
    """Сверка quicksort с sorted() на сотнях случайных входов.

    Генерируйте входы разных размеров (включая маленькие: именно на них
    удобно локализовать расхождение), обязательно с дубликатами и
    отрицательными числами. Каждое расхождение печатайте вместе со входом,
    чтобы затем свести его к минимальному контрпримеру.
    """
    mismatches = 0
    minimal_case = None

    for _ in range(runs):
        size = rng.randint(0, 30)
        data = [rng.randint(-10, 10) for _ in range(size)]

        actual = quicksort(data)
        expected = sorted(data)

        if actual != expected:
            mismatches += 1

            print(f"Расхождение #{mismatches}")
            print(f"  Вход:     {data}")
            print(f"  quicksort: {actual}")
            print(f"  sorted:    {expected}")

            if minimal_case is None or len(data) < len(minimal_case):
                minimal_case = data.copy()

    print(f"\nВсего расхождений: {mismatches} из {runs}")

    if minimal_case is not None:
        print(f"Минимальный найденный контрпример: {minimal_case}")


# ---------------------------------------------------------------------------
# 4. Шаг 4 методики: бенчмарк на трёх классах входов
# (методика — docs/reproducibility.md: прогрев, >=5 повторов, медиана)
# ---------------------------------------------------------------------------

SIZES = [500, 1_000, 2_000, 4_000, 8_000]
REPEATS = 5
INPUT_KINDS = ("random", "sorted", "reversed")


def make_input(rng: random.Random, n: int, kind: str) -> list[int]:
    """Вход размера n одного из трёх классов: random / sorted / reversed."""
    a = [rng.randint(-1000, 1000) for _ in range(n)]
    if kind == "sorted":
        a.sort()
    elif kind == "reversed":
        a.sort(reverse=True)
    return a


def bench(fn, data: list[int]) -> float:
    """Медиана времени выполнения fn(data) по REPEATS запускам, с прогревом."""
    fn(data)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        fn(data)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_benchmarks(seed: int) -> dict[str, list[tuple[int, float | None]]]:
    """Возвращает замеры по классам входов; None обозначает RecursionError."""
    rng = random.Random(seed)
    results: dict[str, list[tuple[int, float | None]]] = {}
    for kind in INPUT_KINDS:
        results[kind] = []
        print(f"\nкласс входа: {kind}")
        for n in SIZES:
            data = make_input(rng, n, kind)
            try:
                elapsed = bench(quicksort, data)
                results[kind].append((n, elapsed))
                print(f"  n={n:>6}  t={elapsed:.6f} c")
            except RecursionError:
                # Аварийное завершение — тоже результат верификации:
                # зафиксируйте его в отчёте вместе с размером входа.
                results[kind].append((n, None))
                print(f"  n={n:>6}  RecursionError")
    # TODO: сопоставить рост времени по классам входов с заявленной в docstring
    # TODO: оценкой O(n log n); объяснить наблюдаемую деградацию и её причину в коде.
    return results


# ---------------------------------------------------------------------------
# 5. Самопроверка каркаса (граничные случаи + сверка с эталоном stdlib)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Проверяет вспомогательные функции до основной верификации."""
    assert is_sorted([]) and is_sorted([7]) and is_sorted([1, 2, 2, 3])
    assert not is_sorted([3, 1, 2])
    assert same_multiset([], []) and same_multiset([2, 1, 2], [1, 2, 2])
    assert not same_multiset([1, 1, 2], [1, 2, 2])
    rng = random.Random(0)
    for _ in range(100):  # сверка помощников с эталоном стандартной библиотеки
        a = [rng.randint(-20, 20) for _ in range(rng.randint(0, 30))]
        assert is_sorted(sorted(a))          # эталон sorted() упорядочен
        assert same_multiset(a, sorted(a))   # эталон — перестановка входа
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 6. Графики
# ---------------------------------------------------------------------------

def plot_results(results: dict[str, list[tuple[int, float | None]]],
                 out_dir: Path, version: str) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib не установлен")
        return

    out_dir.mkdir(parents=True, exist_ok=True)

    names = {
        "random": "Случайный",
        "sorted": "Упорядоченный",
        "reversed": "Обратный"
    }

    fig, ax = plt.subplots(figsize=(7, 5))

    for kind, points in results.items():
        valid_points = [(n, t) for n, t in points if t is not None]
        if not valid_points:
            continue

        ns = [n for n, t in valid_points]
        ts = [t for n, t in valid_points]

        ax.plot(ns, ts, marker="o", label=names[kind])

    if not ax.lines:
        plt.close(fig)
        print("График не построен: нет успешных замеров")
        return

    ax.set_xscale("log")
    ax.set_yscale("log")

    ax.set_xlabel("Размер массива n")
    ax.set_ylabel("Время, с")
    ax.set_title(f"QuickSort — {version}")

    ax.grid(True, which="both", linewidth=0.3)
    ax.legend()

    fig.tight_layout()

    path = out_dir / f"dz01_{version}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)

    print(f"График сохранён: {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    args = ap.parse_args()
    seed = 30 + args.variant  # вариантность — см. docs/reproducibility.md

    # Поток опорных элементов независим от генерации входов и продолжается
    # между вызовами, включая прогрев и повторы бенчмарка.
    pivot_rng = random.Random(seed)
    global quicksort
    quicksort = lambda data: fixed_quicksort(data, pivot_rng)

    random.seed(seed)
    self_check()
    rng = random.Random(seed)
    run_representative_tests(rng)          # шаги 1–2
    compare_with_reference(rng, runs=300)  # шаг 3
    results = run_benchmarks(seed)         # шаг 4
    plot_results(results, Path(__file__).resolve().parent, "fixed")

    # TODO: по итогам шагов 1–4 сформулировать в отчёте вердикт о применимости
    # TODO: (принять / принять с доработкой / отклонить), исправить дефекты в копии
    # TODO: файла и подтвердить исправление повторной полной верификацией.


if __name__ == "__main__":
    main()
