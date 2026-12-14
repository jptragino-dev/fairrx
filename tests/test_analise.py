import pytest

from fairrx.transform import analise, cmed


@pytest.fixture
def resultado(cmed_df, compras_df):
    tetos = cmed.tabela_de_tetos(cmed.preparar(cmed_df))
    return analise.classificar(analise.preparar_compras(compras_df), tetos).set_index("idCompraItem")


def _item(resultado, numero):
    return resultado.loc[f"{numero:022d}"]


def test_compra_normal_fica_dentro_do_teto(resultado):
    item = _item(resultado, 1)
    assert item["status"] == analise.DENTRO_DO_TETO
    assert item["razao_teto"] == pytest.approx(0.25)
    assert item["confianca"] == "ALTA"  # "DIPIRONA SÓDICA" existe com o mesmo sal na CMED


def test_acima_do_mercado_mas_dentro_do_teto(resultado):
    item = _item(resultado, 10)
    assert item["status"] == analise.ACIMA_DO_MERCADO
    assert item["mediana_mercado"] == pytest.approx(0.05)
    assert item["excesso_vs_mercado"] == pytest.approx((0.18 - 0.05) * 100)
    assert item["sobrepreco_vs_teto"] == 0


def test_acima_do_teto(resultado):
    item = _item(resultado, 11)
    assert item["status"] == analise.ACIMA_DO_TETO
    assert item["sobrepreco_vs_teto"] == pytest.approx((0.30 - 0.20) * 100)


def test_preco_de_caixa_vira_erro_de_unidade(resultado):
    assert _item(resultado, 12)["status"] == analise.ERRO_DE_UNIDADE


def test_cap_usa_pmvg(resultado):
    item = _item(resultado, 13)  # teto PMVG 0,50; pagou 0,60
    assert item["status"] == analise.ACIMA_DO_TETO
    assert item["confianca"] == "ALTA"


def test_injetavel_compara_por_ampola(resultado):
    item = _item(resultado, 14)
    assert item["dose_unidade"] == "1000MG"
    assert item["status"] == analise.DENTRO_DO_TETO
    assert item["confianca"] == "MEDIA"


def test_itens_sem_referencia_explicam_o_motivo(resultado):
    assert _item(resultado, 15)["status"] == analise.SEM_REFERENCIA
    assert "fora do escopo" in _item(resultado, 15)["motivo"]
    assert "associação" in _item(resultado, 16)["motivo"]


def test_resumo_e_ranking(resultado):
    numeros = analise.resumo(resultado.reset_index())
    assert numeros["itens_analisados"] == 13
    assert numeros["por_status"][analise.ACIMA_DO_TETO] == 2
    rk = analise.ranking(resultado.reset_index(), ["codigoUasg"])
    assert set(rk["codigoUasg"]) == {"1", "10", "11"}  # item 13 é do órgão "1"
