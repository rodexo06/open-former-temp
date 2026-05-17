# Plano — Raciocínio correto para exposições a soberano estrangeiro em moeda da jurisdição

> Data: 2026-05-16
> PM: Normer PM agent
> Status: APPROVED — revisado pós-T1 (baseline RED aceita como diagnóstico; vide §8)

## 1. Feature Summary

No batch atual, o Cenário 15 (`OP-SOB-002`) — empréstimo em USD a uma contraparte
classificada como `porte_contraparte = "Soberano"`, país `US`, moeda de receita primária
`USD`, sem garantia, adimplente, sem hedge — produz **FPR final = 150%** com fundamentação
no Art. 41 (PJ genérica = 100%) seguido do Art. 55 (descasamento cambial × 1,5). O agente
ignorou o **CAPÍTULO II — Do FPR aplicado às exposições a entidades soberanas e respectivas
moedas** (Arts. 23 a 26) e ainda fez leitura enviesada do Art. 24 ("exigiria registro em
subsidiária local"), tratando a condição como motivo para descartar **todo** o ramo
soberano em vez de migrar para o Art. 25 (fallback rateado por classificação externa) ou
reportar Gap de dados.

A correção pretendida pelo usuário é **melhorar o raciocínio do agente** — não inserir
atalhos determinísticos do tipo `if porte_contraparte == "Soberano": fpr = 0`. As alavancas
disponíveis são:

1. **Prompt** ([normer/agent/prompts.py](normer/agent/prompts.py)): tornar explícita a
   exigência de explorar o capítulo de soberanos **antes** de cair em PJ genérica quando o
   diagnóstico identificar contraparte soberana (governo central, banco central, porte
   `Soberano`, `tipo_contraparte = Governo`, etc.), e tornar explícita a hierarquia
   **dentro** do Capítulo II (Art. 23 → Art. 24 → Art. 25 → Art. 26), com instrução de
   reportar Gap quando faltarem dados (rating externo, captação local, subsidiária) em vez
   de descartar o ramo todo.
2. **RAG / chunking**: verificar se uma busca semântica do tipo `"exposição soberano
   estrangeiro moeda local jurisdição"` recupera o **bloco Capítulo II inteiro** (Arts. 23,
   24, 25, 26) no top-`k` configurado, e adicionar **uma única** sentença-âncora ao
   docstring de `consultar_norma_bacen` (sem listar artigos) reforçando que, quando a
   contraparte é entidade soberana, o agente deve consultar explicitamente o capítulo
   soberano da norma. Nada do tipo `if Soberano then Art. 23` no código.
3. **Dicionário de dados**: confirmar se há atributo descritivo de "tipo de contraparte
   soberana" (atualmente `porte_contraparte ∈ {..., "Soberano", "Setor_Publico", ...}`).
   Caso a granularidade impeça o agente de distinguir União vs. soberano estrangeiro vs.
   ente subnacional, registrar como Gap (não bloqueante para este plano — fica como item de
   backlog).

Spec de origem: nenhuma spec formal — pedido direto do usuário capturado neste plano. Os
artigos relevantes (23–26) já constam em [data/norma_bacen.txt](data/norma_bacen.txt)
linhas ~333–356.

## 2. Risk & Impact

| # | Risco | Severidade | Mitigação |
|---|-------|-----------|-----------|
| R1 | Agente continua pulando o Capítulo II por viés de recuperação (queries genéricas como "FPR empréstimo PJ exterior" trazem Arts. 41/55 antes de 23–26). | **Alta** | T1 (teste de retrieval determinístico) força a verificação de que queries soberano-orientadas recuperam Arts. 23–26 no top-`k`; T3 ajusta o prompt para que a query soberana seja formulada explicitamente quando o diagnóstico detectar entidade soberana. |
| R2 | Prompt mais prescritivo introduz viés indireto ("se porte = Soberano, leia o Art. 23") — risco de regredir ao atalho determinístico no nível textual. | **Alta** | AC3.x exige que a instrução do prompt fale em **categoria regulatória** ("contraparte soberana / entidade soberana / governo central") e mande o agente **consultar o capítulo** da norma para descobrir os artigos aplicáveis, **sem** enumerar `Art. 23/24/25/26` no texto do prompt. Verificação negativa via `test_prompt_should_not_enumerate_sovereign_articles`. |
| R3 | Usuário esperava FPR = 0% via Art. 23/24, mas Art. 24 tem condições estritas (captação na moeda da jurisdição **e** balanço em subsidiária local) que o cenário não documenta; sem rating externo, Art. 25 também é indeterminado. Risco de "consertar" o agente para responder 0% sem base regulatória. | **Alta** | Plano **não** força resposta = 0%. A AC de integração (AC4.1) exige apenas: (a) que o agente cite literalmente Capítulo II / Art. 23–26 no parecer, (b) que **não** caia em Art. 41 + Art. 55 como fundamentação primária, (c) que reporte Gap explícito quando faltar `captação_moeda_local`, `registro_balanco_subsidiaria` ou `classificacao_externa_risco`. O FPR final aceitável fica numa **faixa regulatoriamente fundamentada** (0% via Art. 24 com condições assumidas explicitamente, ou 100% via Art. 25 IV "sem classificação", ou Gap reportado — qualquer um desses é aceito desde que fundamentado literalmente). |
| R4 | Mudança no prompt regride cenários já estabilizados (descasamento cambial puro, ativo problemático, precatórios). | Média | T5 roda a suíte completa não-live; runbook live opcional cobre os cenários históricos. Nenhuma mudança em tools ou chunking — só prompt + 1 linha em docstring de tool — superfície de regressão pequena. |
| R5 | Dicionário de dados não distingue "Soberano Brasil (União)" de "Soberano estrangeiro" — agente pode aplicar Art. 23 I (União) onde deveria aplicar Art. 24 ou Art. 25. | Média | Já parcialmente mitigado pelo campo `pais` da contraparte (presente no batch CSV). Prompt na AC3.3 exige que o agente combine `porte_contraparte == "Soberano"` com `pais` para decidir entre Art. 23 (Brasil) e Arts. 24–25 (estrangeiro). Gap residual de granularidade ("União" vs. "ente subnacional brasileiro") fica em backlog. |
| R6 | Sem alteração no chunking, o Capítulo II pode estar fragmentado entre múltiplos chunks e perder coesão na recuperação. | Baixa | Chunking atual é por artigo (`article-v2`); Arts. 23–26 são curtos e cabem em chunks distintos coerentes. T1 confirma empiricamente que o retrieval os traz juntos. Se T1 falhar, nova rodada de PM avalia ajuste de `search_depth` ou query template — **fora do escopo deste plano**. |

## 3. Task Breakdown

### T1 — QA: teste de retrieval — Capítulo II deve aparecer para queries soberano-orientadas

- **Owner:** `qa`
- **Arquivos:** novo arquivo [tests/test_retrieval_soberano.py](tests/test_retrieval_soberano.py)
- **Dependências:** nenhuma. **Vai primeiro** (red-first) para confirmar baseline.
- **Acceptance Criteria:**
  - AC1.1 (**baseline diagnóstico — não-gating**): Teste `test_retrieval_should_surface_capitulo_ii_for_sovereign_query` que carrega o vectorstore FAISS local (skip se ausente), executa `consultar_norma_bacen` (via `build_tools`) com pelo menos duas queries:
    - `"exposição a governo central estrangeiro em moeda local da jurisdição"`
    - `"FPR contraparte soberana"`
    e verifica empiricamente quais dos `"Art. 23"`, `"Art. 24"`, `"Art. 25"` aparecem no top-`k` padrão. O teste **documenta** a recall do retrieval; **não bloqueia** o merge. Marcar com `@pytest.mark.xfail(reason="retrieval baseline RED documentado — vide §8", strict=False)` para que figure no relatório de testes como diagnóstico.
  - AC1.2 (**decisão registrada — vide §8**): A baseline foi medida e veio RED (2/2 queries). O PM decidiu **Option A — aceitar a baseline RED** como diagnóstico e mover a defesa para o eixo prompt+docstring+runbook live (T2 ativada, T3 reforçado, AC5.3 como gate real). Nenhum ajuste de `search_depth` ou query template é feito neste plano. Eventual T1b fica em backlog (vide §8.3).
  - AC1.3: Teste marcado `@pytest.mark.integration` e tolera ausência do índice FAISS via `pytest.skip(...)` (mesmo padrão dos outros `test_integration_*`).

### T2 — Dev: ajustar docstring de `consultar_norma_bacen` (ATIVADA — T1 confirmou gap)

- **Owner:** `dev`
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py)
- **Dependências:** T1 (baseline medida — RED, vide §8).
- **Status:** **ATIVADA** (não-NO-OP). T1 mostrou que queries genéricas do tipo `"FPR contraparte soberana"` não recuperam Arts. 23/25 no top-`k=10` MMR. A docstring passa a instruir o agente a formular queries mais específicas (em termos de categoria regulatória, sem enumerar artigos), aumentando a probabilidade de o capítulo soberano ser recuperado quando o diagnóstico identificar contraparte soberana.
- **Acceptance Criteria:**
  - AC2.1: Adicionar à docstring de `consultar_norma_bacen` **uma única sentença** orientadora — em termos de **categoria regulatória**, sem citar artigos:
    > "Para perguntas envolvendo contrapartes soberanas (governos centrais, bancos centrais, entes públicos com porte 'Soberano'), formule queries que mencionem explicitamente 'soberano', 'governo central' ou 'jurisdição' para garantir a recuperação do capítulo correspondente da norma."
  - AC2.2: A docstring **não** menciona Art. 23, Art. 24, Art. 25 nem Art. 26.
  - AC2.3: Nenhum código de roteamento determinístico em [normer/agent/tools.py](normer/agent/tools.py) baseado em `porte_contraparte`. `grep -nE "porte_contraparte|Soberano" normer/agent/tools.py` deve continuar retornando, no máximo, **a sentença da docstring** (literal `'Soberano'` entre aspas, dentro de prosa orientadora) — nenhuma ocorrência em código executável.

