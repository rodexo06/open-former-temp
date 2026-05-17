# Plano: Modularização da Codebase do Agente Normer

## 1. Feature Summary

Refatorar a codebase atual (hoje concentrada em [app.py](app.py) com ~500 LOC e em [tracing.py](tracing.py)) em um pacote Python `normer/` com módulos coesos por responsabilidade (config, logging, RAG, tools, agente, UI). Objetivo: aderir a PEP 8, eliminar imports dentro de funções, padronizar logging com níveis, aplicar SOLID **sem injeção de dependências formal** (composição direta + funções factory), e preparar o terreno para escalar o agente LangChain (cache de embeddings/índice, troca de LLM, novas tools) sem alterar comportamento observável.

> Não há spec regulatório associado: este é um trabalho puramente estrutural. Nenhuma regra do BACEN, coluna do dicionário de dados ou contrato de tool é alterado.

## 2. Risk & Impact

| Área | Risco | Severidade | Mitigação |
|---|---|---|---|
| FAISS index cache | Quebra de `data/faiss_index/` se a função de chunking mudar de assinatura/comportamento | **Alta** | Manter `split_by_normative_structure` byte-equivalente; só mover de arquivo. QA compara hash do índice gerado antes/depois. |
| Contrato das `@tool` | Renomear/mover tools quebra prompt do agente | **Alta** | Preservar nomes (`consultar_norma_bacen`, `buscar_artigo`, `consultar_dicionario_dados`), docstrings e assinaturas exatamente. |
| `tracing.py` | PM não pode modificar — testes em [tests/test_tracing.py](tests/test_tracing.py) dependem do módulo top-level | **Bloqueio** | `tracing.py` permanece intocado. Novo pacote `normer/` apenas o **importa**. |
| `app.py` | PM não pode modificar | **Bloqueio** | `app.py` permanece como entrypoint Streamlit; ele passa a importar de `normer.*` em vez de definir tudo inline. **Esta movimentação é tarefa de Dev, não de PM.** |
| Streamlit cache | `@st.cache_resource` precisa continuar envolvendo a factory do vectorstore | Média | Manter o decorador no ponto de uso (camada UI/`app.py`), não dentro do módulo de domínio puro. |
| Logging | Uso atual de `print()` espalhado | Baixa | Substituir por `logging.getLogger(__name__)` com níveis INFO/ERROR; sem mudar a mensagem semântica. |
| Performance/escala | Recriação do `AgentExecutor` a cada clique | Média | Documentar como follow-up; **fora do escopo desta fase** para manter PRs pequenos. |

## 3. Task Breakdown

Estrutura-alvo:

```
normer/
  __init__.py
  config.py          # paths, constantes, model names
  logging_setup.py   # configure_logging()
  rag/
    __init__.py
    chunking.py      # split_by_normative_structure
    hashing.py       # calculate_file_hash
    vectorstore.py   # build_or_load_vectorstore(embeddings)
    embeddings.py    # build_embeddings()
  agent/
    __init__.py
    prompts.py       # DEFAULT_SYSTEM_PROMPT
    tools.py         # factory build_tools(vectorstore, search_depth)
    executor.py      # build_agent_executor(api_key, vectorstore, search_depth, system_prompt_text)
  ui/
    __init__.py
    rendering.py     # normalize_agent_output(), render_intermediate_steps()
```

### T1 — Scaffold do pacote `normer/` e config
- **Owner:** dev
- **Arquivos:** `normer/__init__.py`, `normer/config.py`, `normer/logging_setup.py`
- **Acceptance:**
  - `normer/config.py` expõe constantes hoje hard-coded: `SOURCE_FILE = Path("data/norma_bacen.txt")`, `INDEX_DIR`, `INDEX_PATH`, `HASH_PATH`, `DICIONARIO_PATH`, `EMBEDDING_MODEL_NAME`, `LLM_MODEL_NAME = "gemini-2.5-flash"`, `LLM_TEMPERATURE = 0.1`, `MAX_AGENT_ITERATIONS = 12`.
  - `normer/logging_setup.py` define `configure_logging(level: int = logging.INFO) -> None` e `get_logger(name)`. Idempotente.
  - Sem imports dentro de funções; tudo no topo do arquivo.
- **Depends on:** —

