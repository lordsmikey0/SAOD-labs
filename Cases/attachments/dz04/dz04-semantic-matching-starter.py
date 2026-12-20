#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 4. Семантический подбор резюме и вакансий на псевдоэмбеддингах.

Из корня репозитория: python scripts/generate_data.py --variant N --only embeddings
Запуск: python dz04-semantic-matching-starter.py --variant N [--data каталог]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
import math
import random
import statistics
import time
from pathlib import Path

import numpy as np

Vector = list[float]
ROOT = Path(__file__).resolve().parents[3]

# ---------------------------------------------------------------------------
# 0. Параметры и отладочные данные: кластерные псевдо-эмбеддинги «профессий»
# ---------------------------------------------------------------------------

DIM = 24                 # размерность векторов (в данных варианта: 16–32)
N_CLUSTERS = 8           # число кластеров-«профессий»
K = 10                   # k ближайших вакансий для каждого резюме
M_BITS = [4, 8, 12, 16]  # число гиперплоскостей (бит подписи) для сравнения
REPEATS = 5              # повторов на замер (методика — docs/reproducibility.md)


def make_clustered_vectors(rng: random.Random, count: int, dim: int = DIM,
                           n_clusters: int = N_CLUSTERS) -> list[Vector]:
    """Отладочные псевдо-эмбеддинги: центр случайной «профессии» + гауссов шум."""
    centers = [[rng.gauss(0.0, 1.0) for _ in range(dim)] for _ in range(n_clusters)]
    vectors: list[Vector] = []
    for _ in range(count):
        center = centers[rng.randrange(n_clusters)]
        vectors.append([x + rng.gauss(0.0, 0.35) for x in center])
    return vectors


# ---------------------------------------------------------------------------
# 1. Точный поиск: косинусная близость и линейный скан
#    (векторные операции можно ускорить numpy, логика поиска — собственная)
# ---------------------------------------------------------------------------


def _unit_rows(vectors) -> np.ndarray:
    rows = np.array(vectors, dtype=np.float64)
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if np.any(~np.isfinite(norms) | (norms == 0)):
        raise ValueError("Ожидаются конечные ненулевые векторы")
    return rows / norms


def cosine_similarity(u: Vector, v: Vector) -> float:
    """Скалярное произведение двух нормированных векторов, O(d)."""
    unit_u, unit_v = _unit_rows([u, v])
    return float(unit_u @ unit_v)


def _rank(query: np.ndarray, base: np.ndarray, ids, k: int) -> list[int]:
    """Отбирает k наибольших оценок, равенство разрешает меньший индекс."""
    scores = np.einsum("nd,d->n", base, query)
    top = heapq.nsmallest(k, zip(ids, scores), key=lambda pair: (-pair[1], pair[0]))
    return [index for index, _ in top]


def exact_top_k(query: Vector, base: list[Vector], k: int) -> list[int]:
    """Точный линейный скан по косинусу, O(n·d + n·log(k + 1))."""
    if len(base) == 0 or k <= 0:
        return []
    return _rank(_unit_rows([query])[0], _unit_rows(base), range(len(base)), k)


# ---------------------------------------------------------------------------
# 2. Ускорение: LSH-подпись случайными гиперплоскостями
#    + собственная хеш-таблица бакетов (по образцу ЛР 8)
# ---------------------------------------------------------------------------


def random_hyperplanes(m: int, dim: int, rng: random.Random) -> list[Vector]:
    """m нормалей с независимыми стандартными гауссовыми координатами."""
    return [[rng.gauss(0.0, 1.0) for _ in range(dim)] for _ in range(m)]


def lsh_signature(v: Vector, planes: list[Vector]) -> int:
    """Собирает биты знаков проекций в целое, включая ноль в полупространство 1."""
    if len(planes) == 0:
        return 0
    return sum(1 << i for i, projection in enumerate(np.asarray(planes) @ v)
               if projection >= 0)


class BucketHashTable:
    """Подпись → индексы векторов. Коллизии обрабатываются цепочками."""

    def __init__(self, n_slots: int = 1024) -> None:
        if n_slots <= 0:
            raise ValueError("Нужно положительное число слотов")
        self._slots: list[list[tuple[int, list[int]]]] = [[] for _ in range(n_slots)]

    def _slot_index(self, signature: int) -> int:
        return signature % len(self._slots)

    def add(self, signature: int, index: int) -> None:
        bucket = self._slots[self._slot_index(signature)]
        for existing, indices in bucket:
            if signature == existing:
                indices.append(index)
                return
        bucket.append((signature, [index]))

    def get(self, signature: int) -> list[int]:
        for existing, indices in self._slots[self._slot_index(signature)]:
            if signature == existing:
                return indices
        return []


