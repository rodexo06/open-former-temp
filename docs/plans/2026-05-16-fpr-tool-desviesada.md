# Plano — Desviesar a tool de cálculo de FPR (primitivas neutras)

> Data: 2026-05-16
> PM: Normer PM agent
> Status: APPROVED (revisado após CHANGES_REQUESTED do spec review)

## 1. Feature Summary

A tool `calcular_fpr_final` em [normer/agent/tools.py](normer/agent/tools.py) está fortemente
viesada por artigos específicos da Resolução BCB nº 229/2022: hard-codeia o piso de 150% do
Art. 66 (ativo problemático), o multiplicador 1.5 com teto 150% do Art. 55 (descasamento
cambial) e ainda fixa a hierarquia entre esses dois ajustes. Isso contradiz o princípio do
projeto (vide [/memories/repo/rag-agent-principles.md](.) e
[separation-of-concerns.instructions.md](.github/instructions/separation-of-concerns.instructions.md)):
o mapeamento modalidade/atributo → artigo deve emergir do RAG + raciocínio do agente, e a
camada de tools deve ser composta por primitivas neutras de cálculo + registro de
justificativa textual. Este plano substitui `calcular_fpr_final` por duas primitivas
neutras (`aplicar_piso_fpr` e `aplicar_multiplicador_fpr`), atualiza o prompt do agente
para usá-las composicionalmente, e adapta os testes (incluindo integração) para validar a
composição em vez do cálculo monolítico.

Spec de origem: nenhuma spec formal — pedido direto do usuário capturado em
[docs/plans/2026-05-16-fpr-tool-desviesada.md](docs/plans/2026-05-16-fpr-tool-desviesada.md)
(este arquivo). O plano referencia regras já cobertas em
[docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md](docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md)
e [docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md](docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md).

## 2. Risk & Impact

| # | Risco | Severidade | Mitigação |
|---|-------|-----------|-----------|
| R1 | Agente pode aplicar ajustes na ordem errada (ex.: multiplicar antes de elevar para o piso) e produzir FPR final divergente da norma. | **Alta** | Prompt reforçado com regra de ordenação genérica: "ajustes que **elevam para um piso** devem ser avaliados primeiro; ajustes **multiplicativos** depois". Esta regra é declarada como princípio aritmético, NÃO como hierarquia Art. 66 → Art. 55. Runbook manual cobre cenários compostos. |
| R2 | Regressão nos testes de integração (`test_integration_cotas_fundo.py`, `test_integration_descasamento_cambial.py`, `test_integration_precatorio_art_84a.py`) que invocam `calcular_fpr_final` diretamente. | **Alta** | Tarefa T5 reescreve esses testes para validar a composição via primitivas (mesma asserção final: FPR esperado), preservando a cobertura regulatória. |
| R3 | `test_tools.py` tem ~7 testes acoplados a `calcular_fpr_final`. | Média | T5 reescreve/remove esses testes em conjunto com T3 (mesmo PR lógico). |
| R4 | Prompt mais "aberto" pode permitir que o agente esqueça de aplicar um ajuste relevante (ex.: ignorar piso de ativo problemático, esquecer descasamento sem hedge). | **Alta** | Prompt mantém checklist explícito de gatilhos no diagnóstico (ETAPA 1) e, via **AC4.6**, exige que ao final da ETAPA 5 o agente enumere cada gatilho identificado e indique a primitiva chamada — ou justifique literalmente, com citação do RAG, por que não se aplica. |
| R5 | Outros plans em backlog referenciam `calcular_fpr_final` por nome (ex.: 2026-05-16-fpr-cap-e-citacoes-cruzadas.md). | Baixa | Não reescrever planos antigos; mencionar a depreciação em rollout notes para o próximo PM tocar. |
| R6 | Quebra de contrato silencioso para qualquer integrador externo. | Baixa | Projeto não expõe API externa; tools são internas ao agente. |

## 3. Task Breakdown

### T1 — Dev: implementar `aplicar_piso_fpr` e `aplicar_multiplicador_fpr` (TDD)