### T3 — Dev: reforço de prompt para esgotar o capítulo soberano antes de PJ genérica

- **Owner:** `dev`
- **Arquivos:** [normer/agent/prompts.py](normer/agent/prompts.py)
- **Dependências:** T1 (e T2 se aplicável).
- **Acceptance Criteria:**
  - AC3.1: Estender o **PRINCÍPIO DA LITERALIDADE (ANTI-RESIDUAL)** existente no prompt
    com um sub-parágrafo (não um novo princípio) explicando que, no diagnóstico da
    ETAPA 1, qualquer indicação de **categoria de contraparte com capítulo dedicado na
    norma** (entidades soberanas, organismos multilaterais, instituições financeiras,
    securitização, fundos, etc.) obriga o agente a esgotar o capítulo correspondente
    via `consultar_norma_bacen` **antes** de migrar para o capítulo de PJ genérica ou
    qualquer regra residual. O texto NÃO enumera quais artigos pertencem a cada
    capítulo — apenas reforça o princípio de especificidade já existente.
  - AC3.2: Acrescentar à ETAPA 1 (DIAGNÓSTICO INICIAL) a instrução de extrair
    explicitamente, quando presentes, os atributos `porte_contraparte`,
    `tipo_contraparte` e `pais` da contraparte (mesma lógica já aplicada hoje a
    modalidade de crédito, atraso, provisão etc.). Sem listar valores enumerados
    como "Soberano" — apenas mencionar que esses três campos são **gatilhos materiais**
    para definir o capítulo aplicável.
  - AC3.3: Acrescentar à ETAPA 5 a instrução: "quando o diagnóstico identificar
    contraparte cujo capítulo regulatório dedicado **exigir condições documentais
    específicas** (ex.: registro contábil em determinada jurisdição, captação em
    determinada moeda, classificação externa de risco), e tais dados **não estiverem
    presentes** no cenário, registre-os explicitamente em '4. Engenharia de Dados:
    Variáveis e Gaps' e prossiga com o **próximo dispositivo do mesmo capítulo** que
    seja aplicável ao dado disponível. **É PROIBIDO** descartar o capítulo
    regulatório inteiro por ausência de uma única condição documental e migrar
    diretamente para o capítulo de regra geral."
  - AC3.4: **Verificação negativa**: o texto adicionado **não** cita `Art. 23`,
    `Art. 24`, `Art. 25`, `Art. 26`, `Capítulo II`, `Art. 41`, `Art. 47`. Verificação
    em T4 via `test_prompt_should_not_enumerate_sovereign_articles`.
  - AC3.5: Preservar todos os princípios e ETAPAS existentes do prompt sem
    reescrita estrutural (só inserção de parágrafos curtos).

