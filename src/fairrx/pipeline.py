"""Etapa de análise: lê os dados brutos e grava os resultados em data/output."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from fairrx.transform import analise, cmed

log = logging.getLogger(__name__)

COLUNAS_SAIDA = [
    "idCompraItem", "dataCompra", "dataResultado", "estado", "municipio", "esfera", "codigoUasg", "nomeUasg",
    "nomeOrgao", "niFornecedor", "nomeFornecedor", "marca", "nomePdm", "descricaoItem",
    "siglaUnidadeFornecimento", "quantidade", "precoUnitario", "principio", "dose_unidade", "forma",
    "teto_unitario_max", "teto_unitario_mediano", "n_apresentacoes", "ref_produto", "ref_laboratorio",
    "ref_apresentacao", "razao_teto", "status", "confianca", "sobrepreco_estimado", "mediana_mercado",
    "n_compras_mercado", "razao_mercado",
]


def analisar(raw: Path, out: Path) -> dict:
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
    indicios = resultado[resultado["status"].eq(analise.ACIMA_DO_TETO)].sort_values(
        "sobrepreco_estimado", ascending=False
    )
    indicios[COLUNAS_SAIDA].to_csv(out / "indicios.csv", index=False)

    numeros = analise.resumo(resultado)
    numeros["origem_cmed"] = lista["arquivo_origem"].iloc[0] if "arquivo_origem" in lista and len(lista) else None
    (out / "resumo.json").write_text(json.dumps(numeros, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Análise: %s", numeros)
    return numeros
