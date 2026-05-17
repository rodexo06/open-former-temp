# Plano: Cálculo Estruturado de FPR com Penalidades (Descasamento Cambial)

## 1. Feature Summary

O agente Normer reconhece corretamente cenários de descasamento cambial (operação em moeda diferente da fonte de renda, ausência de hedge), mas **não aplica a matemática de ajuste** prevista no **Art. 55** da Resolução BCB nº 229/2022: _FPR final = min(FPR_base × 1.5, 150%)_.

**Teste 5 (Descasamento de Moedas)** evidencia o problema:
- **Input:** Operação de varejo (FPR base 75%), saldo USD, fonte BRL, sem hedge.
- **Esperado:** FPR final = 112.5% (75% × 1.5).
- **Obtido:** FPR final = 75% (o agente cita o Art. 55 mas não calcula).

**Root cause:** O LLM depende de aritmética no prompt (unreliable) e não existe uma tool de cálculo estruturado. O agente pode identificar a regra mas não executá-la.

**Solução:** Criar uma tool `calcular_fpr_final` que recebe parâmetros estruturados (FPR base, descasamento cambial, ativo problemático, tipo de garantia) e aplica a hierarquia de ajustes da Resolução BCB nº 229/2022, retornando o FPR final + trilha de cálculo. Atualizar o prompt para exigir o uso dessa tool como etapa final obrigatória antes de retornar o FPR ao usuário.

> Esta feature **não tem spec formal** — é um bug fix + melhoria de arquitetura. A regra regulatória (Art. 55) já existe; o problema é a execução.

## 2. Risk & Impact

| Área | Risco | Severidade | Mitigação |
|---|---|---|
| **Contrato de tool** | Adicionar `calcular_fpr_final` muda o conjunto de tools expostas ao LLM, podendo confundir o agente em cenários não relacionados | **Média** | Docstring clara e diretiva; nome semântico; posicionar no prompt como etapa final obrigatória. QA valida que testes antigos (sem descasamento) ainda funcionam. |
| **Prompt drift** | Alterar o prompt para exigir a nova tool pode quebrar o formato de saída esperado pela UI | **Média** | Manter estrutura das 4 seções intacta; inserir chamada da tool na ETAPA 5 (Síntese). QA roda `tests/test_rendering.py`. |
| **Cálculo incorreto** | Implementação bugada da tool retorna FPR errado (ex: 150% direto em vez de min(75×1.5, 150)) | **Alta** | Testes parametrizados cobrindo: varejo sem descasamento (75%), varejo com descasamento (112.5%), regra geral com descasamento (150%), ativo problemático com descasamento (teto 150%). |
| **Gap de dados** | Campo `in_possui_hedge_cambial` não existe no dicionário; o agente pode não saber onde buscar | **Alta** | **T1 cria coluna nova no dicionário** antes de T3 implementar a tool. Rollout atualiza `.env.example` se necessário. |
| **Hierarquia de ajustes** | Aplicar descasamento após ativo problemático pode gerar FPR > 150% se não houver teto corretamente implementado | **Alta** | A tool aplica teto de 150% ao final de qualquer ajuste, conforme Art. 55, II. Teste de edge case: ativo problemático (150%) + descasamento → continua 150%. |
| **Tracing/observability** | Adicionar tool nova sem instrumentação dificulta debugging se o cálculo falhar | **Baixa** | A tool retorna JSON estruturado com `fpr_base`, `ajustes_aplicados[]`, `fpr_final` — visível no expander "Trilha de Raciocínio". |

## 3. Task Breakdown