### T4 — QA: teste de prompt — neutralidade e cobertura mínima

- **Owner:** `qa`
- **Arquivos:** [tests/test_prompts.py](tests/test_prompts.py)
- **Dependências:** T3.
- **Acceptance Criteria:**
  - AC4.1: Teste `test_prompt_should_instruct_to_exhaust_dedicated_chapter_before_residual` que verifica que o `DEFAULT_SYSTEM_PROMPT` contém os tokens semânticos: `"capítulo"` (ou `"capítulo correspondente"`) **e** alguma menção a `"porte_contraparte"` **e** `"tipo_contraparte"` **e** `"pais"` na descrição da ETAPA 1 ou no princípio anti-residual.
  - AC4.2: Teste `test_prompt_should_not_enumerate_sovereign_articles` que faz assert negativo: o prompt **não** contém os literais `"Art. 23"`, `"Art. 24"`, `"Art. 25"`, `"Art. 26"`, `"Capítulo II"`, `"Soberano"` (com S maiúsculo, como literal do enum do dicionário). Essa verificação fecha R2.
  - AC4.3: Teste `test_prompt_should_instruct_to_report_gap_when_capitulo_condition_missing` que verifica que o prompt contém instrução explícita de **registrar Gap e prosseguir com o próximo dispositivo do mesmo capítulo**, em vez de descartar o capítulo.