def lsh_top_k(query: Vector, base: list[Vector], k: int,
              planes: list[Vector], table: BucketHashTable) -> list[int]:
    """Точный отбор только среди векторов с подписью запроса."""
    if k <= 0:
        return []
    indices = table.get(lsh_signature(query, planes))
    if not indices:
        return []
    unit_query = _unit_rows([query])[0]
    unit_candidates = _unit_rows([base[i] for i in indices])
    return _rank(unit_query, unit_candidates, indices, k)


def recall_at_k(exact_ids: list[int], approx_ids: list[int]) -> float:
    """Доля различных элементов точного ответа, найденных приближённо."""
    reference = set(exact_ids)
    return len(reference.intersection(approx_ids)) / len(reference) if reference else 0.0


# ---------------------------------------------------------------------------
# 3. Репрезентативные тесты и сверка с эталоном (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------


def _reference_cosine(u: Vector, v: Vector) -> float:
    """Эталон из стандартной библиотеки: косинус через math.fsum и math.sqrt."""
    dot = math.fsum(x * y for x, y in zip(u, v))
    norm_u = math.sqrt(math.fsum(x * x for x in u))
    norm_v = math.sqrt(math.fsum(y * y for y in v))
    return dot / (norm_u * norm_v)


def _reference_top_k(query: Vector, base: list[Vector], k: int) -> list[int]:
    """Эталон точного поиска: sorted() по убыванию косинуса, при равенстве — индекс."""
    order = sorted(range(len(base)),
                   key=lambda i: (-_reference_cosine(query, base[i]), i))
    return order[:k]


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(f"Самопроверка: {message}")


def self_check() -> None:
    """Проверяет границы, независимый точный эталон, подписи и коллизии."""
    x = [1.0, 0.0]
    _expect(cosine_similarity(x, [-1.0, 0.0]) == -1.0, "противоположные векторы")
    _expect(cosine_similarity(x, [0.0, 1.0]) == 0.0, "ортогональные векторы")
    _expect(exact_top_k(x, [], 5) == [], "пустая база")
    _expect(exact_top_k(x, [x], 5) == [0], "один вектор при k > размера")
    _expect(exact_top_k(x, [x, x, [-1.0, 0.0]], 2) == [0, 1], "ничья по индексу")
    _expect(exact_top_k(x, [[1.0, 1.0], [1.0, 0.1]], 5) == [1, 0], "k > размера базы")

    rng = random.Random(0)
    for _ in range(200):
        base = [[rng.gauss(0.0, 1.0) for _ in range(5)]
                for _ in range(rng.randint(1, 40))]
        query = [rng.gauss(0.0, 1.0) for _ in range(5)]
        k = rng.randint(1, len(base) + 2)
        _expect(exact_top_k(query, base, k) == _reference_top_k(query, base, k),
                "точный поиск против sorted и math.fsum")

    planes = random_hyperplanes(6, 5, random.Random(2))
    vec = [0.5, -1.0, 2.0, 0.1, -0.3]
    signature = lsh_signature(vec, planes)
    _expect(0 <= signature < 2 ** 6, "диапазон подписи")
    _expect(lsh_signature([2.0 * x for x in vec], planes) == signature, "масштаб вектора")
    table = BucketHashTable(n_slots=8)
    reference = {}
    rng = random.Random(1)
    for index in range(300):
        key = rng.randrange(64)
        table.add(key, index)
        reference.setdefault(key, []).append(index)
    _expect(all(table.get(key) == reference.get(key, []) for key in range(64)),
            "300 вставок в таблицу против dict")
    _expect(recall_at_k([1, 2], [1, 2]) == 1, "полный recall")
    _expect(recall_at_k([1, 2], [2, 2]) == 0.5, "recall с дубликатами")
    _expect(recall_at_k([1, 2], []) == recall_at_k([], [1]) == 0, "пустой recall")
    print("self_check: OK (200 сверок exact, 300 вставок в бакеты, границы recall)")
# ---------------------------------------------------------------------------
# 4. Эксперимент: время запроса и recall@k при разных m
#    (методика бенчмаркинга — docs/reproducibility.md)
# ---------------------------------------------------------------------------


