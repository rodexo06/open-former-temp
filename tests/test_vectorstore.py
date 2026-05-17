from __future__ import annotations

from types import SimpleNamespace

from normer.rag.vectorstore import _install_gpu_thread_lock, _maybe_enable_faiss_gpu


class _DummyVectorstore:
    def __init__(self):
        self.index = "cpu-index"
        self.calls: list[str] = []

    def similarity_search(self, query, k=10, filter=None):
        self.calls.append("similarity_search")
        return [query, k, filter]

    def max_marginal_relevance_search(self, query, k=10, fetch_k=20):
        self.calls.append("max_marginal_relevance_search")
        return [query, k, fetch_k]


def test_install_gpu_thread_lock_wraps_search_methods():
    vectorstore = _DummyVectorstore()

    _install_gpu_thread_lock(vectorstore)

    assert vectorstore.similarity_search("abc")[0] == "abc"
    assert vectorstore.max_marginal_relevance_search("def")[0] == "def"
    assert vectorstore.calls == [
        "similarity_search",
        "max_marginal_relevance_search",
    ]
    assert getattr(vectorstore, "_faiss_gpu_lock", None) is not None


def test_maybe_enable_faiss_gpu_keeps_cpu_when_gpu_support_missing(monkeypatch):
    vectorstore = _DummyVectorstore()

    monkeypatch.setattr("normer.rag.vectorstore.VECTORSTORE_DEVICE", "cuda")
    monkeypatch.setattr(
        "normer.rag.vectorstore._load_faiss_module",
        lambda: SimpleNamespace(),
    )

    result = _maybe_enable_faiss_gpu(vectorstore)

    assert result is vectorstore
    assert result.index == "cpu-index"
    assert getattr(result, "_faiss_runtime_device", None) is None


def test_maybe_enable_faiss_gpu_moves_index_and_installs_lock(monkeypatch):
    vectorstore = _DummyVectorstore()

    class _FakeFaissModule:
        class StandardGpuResources:
            pass

        @staticmethod
        def index_cpu_to_gpu(resources, gpu_id, index):
            return f"gpu:{gpu_id}:{index}"

    monkeypatch.setattr("normer.rag.vectorstore.VECTORSTORE_DEVICE", "cuda")
    monkeypatch.setattr("normer.rag.vectorstore.VECTORSTORE_GPU_ID", 1)
    monkeypatch.setattr(
        "normer.rag.vectorstore._load_faiss_module",
        lambda: _FakeFaissModule(),
    )

    result = _maybe_enable_faiss_gpu(vectorstore)

    assert result.index == "gpu:1:cpu-index"
    assert result._faiss_runtime_device == "cuda"
    assert getattr(result, "_faiss_gpu_resources", None) is not None
    assert getattr(result, "_faiss_gpu_lock", None) is not None
