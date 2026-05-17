from normer.rag.hashing import calculate_file_hash, calculate_versioned_file_hash


def test_same_content_same_hash(tmp_path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("conteudo identico")
    b.write_text("conteudo identico")
    assert calculate_file_hash(a) == calculate_file_hash(b)


def test_one_byte_change_changes_hash(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("payload")
    h1 = calculate_file_hash(a)
    a.write_text("Payload")
    h2 = calculate_file_hash(a)
    assert h1 != h2


def test_versioned_hash_changes_with_strategy_version(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("payload")
    h1 = calculate_versioned_file_hash(a, "article-v1")
    h2 = calculate_versioned_file_hash(a, "article-v2")
    assert h1 != h2
    assert h1.endswith(calculate_file_hash(a))
