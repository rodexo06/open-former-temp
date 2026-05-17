# Plano: Normalizacao do Markdown no Detalhe de Lote

## Bug Summary

O detalhe de resultado do lote esta renderizando a resposta do agente como representacao crua de lista/dict, por exemplo blocos `{"type": "text", "text": "...", "extras": {"signature": "..."}}`, expondo metadados do provedor e quebrando a leitura do Markdown. A correcao deve ficar restrita a normalizacao/renderizacao compartilhada em [normer/ui/rendering.py](../../normer/ui/rendering.py) e ao uso desse caminho em [normer/ui/batch_view.py](../../normer/ui/batch_view.py), para que o detalhe do lote exiba somente o texto do agente como Markdown, no mesmo padrao da tela de chat.

## Risk & Impact

| Risco | Area afetada | Severidade | Mitigacao |
|---|---|---:|---|
| Regressao na exibicao da tela de chat ao ajustar o normalizador compartilhado | [normer/ui/rendering.py](../../normer/ui/rendering.py), [app.py](../../app.py) | Medium | Cobrir `str`, `dict`, `list[dict]` e conteudo vazio em testes unitarios; manter API publica existente |
| Vazamento de metadados do provedor, como `extras.signature`, no detalhe do lote | [normer/ui/rendering.py](../../normer/ui/rendering.py), [normer/ui/batch_view.py](../../normer/ui/batch_view.py) | High | Adicionar teste explicito com payload Gemini/LangChain contendo `extras.signature` e garantir que so `text` aparece |
| Perda de formatacao Markdown em titulos, listas e citacoes | [normer/ui/rendering.py](../../normer/ui/rendering.py) | Medium | Testar que headings e listas sao preservados byte a byte na string normalizada enviada ao renderer |
| Mudanca acidental em execucao de batch, agente, prompts ou RAG | `normer/batch/`, `normer/agent/`, `normer/rag/` | Low | Escopo limitado a UI/rendering; QA revisa diff para confirmar ausencia de alteracoes fora da superficie permitida |
| CSV de download continuar contendo representacao bruta quando o resultado persistido vem como lista/dict | [normer/ui/batch_view.py](../../normer/ui/batch_view.py) | Low | Nao alterar contrato de execucao ou persistencia neste bugfix; validar apenas renderizacao visual do detalhe conforme relato |

## Ordered Task Breakdown

1. **T1 - Reproduzir a normalizacao quebrada com teste unitario**
   - **Owner agent:** `dev`
   - **Affected files:** [tests/test_rendering.py](../../tests/test_rendering.py)
   - **Acceptance criteria:**
     - AC1: Existe teste com payload `list[dict]` contendo `type: "text"`, `text` em Markdown e `extras.signature`, falhando antes da correcao quando metadados aparecem ou o bloco vira `str(raw_output)`.
     - AC2: O teste prova que `extras.signature` e demais chaves de metadados nao sao renderizados.
     - AC3: O teste prova que headings (`###`) e listas (`- item` ou `1.`) permanecem preservados no texto normalizado.
   - **Dependencies:** nenhuma

2. **T2 - QA do teste de regressao de renderizacao**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_rendering.py](../../tests/test_rendering.py)
   - **Acceptance criteria:**
     - AC4: `pytest tests/test_rendering.py -q` demonstra a regressao antes do fix ou passa apos o fix mantendo a cobertura especifica do payload reportado.
     - AC5: A revisao confirma que o teste nao chama Gemini, nao usa rede e nao depende de Streamlit.
   - **Dependencies:** T1

3. **T3 - Corrigir normalizacao compartilhada da saida do agente**
   - **Owner agent:** `dev`
   - **Affected files:** [normer/ui/rendering.py](../../normer/ui/rendering.py), [tests/test_rendering.py](../../tests/test_rendering.py)
   - **Acceptance criteria:**
     - AC6: `normalize_agent_output` extrai somente conteudo textual de blocos LangChain/Gemini `list[dict]`, priorizando `text` e ignorando `extras`, `signature`, `type` e metadados equivalentes.
     - AC7: `render_agent_markdown` continua retornando exatamente a string enviada ao renderer Markdown.
     - AC8: Casos existentes para `str`, `dict`, listas mistas e conteudo vazio continuam passando sem mudar o placeholder atual.
   - **Dependencies:** T2

