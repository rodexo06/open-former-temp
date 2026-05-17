---
description: "Use when modifying Normer Python architecture, Streamlit UI, RAG retrieval, agent tools, prompts, configuration, or tests. Enforces separation of concerns across app.py, normer/ui, normer/rag, normer/agent, normer/config.py, and tests."
applyTo: "**/*.py"
---
# Separation of Concerns

- Always keep Streamlit presentation and page rendering in `app.py` or `normer/ui/`; do not put retrieval, embedding, vector store, prompt, or agent orchestration logic in UI code.
- Always keep RAG responsibilities inside `normer/rag/`: chunking, embeddings, hashing, indexing, and vector store access belong there, behind focused functions.
- Always keep agent orchestration inside `normer/agent/`: prompts, tool definitions, and executor wiring belong there, while tools should delegate domain work to lower-level modules.
- Always keep regulatory/domain analysis logic that powers agent capabilities in `normer/agent/tools.py` or focused helpers under `normer/agent/`; do not bury it in UI rendering or low-level RAG infrastructure.
- Always keep configuration and environment-derived defaults in `normer/config.py`; do not scatter hard-coded paths, model names, or runtime settings through feature code.
- When a change crosses module boundaries, expose a small explicit function or object at the lower-level boundary and wire it from the outer layer.
- Add or update focused tests under `tests/` for behavior changes, matching the module being changed when possible.
