from pathlib import Path
from runpy import run_path


DZ02 = run_path(str(Path(__file__).with_name("dz02-bst-height-starter.py")))


def test_descending_chain_beyond_recursion_depth():
    keys = list(range(1500, 0, -1))
    tree = DZ02["build_bst"](keys)
    assert DZ02["inorder_keys"](tree) == sorted(keys)
    assert DZ02["tree_height"](tree) == 1499
    assert DZ02["avg_depth"](tree) == 749.5


def test_insert_returns_same_root_and_rejects_duplicate():
    insert = DZ02["insert_iter"]
    root = insert(None, 5)
    assert insert(root, 3) is root
    assert insert(root, 6) is root
    assert insert(root, 3) is root
    assert DZ02["inorder_keys"](root) == [3, 5, 6]
