#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ЛР 8. Хеш-таблица с отдельным цепочечным хешированием.

Запуск: python lab08-hash-table-starter.py --variant N
"""
from __future__ import annotations

import argparse
import random
import statistics
import string
import sys
import time
import traceback
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Хеш-функции для строковых ключей
# ---------------------------------------------------------------------------

P = 31  # основание полинома (простое число, близкое к размеру алфавита)


def poly_hash(key: str, mod: int) -> int:
    """Полиномиальный хеш строки по модулю mod.

    h(s) = (s[0]·P^(k-1) + s[1]·P^(k-2) + … + s[k-1]) mod mod,
    где s[i] — код символа (ord). Индекс зависит от всех символов ключа.

    Худший случай: O(k) - перебор каждого символа строки

    """
    h = 0

    for char in key:
        h = (h * P + ord(char)) % mod

    return h


def bad_hash(key: str, mod: int) -> int:
    """Заведомо плохая хеш-функция: только первый символ ключа.

    Все ключи с общим первым символом попадают в один бакет — используется
    в эксперименте с гистограммой длин цепочек как контрпример.

    Худший случай: O(1) - обработка только первого символа

    """
    return (ord(key[0]) if key else 0) % mod


# ---------------------------------------------------------------------------
# 2. Хеш-таблица с отдельными цепочками
# ---------------------------------------------------------------------------


class HashTable:
    """Хеш-таблица: бакеты — списки пар (ключ, значение) (отдельные цепочки).

    Инварианты (проверяются в check_invariants):
      1) каждая пара лежит в бакете с индексом hash_fn(ключ, число бакетов);
      2) сумма длин всех цепочек равна len(таблицы);
      3) ключи внутри таблицы не повторяются.
    """

    INITIAL_CAPACITY = 8

    def __init__(self, capacity: int = INITIAL_CAPACITY, hash_fn=poly_hash,
                 max_load_factor: float = 0.75) -> None:
        self._buckets: list[list[tuple[str, object]]] = [[] for _ in range(capacity)]
        self._size = 0
        self._hash_fn = hash_fn
        # max_load_factor=float("inf") отключает rehash — нужно в эксперименте,
        # где коэффициент загрузки задаётся вручную
        self._max_load_factor = max_load_factor

    def _bucket_index(self, key: str) -> int:
        """Индекс бакета для ключа при текущем числе бакетов."""
        return self._hash_fn(key, len(self._buckets))

    @property
    def load_factor(self) -> float:
        """
        Коэффициент загрузки α = размер / число бакетов.

        Худший случай: O(1) - деление уже известных величин

        """
        return self._size / len(self._buckets)

    def put(self, key: str, value: object) -> None:
        """Вставить пару или обновить значение существующего ключа.

        После вставки нового ключа при load_factor > max_load_factor
        вызвать _rehash().

        При фиксированной длине ключей: O(1 + α) в среднем амортизированно.
        Худший случай O(n) при длинной цепочке или расширении по порогу.

        """
        bucket = self._buckets[self._bucket_index(key)]

        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return

        bucket.append((key, value))
        self._size += 1

        if self.load_factor > self._max_load_factor:
            self._rehash()

    def get(self, key: str, default: object = None) -> object:
        """
        Вернуть значение по ключу или default, если ключа нет.

        При фиксированной длине ключей: O(1 + α) в среднем.

        Худший случай: O(n) - все элементы попадают в одну корзину

        """
        bucket = self._buckets[self._bucket_index(key)]

        for k, v in bucket:
            if k == key:
                return v

        return default

    def delete(self, key: str) -> None:
        """
        Удалить ключ; если ключа нет — возбудить KeyError.

        При фиксированной длине ключей: O(1 + α) в среднем.

        Худший случай: O(n) - все элементы попадают в одну корзину

        """
        bucket = self._buckets[self._bucket_index(key)]

        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket.pop(i)
                self._size -= 1
                return

        raise KeyError(key)

    def __len__(self) -> int:
        return self._size

    def _rehash(self) -> None:
        """
        Удвоить число бакетов и заново распределить все пары.

        Худший случай: O(n) - перенос каждого элемента ровно один раз,
        непосредственно через append, без поиска дубликатов. Если учесть создание
        и обход корзин, то O(m + n), где m - емкость до расширения

        """
        old_buckets = self._buckets

        self._buckets = [[] for _ in range(len(old_buckets) * 2)]

        for bucket in old_buckets:
            for key, value in bucket:
                index = self._bucket_index(key)
                self._buckets[index].append((key, value))

    def chain_lengths(self) -> list[int]:
        """Длины всех цепочек — сырьё для гистограммы."""
        return [len(bucket) for bucket in self._buckets]


# ---------------------------------------------------------------------------
# 3. Верификация: инварианты, граничные случаи, сверка с dict
# ---------------------------------------------------------------------------


class SelfCheckError(Exception):
    """Нарушен контракт или инвариант реализации."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SelfCheckError(message)