### T1 — Adicionar coluna `indicador_hedge_cambial` ao Dicionário de Dados
- **Owner:** dev
- **Arquivos:** `data/dicionario_dados.json`
- **Mudanças:**
  - Adicionar entrada na tabela `operacao_credito`:
    ```json
    {
      "tabela": "operacao_credito",
      "coluna": "indicador_hedge_cambial",
      "descricao": "Flag (S/N) indicando se o devedor possui proteção contra variações cambiais (hedge) que cubra pelo menos 90% do valor da prestação. Usado para isentar de penalidade por descasamento cambial (Art. 55, parágrafo único, Resolução BCB nº 229/2022).",
      "tipo": "string"
    }
    ```
  - Inserir após `operacao_credito.moeda_operacao` para manter agrupamento lógico.
- **Acceptance:**
  - AC1.1: `dicionario_dados.json` contém a coluna `indicador_hedge_cambial` com tipo `string` e descrição citando o Art. 55.
  - AC1.2: `consultar_dicionario_dados("hedge")` retorna a nova coluna.
- **Depends on:** —

### T2 — QA do Dicionário de Dados
- **Owner:** qa
- **Arquivos:** `tests/test_tools.py` (adicionar caso de teste)
- **Mudanças:**
  - `test_dicionario_contains_hedge_field`: carrega `dicionario_dados.json` e verifica que existe entrada com `coluna == "indicador_hedge_cambial"` e `tabela == "operacao_credito"`.
- **Acceptance:** AC1.1, AC1.2 cobertos.
- **Depends on:** T1

### T3 — Implementar tool `calcular_fpr_final`
- **Owner:** dev
- **Arquivos:** `normer/agent/tools.py`
- **Mudanças:**
  - Dentro de `build_tools()`, adicionar a quarta `@tool`:
    ```python
    @tool
    def calcular_fpr_final(
        fpr_base_percentual: float,
        in_descasamento_moeda: bool = False,
        in_possui_hedge_cambial: bool = False,
        in_ativo_problematico: bool = False
    ) -> str:
        """
        Calcula o Fator de Ponderação de Risco (FPR) final aplicando ajustes regulatórios.
        
        Input:
          - fpr_base_percentual: FPR base identificado pela regra principal (ex: 75 para varejo, 100 para regra geral, 35 para hipotecário).
          - in_descasamento_moeda: True se a operação está em moeda diferente da fonte de renda do devedor.
          - in_possui_hedge_cambial: True se o devedor possui hedge >= 90% (isenta penalidade cambial).
          - in_ativo_problematico: True se a operação está classificada como ativo problemático (>= 90 dias de atraso ou provisão >= 20%).
        
        Output: JSON estruturado com fpr_base, ajustes_aplicados (lista de dicts), fpr_final.
        
        Regras aplicadas (hierarquia da Resolução BCB nº 229/2022):
          1. Ativo problemático define FPR mínimo de 150% (Art. 66).
          2. Descasamento cambial sem hedge multiplica FPR por 1.5, limitado a 150% (Art. 55).
          3. O FPR final nunca excede 150% após qualquer ajuste.
        """
        import json
        
        fpr = fpr_base_percentual
        ajustes = []
        
        # Etapa 1: Ativo problemático (prioridade máxima)
        if in_ativo_problematico:
            fpr = max(fpr, 150.0)
            ajustes.append({
                "regra": "Art. 66 - Ativo Problemático",
                "descricao": "FPR mínimo de 150% para ativos problemáticos",
                "fpr_antes": fpr_base_percentual,
                "fpr_depois": fpr
            })
        
        # Etapa 2: Descasamento cambial (se não houver hedge)
        if in_descasamento_moeda and not in_possui_hedge_cambial:
            fpr_antes = fpr
            fpr = min(fpr * 1.5, 150.0)
            ajustes.append({
                "regra": "Art. 55 - Descasamento de Moedas",
                "descricao": "FPR × 1.5 (limitado a 150%) por descasamento sem hedge",
                "fpr_antes": fpr_antes,
                "fpr_depois": fpr
            })
        elif in_descasamento_moeda and in_possui_hedge_cambial:
            ajustes.append({
                "regra": "Art. 55, Parágrafo Único",
                "descricao": "Descasamento isento de penalidade (hedge >= 90%)",
                "fpr_antes": fpr,
                "fpr_depois": fpr
            })
        
        # Etapa 3: Teto regulatório (sempre)
        fpr = min(fpr, 150.0)
        
        resultado = {
            "fpr_base_percentual": fpr_base_percentual,
            "ajustes_aplicados": ajustes,
            "fpr_final_percentual": fpr
        }
        
        return json.dumps(resultado, ensure_ascii=False, indent=2)
    ```
  - Adicionar `calcular_fpr_final` ao retorno de `build_tools()`.
  - **Não alterar** nomes, assinaturas ou docstrings das três tools existentes.
