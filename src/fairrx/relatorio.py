"""Gera um relatório em Markdown com os principais números e indícios.

O relatório fica em resultados/RELATORIO.md e é atualizado a cada execução
mensal, então quem abre o repositório no GitHub já vê o resultado mais recente.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

AVISO = (
    "> **Atenção:** os casos abaixo são **indícios** gerados automaticamente, não acusações. "
    "Antes de qualquer conclusão, confira o processo de compra (edital, ata, nota fiscal): "
    "a unidade pode ter sido cadastrada errada, o item pode ter características especiais, "
    "ou o casamento com a CMED pode não ser exato."
)


def _brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(valor: float) -> str:
    return f"{valor * 100:.1f}%".replace(".", ",")


def _tabela(df: pd.DataFrame) -> str:
    cab = "| " + " | ".join(df.columns) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    linhas = ["| " + " | ".join(str(v).replace("|", "/") for v in linha) + " |" for linha in df.itertuples(index=False)]
    return "\n".join([cab, sep, *linhas])


def gerar(resumo: dict, indicios: pd.DataFrame, orgaos: pd.DataFrame, dias: int | None = None) -> str:
    st = resumo["por_status"]
    partes = [
        "# FairRx: relatório de indícios",
        f"Gerado em {date.today():%d/%m/%Y} a partir da lista CMED `{resumo.get('origem_cmed')}`"
        + (f" e das compras dos últimos {dias} dias." if dias else "."),
        AVISO,
        "## Números gerais",
        _tabela(pd.DataFrame(
            [
                ("Itens de compra analisados", f"{resumo['itens_analisados']:,}".replace(",", ".")),
                ("Valor total comprado (como informado)", _brl(resumo["valor_total_comprado"])),
                ("Itens com referência na CMED", f"{_pct(resumo['taxa_de_casamento'])} do total"),
                ("Preço pago / teto CMED (mediana)", _pct(resumo["razao_mediana_preco_teto"] or 0)),
                ("Itens acima do teto legal", st.get("ACIMA_DO_TETO", 0)),
                ("Itens 3x ou mais acima do mercado", st.get("ACIMA_DO_MERCADO", 0)),
                ("Prováveis erros de unidade (preço de caixa)", st.get("PROVAVEL_ERRO_DE_UNIDADE", 0)),
                ("Sobrepreço estimado vs. teto", _brl(resumo["sobrepreco_vs_teto_total"])),
                ("Excesso estimado vs. mediana do mercado", _brl(resumo["excesso_vs_mercado_total"])),
            ],
            columns=["Indicador", "Valor"],
        )),
        "O teto da CMED é alto: na mediana, os órgãos pagam só "
        f"{_pct(resumo['razao_mediana_preco_teto'] or 0)} dele. Por isso o FairRx usa dois sinais: "
        "o teto legal (ultrapassá-lo é irregular) e a mediana do que outros órgãos pagaram pelo mesmo "
        "produto (pagar 3x mais não é ilegal, mas merece explicação).",
    ]

    acima_teto = indicios[indicios["status"].eq("ACIMA_DO_TETO")].sort_values("sobrepreco_vs_teto", ascending=False)
    if len(acima_teto):
        partes += ["## Compras acima do teto legal da CMED", _tabela(_formatar(acima_teto.head(15), teto=True))]

    mercado = indicios[indicios["status"].eq("ACIMA_DO_MERCADO")].sort_values("excesso_vs_mercado", ascending=False)
    if len(mercado):
        partes += ["## Maiores diferenças em relação ao mercado", _tabela(_formatar(mercado.head(20), teto=False))]

    if len(orgaos):
        top = orgaos.head(10).assign(
            excesso_vs_mercado=lambda d: d["excesso_vs_mercado"].map(_brl),
            percentual_itens_com_indicio=lambda d: d["percentual_itens_com_indicio"].map(_pct),
        )[["nomeUasg", "estado", "itens_analisados", "itens_com_indicio", "percentual_itens_com_indicio",
           "excesso_vs_mercado"]]
        top.columns = ["Órgão", "UF", "Itens analisados", "Com indício", "% com indício", "Excesso vs. mercado"]
        partes += [
            "## Órgãos com mais indícios",
            "Um caso isolado pode ser erro de cadastro; vários itens com indício no mesmo órgão formam um padrão.",
            _tabela(top),
        ]

    motivos = resumo.get("sem_referencia_por_motivo", {})
    if motivos:
        partes += [
            "## O que ficou de fora",
            "Itens sem referência confiável na CMED não são avaliados contra o teto:",
            _tabela(pd.DataFrame(sorted(motivos.items(), key=lambda kv: -kv[1]), columns=["Motivo", "Itens"])),
        ]
    return "\n\n".join(partes) + "\n"


def _formatar(df: pd.DataFrame, teto: bool) -> pd.DataFrame:
    saida = pd.DataFrame({
        "Data": df["dataCompra"].astype(str).str[:10],
        "Órgão": df["nomeUasg"],
        "UF": df["estado"],
        "Item": df["descricaoItem"].astype(str).str.slice(0, 60),
        "Un.": df["siglaUnidadeFornecimento"],
        "Qtd.": df["quantidade"].map(lambda q: f"{q:,.0f}".replace(",", ".")),
        "Pago/un.": df["precoUnitario"].map(_brl),
    })
    if teto:
        saida["Teto/un."] = df["teto_unitario_max"].map(_brl)
        saida["Sobrepreço"] = df["sobrepreco_vs_teto"].map(_brl)
    else:
        saida["Mediana/un."] = df["mediana_mercado"].map(_brl)
        saida["Vezes"] = df["razao_mercado"].map(lambda r: f"{r:.1f}x".replace(".", ","))
        saida["Excesso"] = df["excesso_vs_mercado"].map(_brl)
    saida["Confiança CMED"] = df["confianca"].fillna("sem CMED")
    return saida