def check_invariants(table: HashTable, where: str = "хеш-таблица") -> None:
    """Программная проверка инвариантов таблицы (см. docstring HashTable)."""
    n_buckets = len(table._buckets)
    seen: set[str] = set()
    for i, bucket in enumerate(table._buckets):
        for key, _value in bucket:
            expect(table._hash_fn(key, n_buckets) == i,
                   f"{where}: ключ {key!r} лежит не в своём бакете")
            expect(key not in seen, f"{where}: ключ {key!r} встречается дважды")
            seen.add(key)
    expect(sum(table.chain_lengths()) == len(table),
           f"{where}: сумма длин цепочек не равна размеру таблицы")


def random_keys(rng: random.Random, n: int, length: int = 8) -> list[str]:
    """n различных случайных строковых ключей фиксированной длины."""
    keys: list[str] = []
    seen: set[str] = set()
    while len(keys) < n:
        key = "".join(rng.choice(string.ascii_lowercase) for _ in range(length))
        if key not in seen:
            keys.append(key)
            seen.add(key)
    return keys


def expect_missing_delete(table: HashTable, key: str, where: str) -> None:
    try:
        table.delete(key)
    except KeyError as err:
        expect(err.args == (key,), f"{where}: неверный ключ в KeyError")
    else:
        raise SelfCheckError(f"{where}: удаление {key!r} должно вызвать KeyError")


def check_edge_cases() -> None:
    table = HashTable()
    missing = object()
    expect(len(table) == 0 and table.load_factor == 0, "пустая таблица")
    expect(table.get("нет") is None, "default по умолчанию")
    expect(table.get("нет", missing) is missing, "явный default")
    expect_missing_delete(table, "", "пустая таблица")
    table.put("", None)
    expect(table.get("", missing) is None, "пустой ключ и значение None")
    table.put("", 2)
    expect(len(table) == 1 and table.get("") == 2, "обновление ключа")
    check_invariants(table)
    table.delete("")
    expect(len(table) == 0 and table.get("", missing) is missing,
           "удаление последнего ключа")
    check_invariants(table)


def check_collisions_and_rehash(seed: int) -> None:
    expect(poly_hash("аб", 97) == (ord("а") * P + ord("б")) % 97,
           "полиномиальный хеш ключа из Unicode")
    table = HashTable(capacity=4, hash_fn=bad_hash)
    keys = ("aa", "ab", "ac", "ad")
    for value, key in enumerate(keys[:3]):
        table.put(key, value)
    expect(len(table._buckets) == 4 and table.load_factor == 0.75,
           "при α = 0,75 расширения ещё нет")
    table.put("ab", 1)
    expect(len(table._buckets) == 4 and len(table) == 3,
           "обновление на пороге сохраняет ёмкость и размер")
    table.put("ad", 3)
    expect(len(table._buckets) == 8 and table.load_factor == 0.5,
           "при α > 0,75 ёмкость удваивается")
    expect(max(table.chain_lengths()) == 4, "коллизия после rehash")
    for value, key in enumerate(keys):
        expect(table.get(key) == value, f"после rehash: ключ {key!r}")
    check_invariants(table)
    table.delete("ab")
    expect(len(table) == 3 and table.get("ab") is None, "удаление из середины цепочки")
    for value, key in enumerate(keys):
        if key != "ab":
            expect(table.get(key) == value, f"после удаления соседа: ключ {key!r}")
    check_invariants(table)

    table = HashTable()
    keys = random_keys(random.Random(seed), 100)
    for value, key in enumerate(keys):
        table.put(key, value)
    expect(len(table) == 100 and table.load_factor <= 0.75, "массовая вставка")
    for value, key in enumerate(keys):
        expect(table.get(key) == value, f"после массовой вставки: ключ {key!r}")
    check_invariants(table)


def check_against_reference(seed: int) -> None:
    rng = random.Random(seed)
    table, etalon = HashTable(), {}
    missing = object()
    keys = random_keys(rng, 40)
    for step in range(1, 2001):
        key, op = rng.choice(keys), rng.random()
        where = f"операция №{step}, ключ {key!r}"
        if op < 0.5:
            value = rng.choice((None, rng.randint(0, 999)))
            table.put(key, value)
            etalon[key] = value
        elif op < 0.8:
            expect(table.get(key, missing) == etalon.get(key, missing), where)
        elif key in etalon:
            table.delete(key)
            del etalon[key]
        else:
            expect_missing_delete(table, key, where)
        expect(len(table) == len(etalon), f"{where}: размер расходится с dict")
        for candidate in keys:
            expect(table.get(candidate, missing) == etalon.get(candidate, missing),
                   f"{where}: значение {candidate!r} расходится с dict")
        check_invariants(table, where)