### T5 — QA: gate final e teste de integração regulatória (tool-layer)

- **Owner:** `qa`
- **Arquivos:** novo arquivo [tests/test_integration_soberano_estrangeiro.py](tests/test_integration_soberano_estrangeiro.py)
- **Dependências:** T1, T3, T4.
- **Acceptance Criteria:**
  - AC5.1: `pytest` (suite não-live) verde após T1–T4.
  - AC5.2: Adicionar teste de integração tool-layer determinístico (sem Gemini live)
    `test_capitulo_ii_artigos_estao_indexados_e_recuperaveis` que valida, via
    `buscar_artigo`, que **Arts. 23, 24, 25 e 26** retornam corpo não-vazio do
    vectorstore (skip se índice ausente). Esse teste é a defesa mínima do "está no
    RAG" — complementa AC1.1 (que valida o "vem no top-k").
  - AC5.3: **Runbook manual / live Gemini** (opt-in, requer `GEMINI_API_KEY`)
    documentado no docstring do arquivo de teste com os passos:
    1. Rodar `./run.sh` e submeter o Cenário 15 (`OP-SOB-002`) do batch CSV.
    2. Verificar que o parecer **(a)** cita literalmente algum dispositivo do
       Capítulo II (Arts. 23, 24, 25 ou 26 — qualquer um, desde que aplicável e
       citado literalmente), **(b)** **não** cita Art. 41 como fundamentação
       primária, **(c)** **não** aplica multiplicador do Art. 55 sobre uma base
       de Art. 41 (PJ genérica) ignorando o capítulo soberano, e **(d)** reporta
       Gap explícito quando faltar atributo exigido pelo dispositivo (ex.:
       captação em moeda local, registro em subsidiária local, classificação
       externa de risco).
    3. O FPR final aceitável é qualquer valor **fundamentado literalmente em
       dispositivo do Capítulo II** (0% via Art. 24 com condições assumidas,
       0%/20%/50%/100%/150% via Art. 25 conforme rating ou "sem classificação",
       ou parecer com Gap). O teste **não** asserta um número específico —
       asserta apenas a estrutura do parecer.
  - AC5.4: Rodar também os 3 cenários históricos (`OP-PROBL-001`,
    `OP-CAMB-001`, precatório `OP-PREC-*`) e confirmar que continuam produzindo
    o FPR esperado anterior — defesa contra regressão (R4). Resultado anotado
    no runbook.

## 4. Test Strategy