- **Acceptance:**
  - AC3.1: `calcular_fpr_final(75, True, False, False)` retorna JSON com `fpr_final_percentual == 112.5`.
  - AC3.2: `calcular_fpr_final(100, True, False, False)` retorna JSON com `fpr_final_percentual == 150.0` (100 × 1.5 = 150, teto aplicado).
  - AC3.3: `calcular_fpr_final(75, True, True, False)` retorna JSON com `fpr_final_percentual == 75.0` (hedge isenta).
  - AC3.4: `calcular_fpr_final(75, True, False, True)` retorna JSON com `fpr_final_percentual == 150.0` (ativo problemático força 150%, descasamento não aplica mais).
  - AC3.5: `ajustes_aplicados` contém lista de dicts com `regra`, `descricao`, `fpr_antes`, `fpr_depois`.
- **Depends on:** T1 (para que o agente possa consultar o campo hedge no dicionário antes de chamar a tool)

### T4 — QA da tool `calcular_fpr_final`
- **Owner:** qa
- **Arquivos:** `tests/test_tools.py`
- **Mudanças:**
  - Adicionar `test_calcular_fpr_final_varejo_descasamento_sem_hedge` → AC3.1
  - Adicionar `test_calcular_fpr_final_regra_geral_descasamento_sem_hedge` → AC3.2
  - Adicionar `test_calcular_fpr_final_varejo_descasamento_com_hedge` → AC3.3
  - Adicionar `test_calcular_fpr_final_ativo_problematico_descasamento` → AC3.4
  - Adicionar `test_calcular_fpr_final_ajustes_list_structure` → AC3.5
  - Verificar que `build_tools(...)` retorna 4 tools (3 antigas + nova).
- **Acceptance:** AC3.1–AC3.5 cobertos; `pytest tests/test_tools.py` verde.
- **Depends on:** T3

### T5 — Atualizar prompt para exigir uso de `calcular_fpr_final`
- **Owner:** dev
- **Arquivos:** `normer/agent/prompts.py`
- **Mudanças:**
  - Na **ETAPA 5 — SÍNTESE**, adicionar sub-etapa obrigatória antes de gerar a resposta final:
    ```
    ETAPA 5 — SÍNTESE E CÁLCULO DO FPR FINAL
    
    Antes de produzir a resposta final, você DEVE chamar a ferramenta `calcular_fpr_final` com os seguintes parâmetros:
    - fpr_base_percentual: O FPR identificado pela regra principal (ex: 75 para varejo, 100 para regra geral, 35 para hipotecário).
    - in_descasamento_moeda: True se moeda_operacao != moeda_receita_principal.
    - in_possui_hedge_cambial: True se indicador_hedge_cambial == "S" (consulte o dicionário de dados para validar).
    - in_ativo_problematico: True se dias_atraso >= 90 ou percentual_provisao >= 20%.
    
    A ferramenta retornará um JSON com:
    - fpr_final_percentual: Este é o valor que você deve reportar na seção "2. FPR Aplicado".
    - ajustes_aplicados: Liste cada ajuste na seção "3. Parecer Regulatório" explicando a matemática (ex: "Aplicado Art. 55: 75% × 1.5 = 112.5%").
    
    PROIBIDO: Calcular o FPR manualmente ou pular a chamada desta ferramenta. Ela garante conformidade com a hierarquia regulatória.
    ```
  - Manter estrutura das seções 1–4 da resposta final intacta.
  - Adicionar `calcular_fpr_final` à lista de tools mencionadas na seção "REGRAS ESTABELECIDAS DE EXECUÇÃO".
