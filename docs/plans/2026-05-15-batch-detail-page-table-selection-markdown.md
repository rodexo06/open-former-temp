# Plano: Detalhe de Resultado de Lote por Seleção Direta na Tabela

## Feature Summary

Corrigir a experiência de visualização individual dos resultados do lote para refletir o fluxo desejado pelo usuário: a tabela deve permitir selecionar o item diretamente, sem `selectbox` auxiliar, e a seleção deve navegar para uma página dedicada de detalhe que carrega os dados do item escolhido. O conteúdo do resultado deve ser exibido como Markdown formatado no mesmo padrão já usado na tela de chat, reaproveitando a normalização/renderização existente sempre que possível. Este plano corrige e substitui parcialmente a abordagem proposta em [2026-05-15-batch-results-table-and-detail-view.md](2026-05-15-batch-results-table-and-detail-view.md), sem sobrescrever o plano anterior.

## Risk & Impact

| Risco | Área afetada | Severidade | Mitigação |
|---|---|---:|---|
| Seleção direta em `st.dataframe` variar conforme versão do Streamlit | `normer/ui/batch_view.py` | Medium | Isolar a leitura do evento/seleção em helper pequeno; manter fallback simples caso a seleção nativa não esteja disponível |
| Navegação de detalhe perder estado em reruns do Streamlit | `normer/ui/batch_view.py` | Medium | Persistir `batch_selected_row_index` e `batch_view_mode` em `st.session_state`; testar helpers sem Streamlit |
| Markdown do detalhe divergir da tela de chat | `normer/ui/rendering.py`, `normer/ui/batch_view.py`, `normer/ui/rendering` usage in `app.py` | Medium | Reaproveitar `normalize_agent_output` e, se necessário, extrair um helper de renderização Markdown compartilhado apenas em `normer/ui/rendering.py` |
| Regressão no download CSV ou acompanhamento de progresso do lote | `normer/ui/batch_view.py` | Low | Não alterar `BatchRunner`, `results_to_csv_bytes` ou modelos; manter checklist manual e testes existentes |
| Misturar lógica de negócio de batch/agente na UI | `normer/ui/batch_view.py` | Low | Manter a mudança restrita a seleção, navegação e renderização de dados já disponíveis; sem alterações em `normer/batch`, `normer/agent` ou `normer/rag` |
| Quebra visual em resultados grandes | Streamlit UI | Low | Renderizar tabela somente na página de lista; renderizar detalhe isolado na página dedicada |

## Task Breakdown

1. **T1 — Definir estado e mapeamento de seleção direta da tabela**
   - **Owner agent:** `dev`
   - **Affected files:** [normer/ui/batch_view.py](../../normer/ui/batch_view.py), [tests/test_batch_view.py](../../tests/test_batch_view.py)
   - **Acceptance criteria:**
     - AC1.1: Existe helper puro que recebe as linhas da tabela e um payload/índice de seleção do Streamlit e retorna o `row.index` do `BatchResult` correspondente, sem depender de `streamlit`.
     - AC1.2: Seleção vazia, inválida ou fora do range retorna `None` sem exceção.
     - AC1.3: `get_selected_index`/`set_selected_index` continuam operando sobre `dict` e removem o estado quando recebem `None`.
     - AC1.4: Testes unitários cobrem seleção válida, seleção vazia e seleção inválida antes da implementação final.
   - **Dependencies:** nenhuma

2. **T2 — QA de seleção direta e estado**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_batch_view.py](../../tests/test_batch_view.py)
   - **Acceptance criteria:**
     - AC2.1: `pytest tests/test_batch_view.py -q` passa.
     - AC2.2: Os testes não importam `streamlit` para validar os helpers puros.
     - AC2.3: A revisão confirma que não foi introduzido `selectbox` como mecanismo principal de escolha do item.
   - **Dependencies:** T1

3. **T3 — Reaproveitar renderização Markdown da tela de chat**
   - **Owner agent:** `dev`
   - **Affected files:** [normer/ui/rendering.py](../../normer/ui/rendering.py), [normer/ui/batch_view.py](../../normer/ui/batch_view.py), [tests/test_rendering.py](../../tests/test_rendering.py), [tests/test_batch_view.py](../../tests/test_batch_view.py)
   - **Acceptance criteria:**
     - AC3.1: O detalhe de resultado `DONE` usa a mesma normalização Markdown da tela de chat por meio de `normalize_agent_output`, ou de um helper compartilhado extraído em `normer/ui/rendering.py`.
     - AC3.2: Saídas do agente como `str`, `list[dict]`, `dict` e conteúdo vazio continuam normalizadas conforme os testes existentes de renderização.
     - AC3.3: A camada de UI do lote não duplica lógica de formatação Markdown já presente em `normer/ui/rendering.py`.
   - **Dependencies:** T1, T2

