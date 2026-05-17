# Plano: Restaurar Aba de Envio CSV

## Feature/Bug Summary

Corrigir a regressão em que a aba de envio/processamento de CSV deixou de aparecer na UI Streamlit. A inspeção inicial mostra que [app.py](../../app.py) renderiza apenas o fluxo de chat/análise individual e não cria abas nem chama `render_batch_tab`, embora a implementação de upload exista em [normer/ui/batch_view.py](../../normer/ui/batch_view.py). O escopo é restaurar a visibilidade da aba **Lote (CSV)**, preservar a aba de chat e manter intacto o comportamento recente de tabela/detalhe do lote. Spec formal em `docs/specs/` não foi encontrada; este plano se ancora no relato de bug e nos planos recentes [2026-05-15-batch-results-table-and-detail-view.md](2026-05-15-batch-results-table-and-detail-view.md) e [2026-05-15-batch-detail-page-table-selection-markdown.md](2026-05-15-batch-detail-page-table-selection-markdown.md).

## Risk & Impact

| Risco | Área afetada | Severidade | Mitigação |
|---|---|---:|---|
| Restaurar abas pode alterar o fluxo atual de análise individual | `app.py` / UI de chat | Medium | Manter o conteúdo atual da análise individual dentro da aba de chat sem alterar lógica de agente, tracing ou renderização |
| A aba CSV pode aparecer sem receber dependências necessárias | `app.py`, `render_batch_tab` | Medium | Chamar `render_batch_tab(vectorstore, api_key, search_depth)` com os mesmos objetos já inicializados pelo app |
| Estado do detalhe do lote pode ser perdido ao trocar de aba | `normer/ui/batch_view.py` / `st.session_state` | Low | Não alterar helpers ou estado de detalhe; apenas restaurar a montagem da aba |
| Regressão no RAG/FAISS por tocar na inicialização | RAG index / embeddings | Low | Não modificar `load_rag_components`, chunking, embeddings ou cache FAISS |
| Tracing da análise individual pode deixar de executar | `tracing.py`, fluxo de chat | Low | Preservar o bloco atual de `trace_run` e `flush_tracing` dentro da aba de chat |

## Task Breakdown

1. **T1 — Restaurar estrutura de abas no app**
   - **Owner agent:** `dev`
   - **Affected files:** [app.py](../../app.py)
   - **Acceptance criteria:**
     - AC1: A UI exibe pelo menos duas abas visíveis: uma para análise/chat individual e outra para **Lote (CSV)**.
     - AC2: Todo o fluxo atual de análise individual permanece funcional dentro da aba de chat, incluindo validações de API key/cenário, chamada do agente, tracing e exibição da trilha de raciocínio.
     - AC3: A aba **Lote (CSV)** chama `render_batch_tab(vectorstore, api_key, search_depth)` com as dependências existentes, sem alterar `normer/batch`, `normer/agent`, `normer/rag` ou `tracing.py`.
   - **Dependencies:** nenhuma

2. **T2 — QA de visibilidade e regressão básica das abas**
   - **Owner agent:** `qa`
   - **Affected files:** [app.py](../../app.py)
   - **Acceptance criteria:**
     - AC4: Smoke manual no Streamlit confirma que as abas de chat e **Lote (CSV)** aparecem no primeiro carregamento da página.
     - AC5: A aba **Lote (CSV)** mostra o uploader `Carregar arquivo CSV`, o campo `Coluna do cenário`, controle de concorrência e botões de iniciar/cancelar.
     - AC6: A aba de chat ainda aceita um cenário e mantém as mensagens/validações atuais quando a API key está ausente ou o cenário está vazio.
   - **Dependencies:** T1

3. **T3 — Adicionar proteção automatizada para wiring da aba CSV**
   - **Owner agent:** `dev`
   - **Affected files:** [tests/test_batch_view.py](../../tests/test_batch_view.py) ou novo teste leve de UI/app, se o padrão existente permitir
   - **Acceptance criteria:**
     - AC7: Existe uma verificação automatizada ou helper testável que protege a existência do wiring de `render_batch_tab` no app sem exigir chamada real ao Gemini.
     - AC8: O teste permanece offline e determinístico, sem depender de rede, Langfuse ou execução real do `BatchRunner`.
     - AC9: A cobertura não exige mudança em contratos de tool, prompts, modelos de lote ou pipeline RAG.
   - **Dependencies:** T1, T2

4. **T4 — QA final de regressão do lote e detalhe**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_batch_view.py](../../tests/test_batch_view.py), [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv)
   - **Acceptance criteria:**
     - AC10: `pytest -q` passa ou eventuais falhas pré-existentes são documentadas com evidência.
     - AC11: Com o Streamlit aberto, é possível carregar [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv) na aba **Lote (CSV)**.
     - AC12: O comportamento de tabela/detalhe já implementado para resultados de lote continua visível após processamento ou com estado/snapshot existente.
     - AC13: Nenhuma alteração visual ou funcional é observada em RAG, prompts, ferramentas do agente, chunking, embeddings ou tracing.
   - **Dependencies:** T3

## Test Strategy

- AC1 a AC3 são validados por revisão de wiring em [app.py](../../app.py) e por smoke manual no Streamlit.
- AC4 a AC6 são checklist manual obrigatório porque a regressão é de visibilidade da interface.
- AC7 a AC9 devem virar teste automatizado leve quando viável, preferindo uma extração mínima/testável do layout ou monkeypatch de Streamlit sem inicializar Gemini.
- AC10 roda a suíte completa com `pytest -q`.
- AC11 e AC12 usam o CSV de exemplo [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv); uma execução real com Gemini é opt-in, necessária apenas para validar processamento completo e detalhe com resposta real do agente.
- AC13 é revisão/smoke de regressão: nenhuma mudança esperada fora da montagem de abas e testes associados.

## Rollout Notes

- Não apagar `data/faiss_index/index/`; não há mudança em chunking, embeddings ou FAISS.
- Não alterar `requirements.txt`, `.env.example`, prompts, ferramentas `@tool`, `BatchRunner` ou modelos de lote.
- Reiniciar o Streamlit após o merge para recarregar [app.py](../../app.py) e limpar estado antigo de sessão.
- Caso a aba CSV ainda não apareça após restart, limpar cache/session state do Streamlit antes de investigar mudanças adicionais.

## Definition of Done

- [ ] Aba de chat/análise individual visível e funcional.
- [ ] Aba **Lote (CSV)** visível no primeiro carregamento da aplicação.
- [ ] Upload CSV, coluna de cenário, concorrência e botões de lote visíveis na aba CSV.
- [ ] `render_batch_tab` recebe `vectorstore`, `api_key` e `search_depth` do app sem mudar contratos internos.
- [ ] Comportamento de tabela/detalhe do lote preservado.
- [ ] `pytest -q` executado e resultado registrado.
- [ ] Nenhuma mudança em RAG, agent tools, prompts, batch business logic ou tracing.

## Handoff

Próximo agente: **dev** — iniciar por **T1**, restaurando a estrutura de abas em [app.py](../../app.py) e mantendo o fluxo atual de chat dentro da primeira aba.