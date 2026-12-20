#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ЛР 7. Сравнительный анализ КМП, Рабина–Карпа и Бойера–Мура.

Соглашения:
- каждая функция поиска возвращает пару (occurrences, comparisons):
  список ВСЕХ индексов вхождений шаблона (включая перекрывающиеся,
  по возрастанию) и число выполненных сравнений символов;
- пустой шаблон считаем не встречающимся: возвращаем ([], 0);
- таблица плохого символа хранится в словаре, чтобы поддерживать Юникод.

Запуск: python lab07-substring-search-starter.py --variant N
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
import traceback
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Алгоритмы поиска подстрок
# ---------------------------------------------------------------------------


def naive_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Наивный поиск со сдвигом на одну позицию. Ожидаемая сложность:

    Лучший случай: O(n - m + 1)
    Худший случай: O((n - m + 1) * m)
    Дополнительная память без результата: O(1)

    Эталон для сверки остальных алгоритмов: прост настолько, что в его
    корректности легко убедиться. Считайте каждое сравнение символов.
    """
    n: int = len(text)
    m: int = len(pattern)

    occurrences: list[int] = []
    comparisons: int = 0

    if m == 0 or m > n:
        return [], 0

    for i in range(n - m + 1):
        for j in range(m):
            comparisons += 1

            if text[i + j] != pattern[j]:
                break
        else:
            occurrences.append(i)

    return occurrences, comparisons


def prefix_function(pattern: str) -> list[int]:
    """Префикс-функция шаблона: pi[i] — длина наибольшего собственного
    префикса подстроки pattern[:i+1], совпадающего с её суффиксом.

    Ожидаемая сложность построения:

    Худший случай: O(m)
    Память под массив pi: O(m)
    Рабочая память без результата: O(1)

    """
    m: int = len(pattern)
    pi = [0] * m

    for i in range(1, m):
        j = pi[i - 1]

        while j > 0 and pattern[i] != pattern[j]:
            j = pi[j - 1]

        if pattern[j] == pattern[i]:
            j += 1

        pi[i] = j

    return pi


def kmp_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Поиск Кнута–Морриса–Пратта. Ожидаемая сложность:

    Префикс-функция: O(m)
    Поиск в тексте: O(n)
    Общая временная сложность: O(n + m)
    Дополнительная память без результата: O(m)

    После найденного вхождения продолжайте по префикс-функции —
    перекрывающиеся вхождения не должны теряться.
    """
    n: int = len(text)
    m: int = len(pattern)

    occurrences: list[int] = []
    comparisons: int = 0

    if m == 0 or m > n:
        return [], 0

    pi = prefix_function(pattern)

    i: int = 0
    j: int = 0

    while i < n:
        comparisons += 1

        if text[i] == pattern[j]:
            i += 1
            j += 1

            if j == m:
                occurrences.append(i - m)
                j = pi[j - 1]

        elif j > 0:
            j = pi[j - 1]

        else:
            i += 1

    return occurrences, comparisons


def rabin_karp_search(text: str, pattern: str,
                     base: int = 256, mod: int = 1_000_000_007) -> tuple[list[int], int]:
    """Поиск Рабина–Карпа с полиномиальным хешем по модулю mod.

    Хеш окна пересчитывается за O(1) при сдвиге на один символ.
    При совпадении хешей ОБЯЗАТЕЛЬНА посимвольная проверка окна:
    равенство хешей не гарантирует равенства строк (коллизии).
    Ожидаемая сложность:

    Лучший случай: O(n + m)
    Средний случай при редких совпадениях хешей: O(n + m)
    Худший случай: O(nm)
    Дополнительная память без результата: O(1)

    """
    n: int = len(text)
    m: int = len(pattern)

    occurrences: list[int] = []
    comparisons: int = 0

    if m == 0 or m > n:
        return [], 0

    pattern_hash = 0
    window_hash = 0
    h = pow(base, m - 1, mod)

    for i in range(m):
        pattern_hash = (pattern_hash * base + ord(pattern[i])) % mod
        window_hash = (window_hash * base + ord(text[i])) % mod

    for i in range(n - m + 1):
        if pattern_hash == window_hash:
            for j in range(m):
                comparisons += 1

                if text[i + j] != pattern[j]:
                    break
            else:
                occurrences.append(i)

        if i < n - m:
            window_hash = (
                (window_hash - ord(text[i]) * h) * base + ord(text[i + m])
            ) % mod

    return occurrences, comparisons


def bad_char_table(pattern: str) -> dict[str, int]:
    """Таблица плохого символа: для каждого символа шаблона — индекс его
    последнего вхождения в pattern. Используется Бойером–Муром для сдвига.
    """
    table = {}

    for i in range(len(pattern)):
        table[pattern[i]] = i

    return table