def self_check(seed: int = 0) -> None:
    checks = (
        ("граничные случаи", check_edge_cases),
        ("коллизии и rehash", lambda: check_collisions_and_rehash(seed)),
        ("инварианты и сверка с эталоном dict", lambda: check_against_reference(seed)),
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
# 4. Эксперимент: гистограмма длин цепочек для двух хеш-функций
# ---------------------------------------------------------------------------


def chain_length_experiment(
    seed: int, n_keys: int = 2000, capacity: int = 512,
) -> dict[str, list[int]]:
    """Распределение длин цепочек: poly_hash против bad_hash на одном наборе ключей."""
    rng = random.Random(seed)
    keys = random_keys(rng, n_keys)
    results = {}
    print(f"\nДлины цепочек: {n_keys} ключей, {capacity} бакетов")
    for name, fn in [("poly_hash", poly_hash), ("bad_hash", bad_hash)]:
        # ёмкость фиксирована (rehash отключён), чтобы гистограммы были сравнимы
        table = HashTable(capacity=capacity, hash_fn=fn, max_load_factor=float("inf"))
        for key in keys:
            table.put(key, 0)
        check_invariants(table)
        lengths = table.chain_lengths()
        results[name] = lengths
        print(f"{name}: max цепочка = {max(lengths)}, "
              f"пустых бакетов = {lengths.count(0)} из {capacity}")
    return results


# ---------------------------------------------------------------------------
# 5. Бенчмарк: среднее время операций от α (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

ALPHAS = [0.1, 0.25, 0.5, 0.75, 1.0, 2.0]
CAPACITY = 4096  # фиксированная ёмкость: α регулируется числом ключей
N_PROBES = 1000
N_INSERTS = 100
REPEATS = 5
BenchmarkResults = dict[str, dict[str, list[tuple[float, float]]]]


def bench(fn, prepare) -> float:
    """Медиана времени выполнения fn по REPEATS запускам, с прогревом."""
    fn(prepare())  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        target = prepare()
        t0 = time.perf_counter()
        fn(target)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_benchmarks(seed: int) -> BenchmarkResults:
    """Среднее время успешного get и вставки нового ключа при разных α."""
    rng = random.Random(seed)
    results: BenchmarkResults = {
        "get": {"HashTable": [], "dict": []},
        "put": {"HashTable": [], "dict": []},
    }
    print("\nСреднее время get и put, мкс/операция:")
    for alpha in ALPHAS:
        n = int(CAPACITY * alpha)
        sample = random_keys(rng, n + N_INSERTS)
        keys, new_keys = sample[:n], sample[n:]
        probes = [rng.choice(keys) for _ in range(N_PROBES)]

        def prepare_table() -> HashTable:
            table = HashTable(capacity=CAPACITY, max_load_factor=float("inf"))
            for key in keys:
                table.put(key, 0)
            return table

        def prepare_dict() -> dict[str, int]:
            return dict.fromkeys(keys, 0)

        def probe(target: HashTable | dict[str, int]) -> None:
            for key in probes:
                target.get(key)

        def insert_table(table: HashTable) -> None:
            for key in new_keys:
                table.put(key, 0)

        def insert_dict(etalon: dict[str, int]) -> None:
            for key in new_keys:
                etalon[key] = 0

        # Один и тот же строковый объект используется обеими реализациями.
        # Прогрев кэширует его встроенный хеш до измерения dict.
        operations = (
            ("get", probe, probe, N_PROBES),
            ("put", insert_table, insert_dict, N_INSERTS),
        )
        print(f"  α={alpha:>4}  n={n:>4}")
        for name, table_fn, dict_fn, count in operations:
            t_table = bench(table_fn, prepare_table) / count * 1e6
            t_dict = bench(dict_fn, prepare_dict) / count * 1e6
            results[name]["HashTable"].append((alpha, t_table))
            results[name]["dict"].append((alpha, t_dict))
            print(f"    {name}  HashTable={t_table:8.3f}  dict={t_dict:8.3f}")
    return results


def plot_results(
    chains: dict[str, list[int]], results: BenchmarkResults, out_dir: Path,
) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib не установлен")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, lengths in chains.items():
        fig, ax = plt.subplots(figsize=(7, 4.5))
        bins = [length - 0.5 for length in range(max(lengths) + 2)]
        ax.hist(lengths, bins=bins, log=True)
        ax.set_ylim(0.8, len(lengths) * 1.2)
        ax.set_xlabel("Длина цепочки")
        ax.set_ylabel("Количество бакетов")
        ax.set_title(f"Длины цепочек: {name}")
        ax.grid(True, axis="y", which="both", linewidth=0.3)

        fig.tight_layout()
        path = out_dir / f"lab08_{name}_chains.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        print(f"График сохранён: {path.name}")

    for operation, series in results.items():
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for name, points in series.items():
            alphas = [alpha for alpha, _ in points]
            times = [elapsed for _, elapsed in points]
            ax.plot(alphas, times, marker="o", label=name)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks(ALPHAS, labels=[str(alpha) for alpha in ALPHAS])
        ax.set_xlabel("Начальный коэффициент загрузки HashTable α")
        ax.set_ylabel("Время, мкс/операция")
        ax.set_title(f"Время операции {operation}")
        ax.grid(True, which="both", linewidth=0.3)
        ax.legend()

        fig.tight_layout()
        path = out_dir / f"lab08_{operation}_time.png"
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
    chains = chain_length_experiment(seed)
    results = run_benchmarks(seed)
    plot_results(chains, results, Path(__file__).resolve().parent / "graphs")


if __name__ == "__main__":
    main()
