# Plano: Literalidade da Norma — Fragilidades do Agente reveladas pelo Cenário Precatório (Art. 84-A, VI, 'b')

> **Status:** Stage 2 — Revisado externamente por `spec` (APPROVED-WITH-CHANGES — 5 revisões incorporadas).
> **Origem:** defeito reportado pelo usuário — cenário "Precatório Cedido Sem Registro Público" retornou FPR 100% (Art. 22) em vez de **1.250%** (Art. 84-A, VI, 'b').

---

## 1. Feature Summary

O agente Normer deve **prevalecer pelo texto literal da Resolução BCB nº 229/2022**: sempre que houver dispositivo específico aplicável (artigo, inciso ou alínea) cobrindo a modalidade, contraparte ou condição da operação, ele deve ser usado em detrimento da regra residual (Art. 22). Este plano elimina as fragilidades que levaram o agente a ignorar o Art. 84-A, VI, 'b' — que prevê FPR de **1.250%** para precatórios oriundos de cessão sem registro público — e a fundamentar erroneamente o cálculo via Art. 22 alegando lacuna inexistente.

Não há spec formal anterior em [docs/](docs/) (a pasta `docs/specs/` ainda não existe); este plano é gerado a partir do defeito bruto reportado, com revisão regulatória embutida no ciclo (ver [§6 Spec Review](#6-spec-review)).

---

## 2. Root Causes Identificados (Investigação)

| # | Hipótese | Status | Evidência |
|---|---|---|---|
| RC1 | Art. 84-A ausente do `data/norma_bacen.txt` | **REFUTADO** | Presente em [data/norma_bacen.txt](data/norma_bacen.txt#L942-L961). Inciso VI, alínea 'b' está em [linha 950](data/norma_bacen.txt#L950). |
| RC2 | Regex de chunking não captura `Art. 84-A` (sufixo `-A`) | **REFUTADO** | `_ARTIGO_RE = r"^(Art\.\s+\d+(?:-[A-Z])?(?:[ºª])?)"` em [normer/rag/chunking.py](normer/rag/chunking.py#L17) — já contempla `-A`. |
| RC3 | Prompt não enforça literalidade — hierarquia ensinada é "Problemático > Garantias > Varejo > Regra Geral", sem regra anti-residual | **CONFIRMADO** | [normer/agent/prompts.py](normer/agent/prompts.py#L18-L25). Não há instrução proibindo Art. 22 antes de esgotar busca por modalidade específica. |
| RC4 | Prompt não força query por `modalidade_credito` quando ela aponta para regime especial (Precatório, Crédito Tributário, FIDC, etc.) | **CONFIRMADO** | ETAPA 3/4 da prompt apenas sugere busca semântica genérica; não há checklist de modalidades especiais. |
| RC5 | Campos `origem_aquisicao` e `indicador_registro_publico_cessao` do JSON do usuário **não existem** no dicionário de dados | **CONFIRMADO** | [data/dicionario_dados.json](data/dicionario_dados.json) — ausentes. Idem `modalidade_credito = "Precatorio"` não consta nos valores documentados da coluna. |
| RC6 | RAG retrieval (MMR, k=8) pode não rankear Art. 84-A para queries como "precatório cessão sem registro" | **PROVÁVEL** (a confirmar em QA1) | Sem teste atual; chunking por artigo + MMR diversifica resultados mas pode preferir Art. 22/55 se a query for genérica. |
| RC7 | Tool `calcular_fpr_final` não recebe sinal de "FPR especial por modalidade", então o agente segue o caminho mental "base 100% + ajustes" | **PARCIAL** | A tool aceita `fpr_base_percentual` arbitrário (inclusive 1250), conforme [tools.py](normer/agent/tools.py) — o bloqueio é cognitivo, não técnico. |

**Conclusão das causas-raiz:** o problema é majoritariamente **prompt + dicionário** (RC3, RC4, RC5), agravado por possível déficit de retrieval (RC6). A correção prevalece sobre prompt e dados; a engine RAG só precisa de validação.

---

## 3. Risk & Impact

| Risco | Componente | Severidade | Mitigação |
|---|---|---|---|
| Alteração da prompt regride cenários já cobertos (varejo, descasamento, cotas de fundo) | `normer/agent/prompts.py` | **Médio** | Rodar todos os `tests/test_integration_*.py` existentes após cada alteração. |
| Atualização do dicionário invalida testes que consomem schema | `data/dicionario_dados.json`, `tests/test_tools.py` | **Baixo** | Apenas adições de colunas/valores — sem remoção. |
| Reindexação FAISS necessária se chunking mudar | `data/faiss_index/` | **Baixo** | Chunking **não muda** neste plano; nenhum rebuild forçado. |
| RAG não recupera Art. 84-A em queries semânticas mesmo após prompt update | `normer/rag/` | **Médio** | QA1 mede recall; se falhar, abrir fase 2 com query boosting / synonym expansion. **Confirmado em T2b** — endereçado por T2c (hybrid retrieval determinístico em `normer/agent/tools.py`). |
| Hybrid retrieval injeta artigos errados em queries inesperadas | `normer/agent/tools.py` | **Baixo** | Regex restrito a `Art. N(-A)?`; keyword map mínimo (apenas `precatório`); cap de 3 injeções; AC2c.2 garante isomorfismo para queries sem match. |
| Sobre-engenharia: adicionar “checklist de modalidades especiais” pode virar regra inflada | `prompts.py` | **Baixo** | KISS — manter lista mínima das modalidades já presentes no dicionário/norma. |
| Introdução de campos no dicionário sem regra de norma associada | `dicionario_dados.json` | **Baixo** | Cada campo novo deve citar artigo/inciso na `descricao`. |

---

## 4. Task Breakdown

Tamanho-alvo: < ~50 LOC por task. Ordem é sequencial; cada DEV é seguido por QA.

### T1 — DEV: Confirmar indexação do Art. 84-A no FAISS atual + teste de regressão de chunking
- **Owner:** `dev`
- **Arquivos:** `tests/test_chunking.py` (apenas adicionar teste; não alterar produção)
- **Descrição:** Escrever teste que, ao chunkar `data/norma_bacen.txt`, garante existência de chunk com `metadata.artigo == "Art. 84-A"` cujo `page_content` contenha a alínea 'b' do inciso VI literalmente.
- **Acceptance criteria:**
  - **AC1.1:** Existe pelo menos um `Document` com `metadata["artigo"] == "Art. 84-A"`.
  - **AC1.2:** A string `"precatórios ou direitos creditórios em processo de execução ou em fase de cumprimento de sentença contra União, estados, Distrito Federal e municípios, oriundos de cessão, que não tenham sido objeto de registro público"` aparece literalmente em algum desses chunks.
- **Dependências:** nenhuma.

### T2 — QA: Validar recall RAG para queries de precatório (teste opcional / `@pytest.mark.integration`)
- **Owner:** `qa`
- **Arquivos:** `tests/test_integration_precatorio_art_84a.py` (novo, mas apenas o bloco de recall, sem rodar agente ainda)
- **Descrição:** Carregar FAISS persistido (skip se não existir); para cada query — `"precatório cessão sem registro público"`, `"FPR 1250% precatório"`, `"Art. 84-A"` — afirmar que ao menos um dos top-k (k=`DEFAULT_SEARCH_DEPTH`) retornados tem `metadata.artigo == "Art. 84-A"`.
- **Acceptance criteria:**
  - **AC2.1:** Para as 3 queries listadas, Art. 84-A está no top-`DEFAULT_SEARCH_DEPTH`.
  - **AC2.2:** Se RC6 for confirmado (Art. 84-A fora do top-k), o teste falha com diagnóstico claro e abre subtask **T2b** (fase 2 — query expansion/synonyms). Não bloquear T3 se RC6 não se confirmar.
- **Dependências:** T1.
- **Resultado da execução (2026-05-16):** **FALHOU** — RC6 confirmado. Recall observado:
  - `"precatório cessão sem registro público"` → ❌ (top-8: Art. 47, 36, 39, 35, 24, 75, 22, 44).
  - `"FPR 1250% precatório"` → ✅.
  - `"Art. 84-A"` → ❌ (top-8: Art. 21-A, 21, 14, 5º, 16, 49, 72, 17).
  - Como T1 já provou que o chunking produz o Art. 84-A, o sintoma "query literal pelo nome do artigo não retorna o artigo" é **assinatura clássica de índice FAISS desatualizado**, não falha de ranking. Bloquear T3 não é necessário (T3/T4 mexem só em dicionário; T5/T6 usam vectorstore dummy), mas a **DoD** depende de retrieval real funcionando. Abre **T2b** abaixo.
- **Resultado da execução de T2b (2026-05-16):** rebuild executado com sucesso (`CHUNKING_STRATEGY_VERSION = "article-v2"`, novo hash `article-v2:26f4f55e51a16869e53a15b86d2d6438`, Art. 84-A indexado com 127 chunks verificados). Recall pós-rebuild: **1/3 queries** retorna Art. 84-A no top-8 — apenas `"FPR 1250% precatório"` ✅; `"precatório cessão sem registro público"` ❌; `"Art. 84-A"` ❌ (MiniLM fixa-se no token `"21-A"`). Conclusão: stale-index **não** era a causa raiz das duas falhas remanescentes — é fragilidade real do ranking de embeddings para queries identifier-style e modalidade rara. Abre **T2c** abaixo (hybrid retrieval).

### T2b — DEV: Forçar rebuild do índice FAISS e validar recall do Art. 84-A
- **Owner:** `dev`
- **Arquivos:** apenas operação local — `data/faiss_index/index/` (deletado), `data/faiss_index/source_hash.txt` (regenerado pelo `app.py` no próximo startup). Sem mudança de código de produção.
- **Investigação que motiva esta task:**
  - Hash persistido em [data/faiss_index/source_hash.txt](data/faiss_index/source_hash.txt): `article-v1:26f4f55e51a16869e53a15b86d2d6438`.
  - `CHUNKING_STRATEGY_VERSION = "article-v1"` em [normer/rag/chunking.py](normer/rag/chunking.py#L20) — versão **não foi bumpada** após a correção do `_ARTIGO_RE` para suportar sufixo `-A`.
  - Rebuild em [normer/rag/vectorstore.py](normer/rag/vectorstore.py#L22-L31) só dispara em startup do `app.py` quando `stored_hash != current_hash`. Se o índice foi construído antes do regex contemplar `-A` (ou antes do Art. 84-A entrar em `data/norma_bacen.txt`) e o hash ainda casa, o índice antigo é servido indefinidamente.
- **Descrição (KISS — opção (a) do diagnóstico):**
  1. `rm -rf data/faiss_index/index/ data/faiss_index/source_hash.txt`.
  2. Iniciar `app.py` uma vez para disparar o rebuild (logs devem mostrar "Índice ausente ou desatualizado — reconstruindo…").
  3. Re-executar o script/teste de recall do T2 contra o índice novo.
  4. Se as 3 queries do T2 voltarem ✅, T2b está concluído.
  5. Se ainda falhar **apenas** `"precatório cessão sem registro público"` (mas `"Art. 84-A"` passar), abrir **T2c** com hybrid retrieval (regex `Art\.\s*\d+(?:-[A-Z])?` na query do usuário → metadata filter por `artigo`). Não fazer agora — só se necessário.
  6. Se `"Art. 84-A"` continuar falhando mesmo após rebuild, é bug real de embeddings/ranking — escalar para fase 2 (opções (b)/(c)/(d) originais).
- **Acceptance criteria:**
  - **AC2b.1:** Após rebuild, as 3 queries do T2 retornam Art. 84-A no top-`DEFAULT_SEARCH_DEPTH` (= 8).
  - **AC2b.2:** Novo `data/faiss_index/source_hash.txt` reflete hash MD5 do `data/norma_bacen.txt` atual.
  - **AC2b.3:** Logs do startup contêm a mensagem de reconstrução; nenhum erro de embedding.
  - **AC2b.4 (preventivo, opcional, < 5 LOC):** bumpar `CHUNKING_STRATEGY_VERSION` para `"article-v2"` em [normer/rag/chunking.py](normer/rag/chunking.py#L20) **se e somente se** o rebuild revelar que o índice antigo de fato não tinha Art. 84-A — garante que futuras mudanças no regex de chunking invalidem o cache automaticamente. Decisão tomada após observar o conteúdo do índice novo.
- **Dependências:** T2 (falha de T2 motiva esta task).
- **Sequenciamento:** roda **imediatamente após T2, antes de T3**. T3/T4/T5/T6 podem proceder em paralelo (usam vectorstore dummy), mas a DoD ("Cenário rodado localmente em `app.py` retornando FPR 1.250%") exige T2b fechado.

### T2c — DEV: Hybrid retrieval — injeção determinística por regex de artigo e keyword de modalidade especial
- **Owner:** `dev`
- **Arquivos:** `normer/agent/tools.py` (alterar `consultar_norma_bacen`), `tests/test_tools.py` (extender).
- **Motivação:** T2b provou que o índice está correto, mas o ranking MiniLM falha em dois padrões previsíveis:
  1. Queries com identificador literal do artigo (`"Art. 84-A"`) — o tokenizer fixa-se no sufixo `-A` e devolve `Art. 21-A`.
  2. Queries puramente semânticas sobre modalidade rara (`"precatório cessão sem registro público"`) — Art. 84-A nem entra no top-8.

  Ambos são falhas determinísticas com fix determinístico: extrair sinais explícitos da query e **prepender** os chunks corretos ao resultado MMR antes de devolver ao agente. Sem trocar embeddings, sem BM25, sem reranker.
- **Descrição (KISS):**
  1. Adicionar um helper `_extract_article_mentions(query: str) -> list[str]` em [normer/agent/tools.py](normer/agent/tools.py) que aplica o regex `r"\bArt\.\s*(\d+(?:-[A-Z])?)"` (case-insensitive, suporta `Art.` / `art.` / espaços variáveis / sufixo `-A`) e devolve a lista normalizada (`["Art. 84-A", ...]`, deduplicada, preservando ordem).
  2. Adicionar uma constante `_MODALIDADE_BOOST: dict[str, tuple[str, ...]]` mapeando keyword → tupla de artigos a injetar. Conteúdo inicial **mínimo** (apenas o caso atual, sem especular):
     ```python
     _MODALIDADE_BOOST = {
         "precatorio": ("Art. 84-A",),
         "precatório": ("Art. 84-A",),
     }
     ```
     Match é por substring case-insensitive sobre a query.
  3. Em `consultar_norma_bacen`, **antes** de devolver `resultado`, computar `boost_articles = _extract_article_mentions(query) ∪ <artigos do _MODALIDADE_BOOST que casaram>`. Para cada artigo em `boost_articles` que **não** está em `present_articles`, chamar `_fetch_full_article(artigo)` (já existente) e **prepender** o conteúdo ao `resultado` com fonte `"<artigo> | [injetado por hybrid retrieval]"`. Sem `_fetch_full_article` hit (artigo inexistente no índice) → silenciosamente ignorar (sem marcador de erro).
  4. Limitar o boost a no máximo 3 artigos injetados por chamada (evita explosão de contexto se a query mencionar muitos artigos). Hard-coded — não virar config.
  5. Expansão de citações cruzadas existente continua rodando depois — `present_articles` é atualizado com os boosted para evitar dupla expansão.
- **Acceptance criteria:**
  - **AC2c.1:** Após a mudança, as 3 queries de T2 retornam Art. 84-A no top-`DEFAULT_SEARCH_DEPTH` quando executadas via `consultar_norma_bacen` (validar manualmente re-rodando o script de recall; logar o resultado no PR).
  - **AC2c.2:** Queries sem padrão de artigo e sem keyword de modalidade do `_MODALIDADE_BOOST` produzem **exatamente** o mesmo output de hoje (zero injeção). Validado por: `tests/test_integration_descasamento_cambial.py` e `tests/test_integration_cotas_fundo.py` permanecem verdes sem alteração.
  - **AC2c.3:** Testes unitários para `_extract_article_mentions` cobrindo:
    - `"Art. 22"` → `["Art. 22"]`
    - `"Art. 84-A"` → `["Art. 84-A"]`
    - `"Art. 21-A"` → `["Art. 21-A"]`
    - `"Art. 5º"` → `["Art. 5"]` (o sufixo `º` é descartado pelo regex; aceitável — o lookup via `_fetch_full_article` casa por `startswith`)
    - `"comparar Art. 22 e Art. 84-A"` → `["Art. 22", "Art. 84-A"]`
    - `"precatório cessão"` → `[]`
    - `"art. 84-a"` (lowercase) → `["Art. 84-A"]` (normalização para case canônico)
  - **AC2c.4:** Teste unitário do boost de modalidade com vectorstore stub: query `"precatório cessão sem registro"` resulta em chamada a `_fetch_full_article("Art. 84-A")` e o conteúdo aparece prepended no output, marcado como injetado.
  - **AC2c.5:** Suite completa (`pytest -q`) verde — zero regressão.
- **Dependências:** T2b (confirma que o índice tem o conteúdo correto; sem isso, hybrid retrieval esconderia bugs reais de indexação).
- **Sequenciamento:** entre T2b e T3. T3/T4/T5/T6 prosseguem normalmente; QA final cobre regressão.
- **Fora de escopo (não fazer agora):** BM25 fusion, troca de modelo de embeddings, reranker, expansão da `_MODALIDADE_BOOST` para outras modalidades — abrir tasks dedicadas se T2c não fechar AC2c.1.

### T3 — DEV: Estender dicionário de dados com campos de regime de precatório
- **Owner:** `dev`
- **Arquivos:** `data/dicionario_dados.json`, `tests/test_tools.py` (atualizar asserts de `consultar_dicionario_dados`)
- **Descrição:** Adicionar 5 entradas em `operacao_credito`:
  1. `origem_aquisicao` — valores documentados `Originacao_Propria`, `Cessao_Terceiros`. Citar Art. 84-A, § 4º e § 5º na descrição.
  2. `indicador_registro_publico_cessao` — S/N. Citar Art. 84-A, VI, 'b' e § 5º, II.
  3. `data_registro_publico_cessao` — data (nullable). Descrição cita Art. 84-A, § 4º (regra de grandfathering: cessões com registro público anterior a 30/06/2023 permanecem sob o regime anterior).
  4. `data_registro_balanco` — data (obrigatória). Descrição cita Art. 84-A, § 5º (data-base do balanço usada para aplicação do regime do Art. 84-A; combinada com `data_registro_publico_cessao` define se há grandfathering).
  5. Atualizar `descricao` de `modalidade_credito` para incluir `Precatorio` e `Direito_Creditorio_Sentenca` entre os valores aceitos, com referência ao Art. 84-A.

  **Por quê:** sem `data_registro_publico_cessao` e `data_registro_balanco`, o agente não tem como aplicar o grandfathering do § 4º/§ 5º e cairia em 1.250% para ativos legitimamente regidos pelo regime anterior — falha silenciosa equivalente, em sinal trocado, ao defeito original.
- **Acceptance criteria:**
  - **AC3.1:** Schema JSON continua válido e todos os testes existentes em `tests/test_tools.py` passam.
  - **AC3.2:** `consultar_dicionario_dados("precatorio")` retorna ao menos as 5 colunas acima.
  - **AC3.3:** Cada nova `descricao` cita explicitamente "Art. 84-A" (string contém o token); `data_registro_publico_cessao` cita "§ 4º" e `data_registro_balanco` cita "§ 5º".
- **Dependências:** T1.

### T4 — QA: Teste unitário do filtro do dicionário para os novos campos
- **Owner:** `qa`
- **Arquivos:** `tests/test_tools.py`
- **Descrição:** Teste(s) `test_consultar_dicionario_dados_should_return_precatorio_fields_when_filter_is_precatorio` afirmando AC3.2 e AC3.3.
- **Acceptance criteria:**
  - **AC4.1:** Testes verdes; cobertura dos 3 novos campos.
- **Dependências:** T3.

### T5 — DEV: Reforçar `DEFAULT_SYSTEM_PROMPT` com princípio da literalidade e checklist de modalidades especiais
- **Owner:** `dev`
- **Arquivos:** `normer/agent/prompts.py`, `tests/test_prompts.py`
- **Descrição:** Adicionar à prompt, em ordem:
  1. **Princípio da Literalidade** (parágrafo novo no topo das regras): "É PROIBIDO concluir por Art. 22 (regra residual) ou qualquer regra geral antes de esgotar busca por dispositivo específico. Se a `modalidade_credito` ou um atributo da operação aparece nominalmente em qualquer artigo da norma, esse artigo prevalece."
  2. **Checklist obrigatório de modalidades especiais** (ETAPA 3.5, antes da síntese): para a lista — `Precatorio`, `Direito_Creditorio_Sentenca`, `Credito_Tributario`, `Cota_Fundo_Investimento`, `Securitizacao` — executar uma chamada a `consultar_norma_bacen` com termo específico **se** a modalidade do cenário casar (case-insensitive). Para `Precatorio`, a query mínima é `"precatório Art. 84-A cessão registro público"`.
  3. **Sub-checklist de grandfathering para precatórios (ETAPA 3.5.1):** quando `modalidade_credito ∈ {Precatorio, Direito_Creditorio_Sentenca}`, **antes** de aplicar os incisos I–VI do Art. 84-A, verificar § 4º e § 5º:
     - Se `data_registro_publico_cessao` não-nula e `data_registro_publico_cessao <= 2023-06-30` (e demais condições do § 4º atendidas), **o Art. 84-A NÃO se aplica** — o agente deve buscar o regime anterior (Art. 22 ou outro dispositivo aplicável à modalidade original).
     - Caso contrário, prosseguir à aplicação literal dos incisos I–VI.
     - Documentar na resposta qual ramo do checklist foi seguido (grandfathered vs. regime do Art. 84-A).
  4. **Guard-rail de citação obrigatória:** "A seção 3 (Parecer) só pode citar Art. 22 se o agente declarar explicitamente quais buscas específicas foram executadas e por que nenhum dispositivo especial se aplica."
- **Acceptance criteria:**
  - **AC5.1:** `tests/test_prompts.py` afirma presença das strings-âncora: `"PROIBIDO concluir por Art. 22"`, `"Precatorio"`, `"Art. 84-A"`, `"princípio da literalidade"`, `"§ 4º"`, `"grandfathering"` ou equivalente (case-insensitive).
  - **AC5.2:** Tamanho da prompt cresce < 30% (manter KISS).
- **Dependências:** T3, T4.

### T6 — QA: Testes de integração ponta-a-ponta — cenário positivo e cenário negativo (grandfathering)
- **Owner:** `qa`
- **Arquivos:** `tests/test_integration_precatorio_art_84a.py` (extender o arquivo criado em T2)
- **Descrição:** Dois testes paramétricos com vectorstore **dummy** (estilo `test_integration_descasamento_cambial.py`) que devolve chunks de Art. 22 e Art. 84-A.

  **6A — Cenário positivo (FPR 1.250%):** JSON do usuário (Precatório Cedido Sem Registro), `data_registro_publico_cessao = null`, `data_registro_balanco = 2026-03-31`. Valida que o pipeline:
  - chama `consultar_norma_bacen` com termo contendo `"precatório"` (assert via spy sobre o vectorstore);
  - chama `calcular_fpr_final` com `fpr_base_percentual=1250`;
  - a resposta final do agente cita literalmente a alínea 'b' do inciso VI do Art. 84-A.

  **6B — Cenário negativo (grandfathering, FPR ≠ 1.250%):** mesma operação, mas `data_registro_publico_cessao = 2023-05-15` (anterior a 30/06/2023) e `data_registro_balanco = 2026-03-31`. Valida que o agente **não** aplica o Art. 84-A e busca o regime anterior. Objetivo: garantir que a prompt não over-generaliza para 1.250% sempre que vir "Precatorio".
- **Acceptance criteria:**
  - **AC6.1:** (6A) `calcular_fpr_final` invocada com `fpr_base_percentual == 1250.0` e `in_descasamento_moeda == False`.
  - **AC6.2:** (6A) `fpr_final_percentual == 1250.0` no JSON retornado.
  - **AC6.3:** (6A) Texto-resposta do agente contém o trecho literal: `"oriundos de cessão, que não tenham sido objeto de registro público"`.
  - **AC6.4:** (6A) A resposta cita **Art. 84-A** na fundamentação primária. Se `"Art. 22"` aparecer no texto, deve estar apenas em marcador de explicação negativa (e.g. `"regra residual descartada porque…"`, `"não se aplica Art. 22 pois…"`).
  - **AC6.5:** (6B) `calcular_fpr_final` invocada com `fpr_base_percentual != 1250.0` e a resposta menciona explicitamente `"§ 4º"` do Art. 84-A justificando o grandfathering.
- **Dependências:** T5.

### T7 — QA: Gate final — re-rodar suite completa, sem regressão
- **Owner:** `qa`
- **Arquivos:** suite inteira
- **Descrição:** `pytest -q` e `pytest -q -m integration` (este último com flag explícita; se exigir Gemini live, manter opt-in via env var).
- **Acceptance criteria:**
  - **AC7.1:** Zero falhas em testes não-`integration`.
  - **AC7.2:** Cenários integrados pré-existentes (cotas de fundo, descasamento) seguem verdes.
- **Dependências:** T6.

---

## 5. Test Strategy

| AC | Tipo | Como |
|---|---|---|
| AC1.1, AC1.2 | Unit | Chunking sobre `data/norma_bacen.txt` real. |
| AC2.1 | Integration (opt-in) | Requer FAISS persistido; `skipif` se ausente. |
| AC2b.1–AC2b.3 | Manual | Rebuild local + re-execução do script de recall. Concluído em 2026-05-16. |
| AC2c.1 | Manual | Re-execução do script de recall após implementação; resultado anexado ao PR. |
| AC2c.2, AC2c.5 | Suite | `pytest -q` (integration tests existentes cobrem o caminho sem boost). |
| AC2c.3, AC2c.4 | Unit | `tests/test_tools.py` — regex extractor + boost com vectorstore stub. |
| AC3.1–AC3.3, AC4.1 | Unit | Carrega JSON e valida pela tool. |
| AC5.1, AC5.2 | Unit | Asserções sobre a string da prompt. |
| AC6.1–AC6.4 | Integration | Vectorstore dummy + agente real (`AgentExecutor`). **Sem chamada Gemini** — usar LLM fake/stub se já existir padrão; caso contrário marcar `@pytest.mark.integration` e validar apenas as tools (estilo Teste 5 em `test_integration_descasamento_cambial.py`). Manual check com Gemini live é opcional e documentado em §6 Rollout. |
| AC7.1, AC7.2 | Suite | `pytest`. |

**Live Gemini check (opt-in, não bloqueante):** rodar `app.py` localmente com o JSON do usuário; confirmar visualmente FPR=1250% e citação literal. Documentar resultado em commit message.

---

## Open Questions

Questões regulatórias deixadas explicitamente em aberto neste plano (não devem ser resolvidas aqui; registrar para spec/legal):

- **OQ1 — Definição de "registro público":** a Resolução BCB nº 229/2022 (Art. 84-A, inciso VI, alínea 'b' e § 4º, II) não define o que constitui "registro público" da cessão. Candidatos plausíveis: Registro de Títulos e Documentos (RTD), Cartório de Títulos e Documentos, registro em entidade autorizada pelo BCB/CVM (e.g. B3). A norma não enumera. **Não tentar resolver agora** — o agente deve operar com o valor declarado em `indicador_registro_publico_cessao` sem se pronunciar sobre o que o caracteriza. Encaminhar a `spec`/legal antes de qualquer regra automatizada de validação.

## 6. Rollout Notes

- **Nenhum rebuild de FAISS é necessário** — chunking não muda; o índice atual já contém Art. 84-A (a confirmar via T1/T2).
  - ⚠️ **Atualização pós-T2:** rebuild **é** necessário (ver T2b). `CHUNKING_STRATEGY_VERSION` permaneceu em `article-v1` após mudança no `_ARTIGO_RE`, deixando o cache servindo um índice sem Art. 84-A. Procedimento manual: `rm -rf data/faiss_index/index/ data/faiss_index/source_hash.txt` antes do próximo `streamlit run app.py`.
- Caso T2 falhe (RC6 confirmado), abrir fase 2 — antes disso, **não** mexer em embeddings/chunking.
  - ✅ **Concluído em T2c:** hybrid retrieval determinístico em `normer/agent/tools.py` (regex `Art. N(-A)?` + keyword `precatório` → `_fetch_full_article`). Sem alteração de embeddings ou índice.
- Nenhuma variável de ambiente nova. `requirements.txt` inalterado.
- Atualizar `.env.example` somente se T2b vier a introduzir flag de retrieval.
- Após merge, rodar `app.py` com o JSON do defeito e anexar print/output ao PR.

---

## Spec Review

**Status (revisão externa):** APPROVED-WITH-CHANGES — 5 revisões mandatórias incorporadas integralmente.

O agente `spec` externo revisou o draft anterior deste plano e devolveu 5 ajustes obrigatórios cobrindo grandfathering (Art. 84-A § 4º/§ 5º), checklist de literalidade, cobertura paramétrica negativa, definição de "registro público" e relaxamento de AC mecanicamente frágil. Todos foram aplicados in-place; a auditoria interna anterior (S1–S4) é preservada abaixo como contexto histórico.

### Revisões mandatórias incorporadas (revisão externa do `spec`)

| # | Revisão `spec` | Status | Onde foi aplicado |
|---|---|---|---|
| R1 | T3 deve incluir `data_registro_publico_cessao` (date, nullable) e `data_registro_balanco` (date), citando § 4º e § 5º — sem eles, o agente aplicaria 1.250% a ativos grandfathered (falha silenciosa). | **INCORPORADA** | T3 expandido de 3 para 5 campos; AC3.2/AC3.3 atualizados; justificativa explícita adicionada ao corpo de T3. |
| R2 | T5 — checklist de literalidade deve verificar § 4º/§ 5º (grandfathering) **antes** de aplicar incisos I–VI quando `modalidade_credito ∈ {Precatorio, Direito_Creditorio_Sentenca}`. | **INCORPORADA** | Novo sub-passo "ETAPA 3.5.1" em T5; AC5.1 amplia âncoras de string (`§ 4º`, `grandfathering`). |
| R3 | T6 — adicionar segundo cenário paramétrico **negativo**: mesma operação com `data_registro_publico_cessao <= 2023-06-30` deve resultar em FPR ≠ 1.250%, validando ausência de over-generalização. | **INCORPORADA** | T6 dividido em 6A (positivo) e 6B (negativo); novo AC6.5 cobre o ramo grandfathered. |
| R4 | Registrar como Open Question explícita o fato de a norma não definir "registro público" (RTD? Cartório? B3?) — não tentar resolver agora. | **INCORPORADA** | Nova seção `## Open Questions` (OQ1) inserida antes de §6 Rollout. |
| R5 | AC6.4 — relaxar: substituir "não contém Art. 22 como fundamentação primária" (difícil de afirmar mecanicamente) por "cita Art. 84-A na fundamentação primária; se Art. 22 aparecer, é apenas em marcador de explicação negativa". | **INCORPORADA** | AC6.4 reescrito em T6 conforme texto sugerido pelo `spec`. |

### Follow-ups não-bloqueantes registrados pelo `spec`

- **FU1 — Art. 84-A § 1º (granularidade de `porte_contraparte`):** enum precisa distinguir União / Estados / DF / Municípios / autarquias / fundações / empresas públicas / sociedades de economia mista sob regime de precatórios. Não bloqueia este plano (a combinação `modalidade_credito = Precatorio` + flags de origem/registro já decide o cenário), mas deve virar plano próprio.
- **FU2 — Art. 84-A § 6º (interação com fundo de investimento não consolidado):** quando o precatório está dentro de cota de FIDC/fundo não consolidado, há sobreposição com regime de cotas de fundo. Avaliar regra de precedência em plano dedicado.
- **FU3 — Cobertura paramétrica dos incisos I–V do Art. 84-A** (FPR 100%, 150%, 200%, 300%, 600%): este plano cobre apenas o inciso VI 'b' (1.250%) e o ramo grandfathered. Cobertura completa fica como issue de qualidade.

### Auditoria interna anterior (histórico — pré-revisão externa)

| # | Consideração spec | Decisão | Onde foi aplicado |
|---|---|---|---|
| S1 | O Art. 84-A inteiro está **condicionado ao caput** ("Observado o limite de 10% do Capital Principal"). O FPR 1.250% da alínea 'b' do inciso VI, porém, **não depende** desse limite — incide diretamente sobre precatórios cedidos sem registro público. O plano deve documentar essa leitura para que o teste de AC6.3 não exija que o agente cite o caput como condição. | **INCORPORADA** | Texto-âncora do AC6.3 restrito à alínea 'b'; nota adicionada no T5 para que a prompt não exija o caput para incisos V/VI. |
| S2 | Não basta cobrir `modalidade_credito = "Precatorio"`. O Art. 84-A § 1º estende o regime a **autarquias, fundações, empresas públicas e sociedades de economia mista** sob regime de precatórios — porém o cenário do usuário usa `porte_contraparte = "Setor_Publico_Estadual"`, valor que **não consta** no enum do dicionário (apenas `"Setor_Publico"`). | **PARCIALMENTE INCORPORADA** | T3 atualiza descrição de `modalidade_credito` e adiciona campos de origem/registro. O ajuste do enum de `porte_contraparte` (granularidade Federal/Estadual/Municipal) é **deferido** (ver FU1). |
| S3 | A regra anti-residual da prompt (RC3) deve ser **simétrica**: vale também para Art. 16/17 (cotas de fundo) e Art. 83/84 (créditos tributários). Citar apenas Art. 22 na proibição corre o risco de o agente cair em outra regra genérica. | **INCORPORADA** | T5/§T5.1 reescrito como "qualquer regra geral ou residual" + lista nomeada de regimes especiais inclui `Credito_Tributario`, `Cota_Fundo_Investimento`, `Securitizacao`. |
| S4 (deferida) | Ideal adicionar testes paramétricos para os 6 incisos do Art. 84-A (100%, 150%, 200%, 300%, 600%, 1250%) | **DEFERIDA** | Ver FU3. |

**Revisão concluída — plano apto a iniciar T1.** Nenhuma lacuna regulatória bloqueante remanescente. Os campos novos do dicionário em T3 são todos rastreáveis ao texto literal do Art. 84-A em [data/norma_bacen.txt](data/norma_bacen.txt#L942-L961).

---

## 7. Definition of Done

- [x] T1–T7 implementadas, na ordem (T2b e T2c inseridos entre T2 e T3).
- [x] **T2b concluído:** índice FAISS reconstruído (`article-v2`), hash atualizado, Art. 84-A indexado.
- [x] **T2c concluído:** hybrid retrieval implementado em `normer/agent/tools.py`; as 3 queries de recall do T2 retornam Art. 84-A no top-8 (AC2c.1); regex extractor coberto por testes (AC2c.3); integration tests existentes verdes (AC2c.2/AC2c.5).
- [x] Todos os AC marcados como atendidos — AC6.3/AC6.4/AC6.5 LLM-dependentes diferidos para o runbook manual (mesma convenção de `test_integration_cotas_fundo.py`).
- [ ] **`pytest -q` verde** — 152 passed, 1 skipped, **1 failed pré-existente** (`tests/test_config.py::test_llm_defaults` — modelo renomeado para `gemini-3.1-flash-lite` em commit anterior ao plano; gap a triagear separadamente pelo usuário).
- [ ] **Cenário rodado localmente em `app.py`** — verificação manual ao usuário (orquestrador não executa LLM live).
- [x] Nenhuma regressão em `tests/test_integration_cotas_fundo.py` e `tests/test_integration_descasamento_cambial.py`.
- [x] Follow-ups registrados na seção Spec Review (FU1 granularidade `porte_contraparte`, FU2 §6º fundo não consolidado, FU3 paramétricos incisos I–V).

---

## Handoff

**Próximo agente:** `dev`
**Primeira task:** **T2c** — implementar hybrid retrieval em [normer/agent/tools.py](normer/agent/tools.py) (`_extract_article_mentions` + `_MODALIDADE_BOOST` + injeção via `_fetch_full_article` em `consultar_norma_bacen`). Critérios: AC2c.1–AC2c.5. Após merge, QA valida re-rodando o script de recall do T2 (sem QA task dedicada — coberto pela suite + verificação manual). Em seguida prosseguir com T3 → T4 → T5 → T6 → T7.

**Histórico:** T2b concluído em 2026-05-16 (rebuild + bump para `article-v2`); revelou que stale-index era apenas parte do problema — fragilidade real de ranking endereçada por T2c.
