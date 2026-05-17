# Plano: Tabela de Resultados do Lote + Visualização Detalhada por Linha

## 1. Feature Summary

Melhorar a UX da aba **Lote (CSV)** substituindo a lista atual de expanders por
uma **tabela navegável** das linhas processadas, com seleção de uma linha que
abre uma **página de detalhe dedicada** renderizando o resultado individual no
mesmo padrão visual da aba de chat (markdown estruturado do agente, citações,
duração, erro). O objetivo é facilitar a inspeção pontual de cada cenário do
lote sem rolar uma lista longa de expanders. Spec de referência: ainda não há
spec formal — esta feature é uma evolução incremental do plano
[2026-05-15-csv-batch-processing-validation.md](2026-05-15-csv-batch-processing-validation.md).

## 2. Risk & Impact

| # | Risco | Área afetada | Severidade | Mitigação |
|---|-------|--------------|------------|-----------|
| R1 | Estado de seleção perdido em re-render do Streamlit (rerun durante polling do runner) | `normer/ui/batch_view.py` | **Medium** | Persistir `selected_row_index` em `st.session_state`; só fazer rerun de polling enquanto houver linhas em execução |
| R2 | Tabela com muitas linhas pode degradar performance da UI | `normer/ui/batch_view.py` | Low | Usar `st.dataframe` nativo (virtualizado); truncar coluna `scenario` na visualização |
| R3 | Vazamento de lógica de negócio para a camada de UI ao construir as linhas da tabela | `normer/ui/batch_view.py` | **Medium** | Criar helper puro `results_to_table_rows()` em `normer/ui/batch_view.py` (mesmo módulo de UI, mas função pura testável, seguindo o padrão de `results_to_csv_bytes`) |
| R4 | Quebra do download CSV existente ao refatorar a renderização | `normer/ui/batch_view.py`, `tests/test_batch_view.py` | Low | Manter `results_to_csv_bytes` intocado; cobertura de regressão por testes existentes |
| R5 | Confusão de navegação entre "lista" e "detalhe" dentro de uma única aba | UX | Low | Botão explícito "← Voltar à lista" no topo da view de detalhe |

Nenhum risco em `app.py`, `tracing.py`, RAG, agente ou prompts — mudança
estritamente de UI sobre dados já produzidos pelo `BatchRunner`.

## 3. Task Breakdown

### T1 — Helper puro: `results_to_table_rows`
- **Owner:** dev
- **Affected files:** `normer/ui/batch_view.py`, `tests/test_batch_view.py`
- **Acceptance criteria:**
  - AC1.1: Função `results_to_table_rows(results: list[BatchResult]) -> list[dict]` retorna uma lista de dicts com chaves estáveis `index`, `status`, `scenario_preview` (≤ 80 chars), `duration_s`, `error_preview` (≤ 80 chars ou string vazia).
  - AC1.2: Para um `BatchResult` com `status=DONE`, `error_preview` é `""`; para `FAILED`, contém o início da mensagem de erro.
  - AC1.3: A ordem da lista de saída preserva a ordem da lista de entrada.
  - AC1.4: Função é pura (sem dependência de Streamlit) e tem testes unitários cobrindo os 3 ACs acima.
- **Dependencies:** —

### T2 — QA de T1
- **Owner:** qa
- **Affected files:** `tests/test_batch_view.py`
- **Acceptance criteria:**
  - AC2.1: Suite de testes passa com `pytest tests/test_batch_view.py -q`.
  - AC2.2: Cobertura inclui pelo menos um caso `DONE` e um caso `FAILED`.
  - AC2.3: Nenhum import de `streamlit` é necessário para rodar o teste do helper.
- **Dependencies:** T1

### T3 — State helpers para seleção de linha
- **Owner:** dev
- **Affected files:** `normer/ui/batch_view.py`, `tests/test_batch_view.py`
- **Acceptance criteria:**
  - AC3.1: Funções puras `get_selected_index(state: dict) -> int | None` e `set_selected_index(state: dict, idx: int | None) -> None` operam sobre um dict (ex.: simulando `st.session_state`) usando a chave `"batch_selected_row_index"`.
  - AC3.2: `get_selected_index` retorna `None` quando a chave ausente.
  - AC3.3: `set_selected_index(state, None)` remove a chave do dict.
  - AC3.4: Testes unitários cobrem AC3.1–AC3.3 sem Streamlit.
- **Dependencies:** —

