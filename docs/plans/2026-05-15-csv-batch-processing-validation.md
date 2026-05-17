# Plano: Processamento em Lote via CSV para Validação em Escala

## 1. Feature Summary

Adicionar uma segunda forma de uso ao Normer: além do chat ad-hoc atual (cenário único em
texto livre), permitir que o usuário faça upload de um arquivo CSV contendo múltiplos cenários
e dispare o agente em lote, **de forma assíncrona**, acompanhando em tempo real (a) o progresso
agregado, (b) métricas básicas (total / concluídas / falhas / em execução / tempo médio) e
(c) o resultado de **cada linha individualmente** assim que ela termina — sem precisar esperar
o lote inteiro. A UI passa a ter duas abas (`st.tabs`): **Chat** (comportamento atual preservado)
e **Lote (CSV)** (novo). Não há spec regulatório associado: nenhuma regra do BACEN, coluna do
dicionário de dados ou contrato de tool é alterado. O objetivo é puramente avaliação em escala
do agente já existente.

> Não há arquivo em `docs/specs/` para este trabalho — é uma feature de produto/UX para apoiar
> validação. Seguindo o precedente de [`2026-05-15-modularizacao-codebase.md`](2026-05-15-modularizacao-codebase.md),
> o plano segue adiante; caso `qa` ou `spec` levantem dúvida regulatória sobre o formato esperado
> de input/output em lote, devolveremos para `spec`.

## 2. Risk & Impact

| Área | Risco | Severidade | Mitigação |
|---|---|---|---|
| `app.py` (UI) | PM não pode modificar; introdução de `st.tabs` exige edição do entrypoint | **Bloqueio para PM, tarefa de Dev** | Toda alteração estrutural de `app.py` é executada pelo agente `dev`, conforme precedente. PM apenas planeja. |
| Concorrência em Streamlit | Streamlit roda script de cima a baixo a cada rerun; threads vivem fora desse ciclo e podem vazar estado entre sessões | **Alta** | Encapsular execução em um `BatchRunner` baseado em `concurrent.futures.ThreadPoolExecutor` cujo handle vive em `st.session_state`. Cancelar/encerrar no rerun se o usuário trocar de arquivo. |
| Custo / rate-limit Gemini | Lote de N linhas = N chamadas LLM em paralelo; pode estourar quota | **Alta** | Limite de concorrência configurável (default baixo, ex.: 4) + slider na UI; cap absoluto (ex.: 16) no código. Documentar custo estimado. |
| Reuso do `AgentExecutor` | `build_agent_executor` é criado por clique no fluxo atual; em lote queremos UM executor compartilhado por linhas | Média | `BatchRunner` recebe um `AgentExecutor` já construído (ou uma factory `() -> AgentExecutor`) e o reutiliza para todas as linhas do lote. |
| Tracing Langfuse | `trace_run` atualmente envolve uma única invocação; em lote teremos N spans | Média | Cada linha vira um span filho com `name="normer-fpr-batch-row"` e metadata `{row_index, batch_id}`. Span pai opcional `name="normer-fpr-batch"` agrupa o lote. **Sem alterar `tracing.py`** — apenas usar suas APIs públicas. |
| Validação do CSV | Arquivos malformados, encoding errado, coluna ausente, linhas vazias | Média | Parser dedicado em `normer/batch/csv_loader.py` com regras explícitas: detecta delimitador, exige coluna `scenario` (configurável), trim, descarta vazios, reporta erros por linha sem abortar. |
| Persistência de resultados | Usuário pode querer baixar resultados consolidados | Baixa | Botão "Baixar resultados (CSV)" gerado a partir do estado em memória. Sem persistência em disco. |
| FAISS / chunking | Inalterado | Nenhum | N/A |
| Contratos de `@tool` | Inalterado | Nenhum | N/A |

## 3. Task Breakdown

Estrutura-alvo (novos arquivos sob `normer/batch/` e `normer/ui/`):

```
normer/
  batch/
    __init__.py
    models.py        # dataclasses: BatchRow, BatchResult, BatchMetrics, RowStatus
    csv_loader.py    # parse_csv(file) -> list[BatchRow] + erros
    runner.py        # BatchRunner: submit, iter_completed, metrics, cancel
  ui/
    batch_view.py    # render_batch_tab(vectorstore, api_key, search_depth)
tests/
  test_batch_csv_loader.py
  test_batch_runner.py
  test_batch_models.py
```

