import json

import pandas as pd
import pytest

from fairrx import pipeline
from fairrx.load.postgres import snake_case


def test_pipeline_de_ponta_a_ponta(tmp_path, cmed_df, compras_df):
    raw, out = tmp_path / "raw", tmp_path / "output"
    raw.mkdir()
    cmed_df.assign(arquivo_origem="lista_pmvg_teste.xlsx").to_csv(raw / "cmed_pmvg.csv", index=False)
    compras_df.to_csv(raw / "compras.csv", index=False)

    numeros = pipeline.analisar(raw, out)

    for arquivo in ["compras_analisadas.csv", "indicios.csv", "tetos_cmed.csv", "ranking_orgaos.csv",
                    "ranking_fornecedores.csv", "resumo.json", "RELATORIO.md"]:
        assert (out / arquivo).exists(), arquivo
    indicios = pd.read_csv(out / "indicios.csv")
    assert list(indicios["status"].unique()) == ["ACIMA_DO_MERCADO", "ACIMA_DO_TETO"]
    assert json.loads((out / "resumo.json").read_text())["origem_cmed"] == "lista_pmvg_teste.xlsx"
    assert numeros["itens_analisados"] == len(compras_df)
    relatorio = (out / "RELATORIO.md").read_text()
    assert "Compras acima do teto legal" in relatorio
    assert "indícios" in relatorio


def test_snake_case():
    assert snake_case("precoUnitario") == "preco_unitario"
    assert snake_case("siglaUnidadeFornecimento") == "sigla_unidade_fornecimento"
    assert snake_case("razao_teto") == "razao_teto"


def test_painel_abre_sem_erros(tmp_path, cmed_df, compras_df, monkeypatch):
    testing = pytest.importorskip("streamlit.testing.v1")
    raw, out = tmp_path / "raw", tmp_path / "resultados"
    raw.mkdir()
    cmed_df.to_csv(raw / "cmed_pmvg.csv", index=False)
    compras_df.to_csv(raw / "compras.csv", index=False)
    pipeline.analisar(raw, out)
    monkeypatch.setenv("FAIRRX_RESULTADOS", str(out))
    app = testing.AppTest.from_file("../app/painel.py", default_timeout=60).run()
    assert not app.exception
    assert app.subheader[0].value == "3 itens com indício"  # itens 10, 11 e 13 da fixture
