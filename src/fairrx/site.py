"""Dados resumidos para o site (GitHub Pages).

O site é estático: um HTML que lê `dados.json`. Aqui geramos esse JSON com o mínimo
necessário (distribuição de preços por medicamento, indícios e órgãos), para a página
carregar rápido sem precisar das 10 mil linhas de compras.
"""

from __future__ import annotations

import pandas as pd

from fairrx.transform import analise
from fairrx.transform import normalizacao as nz

FORMAS = {
    nz.SOLIDO_ORAL: "comprimido/cápsula",
    nz.SOLIDO_ORAL_LM: "comprimido de liberação prolongada",
    nz.INJETAVEL: "ampola/frasco-ampola",
}
MIN_COMPRAS = 10


def _dose(chave: str) -> str:
    """'500MG' -> '500 mg'; '0.025MG' -> '25 mcg'; '1000MG' -> '1 g'."""
    if chave.endswith("UI"):
        return f"{float(chave[:-2]):g} UI"
    mg = float(chave.removesuffix("MG"))
    if mg < 1:
        return f"{mg * 1000:g} mcg"
    if mg >= 1000 and mg % 1000 == 0:
        return f"{mg / 1000:g} g"
    return f"{mg:g} mg".replace(".", ",")


def _rotulo(principio: str, dose: str, forma: str) -> str:
    return f"{principio.capitalize()} {_dose(dose)}, {FORMAS.get(forma, forma)}"


def _r(x: float | None, casas: int = 4) -> float | None:
    return None if x is None or pd.isna(x) else round(float(x), casas)


def gerar(resultado: pd.DataFrame, orgaos: pd.DataFrame, resumo: dict) -> dict:
    base = resultado[
        resultado["teto_unitario_max"].notna()
        & resultado["precoUnitario"].gt(0)
        & resultado["status"].ne(analise.ERRO_DE_UNIDADE)  # preço de caixa distorceria a régua
    ]
    medicamentos = []
    for (principio, dose, forma), g in base.groupby(["principio", "dose_unidade", "forma"]):
        if len(g) < MIN_COMPRAS:
            continue
        p = g["precoUnitario"]
        destaque = g[g["status"].isin([analise.ACIMA_DO_TETO, analise.ACIMA_DO_MERCADO])]
        medicamentos.append({
            "id": f"{principio}|{dose}|{forma}",
            "nome": _rotulo(principio, dose, forma),
            "compras": int(len(g)),
            "p10": _r(p.quantile(0.10)), "p25": _r(p.quantile(0.25)), "mediana": _r(p.median()),
            "p75": _r(p.quantile(0.75)), "p90": _r(p.quantile(0.90)),
            "teto": _r(g["teto_unitario_max"].iloc[0]),
            "indicios": [
                {"preco": _r(r.precoUnitario), "orgao": r.nomeUasg, "uf": r.estado, "status": r.status}
                for r in destaque.sort_values("precoUnitario", ascending=False).head(25).itertuples()
            ],
        })
    medicamentos.sort(key=lambda m: -m["compras"])

    ind = resultado[resultado["status"].isin([analise.ACIMA_DO_TETO, analise.ACIMA_DO_MERCADO])]
    indicios = [
        {
            "data": str(r.dataCompra)[:10], "uf": r.estado, "orgao": r.nomeUasg, "fornecedor": r.nomeFornecedor,
            "item": _rotulo(r.principio, r.dose_unidade, r.forma), "quantidade": _r(r.quantidade, 0),
            "preco": _r(r.precoUnitario), "mediana": _r(r.mediana_mercado), "teto": _r(r.teto_unitario_max),
            "vezes": _r(r.razao_mercado, 1), "status": r.status, "excesso": _r(r.excesso_vs_mercado, 2),
            "confianca": r.confianca if isinstance(r.confianca, str) else None,
        }
        for r in ind.sort_values("excesso_vs_mercado", ascending=False).itertuples()
    ]
    top_orgaos = [
        {"orgao": r.nomeUasg, "uf": r.estado, "itens": int(r.itens_analisados), "com_indicio": int(r.itens_com_indicio),
         "excesso": _r(r.excesso_vs_mercado, 2)}
        for r in orgaos.head(12).itertuples()
    ]
    return {"resumo": resumo, "medicamentos": medicamentos, "indicios": indicios, "orgaos": top_orgaos}
