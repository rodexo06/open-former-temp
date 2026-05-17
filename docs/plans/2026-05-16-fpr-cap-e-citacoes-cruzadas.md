# Plano — Correção do teto do FPR e resolução de citações cruzadas

## 1. Feature Summary

Este plano cobre dois defeitos correlatos detectados na execução do agente sobre cenários da Resolução BCB nº 229/2022:

1. **Teto incorreto em `calcular_fpr_final`** — a tool aplica `min(fpr, 150.0)` incondicionalmente, rebaixando FPRs base de 1.250% definidos pela própria norma (ex.: Art. 59 II c/c Art. 17 §8º para cotas de fundo sem carteira identificada). O teto de 150% só se aplica a **ajustes** específicos (descasamento cambial, ativo problemático), não ao FPR base.
2. **Citações cruzadas entre artigos não são resolvidas** — quando um artigo recuperado cita outro (ex.: Art. 17 §8º remete ao Art. 59 II), o agente não busca automaticamente o artigo citado nem sinaliza quando ele falta. Isso compromete a fundamentação textual exigida na seção 3 do output.

As duas correções são independentes e podem ser sequenciadas: primeiro o teto do FPR (cirúrgico, alto impacto numérico, baixo risco), depois as citações cruzadas (mais profundo, exige nova tool e prompt update). Não há mudanças que invalidem a chunking pipeline ou o cache FAISS.

Referência da spec aprovada: ver descrição do usuário (PM input direto, sem arquivo de spec dedicado — confirmar com `spec` se for necessário formalizar).

## 2. Risk & Impact

| # | Risco | Área afetada | Probabilidade | Severidade | Mitigação |
|---|-------|--------------|---------------|------------|-----------|
| R1 | Mudança no teto pode quebrar cenários onde o teto era “acidentalmente” correto | `tests/test_tools.py` AC3.2 | Média | Média | Manter os 4 testes existentes; só relaxa o teto quando o **FPR base** já é maior que 150% |
| R2 | Prompt não reflete a nova semântica e LLM continua afirmando "teto de 150%" no parecer | `normer/agent/prompts.py` | Alta | Média | Atualizar ETAPA 5 e docstring da tool simultaneamente |
| R3 | Nova tool de resolução de citações pode estourar contexto se artigos citados forem longos | `normer/agent/tools.py` | Média | Média | Reusar `buscar_artigo` por baixo; deduplicar; limitar a N citações por chamada |
| R4 | Regex de extração de citações captura falsos positivos (ex.: "Art. 1º desta Lei" referindo-se a outra norma) | `normer/agent/tools.py` | Média | Baixa | Restringir ao padrão `Art\.\s*\d+`, ignorar quando seguido de "desta Lei" ou nome de outra norma; documentar limites |
| R5 | Mudança de prompt aumenta nº de tool calls e latência | `normer/agent/prompts.py`, `executor.py` | Média | Baixa | Limitar a 1 rodada de resolução de citações por consulta |
| R6 | Sem mudança em chunking — cache FAISS intacto | `data/faiss_index/` | Baixa | Nenhuma | N/A |

Nenhum risco Alto-Alto. R2 é o mais crítico: o prompt **precisa** ser atualizado no mesmo PR da tool.

## 3. Task Breakdown

### Fase A — Correção do teto do FPR (Problema 1)

#### T1 — QA: testes vermelhos para o teto incorreto
- **Owner:** qa
- **Arquivos:** [tests/test_tools.py](tests/test_tools.py)
- **Critérios de aceitação:**
  - AC1.1: `test_calcular_fpr_final_base_1250_nao_rebaixado` — chamar com `fpr_base_percentual=1250.0`, sem ajustes → `fpr_final_percentual == 1250.0`.
  - AC1.2: `test_calcular_fpr_final_base_1250_com_descasamento` — `fpr_base=1250`, descasamento sem hedge → `fpr_final == 1250.0` (descasamento não rebaixa; o `min(...,150)` do ajuste cambial não deve ser aplicado a um FPR base que já é punitivo acima de 150%).
  - AC1.3: `test_calcular_fpr_final_base_1250_ativo_problematico` — `fpr_base=1250` + ativo problemático → `fpr_final == 1250.0` (o piso de 150% do Art. 66 não rebaixa um FPR maior).
  - AC1.4: manter verde os 4 testes existentes (AC3.1–3.5).
