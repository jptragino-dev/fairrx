"""Carga dos resultados no PostgreSQL.

Cada execução substitui as tabelas (estratégia "full refresh"): os dados são
recalculados do zero a cada mês, então não há histórico para mesclar. Para
manter histórico, o próximo passo seria uma coluna `execucao_em` com carga
incremental.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

log = logging.getLogger(__name__)

SCHEMA = "fairrx"
TABELAS = {
    "compras_analisadas": "compras_analisadas.csv",
    "tetos_cmed": "tetos_cmed.csv",
    "ranking_orgaos": "ranking_orgaos.csv",
    "ranking_fornecedores": "ranking_fornecedores.csv",
}
# Identificadores ficam como texto: têm zeros à esquerda ou passam do limite do BIGINT
COLUNAS_TEXTO = {"idCompraItem": str, "codigoUasg": str, "niFornecedor": str, "ref_ggrem": str}
VIEWS = Path(__file__).with_name("views.sql")


def snake_case(nome: str) -> str:
    """precoUnitario -> preco_unitario (padrão de nomes no banco)."""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", nome).lower()


def carregar(pasta: Path, url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as con:
        con.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        con.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        for tabela, arquivo in TABELAS.items():
            df = pd.read_csv(pasta / arquivo, dtype=COLUNAS_TEXTO)
            df.columns = [snake_case(c) for c in df.columns]
            # 1000 linhas x ~35 colunas fica abaixo do limite de 65.535 parâmetros por comando do PostgreSQL
            df.to_sql(tabela, con, schema=SCHEMA, index=False, chunksize=1000, method="multi")
            log.info("Banco: %s.%s com %d linhas", SCHEMA, tabela, len(df))
        con.execute(text(VIEWS.read_text(encoding="utf-8")))
    log.info("Banco: visões criadas")