Nenhum dos novos módulos importa Streamlit, exceto `normer/ui/batch_view.py`.

### T1 — Modelos de domínio do lote
- **Owner:** `dev`
- **Arquivos:** `normer/batch/__init__.py`, `normer/batch/models.py`
- **Critérios de aceite:**
  - Define `RowStatus` (`PENDING | RUNNING | DONE | FAILED`).
  - Define `BatchRow(index: int, scenario: str, extra: dict[str, str])`.
  - Define `BatchResult(row: BatchRow, status: RowStatus, output: str | None, error: str | None, started_at, finished_at, duration_s)`.
  - Define `BatchMetrics` com propriedades `total`, `done`, `failed`, `running`, `pending`, `avg_duration_s`, `progress_ratio`.
  - Sem dependência de Streamlit / LangChain.
- **Depende de:** —

### T2 — QA dos modelos
- **Owner:** `qa`
- **Arquivos:** `tests/test_batch_models.py`
- **Critérios de aceite:**
  - Testes unitários determinísticos para transições de status e cálculos de `BatchMetrics`
    (incluindo `avg_duration_s` quando `done == 0`, `progress_ratio` quando `total == 0`).
- **Depende de:** T1

### T3 — Loader de CSV
- **Owner:** `dev`
- **Arquivos:** `normer/batch/csv_loader.py`
- **Critérios de aceite:**
  - Função `parse_csv(file_like, scenario_column: str = "scenario") -> tuple[list[BatchRow], list[LoadError]]`.
  - Detecta delimitador (`,` ou `;`) via `csv.Sniffer` com fallback `,`.
  - Aceita encoding `utf-8` e `latin-1` (fallback).
  - Erros por linha (vazia, sem coluna obrigatória) são coletados, não abortam o parse.
  - Retorna `BatchRow` com `extra` contendo demais colunas (preserva contexto para download).
- **Depende de:** T1

### T4 — QA do loader
- **Owner:** `qa`
- **Arquivos:** `tests/test_batch_csv_loader.py`
- **Critérios de aceite:**
  - Cobre: delimitador `,` e `;`; encoding latin-1; coluna ausente; linhas em branco; cabeçalho
    com espaços; preservação de colunas extras em `extra`.
- **Depende de:** T3

### T5 — `BatchRunner` assíncrono
- **Owner:** `dev`
- **Arquivos:** `normer/batch/runner.py`
- **Critérios de aceite:**
  - Classe `BatchRunner(executor_factory: Callable[[], AgentExecutor], max_workers: int)`.
  - Método `submit(rows: list[BatchRow]) -> None` inicia processamento em `ThreadPoolExecutor`.
  - Método `iter_results() -> Iterator[BatchResult]` rende resultados conforme `as_completed`,
    sem bloquear (consumível em ticks da UI).
  - Método `metrics() -> BatchMetrics` é thread-safe (lock interno).
  - Método `cancel()` sinaliza shutdown; resultados em andamento não são interrompidos
    abruptamente, mas pendentes não iniciam.
  - Cada execução de linha chama `agent_executor.invoke({"input": row.scenario})` e usa as
    APIs públicas de `tracing` (`build_tracing_callbacks`, `trace_run`) — **sem editar `tracing.py`**.
  - Falhas em uma linha **não** derrubam o lote; viram `BatchResult(status=FAILED, error=...)`.
  - Limite hard-coded de `max_workers <= 16`.
- **Depende de:** T1

### T6 — QA do runner
- **Owner:** `qa`
- **Arquivos:** `tests/test_batch_runner.py`
- **Critérios de aceite:**
  - Usa um `AgentExecutor` fake (stub) — **não chama Gemini**.
  - Verifica: ordem-independente de `iter_results`, contagem correta em `metrics()`, captura de
    exceção como `FAILED`, respeito a `max_workers`, `cancel()` impede novas tarefas.
  - Determinístico (sem `sleep` real significativo; usar `Event` para sincronização).
- **Depende de:** T5