- **Dependências:** nenhuma.

#### T2 — Dev: ajustar lógica do teto em `calcular_fpr_final`
- **Owner:** dev
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py)
- **Critérios de aceitação:**
  - AC2.1: remover a linha `fpr = min(fpr, 150.0)` da Etapa 3.
  - AC2.2: o ajuste de descasamento cambial (Art. 55) só aplica o teto de 150% **quando o FPR resultante do produto `fpr × 1.5` exceder 150% E o FPR antes do ajuste for ≤ 150%**. Se `fpr_antes > 150%`, manter `fpr_antes` (a penalidade cambial não rebaixa).
  - AC2.3: a docstring da tool é reescrita para refletir: "O teto de 150% aplica-se apenas ao ajuste de descasamento cambial (Art. 55) e como **piso** para ativos problemáticos (Art. 66). FPRs base superiores a 150% definidos pela norma (ex.: 1.250% do Art. 59 II) são preservados."
  - AC2.4: todos os testes de T1 ficam verdes; os 4 testes pré-existentes continuam verdes.
- **Dependências:** T1.

#### T3 — Dev: atualizar prompt para refletir a nova regra de teto
- **Owner:** dev
- **Arquivos:** [normer/agent/prompts.py](normer/agent/prompts.py)
- **Critérios de aceitação:**
  - AC3.1: remover/substituir qualquer afirmação implícita de que o FPR final nunca excede 150%.
  - AC3.2: adicionar nota na ETAPA 5 explicando que FPRs punitivos da norma (1.250%, 250%, etc.) devem ser passados como `fpr_base_percentual` integrais e que a tool **não** os rebaixará.
  - AC3.3: o teste `test_prompts.py` (se existente) continua verde; adicionar asserção sobre presença da frase "1.250%" ou equivalente que prova que o prompt menciona FPRs > 150%.
- **Dependências:** T2.

#### T4 — QA: validação manual do cenário "Aplicacao_Cotas_Fundo"
- **Owner:** qa
- **Arquivos:** [tests/test_integration_descasamento_cambial.py](tests/test_integration_descasamento_cambial.py) (espelho de padrão) ou novo `tests/test_integration_cotas_fundo.py`
- **Critérios de aceitação:**
  - AC4.1: criar teste unitário (mock do LLM ou apenas da tool) que verifica que `calcular_fpr_final(1250, ...)` propaga 1.250% para a saída final.
  - AC4.2: registrar checklist manual no plano para rodar o cenário real com Gemini (opt-in) e confirmar que a seção "2. FPR Aplicado" reporta **1.250%** e a seção 3 cita Art. 59 II + Art. 17 §8º.
- **Dependências:** T2, T3.

### Fase B — Resolução de citações cruzadas (Problema 2)

#### T5 — QA: testes vermelhos para extração de citações
- **Owner:** qa
- **Arquivos:** [tests/test_tools.py](tests/test_tools.py)
- **Critérios de aceitação:**
  - AC5.1: `test_extrai_citacoes_simples` — dado texto contendo "conforme Art. 59, inciso II", retorna `["Art. 59"]`.
  - AC5.2: `test_extrai_citacoes_multiplas_e_dedupe` — texto com "Art. 17, Art. 59 II e novamente Art. 17" retorna `["Art. 17", "Art. 59"]` (ordem preservada, sem duplicatas).
  - AC5.3: `test_extrai_citacoes_ignora_self` — extração não inclui o próprio artigo de origem se passado como contexto.
  - AC5.4: `test_extrai_citacoes_ignora_outras_normas` — "Art. 1º da Lei nº 4.595/1964" não é extraído.