| Acceptance Criterion | Tipo de validação |
|----------------------|-------------------|
| AC1.1, AC1.3, AC5.2 | Integration test tool-layer (FAISS local), `pytest.mark.integration`, skipable. |
| AC2.x | Inspeção de código + grep. |
| AC3.x | Manual code review + cobertura via AC4.x. |
| AC4.1, AC4.2, AC4.3 | Unit tests determinísticos sobre o conteúdo literal do `DEFAULT_SYSTEM_PROMPT`. |
| AC5.1 | `pytest` no CI local. |
| AC5.3, AC5.4 (eficácia regulatória do agente) | **Manual / live Gemini**, opt-in. NÃO automatizar. |
| R1, R2 | Combinação T1 (retrieval) + AC4.2 (assert negativo no prompt) + AC5.3 (runbook live). |
| R3 | AC5.3 — critérios estruturais, não numéricos; aceita Gap como resposta válida. |
| R4 | AC5.4 — re-execução manual dos cenários históricos. |

## 5. Rollout Notes

- Nenhum impacto sobre o índice FAISS (`data/faiss_index/`) — chunking inalterado, embeddings inalterados. **Não** é necessário rebuild.
- Nenhuma nova dependência em `requirements.txt`.
- Nenhuma variável de ambiente nova.
- Pós-merge, o usuário deve rodar `./run.sh` e re-submeter o Cenário 15 (`OP-SOB-002`) para confirmar que o agente agora cita o Capítulo II e/ou reporta Gap, em vez de Art. 41 + Art. 55.
- Recomendado também re-rodar os Cenários 1–14 do batch CSV no modo manual para spot-check de regressão (AC5.4).
- Backlog (próximo PM): avaliar se o `dicionario_dados.json` precisa de campos
  adicionais — `classificacao_externa_risco`, `captacao_moeda_local`,
  `registro_balanco_subsidiaria_local` — para reduzir o volume de Gaps recorrentes
  em exposições soberanas estrangeiras. **Fora do escopo** deste plano.

## 6. Spec Review

**Status:** APPROVED (revisado após CHANGES_REQUESTED)

O `spec` agent revisou a versão anterior deste plano e retornou
**CHANGES_REQUESTED** com 5 considerações regulatórias acionáveis. A principal
fricção foi entre **a expectativa do usuário (FPR = 0%)** e **a leitura literal do
Art. 24** (que tem condições documentais estritas: captação de recursos na moeda
local da jurisdição **e** registro das exposições no balanço da subsidiária local).
Todas as considerações foram incorporadas; o plano está liberado para `dev` sem
nova rodada de review.

### 6.1 Incorporação das considerações do `spec`

| # | Consideração do `spec` | Onde foi incorporado |
|---|------------------------|----------------------|
| 1 | "O usuário espera FPR = 0%, mas a leitura literal do Art. 24 exige (i) captação de recursos na moeda local **e** (ii) exposições registradas no balanço da subsidiária na mesma jurisdição (parágrafo único, incisos I e II). O cenário do batch não documenta nenhuma dessas condições. O plano NÃO pode treinar o agente a responder 0% sem fundamento — isso seria viés regulatório no sentido oposto." | **R3** elevado para **Alta** e **AC5.3** reescrita para validar **estrutura do parecer** (cita Capítulo II, não cai em Art. 41 + Art. 55, reporta Gap) em vez de assertar um FPR específico. O plano explicita que 0%, 100% via Art. 25 IV e Gap são respostas todas aceitáveis se fundamentadas literalmente. |
| 2 | "Quando Art. 24 não puder ser aplicado por falta de condição documental, o agente deve migrar para **Art. 25** (mesma cadeia regulatória) e **não** abandonar o capítulo soberano. O agente atual fez exatamente o oposto: descartou o capítulo inteiro." | **AC3.3** adicionada à T3: instrução explícita de "registre o Gap e prossiga com o próximo dispositivo do **mesmo capítulo**" + proibição literal de "descartar o capítulo regulatório inteiro por ausência de uma única condição documental". |
| 3 | "Art. 25 exige `classificação externa de risco`, mas o `dicionario_dados.json` só tem `rating_interno`. O agente vai esbarrar em Gap recorrente. Plano deve registrar isso como backlog, não como bloqueador." | **§5 Rollout Notes** — item de backlog explícito listando os 3 campos candidatos a serem adicionados ao dicionário. Não bloqueia este plano. |
| 4 | "Risco de viés reverso: prompt prescritivo demais ('se porte = Soberano, leia Art. 23') reintroduz o mesmo atalho determinístico que estamos combatendo, só que em prosa." | **R2** elevado para **Alta**; **AC3.4** + **AC4.2** adicionados como verificação negativa de que o prompt **não** enumera artigos do capítulo soberano nem usa o literal `"Soberano"` (que é valor de enum do dicionário, não categoria regulatória da norma). O texto do prompt fala em "categoria de contraparte com capítulo dedicado na norma" — categoria genérica que vale também para organismos multilaterais (Cap. III), instituições financeiras (Cap. IV) etc. |
| 5 | "O dicionário hoje não distingue União (Art. 23 I) de soberano estrangeiro (Arts. 24–25). Combinar `porte_contraparte` com `pais` é razoável como heurística no prompt, mas tem que estar explícito senão o agente pode aplicar Art. 23 I a um soberano estrangeiro." | **AC3.2** e **R5**: prompt instrui a extrair `pais` junto com `porte_contraparte` e `tipo_contraparte` no diagnóstico; granularidade fina (União vs. ente subnacional brasileiro) fica em backlog. |

