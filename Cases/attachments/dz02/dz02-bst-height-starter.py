#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 2. Эксперимент: высота BST и деградация операций.

Запуск: python dz02-bst-height-starter.py --variant N
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
import time
from pathlib import Path
from runpy import run_path

# ---------------------------------------------------------------------------
# 1. Узел и итеративная вставка
#    Внимание: на упорядоченном потоке дерево вырождается в список глубиной
#    до 10^4, поэтому вставка и обходы должны быть итеративными —
#    рекурсивные варианты вызовут RecursionError.
# ---------------------------------------------------------------------------


LAB05 = run_path(str(
    Path(__file__).resolve().parents[3] / "M3-trees" / "attachments" / "lab05"
    / "lab05-bst-starter.py"
))
Node = LAB05["Node"]
BST = LAB05["BST"]
expect = LAB05["expect"]


def insert_iter(root: Node | None, key: int) -> Node:
    """Вставляет ключ итеративным методом из ЛР 5 и возвращает корень."""
    tree = BST()
    tree.root = root
    tree.insert(key)
    return tree.root


def build_bst(keys: list[int]) -> Node | None:
    """Строит BST последовательной итеративной вставкой ключей."""
    tree = BST()
    for key in keys:
        tree.insert(key)
    return tree.root


# ---------------------------------------------------------------------------
# 2. Измеряемые величины: высота и средняя глубина узла
# ---------------------------------------------------------------------------


def _depths(root: Node | None):
    """Глубины узлов при итеративном обходе DFS."""
    stack = [(root, 0)] if root is not None else []
    while stack:
        node, depth = stack.pop()
        yield depth
        if node.right is not None:
            stack.append((node.right, depth + 1))
        if node.left is not None:
            stack.append((node.left, depth + 1))


def tree_height(root: Node | None) -> int:
    """Максимальное число рёбер от корня до листа. Для пустого дерева −1."""
    return max(_depths(root), default=-1)


def sum_depths(root: Node | None) -> int:
    """Сумма глубин всех узлов, глубина корня равна нулю."""
    return sum(_depths(root))


def count_nodes(root: Node | None) -> int:
    """Число узлов дерева."""
    return sum(1 for _ in _depths(root))


def avg_depth(root: Node | None) -> float:
    """Средняя глубина узла, 0.0 для пустого дерева."""
    count = count_nodes(root)
    return sum_depths(root) / count if count else 0.0


def inorder_keys(root: Node | None) -> list[int]:
    """Ключи in-order-обхода с явным стеком."""
    keys = []
    stack = []
    current = root
    while current is not None or stack:
        while current is not None:
            stack.append(current)
            current = current.left
        current = stack.pop()
        keys.append(current.key)
        current = current.right
    return keys