- **Acceptance:**
  - AC5.1: `DEFAULT_SYSTEM_PROMPT` contém substring `"calcular_fpr_final"` e instrução `"você DEVE chamar a ferramenta"`.
  - AC5.2: A estrutura de 4 seções da resposta final permanece idêntica (apenas a seção 2 passa a referenciar o output da tool).
- **Depends on:** T3 (tool precisa existir para ser citada no prompt)

### T6 — QA do prompt atualizado
- **Owner:** qa
- **Arquivos:** `tests/test_prompts.py`
- **Mudanças:**
  - `test_prompt_requires_calcular_fpr_final`: verifica substrings `"calcular_fpr_final"`, `"você DEVE chamar a ferramenta"`, `"ETAPA 5"`.
  - `test_prompt_lists_all_four_tools`: garante que as 4 tools (`consultar_norma_bacen`, `buscar_artigo`, `consultar_dicionario_dados`, `calcular_fpr_final`) são citadas.
  - `test_prompt_keeps_four_sections_structure`: verifica que `"### 1. Diagnóstico"`, `"### 2. FPR Aplicado"`, `"### 3. Parecer Regulatório"`, `"### 4. Engenharia de Dados"` continuam presentes.
- **Acceptance:** AC5.1, AC5.2 cobertos.
- **Depends on:** T5

### T7 — Teste de integração: cenário Teste 5 (Descasamento de Moedas)
- **Owner:** qa
- **Arquivos:** `tests/test_integration_descasamento_cambial.py` (novo)
- **Mudanças:**
  - Criar teste que:
    1. Monta o `AgentExecutor` com `_DummyVectorstore` retornando fragmentos dos Art. 46, 55, 66.
    2. Passa o JSON do Teste 5:
       ```json
       {
         "id_operacao": "OP-55612",
         "cd_tipo_pessoa": "F",
         "cd_modalidade_credito": "EMPRESTIMO_PESSOAL",
         "vl_saldo_devedor": 50000.00,
         "cd_moeda_operacao": "USD",
         "cd_moeda_fonte_renda": "BRL",
         "in_possui_hedge_cambial": 0,
         "qt_dias_atraso": 0
       }
       ```
    3. Verifica que `response["output"]` contém:
       - `"112.5%"` ou `"112,5%"` (FPR final).
       - `"Art. 55"` (citação da regra).
       - `"75% × 1.5"` ou equivalente (matemática explícita).
  - Marcar como `@pytest.mark.slow` ou `@pytest.mark.integration` para rodar separado do CI rápido.
- **Acceptance:**
  - AC7.1: O agente chama `calcular_fpr_final` com `fpr_base=75`, `in_descasamento=True`, `in_possui_hedge=False`.
  - AC7.2: A resposta final contém `fpr_final_percentual: 112.5` no JSON da tool e na seção 2.
  - AC7.3: A seção 3 explica o cálculo literalmente (não apenas "há descasamento").
- **Depends on:** T4, T6

## 4. Test Strategy

| Nível | Cobertura | Ferramentas | Bloqueio de Merge |
|---|---|---|---|
| **Unit (pytest, sem LLM)** | AC1.x (dicionário), AC3.x (lógica da tool), AC5.x (prompt strings) | `tests/test_tools.py`, `tests/test_prompts.py` | **Sim** |
| **Integration (pytest + mock LLM)** | AC7.x (agente chama a tool no fluxo correto) | `tests/test_integration_descasamento_cambial.py` com `_DummyVectorstore` | **Sim** (mas pode ser lento; rodar em stage separado no CI) |
| **Manual (./run.sh + Gemini real)** | Teste 5 completo + outros 4 testes de regressão (garantia hipotecária, ativo problemático, varejo puro, regra geral) | Streamlit UI + checklist manual | **Não** (opt-in, pós-merge) |

