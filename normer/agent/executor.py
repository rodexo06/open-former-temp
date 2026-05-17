"""Factory do AgentExecutor LangChain (tool-calling, OpenAI)."""
from __future__ import annotations

from typing import Optional

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI

try:
    from langchain_classic.agents.agent import AgentExecutor
    from langchain_classic.agents.tool_calling_agent.base import create_tool_calling_agent
except ImportError:
    from langchain.agents import AgentExecutor, create_tool_calling_agent

from normer.agent.prompts import DEFAULT_SYSTEM_PROMPT
from normer.agent.tools import build_tools
from normer.config import (
    DEFAULT_SEARCH_DEPTH,
    LLM_MODEL_NAME,
    LLM_TEMPERATURE,
    MAX_AGENT_ITERATIONS,
)


def build_agent_executor(
    api_key: str,
    vectorstore,
    search_depth: int = DEFAULT_SEARCH_DEPTH,
    system_prompt_text: Optional[str] = None,
) -> AgentExecutor:
    """Cria o AgentExecutor configurado com tools e prompt."""
    llm = ChatOpenAI(
        model=LLM_MODEL_NAME,
        api_key=api_key,
        temperature=LLM_TEMPERATURE,
    )

    tools = build_tools(vectorstore, search_depth=search_depth)

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt_text or DEFAULT_SYSTEM_PROMPT),
        ("human", "{input}"),
        MessagesPlaceholder("agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm, tools, prompt)
    return AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=MAX_AGENT_ITERATIONS,
        return_intermediate_steps=True,
        stream_runnable=False,
    )