# ---------------------------------------------------------------------------
# 3. Верификация (шаги 1–3 методики docs/ai-verification.md)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Граничные деревья, аналитические значения, сверка с эталоном sorted()."""
    single = build_bst([42])
    small = build_bst([2, 1, 3])
    n = 100
    degenerate = build_bst(list(range(1, n + 1)))
    for root, height, size, total, mean in (
        (None, -1, 0, 0, 0.0),
        (single, 0, 1, 0, 0.0),
        (small, 1, 3, 2, 2 / 3),
        (degenerate, n - 1, n, n * (n - 1) // 2, (n - 1) / 2),
    ):
        expect((tree_height(root), count_nodes(root), sum_depths(root), avg_depth(root))
               == (height, size, total, mean), f"аналитическая сверка дерева из {size} узлов")

    # Сверка с эталоном стандартной библиотеки: инвариант BST —
    # in-order-обход совпадает с sorted() на случайных наборах ключей
    rng = random.Random(0)
    for _ in range(200):
        keys = rng.sample(range(-1000, 1000), rng.randint(1, 60))
        root = build_bst(keys)
        expect(inorder_keys(root) == sorted(keys), f"порядок узлов на входе {keys}")
        expect(count_nodes(root) == len(keys), f"число узлов на входе {keys}")
    expect(inorder_keys(build_bst([4, 2, 4])) == [2, 4], "дубликат ключа")
    print("self_check: OK (границы, цепочка, дубликаты и 200 сверок с sorted)")


# ---------------------------------------------------------------------------
# 4. Эксперимент и каркас замеров (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

SIZES = [100, 300, 1_000, 3_000, 10_000]  # геометрический шаг, n до 10^4
REPEATS = 5


def random_keys(n: int, rng: random.Random) -> list[int]:
    """Случайная перестановка упорядоченного потока (по seed варианта)."""
    return rng.sample(range(1, n + 1), n)


def ordered_keys(n: int) -> list[int]:
    """n упорядоченных ключей 1..n — худший поток вставок для BST."""
    return list(range(1, n + 1))


def bench_search(root: Node | None, queries: list[int]) -> float:
    """Медиана времени поиска всей серии запросов в BST из ЛР 5."""
    tree = BST()
    tree.root = root

    def run() -> None:
        for query in queries:
            tree.search(query)

    run()
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        run()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def plot_results(rows: list[dict], out_dir: Path) -> None:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), layout="constrained")
    sizes = [row["n"] for row in rows]
    metrics = (("height", "Высота дерева"), ("depth", "Средняя глубина"))
    for ax, (metric, label) in zip(axes, metrics):
        for stream, stream_name in (("random", "Случайный"), ("ordered", "Упорядоченный")):
            ax.loglog(sizes, [row[f"{metric}_{stream}"] for row in rows],
                      marker="o", label=stream_name)
        ax.loglog(sizes, [row["log2_n"] for row in rows], "--", label=r"$\log_2 n$")
        ax.loglog(sizes, sizes, ":", label=r"$n$")
        ax.set(xlabel="Ключи, n", ylabel=f"{label}, рёбра")
        ax.grid(True, which="both", alpha=0.25)
        ax.legend()
    fig.savefig(out_dir / "bst_shapes.png", dpi=150)
    plt.close(fig)


def run_experiment(seed: int, out_dir: Path | None = None) -> None:
    """Измеряет форму деревьев и время поиска на одинаковых сериях запросов."""
    rng = random.Random(seed)
    query_rng = random.Random(seed + 1)
    rows = []
    for n in SIZES:
        # Перестановка одного набора исключает различия в составе запросов.
        ordered = ordered_keys(n)
        shuffled = random_keys(n, rng)
        root_rand = build_bst(shuffled)
        root_ord = build_bst(ordered)
        expect(inorder_keys(root_rand) == inorder_keys(root_ord) == ordered,
               f"наблюдаемые деревья n={n}: множества ключей различаются")
        queries = query_rng.choices(ordered, k=200) + list(range(n + 1, n + 21))
        query_rng.shuffle(queries)
        row = dict(n=n, height_random=tree_height(root_rand),
                   depth_random=avg_depth(root_rand), height_ordered=tree_height(root_ord),
                   depth_ordered=avg_depth(root_ord), log2_n=math.log2(n),
                   queries=len(queries), search_random_s=bench_search(root_rand, queries),
                   search_ordered_s=bench_search(root_ord, queries))
        rows.append(row)
        print(f"n={n:5} h={row['height_random']:4}/{row['height_ordered']:5}"
              f" d={row['depth_random']:6.2f}/{row['depth_ordered']:7.2f}"
              f" поиск серии={row['search_random_s']:.6f}/{row['search_ordered_s']:.6f} с")
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / "experiment.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        plot_results(rows, out_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent,
                    help="каталог результатов")
    ap.add_argument("--self-check-only", action="store_true", help="только самопроверка")
    args = ap.parse_args()
    self_check()
    if not args.self_check_only:
        print(f"Вариант {args.variant}, seed={30 + args.variant}, повторы={REPEATS}")
        run_experiment(30 + args.variant, args.out)


if __name__ == "__main__":
    main()
