# Plano — Chunking por artigo completo + citação literal no parecer

## 1. Feature Summary
Hoje o pipeline RAG fragmenta artigos longos da Resolução BCB nº 229/2022 em sub-chunks de até 3000 caracteres (`normer/rag/chunking.py`) e as tools (`normer/agent/tools.py`) ainda truncam a saída em 1500/3000 chars antes de devolver ao agente. Como consequência: (a) artigos como o `Art. 4º` chegam ao LLM mutilados; (b) o agente não consegue citar literalmente o trecho aplicado no parecer. Esta feature reescreve a estratégia de chunking para "um chunk por artigo completo" (sem corte por tamanho), elimina o truncamento nas tools e atualiza o system prompt para exigir o texto literal do dispositivo aplicado dentro de **§ 3. Parecer Regulatório**.

Não há spec formal sob `docs/specs/` — a feature é estrutural e não depende de novas regras regulatórias nem de colunas do dicionário, então prossigo sem rebote ao agente `spec`.

## 2. Risk & Impact
| Risco | Nível | Mitigação |
|---|---|---|
| Cache FAISS antigo em `data/faiss_index/index/` fica inválido (chunks mudam de granularidade) | **High** | Rollout obriga apagar o índice; `source_hash` já invalida quando o fonte muda, mas a estratégia de chunking não está hasheada — ver Rollout. |
| Artigos muito longos (ex.: `Art. 4º` com vários incisos/parágrafos) excederem o limite de tokens do embedding model (`text-embedding-004` ≈ 2048 tokens / ~8000 chars) | **Medium** | Medir tamanho máximo dos chunks no T1; se algum artigo passar do limite, dividir SOMENTE por `§`/inciso preservando o cabeçalho do artigo nos metadados — nunca por janela cega de chars. |
| Tool `consultar_norma_bacen` devolvendo respostas muito grandes estoura contexto do agente | **Medium** | Manter `k` default baixo (já é `DEFAULT_SEARCH_DEPTH`); remover só o slice `[:1500]`, não aumentar `k`. |
| Prompt change pode quebrar o formato esperado pela UI (`normer/ui/rendering.py`) | **Low** | A nova exigência adiciona um *blockquote* dentro da seção 3 já existente; não cria nova seção. QA roda `tests/test_rendering.py`. |
| Contrato das `@tool` (nome, assinatura, docstring) mudar e confundir o LLM | **Low** | T3 não altera assinatura nem nome — apenas remove o slice final. |

## 3. Task Breakdown

### T1 — `dev`: Reescrever `split_by_normative_structure` para chunk-por-artigo
- **Arquivos:** `normer/rag/chunking.py`
- **Mudanças:**
  - Remover `_MAX_CHUNK_CHARS`, `_SUB_CHUNK_SIZE`, `_SUB_CHUNK_OVERLAP` e a chamada a `RecursiveCharacterTextSplitter`.
  - Granularidade alvo: **um `Document` por `Art. Nº`**, contendo o artigo inteiro (caput + todos os parágrafos/incisos/alíneas até o próximo `Art.` ou marcador estrutural superior).
  - Marcadores `TÍTULO`/`CAPÍTULO`/`Seção` deixam de virar chunks próprios — apenas atualizam o estado de hierarquia propagado nos metadados do próximo artigo.
  - Preâmbulo (texto antes do primeiro `Art.`) e blocos `ANEXO` sem artigos viram chunks próprios com `artigo=""` e `fonte="norma_bacen"` (ou `"anexo"` para anexos), preservando o conteúdo integral.
  - Manter `_MIN_CHUNK_CHARS` apenas para descartar resíduos de espaço em branco (sugestão: baixar para 50).
  - **Salvaguarda token-limit:** se um único artigo exceder ~7500 chars, dividir por `\n§ ` mantendo prefixo `"{artigo} (continuação) "` no início de cada parte e os mesmos metadados — nunca cortar no meio de uma frase.