### T2 — QA do scaffold
- **Owner:** qa
- **Arquivos:** `tests/test_config.py`, `tests/test_logging_setup.py`
- **Acceptance:**
  - Testa que paths em `config.py` são `Path` e apontam para `data/...`.
  - Testa que `configure_logging()` chamado duas vezes não duplica handlers.
- **Depends on:** T1

### T3 — Extrair módulo RAG (chunking + hash + embeddings + vectorstore)
- **Owner:** dev
- **Arquivos:** `normer/rag/chunking.py`, `normer/rag/hashing.py`, `normer/rag/embeddings.py`, `normer/rag/vectorstore.py`, `normer/rag/__init__.py`
- **Acceptance:**
  - `split_by_normative_structure(text: str) -> list[Document]` movida **byte-equivalente** (mesmos regex, mesmos thresholds 50/1500, mesmo sub-splitter `chunk_size=3000, overlap=400`).
  - `calculate_file_hash(path: Path) -> str` aceita `Path` (não `str`).
  - `build_embeddings() -> HuggingFaceEmbeddings` (sem `@st.cache_resource` — caching é responsabilidade da camada UI).
  - `build_or_load_vectorstore(embeddings) -> FAISS` lê paths de `config.py`, usa `logging` no lugar de `print`, e mantém a mesma lógica de cache por hash.
  - Nenhum `import streamlit` neste módulo.
- **Depends on:** T1

### T4 — QA do RAG
- **Owner:** qa
- **Arquivos:** `tests/test_chunking.py`, `tests/test_hashing.py`
- **Acceptance:**
  - Chunking: sobre uma string sintética com TÍTULO/CAPÍTULO/Art. produz documentos com metadados corretos e descarta chunks <50 chars.
  - Hashing: dois conteúdos iguais → mesmo hash; mudança de 1 byte → hash diferente.
  - **Não** testa `build_or_load_vectorstore` em CI (custoso); marcar como `@pytest.mark.manual`.
- **Depends on:** T3

### T5 — Extrair tools e prompt
- **Owner:** dev
- **Arquivos:** `normer/agent/prompts.py`, `normer/agent/tools.py`
- **Acceptance:**
  - `prompts.py` exporta `DEFAULT_SYSTEM_PROMPT` (string idêntica à atual em [app.py](app.py)).
  - `tools.py` expõe `build_tools(vectorstore, search_depth: int = 8) -> list`. As três `@tool` (`consultar_norma_bacen`, `buscar_artigo`, `consultar_dicionario_dados`) são definidas **dentro** dessa factory para capturar `vectorstore`/`search_depth` via closure — nomes, docstrings e retorno preservados literalmente (são parte do contrato com o LLM).
  - Caminho do dicionário lido de `config.DICIONARIO_PATH`.
- **Depends on:** T1

### T6 — QA das tools
- **Owner:** qa
- **Arquivos:** `tests/test_tools.py`
- **Acceptance:**
  - `consultar_dicionario_dados("garantia")` retorna JSON com pelo menos uma linha contendo "garantia" em algum campo.
  - `consultar_dicionario_dados("inexistente_xyz")` retorna a string "Nenhuma coluna encontrada para o(s) filtro(s).".
  - Verifica que os três nomes de tool e suas docstrings (primeira linha) batem exatamente com os valores anteriores — guarda o contrato com o prompt.
- **Depends on:** T5

### T7 — Extrair executor do agente
- **Owner:** dev
- **Arquivos:** `normer/agent/executor.py`, `normer/agent/__init__.py`
- **Acceptance:**
  - `build_agent_executor(api_key, vectorstore, search_depth=8, system_prompt_text=None) -> AgentExecutor`.
  - Mesmo `ChatPromptTemplate`, mesmo `create_tool_calling_agent`, mesmos kwargs do `AgentExecutor` (`verbose=True`, `max_iterations=MAX_AGENT_ITERATIONS`, `return_intermediate_steps=True`, `stream_runnable=False`).
  - Mantém o `try/except` de import LangChain classic vs novo no topo do módulo (não dentro da função).
- **Depends on:** T5

