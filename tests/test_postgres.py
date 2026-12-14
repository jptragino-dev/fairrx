"""Carga no PostgreSQL. Roda só quando FAIRRX_TEST_DB_URL aponta para um banco de teste (o CI sobe um)."""

import os

import pytest
from sqlalchemy import create_engine, text

from fairrx import pipeline
from fairrx.load import postgres

URL = os.environ.get("FAIRRX_TEST_DB_URL")
pytestmark = pytest.mark.skipif(not URL, reason="FAIRRX_TEST_DB_URL não definida")


def test_carga_e_visoes(tmp_path, cmed_df, compras_df):
    raw, out = tmp_path / "raw", tmp_path / "output"
    raw.mkdir()
    cmed_df.to_csv(raw / "cmed_pmvg.csv", index=False)
    compras_df.to_csv(raw / "compras.csv", index=False)
    pipeline.analisar(raw, out)

    postgres.carregar(out, URL)
    postgres.carregar(out, URL)  # rodar duas vezes não duplica nada

    with create_engine(URL).connect() as con:
        assert con.execute(text("select count(*) from fairrx.compras_analisadas")).scalar() == len(compras_df)
        tipos = dict(con.execute(text(
            "select column_name, data_type from information_schema.columns "
            "where table_schema='fairrx' and table_name='compras_analisadas'"
        )).all())
        assert tipos["id_compra_item"] == "text"  # identificador com 22 dígitos não cabe em BIGINT
        indicios = con.execute(text("select status from fairrx.vw_indicios")).scalars().all()
        assert indicios[0] == "ACIMA_DO_TETO"  # a visão põe os casos mais graves primeiro
        assert con.execute(text("select count(*) from fairrx.vw_por_estado")).scalar() == 1