- **Owner:** `dev`
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py), [tests/test_tools.py](tests/test_tools.py)
- **Dependências:** nenhuma.
- **Acceptance Criteria:**
  - AC1.1 (red→green): Adicionar primeiro em [tests/test_tools.py](tests/test_tools.py) testes:
    - `test_aplicar_piso_fpr_should_raise_to_piso_when_piso_above_atual`
    - `test_aplicar_piso_fpr_should_not_lower_when_piso_below_atual`
    - `test_aplicar_piso_fpr_should_include_justificativa_in_output`
    - `test_aplicar_multiplicador_fpr_should_multiply_when_no_teto`
    - `test_aplicar_multiplicador_fpr_should_cap_when_resultado_excede_teto`
    - `test_aplicar_multiplicador_fpr_should_preserve_quando_resultado_abaixo_do_teto`
    - `test_aplicar_multiplicador_fpr_should_include_justificativa_in_output`
    - `test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_excede_teto` — invocar com `fpr_atual=1250, multiplicador=1.5, teto=150` e exigir `fpr_depois == 1250` + justificativa anotada com "teto inferior ao FPR atual — multiplicador não rebaixa".
    - `test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_igual_teto` — invocar com `fpr_atual=150, multiplicador=1.5, teto=150` e exigir `fpr_depois == 150` (no-op) com a mesma anotação.
  - AC1.2: Adicionar as primitivas em [normer/agent/tools.py](normer/agent/tools.py) com as assinaturas:
    ```
    aplicar_piso_fpr(fpr_atual: float, piso: float, justificativa: str) -> str
    aplicar_multiplicador_fpr(fpr_atual: float, multiplicador: float, justificativa: str, teto: float | None = None) -> str
    ```
    Retorno: JSON com `{"operacao", "fpr_antes", "fpr_depois", "justificativa", "observacao"}` (campo `observacao` opcional, usado para anotar no-ops).

    **Semântica de `aplicar_multiplicador_fpr` quando `teto` é informado e `fpr_atual > teto`:** a primitiva é **no-op** — retorna `fpr_depois == fpr_atual` e adiciona em `observacao` o texto literal `"teto inferior ao FPR atual — multiplicador não rebaixa"`. Justificativa: garantia aritmética genérica de que "um multiplicador com teto nunca rebaixa o valor de entrada". Esta semântica NÃO codifica conhecimento regulatório (Art. 55, Art. 59 etc.) na tool; é puramente uma propriedade da operação `min(fpr_atual * multiplicador, teto)` estendida para preservar a entrada quando ela já excede o teto. A docstring DEVE descrever esse comportamento em termos exclusivamente aritméticos.
  - AC1.3: **Nenhuma** das docstrings/mensagens das novas primitivas pode citar Art. 55, Art. 66, Art. 84-A ou qualquer artigo específico — somente conceitos aritméticos genéricos.
  - AC1.4: A justificativa textual recebida é repassada literalmente no JSON, sem reescrita.

### T2 — QA: validar contrato das primitivas

- **Owner:** `qa`
- **Arquivos:** [tests/test_tools.py](tests/test_tools.py)
- **Dependências:** T1.
- **Acceptance Criteria:**
  - AC2.1: Cobertura das primitivas inclui caso de borda `piso == fpr_atual` (no-op), `multiplicador == 1.0` (no-op), `fpr_atual == teto` (no-op via `test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_igual_teto`) e `fpr_atual > teto` (no-op via `test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_excede_teto`). Os dois últimos testes garantem que a semântica no-op definida em AC1.2 está implementada.
  - AC2.2: Adicionar `test_tools_module_should_not_mention_specific_articles_in_primitive_docstrings` que faz introspecção das docstrings das duas novas primitivas e garante que nenhum dos tokens `Art. 55`, `Art. 66`, `Art. 84`, `Art. 59` aparece.
  - AC2.3: `pytest tests/test_tools.py -k "aplicar_"` verde.

### T3 — Dev: remover `calcular_fpr_final` da tool factory