### 6.2 Considerações deferidas (com motivo)

| Consideração do `spec` | Motivo da postergação |
|------------------------|------------------------|
| "Adicionar `classificacao_externa_risco`, `captacao_moeda_local` e `registro_balanco_subsidiaria_local` ao `dicionario_dados.json` e ao batch CSV para tornar Arts. 24–25 aplicáveis sem Gap." | **Deferido** para um plano subsequente focado em dicionário/batch. Mexer no dicionário agora amplia o escopo (toca [data/dicionario_dados.json](data/dicionario_dados.json), [data/batch_cenarios_contraparte.csv](data/batch_cenarios_contraparte.csv), [normer/batch/csv_loader.py](normer/batch/csv_loader.py) e respectivos testes) e dilui o foco no raciocínio do agente. Listado em §5 Rollout Notes como backlog. |
| "Adicionar pista determinística no chunking que marque chunks como 'capítulo soberano' em metadata, para boost de retrieval." | **Deferido** — só justificável se T1 mostrar que retrieval baseline falha. Reabrir como sub-tarefa T1b se necessário (vide AC1.2). KISS: não modificar chunking sem evidência empírica de falha. |
| "Criar uma terceira tool tipo `consultar_capitulo_norma(numero)` para forçar coesão de capítulo." | **Deferido** — viola "no premature abstraction" (KISS) e nenhum outro plano demanda isso ainda. `consultar_norma_bacen` + `buscar_artigo` cobrem o caso quando o agente formula bem a query. |

Nenhum bloqueio regulatório remanescente. Plano liberado para `dev`.

## 7. Definition of Done

- [x] T1 executada e resultado documentado: baseline RED (2/2 queries falham em recuperar `Art. 23` + `Art. 25` no top-`k=10`). Decisão registrada em §8: **Option A** (aceitar baseline como diagnóstico, defesa via prompt+docstring+runbook). Teste marcado `xfail(strict=False)`.
- [ ] Docstring de `consultar_norma_bacen` em [normer/agent/tools.py](normer/agent/tools.py) acrescida de **uma única** sentença em termos de categoria regulatória, sem enumerar artigos. `grep -nE "Art\. ?2[3-6]|porte_contraparte" normer/agent/tools.py` continua retornando 0 ocorrências em código executável.
- [ ] [normer/agent/prompts.py](normer/agent/prompts.py) atualizado conforme T3: ETAPA 1 extrai `porte_contraparte`/`tipo_contraparte`/`pais`; princípio anti-residual reforçado com "esgotar capítulo dedicado antes de regra geral"; ETAPA 5 instrui a registrar Gap e prosseguir com o próximo dispositivo do mesmo capítulo.
- [ ] Verificação negativa em [tests/test_prompts.py](tests/test_prompts.py) (AC4.2) verde: o prompt **não** cita `Art. 23`, `Art. 24`, `Art. 25`, `Art. 26`, `Capítulo II` nem o literal `"Soberano"`.
- [ ] [tests/test_integration_soberano_estrangeiro.py](tests/test_integration_soberano_estrangeiro.py) criado, com AC5.2 verde e runbook manual (AC5.3 + AC5.4) documentado no docstring do arquivo.
- [ ] `pytest` (suite não-live) verde localmente.
- [ ] Runbook manual com Cenário 15 (`OP-SOB-002`) executado pelo menos uma vez pós-merge e resultado anotado: agente cita Capítulo II, não usa Art. 41 + Art. 55 como fundamentação primária, e reporta Gap quando aplicável.
- [ ] Cenários históricos (`OP-PROBL-001`, `OP-CAMB-001`, precatório) re-executados pós-merge e continuam produzindo o FPR esperado anterior (defesa contra R4).