def bench_per_query(fn, queries: list[Vector]) -> float:
    """Медиана времени запроса по пяти полным сериям после прогрева."""
    def run() -> None:
        for query in queries:
            fn(query)

    if len(queries) == 0:
        raise ValueError("Для замера нужен хотя бы один запрос")
    run()
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        run()
        times.append((time.perf_counter() - start) / len(queries))
    return statistics.median(times)


def load_vectors(path: Path) -> tuple[list[str], list[Vector]]:
    """Загружает таблицу векторов с уникальными идентификаторами."""
    ids = []
    vectors = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, [])
        if len(header) < 2 or header[0] != "id":
            raise ValueError(f"{path}: ожидаются id и координаты")
        for row in reader:
            if len(row) != len(header) or not row[0]:
                raise ValueError(f"{path}: неверная строка {reader.line_num}")
            ids.append(row[0])
            vectors.append([float(value) for value in row[1:]])
    if not ids or len(ids) != len(set(ids)):
        raise ValueError(f"{path}: ожидаются непустые данные и уникальные id")
    return ids, vectors


def _load_relevant(path: Path, queries: list[str], vacancies: list[str]) -> list[set[str]]:
    matches = json.loads(path.read_text(encoding="utf-8"))["matches"]
    if set(matches) != set(queries):
        raise ValueError("Эталон должен описывать все резюме набора")
    vacancy_ids = set(vacancies)
    relevant = [set(matches[id_]) for id_ in queries]
    if any(not ids or not ids.issubset(vacancy_ids) for ids in relevant):
        raise ValueError("Эталон должен ссылаться на известные вакансии")
    return relevant


def _quality(answers: list[list[int]], relevant: list[set[str]], ids: list[str]) -> dict:
    tp = [sum(ids[index] in expected for index in answer)
          for answer, expected in zip(answers, relevant, strict=True)]
    return dict(precision_at_k=statistics.fmean(n / K for n in tp),
                hit_rate=statistics.fmean(n > 0 for n in tp),
                relevance_recall=statistics.fmean(
                    n / len(expected) for n, expected in zip(tp, relevant, strict=True)))


def _plot(rows: list[dict], out_dir: Path) -> None:
    import matplotlib.pyplot as plt

    fig, (quality, candidates) = plt.subplots(1, 2, figsize=(11, 4.5), layout="constrained")
    lsh_rows = rows[1:]
    quality.axhline(1, linestyle=":", color="0.5", label="Точное совпадение")
    quality.scatter(rows[0]["query_ms"], rows[0]["recall_at_k"], marker="s", label="Линейный скан")
    quality.plot([row["query_ms"] for row in lsh_rows],
                 [row["recall_at_k"] for row in lsh_rows], marker="o", label="LSH")
    for i, row in enumerate(lsh_rows):
        y_offset = 7 if i % 2 == 0 else -13
        quality.annotate(f"m={row['m']}", (row["query_ms"], row["recall_at_k"]),
                         xytext=(7, y_offset), textcoords="offset points")
    quality.set(xlabel="Время запроса, мс (log)", ylabel="Recall@10 относительно точного поиска",
                xscale="log", ylim=(0, 1.07))
    quality.legend(loc="lower right")
    candidates.plot([row["m"] for row in lsh_rows],
                    [row["mean_candidates"] for row in lsh_rows], marker="o")
    candidates.set(xlabel="Число гиперплоскостей",
                   ylabel="Среднее число кандидатов", xticks=M_BITS)
    for ax in (quality, candidates):
        ax.grid(True, alpha=0.25)
    fig.savefig(out_dir / "time_recall.png", dpi=150)
    plt.close(fig)