- **Owner:** `dev`
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py)
- **Dependências:** T1, T2.
- **Acceptance Criteria:**
  - AC3.1: A função `calcular_fpr_final` é removida (não comentada) de [normer/agent/tools.py](normer/agent/tools.py).
  - AC3.2: `build_tools(...)` retorna `[consultar_norma_bacen, buscar_artigo, consultar_dicionario_dados, aplicar_piso_fpr, aplicar_multiplicador_fpr]`.
  - AC3.3: `grep -R "calcular_fpr_final" normer/` retorna 0 ocorrências.

### T4 — Dev: atualizar prompt do agente para composição

- **Owner:** `dev`
- **Arquivos:** [normer/agent/prompts.py](normer/agent/prompts.py)
- **Dependências:** T3.
- **Acceptance Criteria:**
  - AC4.1: Reescrever a "ETAPA 5 — SÍNTESE E CÁLCULO DO FPR FINAL" para:
    - Instruir o agente a identificar, a partir dos trechos recuperados pelo RAG, todos os ajustes regulatórios aplicáveis (sem listar artigos no prompt).
    - Compor a sequência de chamadas `aplicar_piso_fpr` / `aplicar_multiplicador_fpr` na ordem **aritmeticamente correta**: pisos antes de multiplicadores (princípio genérico, não regulatório).
    - Para cada chamada, a `justificativa` DEVE conter a citação literal do dispositivo (artigo/parágrafo/inciso) que motivou o ajuste, extraída do RAG.
    - O `fpr_atual` da primeira chamada é o `fpr_base` identificado pela busca; cada chamada subsequente usa o `fpr_depois` da anterior como `fpr_atual`.
  - AC4.2: Remover toda menção a `calcular_fpr_final`, `in_descasamento_moeda`, `in_possui_hedge_cambial`, `in_ativo_problematico` do prompt.
  - AC4.3: Remover do prompt qualquer hierarquia hard-coded entre artigos específicos (Art. 66 antes de Art. 55 etc.). Substituir por princípio aritmético genérico.
  - AC4.4: Preservar a NOTA SOBRE FPRs PUNITIVOS (> 150%) — continua válida como princípio: tetos só se aplicam quando explicitamente passados via parâmetro `teto`.
  - AC4.5: Adicionar instrução explícita: "se nenhum ajuste se aplica, reporte o `fpr_base` diretamente sem chamar primitivas de ajuste".
  - AC4.6 (fecha R4): Adicionar ao final da ETAPA 5 a instrução: **"Ao concluir a ETAPA 5, enumere explicitamente cada gatilho regulatório identificado na ETAPA 1 (ex.: atraso ≥ 90 dias, provisão ≥ 20%, moeda da operação ≠ fonte de renda, presença/ausência de hedge cambial, característica de ativo problemático, etc.) e, para cada um, indique qual primitiva foi chamada — ou justifique literalmente, com citação do trecho do RAG, por que ele não se aplica ao caso. Nenhum gatilho identificado na ETAPA 1 pode ficar sem tratamento explícito."**

### T5 — QA: reescrever testes acoplados a `calcular_fpr_final`

