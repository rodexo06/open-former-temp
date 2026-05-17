"""Streamlit view para processamento de lote (CSV) — aba "Lote (CSV)".

Separa a lógica pura (results_to_csv_bytes) da lógica de UI (render_batch_tab)
para permitir testes unitários sem dependência de Streamlit.
"""
from __future__ import annotations

import csv
import io
import time

import streamlit as st

from normer.batch.csv_loader import parse_csv
from normer.batch.models import BatchMetrics, BatchResult, BatchRow, RowStatus
from normer.batch.runner import BatchRunner
from normer.ui.rendering import render_agent_markdown


# ---------------------------------------------------------------------------
# Pure helper — testable without Streamlit
# ---------------------------------------------------------------------------


def results_to_csv_bytes(results: list[BatchResult]) -> bytes:
    """Converte lista de BatchResult em bytes CSV para download.

    Não possui dependência de Streamlit — pode ser testado unitariamente.
    """
    # Collect all extra column names (preserving insertion order across rows)
    extra_keys: list[str] = []
    seen: set[str] = set()
    for r in results:
        for k in r.row.extra:
            if k not in seen:
                extra_keys.append(k)
                seen.add(k)

    fieldnames = extra_keys + ["scenario", "status", "output", "error", "duration_s"]

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()

    for r in results:
        row: dict[str, str] = {}
        for k in extra_keys:
            row[k] = r.row.extra.get(k, "")
        row["scenario"] = r.row.scenario
        row["status"] = r.status.name
        row["output"] = r.output if r.output is not None else ""
        row["error"] = r.error if r.error is not None else ""
        row["duration_s"] = str(r.duration_s) if r.duration_s is not None else ""
        writer.writerow(row)

    return buf.getvalue().encode("utf-8-sig")


def results_to_table_rows(results: list[BatchResult]) -> list[dict]:
    """Converte lista de BatchResult em linhas de tabela para a UI.

    Função pura (sem dependência de Streamlit). Cada dict contém chaves estáveis:
    ``index``, ``status``, ``scenario_preview`` (≤ 80 chars), ``duration_s``,
    ``error_preview`` (≤ 80 chars; vazio quando status != FAILED).
    Preserva a ordem da lista de entrada.
    """
    preview_limit = 80
    rows: list[dict] = []
    for r in results:
        error_preview = ""
        if r.status is RowStatus.FAILED and r.error:
            error_preview = r.error[:preview_limit]
        rows.append(
            {
                "index": r.row.index,
                "status": r.status.name,
                "scenario_preview": r.row.scenario[:preview_limit],
                "duration_s": r.duration_s,
                "error_preview": error_preview,
            }
        )
    return rows


def resolve_table_selection_index(table_rows: list[dict], selection: object) -> int | None:
    """Mapeia a seleção da tabela para o ``row.index`` original do BatchResult.

    Aceita formatos simples usados por testes e pelo ``st.dataframe`` com
    seleção, como ``{"selection": {"rows": [0]}}``, ``[0]`` ou ``0``.
    Seleções vazias, inválidas ou fora do range retornam ``None``.
    """
    selected_position = _extract_selected_table_position(selection)
    if selected_position is None:
        return None
    if selected_position < 0 or selected_position >= len(table_rows):
        return None

    original_index = table_rows[selected_position].get("index")
    if type(original_index) is not int:
        return None
    return original_index


def _extract_selected_table_position(selection: object) -> int | None:
    if type(selection) is int:
        return selection

    rows: object = None
    if isinstance(selection, dict):
        selection_payload = selection.get("selection", selection)
        if isinstance(selection_payload, dict):
            rows = selection_payload.get("rows")
    elif isinstance(selection, (list, tuple)):
        rows = selection
    else:
        selection_payload = getattr(selection, "selection", None)
        if isinstance(selection_payload, dict):
            rows = selection_payload.get("rows")
        else:
            rows = getattr(selection_payload, "rows", None)

    if not isinstance(rows, (list, tuple)) or not rows:
        return None

    selected_position = rows[0]
    if type(selected_position) is not int:
        return None
    return selected_position


_SELECTED_INDEX_KEY = "batch_selected_row_index"


def get_selected_index(state: dict) -> int | None:
    """Lê o índice da linha selecionada a partir de um dict (ex.: ``st.session_state``).

    Função pura: retorna ``None`` quando a chave ``batch_selected_row_index``
    está ausente.
    """
    return state.get(_SELECTED_INDEX_KEY)


def set_selected_index(state: dict, idx: int | None) -> None:
    """Grava o índice da linha selecionada no dict de estado.

    Quando ``idx`` é ``None``, remove a chave do dict (no-op se já ausente).
    Função pura sobre o dict — não depende de Streamlit.
    """
    if idx is None:
        state.pop(_SELECTED_INDEX_KEY, None)
    else:
        state[_SELECTED_INDEX_KEY] = idx