def good_suffix_table(pattern: str) -> list[int]:
    """Сдвиг по совпавшему суффиксу при несовпадении в j хранится в j + 1.

    Элемент 0 задаёт сдвиг после полного совпадения шаблона.
    """
    m = len(pattern)
    shifts = [0] * (m + 1)
    borders = [0] * (m + 1)
    i, j = m, m + 1
    borders[i] = j

    # Цепочка границ перечисляет всё более короткие совпадающие суффиксы.
    while i > 0:
        while j <= m and pattern[i - 1] != pattern[j - 1]:
            if shifts[j] == 0:
                shifts[j] = j - i
            j = borders[j]
        i -= 1
        j -= 1
        borders[i] = j

    # Если подходящего повторения внутри шаблона нет, совмещаем его префикс.
    j = borders[0]
    for i in range(m + 1):
        if shifts[i] == 0:
            shifts[i] = j
        if i == j:
            j = borders[j]
    return shifts


def boyer_moore_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Поиск Бойера–Мура со сдвигами по плохому символу и хорошему суффиксу.

    Лучший случай поиска: O(n/m)
    Средний случай: зависит от распределения символов
    и размера алфавита; при благоприятных условиях O(n/m)
    Худший случай: O(nm)
    Построение таблиц: O(m)
    Дополнительная память без результата: O(m)

    """
    n: int = len(text)
    m: int = len(pattern)

    occurrences: list[int] = []
    comparisons: int = 0

    if m == 0 or m > n:
        return [], 0

    table = bad_char_table(pattern)
    suffix_shifts = good_suffix_table(pattern)
    i: int = 0

    while i <= n - m:
        j = m - 1

        while j >= 0:
            comparisons += 1

            if text[i + j] != pattern[j]:
                break

            j -= 1

        if j < 0:
            occurrences.append(i)
            i += suffix_shifts[0]
        else:
            bad_char_shift = j - table.get(text[i + j], -1)
            i += max(bad_char_shift, suffix_shifts[j + 1])

    return occurrences, comparisons


# ---------------------------------------------------------------------------
# 2. Репрезентативные тесты и инварианты (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------


def reference_occurrences(text: str, pattern: str) -> list[int]:
    """Эталон из стандартной библиотеки: все вхождения через str.find
    с шагом 1 (перекрывающиеся вхождения учитываются)."""
    if not pattern:
        return []
    result = []
    pos = text.find(pattern)
    while pos != -1:
        result.append(pos)
        pos = text.find(pattern, pos + 1)
    return result


ALGORITHMS = [
    ("Наивный", naive_search),
    ("КМП", kmp_search),
    ("Рабин–Карп", rabin_karp_search),
    ("Бойер–Мур", boyer_moore_search),
]


class SelfCheckError(Exception):
    """Нарушен контракт или инвариант реализации."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SelfCheckError(message)


def check_search_result(text: str, pattern: str, expected: list[int]) -> None:
    n, m = len(text), len(pattern)
    for name, search in ALGORITHMS:
        occurrences, comparisons = search(text, pattern)
        where = f"{name}: text={text!r}, pattern={pattern!r}"
        expect(occurrences == expected,
               f"{where}: получено {occurrences}, ожидалось {expected}")
        if m == 0 or m > n:
            expect(comparisons == 0, f"{where}: ожидалось 0 сравнений")
        else:
            max_count = 2 * n - 1 if search is kmp_search else (n - m + 1) * m
            expect(0 <= comparisons <= max_count,
                   f"{where}: неверный счётчик {comparisons}")


def check_edge_cases() -> None:
    cases = (
        ("", "", []),
        ("abc", "", []),
        ("", "a", []),
        ("abc", "abcd", []),
        ("a", "a", [0]),
        ("aa", "a", [0, 1]),
        ("abc", "abc", [0]),
        ("abc", "ac", []),
        ("abcxxabc", "abc", [0, 5]),
        ("aaaa", "aa", [0, 1, 2]),
        ("abababa", "aba", [0, 2, 4]),
        ("я🙂я🙂я", "я🙂я", [0, 2]),
    )
    for text, pattern, expected in cases:
        expect(reference_occurrences(text, pattern) == expected,
               f"str.find: text={text!r}, pattern={pattern!r}")
        check_search_result(text, pattern, expected)


def check_tables_and_counts() -> None:
    expect(prefix_function("abcabcd") == [0, 0, 0, 1, 2, 3, 0], "КМП: abcabcd")
    expect(prefix_function("aabaaab") == [0, 1, 0, 1, 2, 2, 3], "КМП: aabaaab")
    expect(bad_char_table("я🙂я") == {"я": 2, "🙂": 1}, "Бойер–Мур: плохой символ")
    expect(good_suffix_table("abab") == [2, 2, 2, 4, 1], "Бойер–Мур: хороший суффикс")
    expect(good_suffix_table("aaaa") == [1, 1, 2, 3, 4], "Бойер–Мур: одинаковые символы")

    expect(naive_search("aaaa", "aa") == ([0, 1, 2], 6), "наивный поиск: перекрытия")
    expect(kmp_search("abaaa", "aaa") == ([2], 6), "КМП: возврат по префикс-функции")
    expect(rabin_karp_search("bbbb", "aa") == ([], 0), "Рабин–Карп: разные хеши")
    expect(rabin_karp_search("acaa", "aa", mod=2) == ([2], 5), "Рабин–Карп: коллизия")
    expect(boyer_moore_search("xxxabc", "abc") == ([3], 4), "Бойер–Мур: плохой символ")
    expect(boyer_moore_search("xbabab", "abab") == ([2], 8), "Бойер–Мур: хороший суффикс")
    expect(boyer_moore_search("ababab", "abab") == ([0, 2], 8), "Бойер–Мур: перекрытия")