### T4 — QA de T3
- **Owner:** qa
- **Affected files:** `tests/test_batch_view.py`
- **Acceptance criteria:**
  - AC4.1: Testes de T3 passam isoladamente e em conjunto com T2.
- **Dependencies:** T3

### T5 — Renderização: tabela de resultados + roteamento lista/detalhe
- **Owner:** dev
- **Affected files:** `normer/ui/batch_view.py`
- **Acceptance criteria:**
  - AC5.1: Quando `results_snapshot` está populado e nenhum índice selecionado, `render_batch_tab` renderiza um `st.dataframe` (ou equivalente) com as colunas de `results_to_table_rows`, e um seletor (`st.selectbox` ou botões "Ver detalhes") que grava o índice em `st.session_state` via `set_selected_index`.
  - AC5.2: Quando há índice selecionado, `render_batch_tab` renderiza apenas a **view de detalhe** da linha (não a tabela), incluindo: cabeçalho com `#index` e status, render markdown via `normalize_agent_output(result.output)` para `DONE`, mensagem de erro para `FAILED`, duração, e botão "← Voltar à lista" que chama `set_selected_index(state, None)` e re-renderiza.
  - AC5.3: O botão de download CSV continua disponível na view de lista, com o mesmo comportamento atual (regressão coberta pelos testes existentes de `results_to_csv_bytes`).
  - AC5.4: A função privada antiga `_render_result_expander` é removida (KISS — sem código morto).
- **Dependencies:** T1, T3

### T6 — QA end-to-end manual + regressão automatizada
- **Owner:** qa
- **Affected files:** `tests/test_batch_view.py` (apenas se necessário expor helpers adicionais)
- **Acceptance criteria:**
  - AC6.1: `pytest -q` passa integralmente (toda a suíte existente + novos testes).
  - AC6.2: Checklist manual no Streamlit, usando [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv):
    - Lote roda até o fim, tabela aparece com N linhas.
    - Selecionar uma linha `DONE` mostra a view de detalhe com markdown formatado igual à aba de chat.
    - Selecionar uma linha `FAILED` (forçar removendo API key ou similar) mostra a mensagem de erro.
    - "← Voltar à lista" retorna à tabela preservando os resultados.
    - Download CSV continua funcionando após navegar entre detalhe e lista.
  - AC6.3: Nenhuma regressão visível na aba de chat.
- **Dependencies:** T5

## 4. Test Strategy

| AC | Tipo de validação |
|----|-------------------|
| AC1.1–AC1.4 | Unit test puro em [tests/test_batch_view.py](../../tests/test_batch_view.py) |
| AC3.1–AC3.4 | Unit test puro em [tests/test_batch_view.py](../../tests/test_batch_view.py) |
| AC5.1–AC5.4 | Validação manual no Streamlit (a função `render_batch_tab` é integradora; cobertura unitária restrita aos helpers) |
| AC6.1 | `pytest -q` (CI/local) |
| AC6.2 | Checklist manual com CSV de exemplo |
| AC6.3 | Manual smoke test |

Nenhuma chamada a Gemini é introduzida por esta feature — todos os testes são
offline e determinísticos.

## 5. Rollout Notes

- Nenhuma mudança em `requirements.txt`.
- Nenhuma mudança em variáveis de ambiente / `.env.example`.
- Nenhuma invalidação de cache FAISS — pipeline de chunking/embeddings
  permanece intocada; **não** é necessário apagar `data/faiss_index/index/`.
- Sem alteração de contrato em ferramentas (`@tool`) ou prompts do agente.
- Usuário deve apenas reiniciar o Streamlit (`./run.sh`) após o merge.

## 6. Definition of Done

- [ ] T1 implementada com testes verdes (AC1.1–AC1.4)
- [ ] T2 — QA aprovado (AC2.1–AC2.3)
- [ ] T3 implementada com testes verdes (AC3.1–AC3.4)
- [ ] T4 — QA aprovado (AC4.1)
- [ ] T5 implementada (AC5.1–AC5.4); `_render_result_expander` removido
- [ ] T6 — `pytest -q` 100% verde + checklist manual aprovado (AC6.1–AC6.3)
- [ ] Sem mudanças em `app.py`, `tracing.py`, `normer/agent/`, `normer/rag/`, `normer/batch/`
- [ ] Sem regressão na aba de chat nem no download CSV
- [ ] Plano linkado pelo PR e marcado como concluído

## Handoff

Próximo agente: **dev** — iniciar por **T1** (`results_to_table_rows` + testes,
ciclo TDD red → green → refactor).
