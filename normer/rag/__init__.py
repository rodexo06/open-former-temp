"""RAG primitives: chunking, hashing, embeddings, vectorstore."""
from normer.rag.chunking import split_by_normative_structure
from normer.rag.embeddings import build_embeddings
from normer.rag.hashing import calculate_file_hash
from normer.rag.vectorstore import build_or_load_vectorstore

__all__ = [
    "split_by_normative_structure",
    "build_embeddings",
    "calculate_file_hash",
    "build_or_load_vectorstore",
]
