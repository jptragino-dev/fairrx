"""Painel do FairRx.

    pip install -e ".[dashboard]"
    streamlit run app/painel.py

Lê os arquivos de resultados/ (atualizados todo mês pelo GitHub Actions).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

PASTA = Path(os.environ.get("FAIRRX_RESULTADOS", Path(__file__).resolve().parents[1] / "resultados"))
ROTULOS = {
    "ACIMA_DO_TETO": "Acima do teto CMED",
    "ACIMA_DO_MERCADO": "3x ou mais acima do mercado",
}

st.set_page_config(page_title="FairRx", page_icon="💊", layout="wide")


@st.cache_data
def carregar(pasta: Path):
    resumo = json.loads((pasta / "resumo.json").read_text(encoding="utf-8"))
    indicios = pd.read_csv(pasta / "indicios.csv", dtype={"codigoUasg": str, "niFornecedor": str})
    orgaos = pd.read_csv(pasta / "ranking_orgaos.csv", dtype={"codigoUasg": str})
    return resumo, indicios, orgaos


def brl(valor: float) -> str:
    return f"R$ {valor:,.0f}".replace(",", ".")


st.title("💊 FairRx")
st.caption("Indícios de sobrepreço em compras públicas de medicamentos: Compras.gov.br × teto da CMED")

if not (PASTA / "resumo.json").exists():
    st.warning("Ainda não há resultados. Rode `fairrx tudo` e copie data/output para resultados/.")
    st.stop()

resumo, indicios, orgaos = carregar(PASTA)
st.info(
    "Os casos listados são **indícios automáticos**, não acusações. Confira o processo de compra antes de "
    "qualquer conclusão: a unidade pode estar cadastrada errada ou o item pode ter características especiais."
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Itens analisados", f"{resumo['itens_analisados']:,}".replace(",", "."))
c2.metric("Preço pago / teto (mediana)", f"{(resumo['razao_mediana_preco_teto'] or 0) * 100:.1f}%")
c3.metric("Acima do teto CMED", resumo["por_status"].get("ACIMA_DO_TETO", 0))
c4.metric("Excesso vs. mercado", brl(resumo["excesso_vs_mercado_total"]))

st.sidebar.header("Filtros")
tipos = st.sidebar.multiselect("Tipo de indício", list(ROTULOS), default=list(ROTULOS), format_func=ROTULOS.get)
ufs = st.sidebar.multiselect("UF", sorted(indicios["estado"].dropna().unique()))
remedios = st.sidebar.multiselect("Medicamento", sorted(indicios["principio"].dropna().unique()))
so_alta = st.sidebar.checkbox("Só casamentos de confiança ALTA com a CMED")

filtro = indicios["status"].isin(tipos)
if ufs:
    filtro &= indicios["estado"].isin(ufs)
if remedios:
    filtro &= indicios["principio"].isin(remedios)
if so_alta:
    filtro &= indicios["confianca"].eq("ALTA")
vis = indicios[filtro]

aba1, aba2, aba3 = st.tabs(["Indícios", "Órgãos", "Por medicamento"])

with aba1:
    st.subheader(f"{len(vis)} itens com indício")
    st.dataframe(
        vis[[
            "dataCompra", "estado", "nomeUasg", "nomeFornecedor", "descricaoItem", "siglaUnidadeFornecimento",
            "quantidade", "precoUnitario", "teto_unitario_max", "mediana_mercado", "razao_mercado", "status",
            "confianca", "excesso_vs_mercado",
        ]].rename(columns={
            "dataCompra": "Data", "estado": "UF", "nomeUasg": "Órgão", "nomeFornecedor": "Fornecedor",
            "descricaoItem": "Item", "siglaUnidadeFornecimento": "Un.", "quantidade": "Qtd.",
            "precoUnitario": "Pago/un.", "teto_unitario_max": "Teto/un.", "mediana_mercado": "Mediana/un.",
            "razao_mercado": "Vezes o mercado", "status": "Indício", "confianca": "Confiança CMED",
            "excesso_vs_mercado": "Excesso (R$)",
        }),
        hide_index=True,
        width="stretch",
    )

with aba2:
    st.subheader("Órgãos com mais indícios")
    st.caption("Vários itens com indício no mesmo órgão formam um padrão; um caso isolado pode ser erro de cadastro.")
    st.bar_chart(orgaos.head(15).set_index("nomeUasg")["excesso_vs_mercado"], horizontal=True)
    st.dataframe(orgaos, hide_index=True, width="stretch")

with aba3:
    st.subheader("Excesso estimado por medicamento")
    por_remedio = vis.groupby("principio")["excesso_vs_mercado"].sum().sort_values(ascending=False)
    st.bar_chart(por_remedio, horizontal=True)

st.caption(f"Lista CMED: {resumo.get('origem_cmed')} · Fonte das compras: API de dados abertos do Compras.gov.br")
