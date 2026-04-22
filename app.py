from __future__ import annotations

import streamlit as st

from src.job_matcher.auto_apply import AutoApplyService
from src.job_matcher.service import JobMatchService


st.set_page_config(
    page_title="MatchCV AI",
    page_icon=":briefcase:",
    layout="wide",
)


def render_match_card(index: int, match: dict) -> None:
    job = match["job"]
    with st.container(border=True):
        st.subheader(f"{index}. {job['title']}")
        st.caption(f"{job['company_name']} | {job['candidate_required_location']} | {job['job_type'] or 'tipo nao informado'}")
        st.metric("Compatibilidade", f"{match['score']}%")
        st.write(match["reason"])

        tags = []
        if job.get("source"):
            tags.append(f"Fonte: {job['source']}")
        if job.get("search_relevance") is not None:
            tags.append(f"Relevancia da busca: {job['search_relevance']}")
        if job["category"]:
            tags.append(job["category"])
        if job["salary"]:
            tags.append(job["salary"])
        if job["publication_date"]:
            tags.append(str(job["publication_date"])[:10])
        if tags:
            st.write(" | ".join(tags))

        auto_apply_label = "suportado" if job.get("auto_apply_supported") else "nao suportado"
        st.write(f"Candidatura automatica: {auto_apply_label}")

        st.markdown(f"[Abrir vaga]({job['url']})")

        with st.expander("Resumo da descricao"):
            st.write(job["description_preview"])


def main() -> None:
    st.title("MatchCV AI")
    st.write("Envie seu curriculo ou cole o texto para encontrar vagas que combinam com seu perfil.")

    service = JobMatchService()
    auto_apply_service = AutoApplyService()

    if "matches" not in st.session_state:
        st.session_state.matches = []

    with st.sidebar:
        st.header("Busca")
        search_terms = st.text_input(
            "Cargo ou palavras-chave",
            value="devops",
            help="Ex.: devops, software engineer, python developer, backend, support, data analyst",
        )
        limit = st.slider("Quantidade maxima de vagas", min_value=5, max_value=50, value=service.config.max_jobs, step=5)
        use_ai = st.toggle("Usar explicacao com IA", value=service.ai_enabled, disabled=not service.ai_available)
        if not service.ai_available:
            st.caption("ChatGPT Plus nao libera a API local automaticamente. Configure OPENAI_API_KEY no .env para habilitar analise com IA.")

        st.divider()
        st.header("Automacao")
        resume_file_path = st.text_input(
            "Caminho do curriculo para envio",
            value="",
            help="Ex.: D:\\Pessoal\\Curriculo\\cv.pdf",
        )
        profile_path = st.text_input(
            "Caminho do perfil do candidato",
            value=service.config.candidate_profile_path,
            help="Use candidate_profile.json com seus dados pessoais",
        )

    uploaded_file = st.file_uploader("Curriculo em PDF ou TXT", type=["pdf", "txt", "md"])
    resume_text = st.text_area(
        "Ou cole o texto do curriculo",
        height=240,
        placeholder="Cole aqui o conteudo do seu curriculo...",
    )

    if st.button("Buscar vagas compatíveis", type="primary"):
        if not uploaded_file and not resume_text.strip():
            st.warning("Envie um arquivo ou cole o texto do curriculo para continuar.")
            st.stop()

        try:
            with st.spinner("Analisando curriculo e pesquisando vagas..."):
                st.session_state.matches = service.find_matches(
                    resume_file=uploaded_file,
                    resume_text=resume_text,
                    search_terms=search_terms,
                    limit=limit,
                    use_ai=use_ai,
                )
        except Exception as exc:
            st.error(f"Nao foi possivel concluir a busca agora: {exc}")
            st.stop()

    matches = st.session_state.matches
    if not matches:
        st.info("Nenhuma vaga relevante encontrada ainda. Tente termos como `software engineer`, `devops`, `python`, `backend`, `support` ou `data analyst`.")
        return

    top_score = matches[0]["score"]
    avg_score = round(sum(item["score"] for item in matches) / len(matches), 1)

    col1, col2, col3 = st.columns(3)
    col1.metric("Vagas ranqueadas", len(matches))
    col2.metric("Melhor score", f"{top_score}%")
    col3.metric("Score medio", f"{avg_score}%")

    for index, match in enumerate(matches, start=1):
        render_match_card(index, match)

    supported_matches = [item for item in matches if item["job"].get("auto_apply_supported")]
    st.divider()
    st.subheader("Candidatura automatica")
    st.write(f"Vagas suportadas para envio automatico: {len(supported_matches)} de {len(matches)}.")

    if not supported_matches:
        st.warning("Nenhuma vaga encontrada com suporte automatico nesta rodada.")
        return

    selected_titles = st.multiselect(
        "Escolha as vagas para candidatura automatica",
        options=[f"{item['job']['company_name']} - {item['job']['title']}" for item in supported_matches],
        default=[f"{item['job']['company_name']} - {item['job']['title']}" for item in supported_matches[:3]],
    )

    if st.button("Candidatar automaticamente nas vagas selecionadas"):
        if not resume_file_path.strip():
            st.error("Informe o caminho local do curriculo em PDF para anexar nas candidaturas.")
            st.stop()

        selected_jobs = [
            item
            for item in supported_matches
            if f"{item['job']['company_name']} - {item['job']['title']}" in selected_titles
        ]
        if not selected_jobs:
            st.warning("Selecione ao menos uma vaga suportada.")
            st.stop()

        try:
            with st.spinner("Preenchendo formularios e enviando candidaturas..."):
                application_results = auto_apply_service.apply_to_jobs(
                    jobs=selected_jobs,
                    resume_path=resume_file_path,
                    profile_path=profile_path,
                )
        except Exception as exc:
            st.error(f"Falha na automacao: {exc}")
            st.stop()

        for result in application_results:
            detail = result.get("detail", "")
            if result["status"] == "enviado":
                st.success(f"{result['company_name']} - {result['title']}: enviado")
            else:
                st.error(f"{result['company_name']} - {result['title']}: {detail or 'falhou'}")


if __name__ == "__main__":
    main()