- **Owner:** `qa`
- **Arquivos:** [tests/test_tools.py](tests/test_tools.py), [tests/test_integration_cotas_fundo.py](tests/test_integration_cotas_fundo.py), [tests/test_integration_descasamento_cambial.py](tests/test_integration_descasamento_cambial.py), [tests/test_integration_precatorio_art_84a.py](tests/test_integration_precatorio_art_84a.py), [tests/test_prompts.py](tests/test_prompts.py)
- **Dependências:** T3, T4.
- **Acceptance Criteria:**
  - AC5.1: Em [tests/test_tools.py](tests/test_tools.py), remover os testes `test_calcular_fpr_final_*`. Atualizar `test_build_tools_returns_expected_count_and_names` (ou equivalente) para o novo conjunto de 5 tools.
  - AC5.2: [tests/test_integration_cotas_fundo.py](tests/test_integration_cotas_fundo.py) — preservar a asserção semântica ("FPR base 1250 não é rebaixado") mas via composição: cenário sem gatilhos → o agente não deveria chamar nenhuma primitiva e o `fpr_base` permanece 1250. Testar diretamente: invocar `aplicar_piso_fpr(1250, 150, "...")` e `aplicar_multiplicador_fpr(1250, 1.5, "...", teto=150)` separadamente, demonstrando que cada primitiva, isoladamente, preserva 1250 quando o teto/piso é menor. **Esta reescrita depende diretamente da adoção da semântica no-op definida em AC1.2** (sem ela, `aplicar_multiplicador_fpr(1250, 1.5, ..., teto=150)` rebaixaria para 150 e o teste falharia).
  - AC5.3: [tests/test_integration_descasamento_cambial.py](tests/test_integration_descasamento_cambial.py) — reescrever para validar a composição do Teste 5: `aplicar_multiplicador_fpr(fpr_atual=75, multiplicador=1.5, justificativa="...Art. 55...", teto=150)` produz `fpr_depois == 112.5` e a justificativa propagada contém "Art. 55". Adicionar também `test_fpr_base_punitivo_preservado_sob_descasamento`, que invoca `aplicar_multiplicador_fpr(1250, 1.5, "...Art. 55...", teto=150)` e exige `fpr_depois == 1250` (cenário composto Art. 59 II + Art. 55 — o multiplicador cambial não pode rebaixar um FPR base punitivo de 1.250%). Este teste **substitui** a cobertura regulatória do Teste 6 atual (cap punitivo) que era baseado em `calcular_fpr_final`.
  - AC5.4: [tests/test_integration_precatorio_art_84a.py](tests/test_integration_precatorio_art_84a.py) — os dois `test_calcular_fpr_final_*` viram testes de composição: caso "precatório cedido sem registro público" (fpr_base=1250, sem ajustes) e caso grandfathered (fpr_base=100, sem ajustes). Manter o runbook manual; atualizar passos do runbook para refletir as novas primitivas.
  - AC5.5: [tests/test_prompts.py](tests/test_prompts.py) — se tiver assert literal sobre `calcular_fpr_final` no prompt, substituir por assert sobre `aplicar_piso_fpr` e `aplicar_multiplicador_fpr`; adicionar assert negativo: o prompt NÃO menciona `calcular_fpr_final`.
  - AC5.6: `grep -R "calcular_fpr_final" tests/` retorna 0 ocorrências.

### T6 — QA: gate final

- **Owner:** `qa`
- **Arquivos:** —
- **Dependências:** T1–T5.
- **Acceptance Criteria:**
  - AC6.1: `pytest` (suite completa, exceto testes marcados como `live` ou skipados por ausência de FAISS) sai verde.
  - AC6.2: Nenhum plano datado **a partir desta entrega** (2026-05-16-fpr-tool-desviesada.md em diante) introduz referência **nova** a `calcular_fpr_final`. Plans históricos são tolerados como registros — explicitamente: [docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md](docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md) e [docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md](docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md) (vide §5 e R5), além de quaisquer plans anteriores a 2026-05-16. Verificação: `grep -R "calcular_fpr_final" normer/ tests/` deve retornar 0 ocorrências (código/testes ativos limpos).
  - AC6.3: Snapshot manual: rodar `python -c "from normer.agent.tools import build_tools; print([t.name for t in build_tools(None)])"` e confirmar lista esperada.

## 4. Test Strategy

