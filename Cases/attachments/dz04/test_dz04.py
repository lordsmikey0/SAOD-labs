import json
from pathlib import Path
from runpy import run_path

import pytest


DZ04 = run_path(str(Path(__file__).with_name("dz04-semantic-matching-starter.py")))


def test_exact_order_preserves_tie_rule_at_k_boundary():
    query = [2.0, 0.0]
    vectors = [[-1.0, 0.0], [1.0, 1.0], [4.0, 0.0], [2.0, 0.0]]
    assert DZ04["exact_top_k"](query, vectors, 1) == [2]
    assert DZ04["exact_top_k"](query, vectors, 10) == [2, 3, 1, 0]
    assert DZ04["exact_top_k"](query, vectors, 0) == []


def test_exact_rejects_zero_norm():
    with pytest.raises(ValueError, match="ненулевые"):
        DZ04["exact_top_k"]([0.0, 0.0], [[1.0, 0.0]], 1)


def test_lsh_reranks_one_bucket_and_does_not_fill_empty_results():
    planes = [[1.0, 0.0], [0.0, 1.0]]
    base = [[2.0, 1.0], [4.0, 2.0], [1.0, 4.0], [2.0, -0.5]]
    table = DZ04["BucketHashTable"](n_slots=1)
    for i in reversed(range(len(base))):
        table.add(DZ04["lsh_signature"](base[i], planes), i)
    query = [2.0, 1.0]
    assert DZ04["lsh_top_k"](query, base, 1, planes, table) == [0]
    assert DZ04["lsh_top_k"](query, base, 10, planes, table) == [0, 1, 2]
    assert DZ04["lsh_top_k"]([-1.0, -1.0], base, 3, planes, table) == []


def test_signature_includes_zero_projection_and_has_known_bit_order():
    planes = [[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]]
    assert DZ04["lsh_signature"]([2.0, 0.0], planes) == 0b011
    assert DZ04["lsh_signature"]([-1.0, -1.0], planes) == 0b100


def test_relevance_is_separate_from_neighbor_recall():
    quality = DZ04["_quality"]([[0, 1], []], [{"a", "b", "c"}, {"a"}], ["a", "b", "c"])
    assert quality == {"precision_at_k": 0.1, "hit_rate": 0.5, "relevance_recall": 1 / 3}
    assert DZ04["recall_at_k"]([0, 1, 2], [1, 1, 3]) == 1 / 3


def test_checks_ground_truth_ids(tmp_path):
    path = tmp_path / "truth.json"
    path.write_text(json.dumps({"matches": {"r1": ["v1"], "r2": ["unknown"]}}))
    with pytest.raises(ValueError, match="известные вакансии"):
        DZ04["_load_relevant"](path, ["r2", "r1"], ["v1"])
    path.write_text(json.dumps({"matches": {"r1": ["v1"], "r2": ["v2"]}}))
    assert DZ04["_load_relevant"](path, ["r2", "r1"], ["v1", "v2"]) == [{"v2"}, {"v1"}]