- **Dependências:** nenhuma.

#### T6 — Dev: implementar helper `_extract_article_citations`
- **Owner:** dev
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py)
- **Critérios de aceitação:**
  - AC6.1: função pura `_extract_article_citations(text: str, exclude: str | None = None) -> list[str]`.
  - AC6.2: regex `r"Art\.\s*(\d+)(?:-[A-Z])?"`, normaliza para `"Art. N"`, ignora ocorrências seguidas (até ~40 chars) por "da Lei", "do Decreto", "da Resolução nº" diferente de 229/2022.
  - AC6.3: todos os testes de T5 verdes.
- **Dependências:** T5.

#### T7 — QA: testes vermelhos para `consultar_norma_bacen` com expansão de citações
- **Owner:** qa
- **Arquivos:** [tests/test_tools.py](tests/test_tools.py)
- **Critérios de aceitação:**
  - AC7.1: `test_consultar_norma_bacen_anexa_artigos_citados` — usando `_DummyVectorstore` estendido com 2 artigos (Art. 17 cita Art. 59), a chamada retorna texto contendo seções rotuladas para **ambos** os artigos.
  - AC7.2: `test_consultar_norma_bacen_sinaliza_citacao_nao_encontrada` — quando o artigo citado não está no vectorstore, o output inclui marcador explícito `[CITAÇÃO NÃO RESOLVIDA: Art. X]`.
  - AC7.3: `test_consultar_norma_bacen_limita_profundidade` — citações de 2º nível não são expandidas (só 1 hop) para evitar explosão de contexto.
- **Dependências:** T6.

#### T8 — Dev: estender `consultar_norma_bacen` com expansão de citações
- **Owner:** dev
- **Arquivos:** [normer/agent/tools.py](normer/agent/tools.py)
- **Critérios de aceitação:**
  - AC8.1: após montar `resultado` com os docs originais, extrair citações de cada `page_content` via `_extract_article_citations`.
  - AC8.2: deduplicar contra artigos já presentes no resultado; para cada citação restante, reaproveitar a lógica interna de `buscar_artigo` (extrair função privada `_fetch_full_article(numero: str) -> str | None`).
  - AC8.3: anexar bloco `--- Artigo citado: Art. N ---\n<texto>` ou `[CITAÇÃO NÃO RESOLVIDA: Art. N]` se não encontrado.
  - AC8.4: limite máximo de 5 citações expandidas por chamada (configurável via constante); profundidade fixa = 1.
  - AC8.5: docstring atualizada explicando o comportamento de expansão.
  - AC8.6: todos os testes de T7 verdes; testes existentes (`test_consultar_norma_bacen_does_not_truncate_page_content`, etc.) continuam verdes.
- **Dependências:** T6, T7.

#### T9 — Dev: atualizar prompt para instruir sobre citações resolvidas
- **Owner:** dev
- **Arquivos:** [normer/agent/prompts.py](normer/agent/prompts.py)
- **Critérios de aceitação:**
  - AC9.1: ETAPA 3/4 menciona que `consultar_norma_bacen` já retorna artigos citados expandidos; se houver `[CITAÇÃO NÃO RESOLVIDA: ...]`, registrar como Gap na seção 4 do output.
  - AC9.2: instrução explícita de **não inventar** texto de artigos não resolvidos.
- **Dependências:** T8.

#### T10 — QA: gate final
- **Owner:** qa
- **Arquivos:** todo o repo
- **Critérios de aceitação:**
  - AC10.1: `pytest -q` 100% verde.
  - AC10.2: checklist manual com 2 cenários (cotas de fundo carteira não identificada; operação com Art. 17 §8º citando Art. 59 II) executado contra Gemini, screenshots/logs anexados ao PR.
  - AC10.3: nenhum `TODO`/`FIXME` deixado em código tocado.