| Acceptance Criterion | Tipo de validação |
|----------------------|-------------------|
| AC1.1, AC2.1, AC2.2 | Unit tests novos (TDD red-first) em `tests/test_tools.py`. |
| AC5.2, AC5.3, AC5.4 | Unit-level integration (tool-direct, sem LLM) — mesmo padrão já existente nos testes de integração atuais. |
| AC5.5 | Unit test sobre conteúdo literal do prompt. |
| AC4.1–AC4.5 (eficácia regulatória) | **Manual / live Gemini** — runbooks dos arquivos `test_integration_*.py`. Opt-in, requer `GEMINI_API_KEY` e `./run.sh`. NÃO automatizar. |
| AC6.1 | `pytest` no CI local. |
| R1 (ordenação de ajustes pelo agente) | Manual / live Gemini: cenário composto varejo (75%) + ativo problemático + descasamento sem hedge deve produzir **resultado determinístico = 150%** (piso 150 eleva 75→150; multiplicador 1.5 com `teto=150` aplicado sobre 150 dá `min(225, 150) = 150`). Documentar no runbook como cenário composto a validar pós-rollout. |
| R4 (gatilho silenciosamente esquecido) | Manual / live Gemini: para o mesmo cenário composto, exigir que a resposta do agente enumere explicitamente os três gatilhos (varejo, ativo problemático, descasamento sem hedge) conforme AC4.6. |

## 5. Rollout Notes

- Nenhum impacto sobre o índice FAISS (`data/faiss_index/`) — não é necessário rebuild.
- Nenhuma nova dependência em `requirements.txt`.
- Nenhuma variável de ambiente nova.
- Pós-merge, recomenda-se rodar o runbook live (`./run.sh`) com pelo menos um cenário de cada categoria (cotas de fundo, descasamento cambial puro, ativo problemático puro, composto, precatório sem registro público, precatório grandfathered) para confirmar que o agente compõe corretamente as primitivas.
- Plans antigos que mencionam `calcular_fpr_final` (`2026-05-16-fpr-cap-e-citacoes-cruzadas.md`, `2026-05-16-literalidade-precatorios-art-84-a.md`) **não** devem ser reescritos — são registros históricos.

## 6. Spec Review

**Status:** APPROVED (revisado após CHANGES_REQUESTED)

O `spec` agent revisou a versão anterior deste plano e retornou **CHANGES_REQUESTED** com 7 ajustes acionáveis. O bloqueador principal foi regulatório: a semântica original de `aplicar_multiplicador_fpr` quando `fpr_atual > teto` causaria regressão no cenário Art. 59 II (FPR base 1.250%) + Art. 55 (descasamento sem hedge), porque um `min(fpr_atual * mult, teto)` cego rebaixaria 1.250% para 150%. Todos os 7 itens foram incorporados nesta revisão; o plano está liberado para `dev` sem nova rodada de review.

### 6.1 Incorporação dos 7 itens do CHANGES_REQUESTED

| # | Pedido do `spec` | Onde foi incorporado |
|---|------------------|----------------------|
| 1 | Definir semântica explícita de `aplicar_multiplicador_fpr` quando `fpr_atual > teto`: no-op com justificativa, baseado em garantia aritmética genérica (sem conhecimento regulatório na tool). | **AC1.2** — semântica documentada explicitamente; docstring e JSON de retorno (campo `observacao`) refletem o comportamento. |
| 2 | Adicionar testes `test_aplicar_multiplicador_fpr_should_be_noop_when_fpr_atual_excede_teto` e `..._when_fpr_atual_igual_teto`. | **AC1.1** (testes nomeados explicitamente) e **AC2.1** (cobertura de borda). |
| 3 | Adicionar `test_fpr_base_punitivo_preservado_sob_descasamento` em `test_integration_descasamento_cambial.py`, substituindo a cobertura regulatória do antigo Teste 6 (cap punitivo). | **AC5.3** — teste descrito com parâmetros exatos e asserção `fpr_depois == 1250`. |
| 4 | Adicionar **AC4.6** ao prompt: ao concluir a ETAPA 5, enumerar cada gatilho regulatório e indicar a primitiva chamada ou justificar literalmente; reavaliar R4 para **Alta**. | **AC4.6** adicionado na T4; risco **R4 promovido para Alta** na §2; linha extra no Test Strategy (§4) cobrindo a validação manual. |
| 5 | Corrigir a célula R1 da tabela §4: cenário composto é determinístico = 150% (piso 150 → ×1.5 com teto 150 = `min(225,150)` = 150). | **§4** — célula R1 reescrita removendo a ambiguidade "225% ou 150%". |
| 6 | Em AC5.2, declarar explicitamente que a reescrita depende da semântica no-op de AC1.2. | **AC5.2** — referência cruzada adicionada com explicação de por quê (sem a semântica no-op, o teste falharia ao rebaixar 1250 para 150). |
| 7 | Adicionar ao Definition of Done: nenhum plano datado a partir de 2026-05-16 introduz referência a `calcular_fpr_final` (tolerada apenas em plans históricos anteriores). | **§7** — novo item de DoD adicionado. |

