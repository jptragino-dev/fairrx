"""Etapa de análise: lê os dados brutos e grava os resultados em data/output."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd

from fairrx import relatorio, site
from fairrx.transform import analise, cmed

log = logging.getLogger(__name__)

COLUNAS_SAIDA = [
    "idCompraItem", "dataCompra", "dataResultado", "estado", "municipio", "esfera", "codigoUasg", "nomeUasg",
    "nomeOrgao", "niFornecedor", "nomeFornecedor", "marca", "nomePdm", "descricaoItem",
    "siglaUnidadeFornecimento", "quantidade", "precoUnitario", "principio", "dose_unidade", "forma",
    "teto_unitario_max", "teto_unitario_mediano", "n_apresentacoes", "ref_produto", "ref_laboratorio",
    "ref_apresentacao", "razao_teto", "mediana_mercado", "n_compras_mercado", "razao_mercado", "status", "motivo",
    "confianca",
    "sobrepreco_vs_teto", "excesso_vs_mercado",
]


def analisar(raw: Path, out: Path, dias: int | None = None) -> dict:
    lista = pd.read_csv(raw / "cmed_pmvg.csv", dtype=str, keep_default_na=False)
    compras = pd.read_csv(raw / "compras.csv", dtype=str, keep_default_na=False)
    log.info("Análise: %d apresentações CMED, %d itens comprados", len(lista), len(compras))

    apresentacoes = cmed.preparar(lista)
    tetos = cmed.tabela_de_tetos(apresentacoes)
    resultado = analise.classificar(analise.preparar_compras(compras), tetos)

    out.mkdir(parents=True, exist_ok=True)
    tetos.assign(substancias_cmed=tetos["substancias_cmed"].map("; ".join)).to_csv(
        out / "tetos_cmed.csv", index=False
    )
    resultado[COLUNAS_SAIDA].to_csv(out / "compras_analisadas.csv", index=False)
    indicios = resultado[resultado["status"].isin([analise.ACIMA_DO_TETO, analise.ACIMA_DO_MERCADO])]
    indicios = indicios.sort_values(["status", "excesso_vs_mercado"], ascending=[True, False])
    indicios[COLUNAS_SAIDA].to_csv(out / "indicios.csv", index=False)

    orgaos = analise.ranking(resultado, ["codigoUasg", "nomeUasg", "estado", "municipio", "esfera"])
    orgaos.to_csv(out / "ranking_orgaos.csv", index=False)
    analise.ranking(resultado, ["niFornecedor", "nomeFornecedor"]).to_csv(out / "ranking_fornecedores.csv", index=False)

    numeros = analise.resumo(resultado)
    numeros["gerado_em"] = date.today().isoformat()
    numeros["janela_dias"] = dias
    numeros["origem_cmed"] = lista["arquivo_origem"].iloc[0] if "arquivo_origem" in lista and len(lista) else None
    (out / "resumo.json").write_text(json.dumps(numeros, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "dados.json").write_text(
        json.dumps(site.gerar(resultado, orgaos, numeros), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (out / "RELATORIO.md").write_text(relatorio.gerar(numeros, indicios, orgaos, dias), encoding="utf-8")
    log.info("Análise: %s", numeros)
    return numeros