4. **T4 - QA de paridade chat/lote e escopo minimo**
   - **Owner agent:** `qa`
   - **Affected files:** [tests/test_rendering.py](../../tests/test_rendering.py), [normer/ui/rendering.py](../../normer/ui/rendering.py), [normer/ui/batch_view.py](../../normer/ui/batch_view.py)
   - **Acceptance criteria:**
     - AC9: `pytest tests/test_rendering.py -q` passa.
     - AC10: A revisao confirma que o detalhe de lote continua usando `render_agent_markdown` em vez de normalizacao duplicada em [normer/ui/batch_view.py](../../normer/ui/batch_view.py).
     - AC11: O diff nao altera `normer/rag/`, `normer/agent/`, `normer/batch/`, [app.py](../../app.py), [tracing.py](../../tracing.py) ou contratos de execucao do lote.
   - **Dependencies:** T3

5. **T5 - Smoke manual do detalhe de lote**
   - **Owner agent:** `qa`
   - **Affected files:** [normer/ui/batch_view.py](../../normer/ui/batch_view.py), [data/batch_cenarios_contraparte.csv](../../data/batch_cenarios_contraparte.csv)
   - **Acceptance criteria:**
     - AC12: Em Streamlit, um resultado de lote com payload em blocos renderiza somente o texto do agente, sem colchetes, chaves, `extras` ou `signature` visiveis.
     - AC13: Titulos, listas e demais Markdown aparecem formatados como na tela de chat.
     - AC14: Estados `FAILED` e download CSV nao sofrem regressao visual ou funcional.
   - **Dependencies:** T4

## Test Strategy

- AC1 a AC3 viram testes unitarios focados em [tests/test_rendering.py](../../tests/test_rendering.py), usando payload sintetico no formato reportado pelo usuario.
- AC6 a AC8 mantem e ampliam a cobertura do normalizador compartilhado, sem criar helper especifico de lote.
- AC9 a AC11 sao validacoes automatizadas e revisao de escopo do diff.
- AC12 a AC14 sao smoke manual em Streamlit, porque a renderizacao visual de Markdown depende do componente `st.markdown`.
- Live Gemini run e opt-in: util apenas para confirmar uma resposta real do provedor, mas a correcao deve ser comprovada offline com payload sintetico.

## Rollout Notes

- Nao apagar [data/faiss_index/index](../../data/faiss_index/index); o bugfix nao altera chunking, embeddings, RAG ou FAISS.
- Nao alterar `.env`, `.env.example`, `requirements.txt`, prompts, ferramentas `@tool`, `BatchRunner` ou modelos de lote.
- Reiniciar o Streamlit apos aplicar o fix para limpar qualquer resultado antigo ja renderizado no navegador.
- Resultados antigos armazenados como texto bruto no CSV ou em estado de sessao podem precisar ser reprocessados se ja tiverem sido convertidos antes da normalizacao compartilhada.

## Definition of Done

- [ ] Teste unitario cobre payload `list[dict]` com `type: "text"`, Markdown e `extras.signature`.
- [ ] `extras.signature`, `extras` e metadados equivalentes nao aparecem na string normalizada nem no renderer Markdown.
- [ ] Headings e listas em Markdown sao preservados na saida normalizada.
- [ ] Detalhe de lote usa o mesmo caminho `render_agent_markdown` da tela de chat, sem duplicar normalizacao.
- [ ] `pytest tests/test_rendering.py -q` passa.
- [ ] Smoke manual confirma detalhe de lote formatado como Markdown e sem metadados do provedor.
- [ ] Nenhuma alteracao fora de UI/rendering e testes relacionados.

## Handoff

Proximo agente: **dev** - iniciar por **T1**, escrevendo o teste de regressao para payload Gemini/LangChain com `extras.signature` antes de ajustar [normer/ui/rendering.py](../../normer/ui/rendering.py).