def check_against_reference(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(300):
        alphabet = rng.choice(("ab", "abcde", "я🙂ё"))
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 60)))
        pattern = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 8)))
        expected = reference_occurrences(text, pattern)
        check_search_result(text, pattern, expected)


def self_check(seed: int = 0) -> None:
    checks = (
        ("граничные случаи", check_edge_cases),
        ("таблицы сдвигов, коллизии и счётчики сравнений", check_tables_and_counts),
        ("сверка с эталоном str.find", lambda: check_against_reference(seed)),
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
        raise SystemExit(f"self_check: не пройдено разделов — {failed}.")
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 3. Данные по варианту и бенчмарк (методика — docs/reproducibility.md;
#    полные наборы по варианту генерирует scripts/generate_data.py)
# ---------------------------------------------------------------------------

TEXT_SIZE = 100_000
PATTERN_LENGTHS = [4, 16, 64]
REPEATS = 5
TEXT_NAMES = {"small_alphabet": "Малый алфавит (ab)", "natural": "Естественно-подобный текст"}
BenchmarkResults = dict[str, dict[str, list[tuple[int, int, float]]]]

# небольшой лексикон для естественно-подобного текста (частоты символов
# и длины слов ближе к обычному тексту, чем равномерный случайный шум)
LEXICON = [
    "data", "search", "pattern", "index", "hash", "log", "event", "system",
    "error", "server", "signal", "buffer", "stream", "packet", "record",
]


def make_small_alphabet_text(rng: random.Random, length: int) -> str:
    """Равномерно случайный текст над малым алфавитом {a, b}."""
    return "".join(rng.choice("ab") for _ in range(length))


def make_natural_text(rng: random.Random, length: int) -> str:
    """Естественно-подобный текст: случайные слова лексикона через пробел."""
    words = []
    total = 0
    while total < length:
        word = rng.choice(LEXICON)
        words.append(word)
        total += len(word) + 1
    return " ".join(words)[:length]


def plant_pattern(rng: random.Random, text: str, pattern: str, count: int) -> str:
    """Вставить count гарантированных вхождений шаблона в копию текста."""
    chars = list(text)
    m = len(pattern)
    positions = range(0, len(chars) - m + 1, m)
    for pos in rng.sample(positions, count):
        chars[pos:pos + m] = pattern
    return "".join(chars)


def bench(search, text: str, pattern: str) -> float:
    """Медиана времени выполнения search(text, pattern) по REPEATS запускам."""
    search(text, pattern)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        search(text, pattern)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_benchmarks(seed: int) -> BenchmarkResults:
    rng = random.Random(seed)
    texts = {
        "small_alphabet": make_small_alphabet_text(rng, TEXT_SIZE),
        "natural": make_natural_text(rng, TEXT_SIZE),
    }
    results: BenchmarkResults = {
        text_kind: {name: [] for name, _ in ALGORITHMS} for text_kind in texts
    }
    for text_kind, text in texts.items():
        for m in PATTERN_LENGTHS:
            start = rng.randrange(0, len(text) - m + 1)
            pattern = text[start:start + m]
            sample = plant_pattern(rng, text, pattern, 5)
            expected = reference_occurrences(sample, pattern)
            expect(len(expected) >= 5, "в тексте потеряны внедрённые вхождения")
            print(f"\nТекст: {TEXT_NAMES[text_kind]}, |T| = {len(sample)}, |P| = {m}")
            for name, search in ALGORITHMS:
                occurrences, comparisons = search(sample, pattern)
                expect(occurrences == expected, f"{name}: расхождение при |P| = {m}")
                t = bench(search, sample, pattern)
                results[text_kind][name].append((m, comparisons, t))
                print(f"  {name:<12} вхождений = {len(occurrences):>5}  "
                      f"сравнений = {comparisons:>10}  t = {t:.6f} c")
    return results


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
        ("comparisons", 1, "Число сравнений за поиск"),
        ("time", 2, "Время поиска, с"),
    )
    for text_kind, title in TEXT_NAMES.items():
        for metric, column, ylabel in metrics:
            fig, ax = plt.subplots(figsize=(7, 4.5))
            for name, points in results[text_kind].items():
                lengths = [point[0] for point in points]
                values = [point[column] for point in points]
                ax.plot(lengths, values, marker="o", label=name)
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xticks(PATTERN_LENGTHS, labels=[str(m) for m in PATTERN_LENGTHS])
            ax.set_xlabel("Длина шаблона m")
            ax.set_ylabel(ylabel)
            ax.grid(True, which="both", linewidth=0.3)
            ax.legend()

            fig.suptitle(title)
            fig.tight_layout()
            path = out_dir / f"lab07_{text_kind}_{metric}.png"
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
    plot_results(results, Path(__file__).resolve().parent / "graphs")


if __name__ == "__main__":
    main()