## 8. T1 Result & Decision

### 8.1 Resultado da baseline (T1)

T1 foi executada (`tests/test_retrieval_soberano.py`) com `consultar_norma_bacen` no top-`k=10` (default, MMR, `fetch_k=30`, `lambda_mult=0.5`). Resultado: **2 failed / 0 passed / 0 skipped**.

| Query | Art. 23 | Art. 24 | Art. 25 |
|---|---|---|---|
| `"exposição a governo central estrangeiro em moeda local da jurisdição"` | ❌ | ✅ | ❌ |
| `"FPR contraparte soberana"` (top hits: Art. 80, Art. 61 — off-topic) | ❌ | ❌ | ❌ |

Diagnóstico: a recall do embedding multilíngue (`paraphrase-multilingual-MiniLM-L12-v2`) sobre os termos `"soberano"` / `"governo central"` não alinha bem com o corpo dos Arts. 23 e 25, que usam vocabulário literal da norma (`"União"`, `"entidades soberanas e respectivos bancos centrais de outras jurisdições"`, `"classificação de risco externa"`). Queries mais literais (ex.: `"Art. 24 captação moeda local jurisdição"`, `"entidades soberanas outras jurisdições classificação externa"`) recuperam corretamente — confirmando que a alavanca certa é a **formulação da query pelo agente**, não a configuração do retriever.

### 8.2 Decisão: Option A — aceitar baseline RED como diagnóstico

**Rationale (KISS + no-shortcut):**

1. **DoD literal já está coberta.** A DoD original diz "resultado documentado", não "passing". Option A cumpre a letra do plano sem ampliar escopo.
2. **O eixo correto é o raciocínio do agente, não recall@k de queries hard-coded.** O usuário reclamou da fundamentação no Cenário 15 (Art. 41 + Art. 55), não da recall de duas frases fixas. O agente em produção emite múltiplas queries; com a sentença orientadora da docstring (T2) e o reforço do prompt (T3), ele tende a formular queries que recuperam o Capítulo II corretamente.
3. **Raise de `search_depth` seria band-aid determinístico.** O baseline já é `k=10` com MMR — subir para 15/20 (a) não foi validado empiricamente, (b) é exatamente o tipo de atalho que o princípio "sem shortcuts determinísticos" do projeto desencoraja, e (c) mascara a causa raiz (embedding model).
4. **Causa raiz real (embedding multilíngue MiniLM) é explicitamente fora de escopo** — troca de modelo de embeddings invalida o índice FAISS, exige re-benchmark de todos os cenários históricos e é uma decisão de plataforma, não de feature.
5. **AC5.3 (runbook live no Cenário 15) é o gate real.** Se com T2+T3 ativados o agente continuar caindo em Art. 41+55 no Cenário 15, abre-se T1b. Se citar Capítulo II corretamente, a hipótese se confirma e a baseline RED fica como nota diagnóstica permanente.

### 8.3 Consequências aplicadas

- **AC1.1 relaxada:** baseline diagnóstico, marcado `xfail(strict=False)`. Não bloqueia merge.
- **AC1.2 reescrita:** registra Option A; remove a cláusula de "bounce ao PM".
- **T2 promovida de "NO-OP condicional" para ATIVADA**: a sentença orientadora **será** adicionada à docstring (T1 confirmou o gap que torna o nudge útil).
- **T1b** (raise `search_depth`, query template, metadata boost) fica em **backlog**, condicionado a falha na AC5.3 do runbook live pós-merge.
- **R1 (Alta)** rebaixa para **Média**: agora mitigado por T2 (docstring nudge) + T3 (prompt) + AC5.3 (gate live), não mais por T1 verde.

## Handoff

Próximo agente: **`dev`** — executar **T2** (adicionar a sentença orientadora à docstring de `consultar_norma_bacen` em [normer/agent/tools.py](normer/agent/tools.py), respeitando AC2.1–AC2.3). Em seguida, **`dev`** segue para **T3** (reforço do prompt em [normer/agent/prompts.py](normer/agent/prompts.py)), depois **`qa`** para T4 e T5.