4. **T4 — QA de paridade de Markdown**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_rendering.py](../../tests/test_rendering.py), [tests/test_batch_view.py](../../tests/test_batch_view.py)
   - **Acceptance criteria:**
     - AC4.1: `pytest tests/test_rendering.py tests/test_batch_view.py -q` passa.
     - AC4.2: Revisão manual confirma que o caminho de detalhe do lote não cria uma segunda normalização Markdown.
     - AC4.3: Não há alteração em prompts, ferramentas do agente ou execução do batch.
   - **Dependencies:** T3

5. **T5 — Implementar página dedicada de detalhe navegada pela tabela**
   - **Owner agent:** `dev`
   - **Affected files:** [normer/ui/batch_view.py](../../normer/ui/batch_view.py), [tests/test_batch_view.py](../../tests/test_batch_view.py)
   - **Acceptance criteria:**
     - AC5.1: Na página/lista de resultados, a tabela permite selecionar a linha diretamente usando o evento de seleção do componente de tabela, sem `selectbox` separado.
     - AC5.2: Ao selecionar uma linha, a UI muda para uma página/view dedicada de detalhe que renderiza somente os dados do item selecionado, incluindo índice, status, cenário original, duração quando existir e resultado formatado.
     - AC5.3: A página de detalhe de item `DONE` renderiza o Markdown via caminho compartilhado com a tela de chat; item `FAILED` mostra erro de forma clara.
     - AC5.4: O botão de voltar retorna para a tabela preservando `batch_results_snapshot`.
     - AC5.5: Download CSV permanece disponível na página de lista e mantém o comportamento existente.
   - **Dependencies:** T3, T4

6. **T6 — QA final de navegação, regressão e smoke manual**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_batch_view.py](../../tests/test_batch_view.py), [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv)
   - **Acceptance criteria:**
     - AC6.1: `pytest -q` passa integralmente.
     - AC6.2: No Streamlit, usando o CSV de exemplo, a tabela aparece após o processamento e clicar/selecionar uma linha abre a página de detalhe correta.
     - AC6.3: O detalhe mostra Markdown formatado como na tela de chat, inclusive listas, títulos e citações quando presentes na resposta.
     - AC6.4: Voltar para a lista preserva resultados e permite abrir outro item.
     - AC6.5: O download CSV continua funcionando depois de navegar lista -> detalhe -> lista.
   - **Dependencies:** T5

## Test Strategy

- AC1.1 a AC1.4 viram testes unitários puros em [tests/test_batch_view.py](../../tests/test_batch_view.py), com payloads sintéticos de seleção para cobrir comportamento válido e inválido.
- AC3.1 a AC3.3 usam os testes já existentes de [tests/test_rendering.py](../../tests/test_rendering.py) e, se necessário, um teste pequeno garantindo que o detalhe do lote chama o helper compartilhado em vez de duplicar normalização.
- AC5.1 a AC5.5 exigem validação manual em Streamlit porque dependem do evento do componente de tabela e da navegação por `st.session_state`.
- AC6.1 é regressão automatizada completa com `pytest -q`.
- AC6.2 a AC6.5 são checklist manual com [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv).
- Live Gemini run é opt-in: necessário apenas para validar visualmente respostas reais com Markdown rico. Os testes automatizados devem usar dados sintéticos e permanecer offline.

## Rollout Notes

- Não alterar `requirements.txt` salvo se a versão instalada do Streamlit não suportar seleção direta em tabela; nesse caso, a decisão volta para PM/spec antes de trocar dependência.
- Não apagar `data/faiss_index/index/`; a feature não altera chunking, embeddings, RAG ou FAISS.
- Não alterar `.env.example`, prompts, ferramentas `@tool`, `BatchRunner` ou modelos de lote.
- Reiniciar o Streamlit após o merge para limpar estado antigo de sessão.
- Caso exista estado antigo `batch_selected_row_index` no navegador, o botão de voltar ou troca de arquivo CSV deve limpar a seleção.

## Definition of Done

- [ ] T1 implementada seguindo TDD, com helper puro para seleção direta.
- [ ] T2 aprovado por QA sem dependência de Streamlit nos testes de helper.
- [ ] T3 implementada reaproveitando o caminho de Markdown da tela de chat.
- [ ] T4 aprovado por QA, sem duplicação de normalização Markdown.
- [ ] T5 implementada com seleção direta na tabela e página dedicada de detalhe.
- [ ] T6 aprovado com `pytest -q` e smoke manual no Streamlit.
- [ ] Nenhuma alteração em `normer/rag/`, `normer/agent/`, `normer/batch/`, [app.py](../../app.py) ou [tracing.py](../../tracing.py), exceto se uma revisão explícita posterior aprovar.
- [ ] Download CSV e aba de chat sem regressões visíveis.
- [ ] Plano referenciado no PR ou handoff de implementação.

## Handoff

Próximo agente: **dev** — iniciar por **T1**, escrevendo primeiro os testes para o helper de seleção direta da tabela.