- **Acceptance criteria:**
  - AC1.1: Cada `Document` retornado tem `metadata["artigo"]` não vazio **ou** vem de preâmbulo/anexo identificável.
  - AC1.2: Para qualquer artigo presente em `data/norma_bacen.txt`, existe exatamente um `Document` (ou um conjunto contíguo `(continuação)`) cuja concatenação reproduz o texto original do artigo sem perdas.
  - AC1.3: Hierarquia (`titulo`, `capitulo`, `secao`) reflete o estado vigente no ponto onde o artigo aparece.
  - AC1.4: Nenhum chunk excede 8000 chars.
- **Dependências:** —

### T2 — `qa`: Testes de chunking por artigo
- **Arquivos:** `tests/test_chunking.py` (atualizar) + fixtures inline ampliadas.
- **Mudanças:**
  - Atualizar `SAMPLE` para incluir um artigo com múltiplos `§` e incisos.
  - Adicionar testes:
    - `test_one_document_per_article`: conta de `Art.` no fonte == nº de docs com `artigo` preenchido (somando `(continuação)`).
    - `test_article_text_is_preserved_verbatim`: para o `Art. 2º` do sample, `doc.page_content` contém todos os `§ 1º` e `§ 2º`.
    - `test_no_chunk_exceeds_token_safety_limit`: `len(doc.page_content) <= 8000`.
    - `test_hierarchy_propagates_without_standalone_titulo_chunks`: nenhum doc tem só "TÍTULO X" como conteúdo.
  - Manter `test_metadata_propagates_hierarchy` adaptado.
- **Acceptance criteria:** AC1.1–AC1.4 cobertos por asserts; `pytest tests/test_chunking.py` verde.
- **Dependências:** T1.

### T3 — `dev`: Eliminar truncamento nas tools
- **Arquivos:** `normer/agent/tools.py`
- **Mudanças:**
  - Em `consultar_norma_bacen`: remover o `doc.page_content[:1500]` — devolver `doc.page_content` integral.
  - Em `buscar_artigo`: remover `return resultado[:3000]` — devolver `resultado` integral; manter a lógica de filtragem por prefixo de `metadata["artigo"]` (que agora casa 1:1 com o artigo inteiro graças a T1).
  - **Não alterar** nomes, assinaturas, ordem de parâmetros, defaults, nem as docstrings das `@tool` (contrato com o LLM).
- **Acceptance criteria:**
  - AC3.1: `consultar_norma_bacen` devolve o `page_content` completo de cada doc retornado pelo retriever.
  - AC3.2: `buscar_artigo("Art. 4")` devolve o texto integral do artigo 4º (caput + todos os incisos + parágrafos) sem corte.
  - AC3.3: Nomes das tools permanecem `consultar_norma_bacen`, `buscar_artigo`, `consultar_dicionario_dados`.
- **Dependências:** T1 (caso contrário cada chunk ainda viria fragmentado).

### T4 — `qa`: Testes de não-truncamento das tools
- **Arquivos:** `tests/test_tools.py`
- **Mudanças:**
  - Estender `_DummyVectorstore` para devolver, em `as_retriever().invoke()` e `similarity_search()`, `Document`s com `page_content` longo (> 2000 chars) e metadados de artigo.
  - Adicionar:
    - `test_consultar_norma_bacen_does_not_truncate_page_content`: verifica que a string final contém o último caractere do `page_content` longo.
    - `test_buscar_artigo_returns_full_text`: idem para `buscar_artigo` com `page_content` > 3000 chars.
  - Manter `test_tool_names_preserved` e `test_tool_docstrings_first_line` (contrato).
- **Acceptance criteria:** AC3.1–AC3.3 verificados.
- **Dependências:** T3.