# ---------------------------------------------------------------------------
# Streamlit UI
# ---------------------------------------------------------------------------
def render_batch_tab(vectorstore, api_key: str, search_depth: int) -> None:
    """Renderiza a aba 'Lote (CSV)' completa."""
    from normer.agent.executor import build_agent_executor  # local import to avoid circular

    st.subheader("Processamento em Lote (CSV)")
    st.warning(
        "Cada linha consome ~1 chamada LLM + N chamadas de tools. "
        "Concorrência alta pode gerar rate limit (429) na OpenAI."
    )

    # --- Upload ---
    uploaded_file = st.file_uploader("Carregar arquivo CSV", type=["csv"])

    # Detect file change: cancel in-flight runner
    prev_file_id = st.session_state.get("batch_file_id")
    current_file_id = getattr(uploaded_file, "file_id", None) if uploaded_file else None
    if current_file_id != prev_file_id:
        runner: BatchRunner | None = st.session_state.get("batch_runner")
        if runner is not None:
            runner.cancel()
        st.session_state["batch_runner"] = None
        st.session_state["batch_results_snapshot"] = []
        st.session_state["batch_file_id"] = current_file_id
        set_selected_index(st.session_state, None)

    # --- Column selector ---
    scenario_column = st.text_input(
        "Coluna do cenário",
        value="scenario",
        help="Nome da coluna no CSV que contém o texto do cenário.",
    )

    # --- Concurrency slider ---
    concurrency = st.slider(
        "Concorrência",
        min_value=1,
        max_value=16,
        value=1,
        help="Aumente com cuidado. Valores maiores podem disparar 429/rate limit na OpenAI.",
    )

    col_start, col_cancel = st.columns(2)

    with col_start:
        start_clicked = st.button("Iniciar lote", type="primary", disabled=not uploaded_file)

    with col_cancel:
        cancel_clicked = st.button(
            "Cancelar",
            disabled=st.session_state.get("batch_runner") is None,
        )

    # --- Cancel ---
    if cancel_clicked:
        runner = st.session_state.get("batch_runner")
        if runner is not None:
            runner.cancel()

    # --- Start ---
    if start_clicked and uploaded_file is not None:
        if not api_key:
            st.error("Insira a OpenAI API Key na barra lateral antes de iniciar o lote.")
        else:
            raw_bytes = uploaded_file.read()
            rows, load_errors = parse_csv(raw_bytes, scenario_column=scenario_column)

            if load_errors:
                with st.expander(f"⚠️ {len(load_errors)} erro(s) de leitura", expanded=True):
                    for err in load_errors:
                        st.text(f"Linha {err.line}: {err.reason}")

            if not rows:
                st.error("Nenhuma linha válida encontrada no CSV.")
            else:
                runner = BatchRunner(
                    executor_factory=lambda: build_agent_executor(
                        vectorstore=vectorstore,
                        api_key=api_key,
                        search_depth=search_depth,
                    ),
                    max_workers=concurrency,
                )
                st.session_state["batch_runner"] = runner
                st.session_state["batch_results_snapshot"] = []
                set_selected_index(st.session_state, None)
                runner.submit(rows)
                st.rerun()

    # --- Progress polling ---
    runner = st.session_state.get("batch_runner")
    if runner is not None:
        metrics: BatchMetrics = runner.metrics()
        completed_results: list[BatchResult] = runner.get_results()

        # Store snapshot for download even after completion
        st.session_state["batch_results_snapshot"] = completed_results

        is_active = metrics.pending > 0 or metrics.running > 0

        st.progress(metrics.progress_ratio)

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total", metrics.total)
        m2.metric("Concluídas", metrics.done)
        m3.metric("Falhas", metrics.failed)
        m4.metric("Em Execução", metrics.running)
        m5.metric("Tempo Médio (s)", f"{metrics.avg_duration_s:.1f}")

        if is_active:
            time.sleep(0.5)
            st.rerun()

    # --- Results display ---
    results_snapshot: list[BatchResult] = st.session_state.get("batch_results_snapshot", [])

    if results_snapshot:
        if any(
            r.status is RowStatus.FAILED
            and r.error
            and ("429" in r.error or "rate limit" in r.error.lower())
            for r in results_snapshot
        ):
            st.warning(
                "Algumas linhas falharam por rate limit da OpenAI. "
                "Tente novamente com concorrência menor."
            )
        selected_idx = get_selected_index(st.session_state)
        if selected_idx is None:
            _render_results_list(results_snapshot)
        else:
            _render_result_detail(results_snapshot, selected_idx)


def _render_results_list(results_snapshot: list[BatchResult]) -> None:
    """Renderiza a tabela selecionável de resultados e botão de download."""
    st.markdown("### Resultados")
    table_rows = results_to_table_rows(results_snapshot)
    selection_event = st.dataframe(
        table_rows,
        width="stretch",
        hide_index=True,
        selection_mode="single-row",
        on_select="rerun",
    )

    selected_idx = resolve_table_selection_index(table_rows, selection_event)
    if selected_idx is not None:
        set_selected_index(st.session_state, selected_idx)
        st.rerun()

    # --- Download button ---
    csv_bytes = results_to_csv_bytes(results_snapshot)
    st.download_button(
        label="Baixar resultados (CSV)",
        data=csv_bytes,
        file_name="resultados_lote.csv",
        mime="text/csv",
    )


def _render_result_detail(results_snapshot: list[BatchResult], selected_idx: int) -> None:
    """Renderiza apenas a view de detalhe da linha selecionada."""
    result = next((r for r in results_snapshot if r.row.index == selected_idx), None)

    if result is None:
        st.warning(f"Linha #{selected_idx} não encontrada nos resultados.")
        if st.button("← Voltar à lista"):
            set_selected_index(st.session_state, None)
            st.rerun()
        return

    st.markdown(f"### Detalhe do resultado #{result.row.index}")

    if st.button("← Voltar à lista"):
        set_selected_index(st.session_state, None)
        st.rerun()

    metadata = [
        f"- **Índice:** {result.row.index}",
        f"- **Status:** {result.status.name}",
    ]
    if result.duration_s is not None:
        metadata.append(f"- **Duração:** {result.duration_s:.2f}s")

    st.markdown("#### Metadados")
    st.markdown("\n".join(metadata))

    st.markdown("#### Cenário original")
    st.code(result.row.scenario, language="text")

    st.markdown("#### Resultado")

    if result.status is RowStatus.DONE:
        render_agent_markdown(result.output, st.markdown)
    else:
        st.error(f"Erro: {result.error or 'desconhecido'}")