### T8 — Extrair helpers de UI (puros, sem `st.*`)
- **Owner:** dev
- **Arquivos:** `normer/ui/rendering.py`
- **Acceptance:**
  - `normalize_agent_output(raw_output) -> str` encapsula o bloco que hoje trata `list`/`dict`/`str` do Gemini em [app.py](app.py).
  - Função pura, testável, sem `streamlit`.
- **Depends on:** T1

### T9 — QA do rendering
- **Owner:** qa
- **Arquivos:** `tests/test_rendering.py`
- **Acceptance:**
  - Cobre os três caminhos: lista de blocos `{"type":"text","text":...}`, dict com `text`/`content`, string simples, e o caso vazio que retorna o placeholder italic.
- **Depends on:** T8

### T10 — Integração final em `app.py` (Dev)
- **Owner:** dev
- **Arquivos:** [app.py](app.py)
- **Acceptance:**
  - `app.py` reduz para uma camada fina de UI Streamlit que: (a) chama `configure_logging()`, (b) usa `@st.cache_resource` em torno de uma função local que chama `build_embeddings()` + `build_or_load_vectorstore()`, (c) lê `DEFAULT_SYSTEM_PROMPT` de `normer.agent.prompts`, (d) chama `build_agent_executor(...)` no clique, (e) usa `normalize_agent_output(...)` em vez do bloco inline.
  - Imports do módulo `tracing` permanecem inalterados (top-level, mesmos nomes).
  - Comportamento observável idêntico: mesmo título, mesmos widgets, mesmas mensagens.
  - **Nota:** PM não escreve este código; apenas valida o diff produzido por dev.
- **Depends on:** T2, T4, T6, T7, T9

### T11 — QA de integração (gate final)
- **Owner:** qa
- **Arquivos:** `tests/test_app_smoke.py` (opcional) + checklist manual
- **Acceptance:**
  - `pytest -q` passa (incluindo os testes existentes em [tests/test_tracing.py](tests/test_tracing.py)).
  - `streamlit run app.py` sobe sem erros, vectorstore reaproveita índice existente (hash bate, não recria).
  - Smoke test manual com cenário curto (sem chave Gemini válida → erro amigável; com chave → resposta gerada).
- **Depends on:** T10

## 4. Test Strategy

| Acceptance | Forma de validação |
|---|---|
| Estrutura e config (T1, T2) | Unit tests `test_config.py`, `test_logging_setup.py` |
| Chunking byte-equivalente (T3, T4) | Unit test sobre string sintética + comparação manual do `source_hash.txt` antes/depois |
| Tool contract preservado (T5, T6) | Unit test inspecionando `tool.name` e `tool.description` |
| Normalização de output Gemini (T8, T9) | Unit test parametrizado |
| Executor LangChain (T7) | **Não** testar com Gemini real em CI; cobrir construção via assert do tipo `AgentExecutor` e `len(tools) == 3` |
| Integração end-to-end (T10, T11) | Manual: `streamlit run app.py` + 1 cenário; opt-in se uma chave Gemini estiver configurada |

## 5. Rollout Notes

- Não é necessário deletar `data/faiss_index/index/` — o chunking permanece byte-equivalente, então `source_hash.txt` continua válido. Se mesmo assim o hash mudar, o cache se reconstrói automaticamente na primeira execução (custo: ~30–60s).
- Nenhuma nova variável de ambiente.
- `requirements.txt` não muda.
- Atualizar [README.md](README.md) (tarefa de Dev em T10, não documentada aqui) com a nova estrutura de pastas.

## 6. Definition of Done

- [ ] Pacote `normer/` criado com a estrutura proposta na seção 3.
- [ ] `app.py` reduzido a camada de UI; nenhum regex/loader/tool/prompt definido inline.
- [ ] Zero `print()` em código de domínio (`normer/rag`, `normer/agent`); apenas `logging`.
- [ ] Zero imports dentro de funções nos novos módulos.
- [ ] Nomes/docstrings/assinaturas das três `@tool` inalterados.
- [ ] `tracing.py` e `tests/test_tracing.py` intocados.
- [ ] `pytest -q` verde.
- [ ] `streamlit run app.py` sobe e responde a um cenário de teste end-to-end.
- [ ] [README.md](README.md) atualizado com nova árvore de diretórios.

## Handoff

Próximo agente: **dev**
Primeira tarefa: **T1 — Scaffold do pacote `normer/` e config**.