### T5 — `dev`: Exigir citação literal no Parecer Regulatório
- **Arquivos:** `normer/agent/prompts.py`
- **Mudanças:** Em `DEFAULT_SYSTEM_PROMPT`, dentro do bloco "FORMATO DA RESPOSTA FINAL AO USUÁRIO", reescrever a seção 3 para exigir, ANTES da explicação:
  - Um *blockquote* Markdown (`> ...`) com o **texto literal** do(s) dispositivo(s) aplicado(s) (artigo, parágrafo ou inciso decisivo), copiado exatamente como veio de `consultar_norma_bacen` / `buscar_artigo`.
  - Logo após o blockquote, a explicação interpretativa atual.
  - Acrescentar regra dura: "É PROIBIDO parafrasear o dispositivo decisivo. Use blockquote com o texto literal."
  - Atualizar a ETAPA 3/4 da sequência para reforçar que o texto literal do dispositivo decisivo deve ser capturado para uso na seção 3.
- **Acceptance criteria:**
  - AC5.1: `DEFAULT_SYSTEM_PROMPT` contém a substring `"texto literal"` e exige blockquote (`>`).
  - AC5.2: Ordem das demais seções (1, 2, 4) e seus campos permanecem idênticos.
- **Dependências:** T3 (texto literal só existe se a tool não truncar).

### T6 — `qa`: Validação do prompt + smoke da renderização
- **Arquivos:** novo `tests/test_prompts.py`; rodar `tests/test_rendering.py` existente.
- **Mudanças:**
  - `test_prompt_requires_literal_article_text`: checa substrings `"texto literal"`, `"PROIBIDO parafrasear"`, `"### 3. Parecer Regulatório"`.
  - `test_prompt_keeps_tool_names`: garante que `consultar_norma_bacen`, `buscar_artigo`, `consultar_dicionario_dados` continuam citados no prompt.
  - Garantir `pytest` total verde.
- **Acceptance criteria:** AC5.1, AC5.2 + suíte verde.
- **Dependências:** T5.

## 4. Test Strategy
- **Unit (pytest, sem Gemini):** AC1.x via T2; AC3.x via T4; AC5.x via T6. Toda a feature é coberta sem chamadas externas — `_DummyVectorstore` continua sendo o substituto.
- **Manual checks:** após o rollout, rodar `./run.sh` com um cenário JSON conhecido (ex.: varejo com garantia hipotecária) e confirmar visualmente:
  - O parecer agora contém um blockquote com o texto do artigo aplicado.
  - Nenhum trecho da norma aparece reticenciado/cortado.
- **Live Gemini run (opt-in, fora do CI):** somente no review final, validar que o agente realmente cumpre a nova diretriz do prompt em 2–3 cenários do README. Não bloqueia merge se os testes unitários estiverem verdes.

## 5. Rollout Notes
- **Apagar o índice FAISS antigo** antes da primeira execução: `rm -rf data/faiss_index/index/ data/faiss_index/source_hash.txt`. O hash é do **arquivo fonte**, não da estratégia de chunking, então uma mudança só em `chunking.py` **não** invalida o cache automaticamente.
- Sem novas dependências em `requirements.txt`.
- Sem novas variáveis em `.env` / `.env.example`.
- Sugerido (fora do escopo desta feature, abrir issue): incluir um hash da versão do `chunking.py` no `source_hash.txt` para invalidação automática futura.

## 6. Definition of Done
- [ ] T1 implementado, `pytest tests/test_chunking.py` verde.
- [ ] T2 cobre AC1.1–AC1.4.
- [ ] T3 implementado sem mudar nomes/assinaturas/docstrings das `@tool`.
- [ ] T4 cobre AC3.1–AC3.3.
- [ ] T5 atualiza `DEFAULT_SYSTEM_PROMPT` exigindo blockquote literal na seção 3.
- [ ] T6 cobre AC5.1, AC5.2; `pytest` total verde.
- [ ] Índice FAISS regenerado localmente e smoke manual confirmou parecer com citação literal e sem truncamento.
- [ ] Nenhuma alteração em `app.py`, `tracing.py` ou em arquivos sob `tests/` além dos listados.

## Handoff
Próximo agente: **`dev`** — começar pela tarefa **T1** (`normer/rag/chunking.py`).