**Regressão crítica:**
- Testes antigos (Teste 1–4, se existirem) devem **continuar funcionando** após adicionar a tool. QA roda suite completa após T6.

**Live Gemini run (opt-in):**
- Após merge, validar manualmente os 5 testes (Descasamento + 4 cenários base) no Streamlit.
- Confirmar que a seção "Trilha de Raciocínio" exibe a chamada de `calcular_fpr_final` com parâmetros corretos.

## 5. Rollout Notes

**Pré-rollout:**
- Nenhuma ação sobre o índice FAISS (esta feature não altera RAG).
- Se o ambiente de produção usar um `dicionario_dados.json` separado, sincronizar a nova coluna `indicador_hedge_cambial` antes do deploy.

**Pós-rollout:**
- Atualizar `README.md` ou documentação de uso para:
  - Explicar que o campo `in_possui_hedge_cambial` (ou `indicador_hedge_cambial`) deve ser incluído nos JSONs de cenário.
  - Listar os 5 testes de validação (Descasamento, Varejo, Hipotecário, Ativo Problemático, Regra Geral).
- Se `.env.example` contiver exemplos de JSON, adicionar o campo `in_possui_hedge_cambial`.

**Rollback:**
- Se a tool causar regressão (ex: agente para de responder), reverter T3 (remover `calcular_fpr_final` de `build_tools()`) e T5 (restaurar prompt antigo).
- Commit de rollback: remover a tool + revert do prompt.
- **Não reverter T1** (dicionário) — campo extra não quebra nada.

## 6. Definition of Done

- [ ] T1, T3, T5 implementados (coluna no dicionário, tool, prompt).
- [ ] T2, T4, T6 verdes (`pytest tests/` passa 100%).
- [ ] T7 (teste de integração do Teste 5) verde.
- [ ] `get_errors()` não reporta erros em `normer/agent/`.
- [ ] PR code review aprovado (verificar que a tool aplica `min(fpr * 1.5, 150.0)` e não `fpr * 1.5` direto).
- [ ] Teste manual do Teste 5 no Streamlit confirma output `112.5%` e trilha de raciocínio mostrando a chamada da tool.
- [ ] Testes de regressão (4 cenários antigos) continuam funcionando.
- [ ] Documentação atualizada (README com campo `in_possui_hedge_cambial` nos exemplos de JSON).

## Handoff

**Primeiro agente:** `dev`  
**Primeira tarefa:** T1 (adicionar coluna `indicador_hedge_cambial` ao `dicionario_dados.json`)

**Sequência completa:**
1. **dev** → T1 (dicionário)
2. **qa** → T2 (validar dicionário)
3. **dev** → T3 (implementar tool)
4. **qa** → T4 (testar tool)
5. **dev** → T5 (atualizar prompt)
6. **qa** → T6 (validar prompt)
7. **qa** → T7 (teste de integração do Teste 5)
8. **pm** → revisão final + gate de merge

---

**Notas para o time:**

- Esta feature introduz **cálculo estruturado** como primitiva do agente. No futuro, outras penalidades/ajustes (LTV, provisão, prazo) podem migrar para a mesma tool ou para tools especializadas.
- O padrão "LLM identifica regra → tool executa cálculo → LLM explica resultado" é escalável e deve ser replicado em features futuras (ex: cálculo de LTV, classificação de porte da contraparte).
- A tool retorna JSON estruturado → facilita **testes determinísticos** e **observability** (logs/traces da Langfuse/LangSmith podem capturar os parâmetros exatos).