### 6.2 Considerações regulatórias originais (mantidas)

| Consideração do `spec` | Tratamento no plano |
|------------------------|---------------------|
| "Remover a hierarquia hard-coded transfere ao agente a decisão de ordem; o cenário composto precisa de regra clara senão o agente pode multiplicar antes do piso." | Incorporado em **AC4.1** como princípio **aritmético** genérico ("pisos antes de multiplicadores"), não regulatório. Risco R1 registrado e coberto pelo runbook live. |
| "A primitiva `aplicar_multiplicador_fpr` precisa de `teto` opcional, senão o agente teria que pós-processar manualmente o teto, o que reintroduz raciocínio matemático fora da tool." | Incorporado: parâmetro `teto: float \| None = None` em **AC1.2**. |
| "Não criar uma primitiva 'somar' ou 'compor_ajuste' até existirem ≥2 casos regulatórios que a exijam (KISS)." | Aceito — apenas piso e multiplicador são introduzidos. |
| "A NOTA SOBRE FPRs PUNITIVOS no prompt continua válida e deve permanecer." | Incorporado em **AC4.4**. |
| "O grandfathering do Art. 84-A §4º não envolve ajuste — é escolha de FPR base." | Confirmado, sem mudança necessária. |
| "Testes de integração devem permanecer focados em tool-layer (sem Gemini live) para serem determinísticos." | Incorporado em AC5.2–AC5.4. |
| Deferida: "Adicionar uma terceira primitiva `aplicar_soma_fpr` para futuras regras aditivas". | **Deferida**: não há caso regulatório atual que demande soma; introduzir agora violaria KISS. |

Nenhum bloqueio regulatório remanescente. Plano liberado para `dev`.

## 7. Definition of Done

- [ ] As primitivas `aplicar_piso_fpr` e `aplicar_multiplicador_fpr` existem em [normer/agent/tools.py](normer/agent/tools.py) e suas docstrings/mensagens **não citam nenhum artigo específico** da Resolução BCB nº 229/2022.
- [ ] `calcular_fpr_final` foi removida do código de produção (`grep -R "calcular_fpr_final" normer/` ⇒ 0).
- [ ] Os três arquivos de teste de integração (`test_integration_cotas_fundo.py`, `test_integration_descasamento_cambial.py`, `test_integration_precatorio_art_84a.py`) foram reescritos para validar a composição via primitivas, preservando as asserções regulatórias originais (FPR esperado = mesmo valor).
- [ ] O prompt em [normer/agent/prompts.py](normer/agent/prompts.py) foi atualizado: nenhuma menção a `calcular_fpr_final`, nenhuma hierarquia hard-coded entre artigos, e instrui o agente a compor primitivas com justificativas literais extraídas do RAG.
- [ ] `pytest` (não-live) verde localmente.
- [ ] Runbook manual atualizado nos testes de integração reflete as novas primitivas.
- [ ] Nenhum plano datado **a partir desta entrega** introduz referência **nova** a `calcular_fpr_final`. Plans históricos tolerados como registros: [docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md](docs/plans/2026-05-16-fpr-cap-e-citacoes-cruzadas.md), [docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md](docs/plans/2026-05-16-literalidade-precatorios-art-84-a.md) (vide §5 e R5) e quaisquer plans anteriores a 2026-05-16.

## Handoff

Próximo agente: **`dev`** — começar pela tarefa **T1** (TDD red-first das primitivas em `tests/test_tools.py`).