def run_experiment(seed: int, data_dir: Path | None = None,
                   out_dir: Path | None = None) -> None:
    data_dir = data_dir if data_dir is not None else ROOT / "data" / "generated"
    query_path = data_dir / "embeddings_resumes.csv"
    vacancy_path = data_dir / "embeddings_vacancies.csv"
    truth_path = data_dir / "embeddings_ground_truth.json"
    query_ids, raw_queries = load_vectors(query_path)
    vacancy_ids, raw_base = load_vectors(vacancy_path)
    queries, vacancies = _unit_rows(raw_queries), _unit_rows(raw_base)
    dim = vacancies.shape[1]
    if queries.shape[1] != dim:
        raise ValueError("Размерности резюме и вакансий должны совпадать")
    relevant = _load_relevant(truth_path, query_ids, vacancy_ids)
    print(f"Seed={seed}: резюме {len(queries)}, вакансии {len(vacancies)}, "
          f"d={dim}, k={K}, повторы={REPEATS}")

    full_indices = range(len(vacancies))

    def exact(query):
        return _rank(query, vacancies, full_indices, K)

    exact_answers = [exact(query) for query in queries]
    reference_indices = range(0, len(queries), max(1, math.ceil(len(queries) / 12)))
    for i in reference_indices:
        _expect(exact_answers[i] == _reference_top_k(raw_queries[i], raw_base, K),
                f"проверка exact на входе {query_ids[i]}")
    print(f"Точный поиск против math.fsum на полных векторах: {len(reference_indices)} сверок")

    exact_ms = 1000 * bench_per_query(exact, queries)
    rows = [dict(method="exact", m=0, index_ms=0.0, query_ms=exact_ms, speedup=1.0,
                 recall_at_k=1.0, mean_candidates=float(len(vacancies)), empty_buckets=0,
                 enough_candidates=float(len(vacancies) >= K),
                 **_quality(exact_answers, relevant, vacancy_ids))]
    rng = random.Random(seed)
    # Общие первые гиперплоскости делают сравнение m вложенным.
    all_planes = np.array(random_hyperplanes(max(M_BITS), dim, rng))

    for m in M_BITS:
        planes = all_planes[:m]
        start = time.perf_counter()
        table = BucketHashTable(n_slots=max(8, len(vacancies)))
        for i, vector in enumerate(vacancies):
            table.add(lsh_signature(vector, planes), i)
        index_ms = 1000 * (time.perf_counter() - start)

        def approximate(query):
            ids = table.get(lsh_signature(query, planes))
            return _rank(query, vacancies[ids], ids, K) if ids else []

        approx_answers = [approximate(query) for query in queries]
        lengths = [len(table.get(lsh_signature(query, planes))) for query in queries]
        for i in reference_indices:
            candidate_ids = table.get(lsh_signature(queries[i], planes))
            reference_order = _reference_top_k(raw_queries[i],
                                               [raw_base[j] for j in candidate_ids], K)
            _expect(approx_answers[i] == [candidate_ids[j] for j in reference_order],
                    f"переранжирование LSH на {query_ids[i]}, m={m}")
        elapsed_ms = 1000 * bench_per_query(approximate, queries)
        rows.append(dict(method="lsh", m=m, index_ms=index_ms, query_ms=elapsed_ms,
                         speedup=exact_ms / elapsed_ms,
                         recall_at_k=statistics.fmean(
                             recall_at_k(a, b) for a, b in zip(exact_answers, approx_answers)),
                         mean_candidates=statistics.fmean(lengths), empty_buckets=lengths.count(0),
                         enough_candidates=statistics.fmean(length >= K for length in lengths),
                         **_quality(approx_answers, relevant, vacancy_ids)))

    for row in rows:
        print(f"{row['method']:5} m={row['m']:2}: {row['query_ms']:.4f} мс/запрос, "
              f"ускорение {row['speedup']:.2f}×, recall@{K}={row['recall_at_k']:.6f}, "
              f"precision@{K} по разметке={row['precision_at_k']:.6f}, "
              f"кандидатов {row['mean_candidates']:.2f}, пустых {row['empty_buckets']}")

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / "experiment.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        example = {
            "resume": query_ids[0],
            "exact_top_k": [vacancy_ids[i] for i in exact_answers[0]],
            "exact_relevant_count": sum(vacancy_ids[i] in relevant[0] for i in exact_answers[0]),
        }
        run = dict(variant=seed - 30, seed=seed, queries=len(queries), vacancies=len(vacancies),
                   dimension=dim, k=K, hyperplanes=M_BITS, repeats=REPEATS,
                   input_sha256={path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                 for path in (query_path, vacancy_path, truth_path)},
                   independent_reference_queries=[query_ids[i] for i in reference_indices],
                   example=example)
        (out_dir / "run.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _plot(rows, out_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "generated",
                    help="каталог CSV и эталонного JSON")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent,
                    help="каталог результатов")
    ap.add_argument("--self-check-only", action="store_true", help="только самопроверка")
    args = ap.parse_args()
    self_check()
    if args.self_check_only:
        return
    manifest_path = args.data / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["variant"] != args.variant:
            ap.error("Эмбеддинги сгенерированы для другого варианта")
    run_experiment(30 + args.variant, args.data, args.out)


if __name__ == "__main__":
    main()
