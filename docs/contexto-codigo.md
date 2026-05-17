# Contexto do Código

## Visão geral

O projeto `open-normer` é uma aplicação Streamlit para análise regulatória sobre a Resolução BCB nº 229/2022 com apoio de um agente LangChain, ferramentas determinísticas de FPR e uma base RAG local em FAISS.

Fluxo principal:

1. `app.py` monta a interface Streamlit e resolve a `OPENAI_API_KEY` via sidebar ou ambiente.
2. `normer.rag` carrega embeddings, lê `data/norma_bacen.txt`, cria ou reaproveita o índice FAISS persistido e entrega o `vectorstore`.
3. `normer.agent.executor.build_agent_executor` monta o `AgentExecutor` com `ChatOpenAI`, prompt e tools.
4. `normer.agent.tools` expõe recuperação normativa, lookup de artigo, dicionário de dados e primitivas aritméticas de FPR.
5. `normer.ui` normaliza e renderiza a saída do agente; `normer.ui.batch_view` usa o mesmo executor para o fluxo em lote.
6. `tracing.py` injeta observabilidade Langfuse de forma opcional, sem alterar o comportamento quando as chaves não existem.

## Onde fica cada parte

### Entradas e orquestração

- `app.py`: ponto de entrada da UI, tabs de análise individual e lote, resolução da chave da OpenAI, chamada do agente e exibição da trilha de raciocínio.
- `run.sh`: atalho para subir a aplicação.
- `tracing.py`: carga best-effort de `.env`, callbacks do Langfuse, flush e carregamento remoto do prompt.

### Núcleo do pacote `normer/`

- `normer/config.py`: caminhos, defaults do modelo, parâmetros globais e helper `resolve_openai_api_key`.
- `normer/logging_setup.py`: configuração central de logs.
- `normer/agent/prompts.py`: prompt do sistema que impõe o workflow regulatório.
- `normer/agent/executor.py`: fábrica do `AgentExecutor` com `ChatOpenAI`.
- `normer/agent/tools.py`: tools chamadas pelo agente.
- `normer/rag/chunking.py`: quebra da norma por estrutura normativa.
- `normer/rag/embeddings.py`: embeddings Hugging Face locais.
- `normer/rag/vectorstore.py`: criação, carga e persistência do FAISS, com tentativa opcional de mover o índice para GPU em runtime.
- `normer/rag/hashing.py`: hash MD5 do texto-fonte para invalidar o índice.
- `normer/batch/csv_loader.py`: parse do CSV de entrada.
- `normer/batch/models.py`: modelos do processamento em lote.
- `normer/batch/runner.py`: execução concorrente por `ThreadPoolExecutor`.
- `normer/ui/rendering.py`: normalização de saída do agente para Markdown.
- `normer/ui/batch_view.py`: UI da aba de lote, estado, tabela, detalhe e download.

### Dados locais

- `data/norma_bacen.txt`: texto regulatório base.
- `data/dicionario_dados.json`: vocabulário das colunas usado pelo agente.
- `data/batch_cenarios_contraparte.csv`: exemplo de entrada para lote.
- `data/faiss_index/`: índice persistido e hash da fonte; pode ser recriado localmente.

## Fluxos técnicos importantes

### Ciclo do índice FAISS

1. `build_embeddings()` carrega o modelo local de embeddings.
2. `build_or_load_vectorstore()` compara o hash atual de `norma_bacen.txt` com `data/faiss_index/source_hash.txt`.
3. Se o índice existir e o hash bater, o FAISS é recarregado do disco.
4. Se o índice estiver ausente ou inválido, a norma é chunkada, indexada e persistida novamente.

### Caminho de uma análise individual

1. A UI resolve a chave efetiva da OpenAI.
2. O usuário submete um cenário.
3. O executor é criado com prompt, modelo e tools.
4. O agente consulta tools de dicionário, norma e artigos conforme necessário.
5. A resposta e `intermediate_steps` voltam para a UI.
6. `normalize_agent_output()` adapta a resposta para Markdown renderizável.

### Caminho do lote CSV

1. `render_batch_tab()` lê o CSV e transforma linhas em `BatchRow`.
2. `BatchRunner` dispara invocações independentes do mesmo tipo de executor.
3. Resultados parciais são acumulados em `st.session_state`.
4. A UI mostra progresso, tabela selecionável, detalhe por linha e exportação CSV.

## Onde mexer para cada tipo de mudança

- Trocar modelo OpenAI ou temperatura: `normer/config.py`.
- Alterar instruções de raciocínio do agente: `normer/agent/prompts.py`.
- Adicionar ou mudar tools: `normer/agent/tools.py`.
- Ajustar chunking ou recall do RAG: `normer/rag/chunking.py` e `normer/rag/vectorstore.py`.
- Mudar a experiência da análise individual: `app.py`.
- Mudar parsing, concorrência ou rendering do lote: `normer/batch/*` e `normer/ui/batch_view.py`.
- Ajustar tracing ou prompt remoto: `tracing.py`.

## Testes e como ler a suíte

- `tests/test_config.py`: defaults globais e resolução da chave da OpenAI.
- `tests/test_app_wiring.py`: valida wiring estrutural de `app.py` via AST, sem executar Streamlit.
- `tests/test_tools.py`, `tests/test_rendering.py`, `tests/test_chunking.py`: comportamento unitário das camadas centrais.
- `tests/test_batch_*`: fluxo de lote, modelos, parse CSV e rendering.
- `tests/test_integration_*`: cenários de integração e runbooks manuais; em geral dependem do índice FAISS já persistido e, quando indicado, de uma chamada live ao modelo.

## Defaults e cuidados

- A chave principal do projeto é `OPENAI_API_KEY`.
- A sidebar pode sobrescrever a chave do ambiente para testes rápidos.
- O executor deve usar `LLM_MODEL_NAME` como fonte única da verdade, evitando hardcode do modelo.
- O índice FAISS é artefato local e não deve ser tratado como fonte canônica; a fonte canônica continua sendo `data/norma_bacen.txt`.
- Em setups Linux/WSL com wheels compatíveis, embeddings e FAISS podem usar GPU; em qualquer falha, o projeto volta para CPU automaticamente.
- A lógica regulatória interpretativa deve ficar no prompt e no RAG; o código determinístico deve continuar restrito às primitivas aritméticas e utilitários de suporte.
