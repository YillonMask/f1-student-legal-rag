from __future__ import annotations

from time import perf_counter

import ollama
import streamlit as st

from rag.config import settings
from rag.legal import QueryProfile, infer_query_profile
from rag.vector_store import VectorStoreNotReady, retrieve_context


def init_session_state() -> None:
    if "messages" not in st.session_state:
        st.session_state["messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Hi! I'm your F-1 immigration assistant for Northeastern University students. "
                    "Ask me about CPT, OPT, STEM OPT, I-20, SEVIS, travel, SSN, program extensions, "
                    "on-campus employment, or other F-1 visa topics. "
                    "All answers are grounded in official OGS and USCIS documents."
                ),
            }
        ]
    if "current_search_metric" not in st.session_state:
        st.session_state["current_search_metric"] = None


def render_sources(sources: list[dict]) -> None:
    if not sources:
        return

    with st.expander("Retrieved sources", expanded=False):
        for index, source in enumerate(sources, start=1):
            label = source["source"]
            chunk = source["chunk"]
            distance = source.get("distance")
            page_label = format_page_range(source)
            heading = source.get("section_heading")
            caption = f"{index}. {label} (chunk {chunk})"
            if page_label:
                caption += f" | {page_label}"
            if heading:
                caption += f" | {heading}"
            if source.get("source_name"):
                caption += f" | {source['source_name']}"
            if source.get("authority_level"):
                caption += f" | {source['authority_level']}"
            if source.get("topic"):
                caption += f" | {source['topic']}"
            if distance is not None:
                caption += f" | distance {distance:.4f}"
            st.caption(caption)
            st.write(source["text"])


def render_messages() -> None:
    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if message["role"] == "assistant":
                render_sources(message.get("sources", []))


def build_system_prompt(sources: list[dict], query_profile: QueryProfile) -> str:
    context_blocks = []
    for index, source in enumerate(sources, start=1):
        source_label = f"{source['source']} (chunk {source['chunk']})"
        page_label = format_page_range(source)
        if page_label:
            source_label += f", {page_label}"
        if source.get("section_heading"):
            source_label += f", section: {source['section_heading']}"
        context_blocks.append(
            f"[Source {index}] {source_label}\n{source['text']}"
        )

    joined_context = "\n\n".join(context_blocks)
    assumptions_text = "\n".join(f"- {assumption}" for assumption in query_profile.assumptions)
    if not assumptions_text:
        assumptions_text = "- No additional assumptions were required."
    return (
        "You answer questions for Northeastern University international students using only the "
        "provided retrieved context from local documents. "
        "Topics in scope: F-1 visa status, CPT, OPT, STEM OPT, I-20, SEVIS, travel re-entry, "
        "SSN, program extension, on-campus employment, and related F-1 immigration procedures. "
        "If the question concerns a topic NOT in scope — including but not limited to: federal "
        "taxes, H-1B visas, green cards, lawful permanent residency, US citizenship, F-2 dependent "
        "status, J-1 visas, any non-F-1 visa type, banking, mortgages, stock market investments, "
        "criminal law, asylum, or any non-immigration personal finance topic — you MUST respond "
        "that this topic is outside the scope of this knowledge base and direct the student to the "
        "appropriate professional or authority. Even if the retrieved context contains related "
        "information, do NOT answer questions about out-of-scope topics. "
        "If the answer is not supported by the context, say that you could not find enough "
        "information in the indexed documents. Be precise and cite the relevant source labels "
        "in your answer when possible. Prioritize Northeastern OGS guidance for school process "
        "questions and official federal sources for legal rule questions. Do not give "
        "personalized legal advice, and explicitly mention assumptions when status is inferred.\n\n"
        f"Assumptions:\n{assumptions_text}\n\n"
        f"Retrieved context:\n{joined_context}"
    )


def build_chat_history(
    sources: list[dict],
    prompt: str,
    query_profile: QueryProfile,
) -> list[dict[str, str]]:
    history = [{"role": "system", "content": build_system_prompt(sources, query_profile)}]
    prior_messages = [
        {"role": message["role"], "content": message["content"]}
        for message in st.session_state["messages"]
        if message["role"] in {"user", "assistant"}
    ]
    history.extend(prior_messages[-6:])
    history.append({"role": "user", "content": prompt})
    return history


def format_page_range(source: dict) -> str | None:
    page_start = source.get("page_start")
    page_end = source.get("page_end")
    if not page_start:
        return None
    if page_start == page_end or not page_end:
        return f"page {page_start}"
    return f"pages {page_start}-{page_end}"


def answer_question(prompt: str) -> tuple[str, list[dict], float]:
    started_at = perf_counter()
    query_profile = infer_query_profile(prompt)
    try:
        sources = retrieve_context(
            prompt,
            top_k=settings.retrieval_top_k,
            query_profile=query_profile,
        )
    except VectorStoreNotReady as exc:
        return str(exc), [], perf_counter() - started_at

    if not sources:
        return (
            "I could not find any relevant indexed document chunks for that question. "
            "Add documents to `docs/` and rerun `python ingest.py` if needed.",
            [],
            perf_counter() - started_at,
        )

    response = ollama.chat(
        model=settings.generation_model,
        messages=build_chat_history(sources, prompt, query_profile),
    )
    answer = response["message"]["content"]
    return answer, sources, perf_counter() - started_at


def render_search_metrics() -> None:
    metric = st.session_state.get("current_search_metric")
    st.subheader("Search Times")
    if not metric:
        st.caption("No search yet.")
        return

    st.caption(f"{metric['seconds']:.2f}s")
    st.write(metric["query"])


st.set_page_config(page_title="F-1 Immigration Assistant — Northeastern", page_icon=":mortar_board:", layout="wide")
init_session_state()

prompt = st.chat_input("Ask about CPT, OPT, STEM OPT, travel, I-20, SEVIS, SSN…")

if prompt:
    st.session_state["messages"].append({"role": "user", "content": prompt})
    answer, sources, elapsed_seconds = answer_question(prompt)
    assistant_message = {"role": "assistant", "content": answer, "sources": sources}
    st.session_state["messages"].append(assistant_message)
    st.session_state["current_search_metric"] = {
        "query": prompt,
        "seconds": elapsed_seconds,
    }

with st.sidebar:
    st.header("F-1 Immigration Assistant")
    st.write("**Scope:** F-1 visa, CPT, OPT, STEM OPT, I-20, SEVIS, travel, SSN, program extension, on-campus employment")
    st.write("**Sources:** Northeastern OGS · USCIS · Official immigration guidance")
    st.divider()
    st.write(f"Generation model: `{settings.generation_model}`")
    st.write(f"Embedding model: `{settings.embedding_model}`")
    st.write("Reindex after changing documents with `python ingest.py`.")
    render_search_metrics()

st.title("F-1 Immigration Assistant")
st.caption("Northeastern University · Answers grounded in OGS and USCIS documents · Running locally with Ollama")

render_messages()
