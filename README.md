# Open Normer

> Experimental AI agent for reasoning over the Brazilian Central Bank
> **Resolução BCB nº 229/2022** to estimate the **Fator de Ponderação de
> Risco (FPR)** of credit operations.

Open Normer pairs a local FAISS index over the regulatory text with a
tool-calling OpenAI agent. The Streamlit interface lets you analyze a
single credit scenario interactively or process a CSV batch concurrently,
and inspect the full reasoning trail (tool calls, retrieved excerpts,
intermediate FPR computations).

> ⚠️ This is a research prototype. It is **not** regulatory, legal, or
> risk-management advice. Outputs must be reviewed by qualified
> specialists before any operational use.

---

## Table of Contents

- [Quick Start](#quick-start) — get the app running in five minutes (tutorial)
- [How-To Guides](#how-to-guides) — run a batch, enable tracing, rebuild the index
- [Reference](#reference) — architecture, modules, tools, configuration
- [Explanation](#explanation) — design decisions, regulatory reasoning principles

---

## Quick Start

### Prerequisites

- Python 3.10 or newer (validated with **Python 3.12**)
- An OpenAI API key

### Install

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Configure credentials

```bash
cp .env.example .env
```

Set `OPENAI_API_KEY` in `.env` or in your shell environment. If needed,
the sidebar field can temporarily override the environment value for a
manual test session.

### Run

```bash
source .venv/bin/activate
./run.sh        # or: python -m streamlit run app.py
```

Set `OPENAI_API_KEY` in your environment or `.env`, or paste it into the
sidebar when the app opens. Then either:

1. Describe a credit scenario in the **Análise Individual** tab and click
   **Analisar Cenário**, or
2. Upload [data/batch_cenarios_contraparte.csv](data/batch_cenarios_contraparte.csv)
   in the **Lote (CSV)** tab to process a list of scenarios concurrently.

On the first run, the app downloads the multilingual MiniLM embedding
model from Hugging Face (one-off; cached locally), then reads
[data/norma_bacen.txt](data/norma_bacen.txt), chunks it by normative
structure, and builds the FAISS index under `data/faiss_index/`.
Subsequent runs reload the persisted index unless the source file
changes (detected via MD5 hash).

For Linux/WSL setups with NVIDIA GPU, see [docs/wsl-cuda.md](docs/wsl-cuda.md)
to run embeddings on CUDA and enable FAISS GPU runtime when available.

### Verify with tests

```bash
python -m pytest
```

The suite is fully local. Tests that need the FAISS index are marked
with `@pytest.mark.integration` and skip automatically if the index is
absent.

---

## How-To Guides

### Run a CSV batch analysis

1. Switch to the **Lote (CSV)** tab.
2. Upload a CSV whose rows describe credit scenarios. The reference
   sample is [data/batch_cenarios_contraparte.csv](data/batch_cenarios_contraparte.csv).
3. The runner spawns a `ThreadPoolExecutor` (max 16 workers, default 4)
   that shares **one** `AgentExecutor` across worker threads.
4. Results stream into the UI as each row finishes. Click a row to open
   its detail view: original scenario, normalized Markdown output,
   intermediate tool-call trail, duration, status.

The runner is implemented in [normer/batch/runner.py](normer/batch/runner.py)
and is independent of Streamlit — you can drive it from a script if needed.

### Enable Langfuse tracing

Tracing is opt-in. When `LANGFUSE_PUBLIC_KEY`,
`LANGFUSE_SECRET_KEY`, and `LANGFUSE_BASE_URL` are set (an auto-loaded `.env`
works), the app
attaches a Langfuse `CallbackHandler` to every `agent_executor.invoke`.
When the variables are absent the callback list is empty and the app
runs identically — no behavior change, no extra latency.

1. Copy `.env.example` to `.env` and fill in the Langfuse keys plus
   `LANGFUSE_BASE_URL`. `.env` is gitignored.
2. Restart Streamlit. No code changes required.
3. Open your Langfuse instance and browse the **Traces** view. Each
   submission produces one trace tagged with the `search_depth` used.

`LANGFUSE_HOST` is not used by this project anymore.

Inside a trace you will see nested spans emitted automatically by
LangChain:

- **Tool spans** (`consultar_norma_bacen`, `buscar_artigo`,
  `consultar_dicionario_dados`, `aplicar_piso_fpr`,
  `aplicar_multiplicador_fpr`) — diagnose retrieval and arithmetic.
- **LLM spans** (OpenAI calls) — diagnose reasoning (correct excerpts
  retrieved but wrong conclusion).

### Rebuild the FAISS index from scratch

```bash
rm -rf data/faiss_index/
./run.sh
```

The app detects the missing index and rebuilds it on first launch. The
same happens automatically whenever the MD5 of `data/norma_bacen.txt`
changes.

### Manage the system prompt remotely (optional)

If a Langfuse project hosts a prompt named `normer-system-prompt`, the
app loads it instead of `DEFAULT_SYSTEM_PROMPT`. This lets you iterate
on prompt wording without redeploying. The fallback to the in-repo
prompt is automatic when Langfuse is unreachable or the prompt is
missing.

---

## Reference

### Project Layout

```text
app.py                       # Streamlit entry point (thin presentation layer)
run.sh                       # Convenience launcher
tracing.py                   # Optional Langfuse callbacks

normer/
  config.py                  # Paths, model defaults, constants
  logging_setup.py           # Centralized logging
  agent/
    executor.py              # build_agent_executor (LangChain + OpenAI)
    prompts.py               # DEFAULT_SYSTEM_PROMPT (5-step workflow)
    tools.py                 # consultar_norma_bacen, buscar_artigo,
                             # consultar_dicionario_dados,
                             # aplicar_piso_fpr, aplicar_multiplicador_fpr
  rag/
    chunking.py              # split_by_normative_structure (article-v2)
    embeddings.py            # build_embeddings (MiniLM, prefere GPU)
    hashing.py               # MD5 invalidation of the FAISS index
    vectorstore.py           # build_or_load_vectorstore + optional FAISS GPU runtime
  batch/
    csv_loader.py            # CSV -> BatchRow
    models.py                # BatchRow, BatchResult, RowStatus, BatchMetrics
    runner.py                # BatchRunner (ThreadPoolExecutor)
  ui/
    batch_view.py            # Streamlit tab for batch processing
    rendering.py             # normalize_agent_output (Markdown coercion)

data/
  norma_bacen.txt                  # Source regulatory text
  dicionario_dados.json            # Data dictionary for credit operations
  batch_cenarios_contraparte.csv   # Sample batch input
  faiss_index/                     # Local FAISS index + source_hash.txt

tests/                             # pytest suite (unit + integration)
docs/contexto-codigo.md            # Technical map of the codebase
docs/wsl-cuda.md                   # WSL + CUDA setup and runtime notes
docs/plans/                        # PM plans for each delivered change
```

Generated FAISS indexes are gitignored and rebuilt locally on demand.

### High-Level Architecture

```mermaid
flowchart LR
  User([User]) --> UI[Streamlit UI<br/>app.py]
  UI -->|individual| ChatTab[Análise Individual]
  UI -->|CSV upload| BatchTab[Lote CSV<br/>normer.ui.batch_view]

  BatchTab --> Runner[BatchRunner<br/>ThreadPoolExecutor]
  ChatTab --> Factory
  Runner --> Factory[build_agent_executor]

  Factory --> Prompt[DEFAULT_SYSTEM_PROMPT<br/>5-step workflow]
  Factory --> LLM[gpt-5.5<br/>via langchain-openai]
  Factory --> Tools{Agent tools}

  Tools --> Norma[consultar_norma_bacen<br/>hybrid retrieval +<br/>citation expansion]
  Tools --> Artigo[buscar_artigo<br/>deterministic<br/>docstore scan]
  Tools --> Dict[consultar_dicionario_dados]
  Tools --> Piso[aplicar_piso_fpr]
  Tools --> Mult[aplicar_multiplicador_fpr]

  Norma --> FAISS[(FAISS index<br/>data/faiss_index)]
  Artigo --> FAISS
  Dict --> JSON[(dicionario_dados.json)]
  FAISS --> Norm[(norma_bacen.txt)]

  Factory -. opt-in .-> Langfuse[(Langfuse traces)]
  Factory --> Output[Structured Markdown +<br/>intermediate_steps]
  Output --> UI
```

### Local Runtime Boundary

```mermaid
flowchart TB
  subgraph Local[Local Python environment]
    Stream[Streamlit server]
    App[normer.* packages]
    Cache[st.cache_resource]
    Embed[HuggingFace MiniLM on CPU]
    Vector[(FAISS index on disk<br/>CPU persisted / GPU runtime optional)]
    Files[Local data files]
  end

  subgraph External[External services]
    OpenAI[OpenAI API]
    HF[Hugging Face Hub]
    LF[Langfuse cloud or self-host]
  end

  Stream --> App
  App --> Cache
  Cache --> Embed
  Cache --> Vector
  Vector --> Files
  App --> OpenAI
  Embed -. first run only .-> HF
  App -. when keys set .-> LF
```

Local components: Streamlit server, FAISS index, embeddings (CPU), data
files. External calls: OpenAI for reasoning and tool orchestration;
Hugging Face Hub once for the embedding model; optionally Langfuse for
tracing.

### Index Lifecycle

```mermaid
flowchart TD
  Start[load_rag_components] --> Embed[build_embeddings<br/>MiniLM on CPU]
  Embed --> Hash[MD5 of norma_bacen.txt]
  Hash --> Existing{faiss_index/ exists?}

  Existing -->|no| Build
  Existing -->|yes| Match{stored hash<br/>== current hash?}
  Match -->|yes| Load[FAISS.load_local]
  Match -->|no| Build

  Build[read source text] --> Split[split_by_normative_structure]
  Split --> Index[FAISS.from_documents]
  Index --> Persist[save index +<br/>source_hash.txt]

  Load --> Ready[Vectorstore ready]
  Persist --> Ready
```

The index is keyed by the MD5 of [data/norma_bacen.txt](data/norma_bacen.txt).
Any change to the source invalidates the index and forces a rebuild. The
cached resource is declared with `@st.cache_resource` so Streamlit reuses
it across reruns.

### Normative Chunking (article-v2)

`split_by_normative_structure` does **not** apply a fixed-size splitter
first. It detects the legal structure of the document and only falls
back to a recursive character splitter when an article is too large.

```mermaid
flowchart TD
  Text[Raw norm text] --> Regex[Find TÍTULO, CAPÍTULO,<br/>Seção, Art., ANEXO markers]
  Regex --> Sort[Sort markers by position]
  Sort --> State[Track current<br/>titulo / capitulo / secao / artigo]
  State --> Extract[Extract text until<br/>next marker]
  Extract --> Size{Article > 8000 chars?}
  Size -->|no| Doc[Build Document]
  Size -->|yes| Para["Split at paragraphs (§)"]
  Para --> Lines[Split at line breaks<br/>if still too large]
  Lines --> Doc
  Doc --> Meta[Attach metadata:<br/>titulo, capitulo, secao,<br/>artigo, fonte]
```

Constants (see [normer/rag/chunking.py](normer/rag/chunking.py)):

```text
CHUNKING_STRATEGY_VERSION = "article-v2"
_MIN_CHUNK_CHARS          = 100
_MAX_CHUNK_CHARS          = 8000
_ARTICLE_SPLIT_THRESHOLD  = 8000
```

Recognized markers:

```text
TÍTULO   -> ^(TÍTULO [IVXLCDM]+)$
CAPÍTULO -> ^(CAPÍTULO [IVXLCDM]+|CAPÍTULO ÚNICO)$
Seção    -> ^(Seção [IVXLCDM]+)$
Artigo   -> ^(Art\.\s+\d+(-[A-Z])?[ºª]?)
ANEXO    -> ^(ANEXO [IVXLCDM]+)
```

### Agent Workflow

```mermaid
sequenceDiagram
  participant U as User
  participant S as Streamlit
  participant A as AgentExecutor
  participant G as OpenAI gpt-5.5
  participant D as consultar_dicionario_dados
  participant N as consultar_norma_bacen
  participant B as buscar_artigo
  participant P as aplicar_piso / aplicar_multiplicador

  U->>S: Submit credit scenario
  S->>A: invoke(input=scenario)
  A->>G: System prompt (5-step) + scenario

  Note over G,A: ETAPA 1 — Diagnose<br/>porte_contraparte, tipo_contraparte,<br/>pais, modalidade, garantia, atraso
  G->>D: ETAPA 2 — anchor vocabulary
  D-->>G: real column names

  loop ETAPAS 3-4 — iterative retrieval
    G->>N: semantic query
    N-->>G: excerpts + cross-cited articles
    opt cite specific article literally
      G->>B: fetch full article
      B-->>G: article body
    end
  end

  Note over G,P: ETAPA 5 — FPR base then<br/>all floors then all multipliers
  G->>P: aplicar_piso_fpr / aplicar_multiplicador_fpr
  P-->>G: JSON fpr_antes / fpr_depois / justificativa

  G-->>A: Structured Markdown parecer
  A-->>S: output + intermediate_steps
  S-->>U: Render answer + reasoning trail
```

The five mandatory stages enforced by `DEFAULT_SYSTEM_PROMPT`
([normer/agent/prompts.py](normer/agent/prompts.py)):

1. **Diagnose** the scenario — including `porte_contraparte`,
   `tipo_contraparte`, and `pais` whenever present (these are *gatilhos
   materiais* for selecting the applicable regulatory chapter).
2. **Consult the data dictionary first** to anchor vocabulary and avoid
   invented column names.
3. **Iteratively query the norm**, comparing literal article requirements
   against the scenario; **exhaust the dedicated chapter** of the
   identified counterparty category before falling back to PJ genérica
   or any residual rule.
4. **Read decisive articles in full** with `buscar_artigo` and capture
   literal citations for the parecer.
5. **Compose the FPR arithmetically**: identify `fpr_base`, then apply
   **all floors before all multipliers** via the FPR primitives, with
   the literal regulatory citation as `justificativa` on every call.

Gap reporting: if a chapter requires a documental condition not present
in the scenario (e.g. classificação externa de risco, captação em moeda
local), the agent **registers the gap and continues within the same
chapter** instead of discarding it for the generic rule.

### Agent Configuration

Defaults from [normer/config.py](normer/config.py):

| Constant | Value | Purpose |
| --- | --- | --- |
| `LLM_MODEL_NAME` | `gpt-5.5` | Model name for `ChatOpenAI` |
| `LLM_TEMPERATURE` | `1.0` | Temperature passed to the LLM |
| `MAX_AGENT_ITERATIONS` | `50` | `AgentExecutor.max_iterations` |
| `DEFAULT_SEARCH_DEPTH` | `10` | Default `k` for `consultar_norma_bacen` |
| `EMBEDDING_MODEL_NAME` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Embeddings |
| `EMBEDDING_DEVICE` | `cuda` ou `cpu` | `cuda` automático quando disponível; override via env |
| `VECTORSTORE_DEVICE` | `cuda` ou `cpu` | tenta usar GPU em runtime; fallback para CPU |
| `VECTORSTORE_GPU_ID` | `0` | GPU usada pelo FAISS runtime |

`AgentExecutor` is built with `return_intermediate_steps=True` and
`stream_runnable=False` — the latter keeps tool-calling execution on the
stable non-streaming path used by this app.

### Tool Reference

#### `consultar_norma_bacen(query, k=DEFAULT_SEARCH_DEPTH)`

Main semantic retrieval tool. Uses the FAISS vectorstore as an MMR
retriever and performs **hybrid retrieval with cross-citation expansion**.

```mermaid
flowchart TD
  Q[Agent query] --> MMR[MMR retriever<br/>k, fetch_k=k*3,<br/>lambda_mult=0.5]
  MMR --> Docs[Retrieved excerpts]
  Docs --> Extract[Extract Art. N citations<br/>from each excerpt]
  Extract --> Cap{Up to<br/>_MAX_CITATION_EXPANSIONS}
  Cap --> Fetch[_fetch_full_article<br/>per citation]
  Fetch --> Found{Article<br/>indexed?}
  Found -->|yes| Inject[Append full text]
  Found -->|no| Marker["CITAÇÃO NÃO RESOLVIDA marker"]
  Inject --> Output[Joined response<br/>to agent]
  Marker --> Output
```

Notes:

- Excerpt format: `--- Fonte: Art. N | CAPÍTULO X | TÍTULO Y ---`
  followed by content.
- Citations to other norms (`da Lei`, `do Decreto`, `da Resolução nº`
  ≠ 229) are ignored — only Resolução BCB nº 229 cross-references are
  expanded.
- The unresolved-citation marker is a contract with the prompt: the
  agent is **forbidden** to invent the text of an unresolved citation
  and must log it as a Gap.

#### `buscar_artigo(numero)`

Fetches the full body of a specific article (e.g. `"Art. 25"`,
`"Art. 84-A"`).

The implementation does a **deterministic docstore scan** —
`vectorstore.docstore._dict.values()` filtered by `metadata.artigo`. The
previous semantic-search-then-filter version silently failed for
articles whose canonical chunk fell outside the top-50 semantic
neighbors of the synthetic query `"Artigo N"` (bug reproduced for
Art. 25). The current implementation has no recall risk for any indexed
article and falls back to `similarity_search` only for the dummy
vectorstores used in unit tests.

#### `consultar_dicionario_dados(filtro=None)`

Loads [data/dicionario_dados.json](data/dicionario_dados.json) and
returns either the full dictionary or columns whose `coluna` or
`descricao` matches any comma-separated term in `filtro`. Used in
ETAPA 2 to **anchor vocabulary** before any norm query — the prompt
prohibits inventing column names.

#### `aplicar_piso_fpr(fpr_atual, piso, justificativa)`

Pure arithmetic primitive: `fpr_depois = max(fpr_atual, piso)`. Never
lowers the input. Returns a JSON `{operacao, fpr_antes, fpr_depois,
justificativa}`. The `justificativa` carries the literal regulatory
citation from the agent (the prompt requires literal text, not
paraphrase).

#### `aplicar_multiplicador_fpr(fpr_atual, multiplicador, justificativa, teto=None)`

Pure arithmetic primitive:

- Without `teto`: `fpr_depois = fpr_atual * multiplicador`.
- With `teto` and `fpr_atual < teto`:
  `fpr_depois = min(fpr_atual * multiplicador, teto)`.
- With `teto` and `fpr_atual >= teto`: **no-op** — returns `fpr_atual`
  with `"observacao": "teto inferior ao FPR atual — multiplicador não
  rebaixa"`. Generic guarantee that a capped multiplier never lowers a
  value already above the cap.

### Streamlit Rendering Flow

```mermaid
flowchart TD
  Submit[User clicks button<br/>or row finishes batch] --> Guard{API key +<br/>scenario present?}
  Guard -->|no| Error[Show warning]
  Guard -->|yes| Invoke[agent_executor.invoke]
  Invoke --> Raw[response.output]
  Raw --> Normalize[normalize_agent_output<br/>handle string or<br/>list-of-blocks]
  Normalize --> Markdown[st.markdown]
  Invoke --> Steps[response.intermediate_steps]
  Steps --> Trail[Reasoning trail expander]
```

Tool-calling responses can arrive either as a plain string or as
a list of typed content blocks (e.g.
`[{"type": "text", "text": "..."}]`).
`normer.ui.rendering.normalize_agent_output` extracts the textual blocks
before rendering with `st.markdown`.

---

## Explanation

### Why a 5-step workflow prompt?

Regulatory reasoning is hierarchical: specific dispositivos always
prevail over residual or general rules. Without an explicit workflow, an
LLM tends to short-circuit to "PJ genérica = 100%" whenever the scenario
looks novel. The 5-step prompt forces the agent to:

1. Identify which **categoria de contraparte** the scenario belongs to.
2. Anchor its vocabulary in the **real data dictionary** before reading
   the norm.
3. Exhaust the **dedicated chapter** for that category via iterative
   retrieval before considering any residual rule.
4. Cite the decisive dispositivo **literally** (no paraphrase).
5. Compose the final FPR **arithmetically** — *all floors before all
   multipliers* — using deterministic primitives so the math is
   inspectable.

### Why the "no deterministic modality shortcuts" principle?

It would be tempting to add code like
`if porte_contraparte == "Soberano": fpr = 0`. The project deliberately
avoids this for two reasons:

- **Regulatory coverage**: any hard-coded shortcut becomes a hidden rule
  that bypasses the norm and is impossible to audit against the legal
  text.
- **Generalization**: the same prompt must handle sovereigns,
  multilateral organisms, financial institutions, securitization,
  funds, and PJ genérica without growing a special case per category.

All disambiguation lives in the **prompt** (categoria-level cues) and
the **RAG** (article-level retrieval). The only deterministic helpers
in code are the two arithmetic FPR primitives — both pure functions
with no regulatory semantics.

### Why hybrid retrieval with cross-citation expansion?

Articles in the BACEN norm frequently cross-reference each other (e.g.
`"observado o disposto no Art. 49"`). A pure MMR retrieval would
surface the citing article but not the cited one, forcing the agent to
guess or hallucinate the cited content. The expansion in
`consultar_norma_bacen` fetches up to `_MAX_CITATION_EXPANSIONS` cited
articles in full and marks unresolved citations explicitly so the prompt
can flag them as Gaps instead of inventing text.

### Why deterministic docstore scan for `buscar_artigo`?

`buscar_artigo` is a *lookup-by-number* primitive — its semantics are
"give me article N verbatim". The previous implementation routed this
through `similarity_search(k=50)` against the synthetic query
`"Artigo N"` and then post-filtered by metadata. For articles whose
canonical chunk did not rank in the top-50 neighbors of that synthetic
query (reproduced for Art. 25 in the sovereign chapter), the tool
silently returned "não encontrado" even though the chunk was correctly
indexed. The current scan over `docstore._dict` is O(n) over ~127
documents and removes that recall risk entirely.

### Why concurrency in the batch runner?

Each row is an independent invocation of the same agent. The bottleneck
is remote LLM latency, not local CPU. A `ThreadPoolExecutor` of 4 workers
(configurable up to 16) parallelizes those independent calls while
sharing **one** `AgentExecutor` instance — the executor and its tools
are stateless across invocations, so this is safe. Streamlit is not
involved in the runner: tests drive it directly without any UI
dependency.

### Tradeoffs and known limits

- **Not fully offline** — OpenAI is still a remote dependency. Replacing
  it with a local model would require a different prompt-tuning loop
  and is out of scope for this prototype.
- **Embedding model recall** — the multilingual MiniLM occasionally
  fails to surface vocabulary-thin chapters (the sovereign chapter is a
  documented baseline gap; see
  [tests/test_retrieval_soberano.py](tests/test_retrieval_soberano.py)).
  Mitigated by the prompt instructing the agent to formulate explicit
  sovereign queries and by the cross-citation expansion.
- **Data dictionary granularity** — `porte_contraparte = "Soberano"`
  does not distinguish União from foreign sovereigns from subnational
  entities; the agent combines it with `pais` heuristically.
  Backlog item: extend the dictionary with
  `classificacao_externa_risco`, `captacao_moeda_local`,
  `registro_balanco_subsidiaria_local`.

---

## License

MIT