### T7 — View Streamlit da aba "Lote (CSV)"
- **Owner:** `dev`
- **Arquivos:** `normer/ui/batch_view.py`, `app.py` (envolver conteúdo atual em `st.tabs(["Chat", "Lote (CSV)"])` e chamar `render_batch_tab(...)` na segunda aba)
- **Critérios de aceite:**
  - `app.py` passa a ter duas abas; **comportamento da aba Chat é byte-equivalente ao atual**.
  - Aba Lote oferece: upload CSV, seleção da coluna de cenário, slider de concorrência (1–16, default 4), botão "Iniciar lote", botão "Cancelar".
  - Durante execução: `st.progress`, `st.metric` para total/concluídas/falhas/em execução/tempo médio, atualização via `st.rerun()` periódico (ex.: `time.sleep(0.5)` + rerun) **enquanto** houver pendentes.
  - Resultados aparecem incrementalmente em uma lista expansível por linha (status colorido, output renderizado em Markdown).
  - Botão "Baixar resultados (CSV)" disponível assim que ≥1 linha conclui.
  - Estado do `BatchRunner` vive em `st.session_state["batch_runner"]`; trocar arquivo cancela o anterior.
  - Reusa `build_agent_executor` e `normalize_agent_output` já existentes.
- **Depende de:** T5

### T8 — QA da integração da UI (manual + smoke)
- **Owner:** `qa`
- **Arquivos:** seção em `tests/` apenas para o que for testável sem Streamlit (ex.: helpers puros extraídos do `batch_view`); checklist manual no plano.
- **Critérios de aceite:**
  - Checklist manual documentado: (1) aba Chat continua funcionando idêntica; (2) upload CSV válido processa todas as linhas; (3) CSV inválido mostra erros sem travar; (4) cancelar no meio para novas linhas; (5) download CSV inclui colunas originais + `status`, `output`, `error`, `duration_s`; (6) métricas atualizam em tempo real.
  - Smoke test opcional com 1 chamada Gemini real (opt-in, gated por env var) em uma linha.
- **Depende de:** T7

> Total: 4 tarefas Dev + 4 tarefas QA = 8 tarefas. Está acima do limite suave de ~7; se necessário,
> dividir em **Fase 1** (T1–T6: domínio + runner, sem UI) e **Fase 2** (T7–T8: UI + integração).
> Recomendação: tratar como **uma única fase** porque T7 sem T1–T6 não entrega valor e T1–T6 sem T7
> não é demonstrável ao usuário.

## 4. Test Strategy

| Critério | Tipo | Tarefa |
|---|---|---|
| Modelos / métricas | Unit (determinístico) | T2 |
| Parser CSV (delimitadores, encoding, erros por linha) | Unit | T4 |
| Runner: paralelismo, ordem, falhas isoladas, cancel | Unit com `AgentExecutor` fake | T6 |
| UI: aba Chat preservada, fluxo de upload, progresso, download | Manual checklist | T8 |
| Integração end-to-end com Gemini real | Manual opt-in (env var `NORMER_LIVE_TEST=1`) | T8 |

Nenhum teste novo chama Gemini por padrão.

## 5. Rollout Notes

- **Sem invalidação do FAISS index** — chunking/embeddings inalterados.
- **`requirements.txt`**: nenhuma dependência nova esperada (`csv` é stdlib, `concurrent.futures` é stdlib, `pandas` **não** é necessário). Se Dev preferir `pandas` para o download, adicionar e justificar.
- **`.env.example`**: adicionar (opcional) `NORMER_BATCH_MAX_WORKERS=4` documentando o default.
- **Performance**: orientar usuário a começar com concorrência 2–4 para evitar rate-limit do Gemini.
- **Custo**: deixar aviso visível na aba Lote: "Cada linha consome ~1 chamada LLM + N chamadas de tools".

## 6. Definition of Done

- [ ] T1–T8 concluídas e revisadas.
- [ ] Suíte de testes existente continua passando (`pytest`).
- [ ] Novos testes unitários (T2, T4, T6) passam e são determinísticos.
- [ ] Aba **Chat** funciona exatamente como antes (validação manual lado a lado).
- [ ] Aba **Lote (CSV)** processa um CSV de exemplo (≥10 linhas) com concorrência 4 sem travar a UI.
- [ ] Métricas atualizam em tempo real e resultados aparecem por linha conforme concluem.
- [ ] Download CSV de resultados funciona e contém colunas originais + `status`/`output`/`error`/`duration_s`.
- [ ] Cancelamento interrompe novas execuções sem corromper estado.
- [ ] Nenhuma alteração em `tracing.py` nem em arquivos sob `tests/` que não sejam os novos arquivos `test_batch_*.py`.
- [ ] Plano referenciado no PR.

## Handoff

Próximo agente: **`dev`** — iniciar por **T1** (`normer/batch/models.py`).
Em seguida `qa` executa **T2** antes de Dev partir para T3.
