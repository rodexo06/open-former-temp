"""Streamlit UI do agente Normer (FPR / BACEN 229).

Camada fina de apresentação: delega RAG, tools e agente ao pacote ``normer``
e tracing ao módulo ``tracing``.
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from normer.agent import DEFAULT_SYSTEM_PROMPT, build_agent_executor
from normer.config import (
    DEFAULT_SEARCH_DEPTH,
    LLM_MODEL_NAME,
    explain_openai_error,
    resolve_openai_api_key,
)
from normer.logging_setup import configure_logging, get_logger
from normer.rag import build_embeddings, build_or_load_vectorstore
from normer.ui import normalize_agent_output
from normer.ui.batch_view import render_batch_tab
from tracing import (
    build_tracing_callbacks,
    describe_tracing_configuration_issue,
    flush_tracing,
    load_system_prompt,
    trace_run,
)

configure_logging()
logger = get_logger(__name__)


@st.cache_resource(show_spinner="Carregando modelo de embeddings e vetorizando normas...")
def load_rag_components():
    """Inicializa embeddings + vectorstore (com cache do Streamlit)."""
    embeddings = build_embeddings()
    return build_or_load_vectorstore(embeddings)


vectorstore = load_rag_components()

st.title("Agente Interpretador de Normas BACEN (FPR)")

with st.sidebar:
    st.header("Configurações")
    sidebar_api_key = st.text_input("OpenAI API Key", type="password")
    api_key = resolve_openai_api_key(sidebar_api_key)
    if sidebar_api_key.strip():
        st.markdown("Usando a chave digitada na sidebar para esta sessão.")
    elif os.getenv("OPENAI_API_KEY"):
        st.markdown("Usando `OPENAI_API_KEY` carregada do ambiente/.env.")
    else:
        st.markdown("Insira sua chave para ativar o agente.")

    if not os.getenv("OPENAI_API_KEY") and Path(".env.example").exists() and not Path(".env").exists():
        st.warning("`.env.example` não é carregado automaticamente. Crie um arquivo `.env` para evitar digitar a chave manualmente.")

    tracing_issue = describe_tracing_configuration_issue()
    if tracing_issue:
        st.info(f"Tracing Langfuse desabilitado: {tracing_issue}")

    st.caption(f"Modelo atual: `{LLM_MODEL_NAME}`")

    st.divider()

    st.subheader("Parâmetros de Busca")
    search_depth = st.slider(
        "Profundidade da busca (k)",
        min_value=5,
        max_value=15,
        value=DEFAULT_SEARCH_DEPTH,
        help=(
            "Número de trechos da norma a recuperar por consulta. "
            "Valores maiores aumentam recall mas podem adicionar ruído."
        ),
    )

chat_tab, batch_tab = st.tabs(["Análise Individual", "Lote (CSV)"])

with chat_tab:
    st.markdown(
        """
Descreva o cenário da operação de crédito. O agente irá:
1. Analisar as regras do BACEN aplicáveis.
2. Identificar no Dicionário de Dados as colunas necessárias para processar a operação.
"""
    )

    scenario = st.text_area(
        "Cenário da Operação de Crédito:",
        placeholder="Ex: Empresa de varejo, empréstimo em dia, garantia de imóvel.",
        height=150,
    )

    if st.button("Analisar Cenário", type="primary"):
        if not api_key:
            st.error("Por favor, insira a OpenAI API Key na barra lateral ou configure `OPENAI_API_KEY`.")
        elif not scenario.strip():
            st.warning("Por favor, insira uma descrição do cenário.")
        else:
            with st.spinner("O Agente está raciocinando (consultando normas e dicionário)..."):
                callbacks = build_tracing_callbacks()
                try:
                    system_prompt_text, langfuse_prompt = load_system_prompt(
                        name="normer-system-prompt",
                        fallback=DEFAULT_SYSTEM_PROMPT,
                    )

                    agent_executor = build_agent_executor(
                        api_key=api_key,
                        vectorstore=vectorstore,
                        search_depth=search_depth,
                        system_prompt_text=system_prompt_text,
                    )
                    invoke_metadata = {"search_depth": search_depth}
                    if langfuse_prompt is not None:
                        invoke_metadata["langfuse_prompt"] = langfuse_prompt

                    with trace_run(
                        name="normer-fpr-analysis",
                        user_input=scenario,
                        metadata=invoke_metadata,
                        tags=["normer", "fpr", "bacen-229"],
                    ) as parent_span:
                        response = agent_executor.invoke(
                            {"input": scenario},
                            config={
                                "callbacks": callbacks,
                                "run_name": "normer-fpr-analysis",
                                "tags": ["normer", "fpr", "bacen-229"],
                                "metadata": invoke_metadata,
                            },
                        )

                        output_text = normalize_agent_output(response.get("output", ""))

                        if parent_span is not None:
                            try:
                                parent_span.update(output=output_text)
                                parent_span.update_trace(
                                    output=output_text,
                                    metadata={
                                        **invoke_metadata,
                                        "n_tool_calls": len(response.get("intermediate_steps", [])),
                                    },
                                )
                            except Exception:
                                logger.debug("Falha ao atualizar span Langfuse", exc_info=True)

                    st.success("Análise concluída!")
                    st.markdown("### Resultado Estruturado")
                    st.markdown(output_text)

                    with st.expander("🔍 Trilha de Raciocínio (Detalhes da Análise)", expanded=False):
                        intermediate_steps = response.get("intermediate_steps", [])

                        if not intermediate_steps:
                            st.info("Nenhuma etapa intermediária registrada.")
                        else:
                            st.markdown("**Ferramentas chamadas durante a análise:**")

                            for i, (action, observation) in enumerate(intermediate_steps, 1):
                                tool_name = action.tool
                                tool_input = action.tool_input

                                st.markdown(f"**{i}. {tool_name}**")

                                if isinstance(tool_input, dict):
                                    for key, value in tool_input.items():
                                        st.markdown(f"   - *{key}:* `{value}`")
                                else:
                                    st.markdown(f"   - *Input:* `{tool_input}`")

                                observation_preview = str(observation)[:500]
                                if len(str(observation)) > 500:
                                    observation_preview += "..."

                                with st.expander(f"Ver resultado da chamada {i}", expanded=False):
                                    st.text(observation_preview)

                                st.divider()

                            st.markdown(f"**Total de chamadas de ferramentas:** {len(intermediate_steps)}")

                except Exception as e:
                    logger.exception("Erro ao processar a requisição")
                    st.error(
                        "Erro ao processar a requisição: "
                        + explain_openai_error(
                            e,
                            current_model=LLM_MODEL_NAME,
                            context="a análise individual",
                        )
                    )
                    st.exception(e)
                finally:
                    flush_tracing()

with batch_tab:
    render_batch_tab(vectorstore, api_key, search_depth)