- **Dependências:** T1–T9.

## 4. Test Strategy (TDD)

Todo teste de aceitação acima é **escrito antes** do código (Red), seguido pelo mínimo necessário para passar (Green) e refator KISS.

| Critério | Tipo | Onde |
|----------|------|------|
| AC1.1–1.3 | Unit (tool isolada) | `tests/test_tools.py` |
| AC2.1–2.4 | Unit + revalidação dos 4 testes existentes | `tests/test_tools.py` |
| AC3.3 | Unit sobre constante de prompt | `tests/test_prompts.py` |
| AC4.1 | Unit | `tests/test_integration_cotas_fundo.py` (novo) |
| AC4.2 | **Manual (opt-in, requer Gemini live)** | runbook neste plano |
| AC5.1–5.4 | Unit (função pura) | `tests/test_tools.py` |
| AC6.1–6.3 | Unit | `tests/test_tools.py` |
| AC7.1–7.3 | Unit com `_DummyVectorstore` estendido | `tests/test_tools.py` |
| AC8.1–8.6 | Unit | `tests/test_tools.py` |
| AC10.1 | Smoke `pytest -q` | CI / local |
| AC10.2 | **Manual (opt-in)** | runbook neste plano |

Não há testes que exijam Gemini live na suite automatizada — todos os checks com LLM real são opt-in e documentados na seção Rollout.

## 5. Rollout Notes

- **Nenhuma invalidação do cache FAISS** — chunking e embeddings inalterados. Não é necessário apagar `data/faiss_index/index/`.
- **Sem novas dependências** — não tocar em [requirements.txt](requirements.txt).
- **Sem novas variáveis de ambiente.**
- **Runbook manual (opt-in, Gemini live):**
  1. `source .venv/bin/activate && ./run.sh`
  2. Submeter cenário JSON: `{"contraparte_tipo": "FUNDO_INVESTIMENTO", "indicador_carteira_identificada": "N", ...}`.
  3. Confirmar seção "2. FPR Aplicado" = **1250%**.
  4. Confirmar seção "3. Parecer Regulatório" cita Art. 59 II e Art. 17 §8º com texto literal (não parafraseado).
  5. Submeter cenário onde o agente busca Art. 17 §8º — confirmar que o retorno da tool inclui bloco expandido `--- Artigo citado: Art. 59 ---`.
- **Comunicação:** atualizar `README.md` se a seção descrever limites do FPR (verificar; se sim, abrir micro-task fora deste plano).

## 6. Definition of Done

- [ ] T1: testes de T1 commitados em estado vermelho e depois verde após T2.
- [ ] T2: `calcular_fpr_final` preserva FPRs base > 150%; docstring atualizada.
- [ ] T3: `prompts.py` não mais afirma teto absoluto de 150%; menciona explicitamente FPRs punitivos > 150%.
- [ ] T4: teste unitário do cenário "cotas de fundo" verde; runbook manual executado e resultado registrado no PR.
- [ ] T5–T6: helper `_extract_article_citations` implementado com cobertura de citações simples, múltiplas, dedupe, self-exclude e ignore-other-norms.
- [ ] T7–T8: `consultar_norma_bacen` expande citações (profundidade 1, limite 5), sinaliza `[CITAÇÃO NÃO RESOLVIDA: ...]` quando aplicável.
- [ ] T9: prompt instrui o agente a tratar `[CITAÇÃO NÃO RESOLVIDA]` como Gap.
- [ ] T10: `pytest -q` 100% verde; checklist manual completo com os 2 cenários.
- [ ] Nenhuma alteração em `app.py`, `tracing.py` ou na pipeline de chunking/embeddings.
- [ ] Plano arquivado e referenciado no PR.

## Handoff

Próximo agente: **qa** — começar pela tarefa **T1** (testes vermelhos para o teto incorreto do FPR).
