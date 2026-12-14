import pytest

from fairrx.transform import cmed


def test_teto_unitario_usa_pmvg_so_para_cap(cmed_df):
    ap = cmed.preparar(cmed_df).set_index("apresentacao")
    losartana = ap.loc["50 MG COM REV CT BL AL PLAS TRANS X 30"]
    assert losartana["cap"]
    assert losartana["teto_unitario"] == pytest.approx(15.0 / 30)
    dipirona = ap.loc["500 MG COM CT BL AL PLAS TRANS X 100"]
    assert not dipirona["cap"]
    assert dipirona["teto_unitario"] == pytest.approx(10.0 / 100)  # PF, na maior alíquota


def test_injetavel_vira_dose_por_ampola(cmed_df):
    ap = cmed.preparar(cmed_df).set_index("apresentacao")
    amp = ap.loc["500 MG/ML SOL INJ CX 100 AMP VD AMB X 2 ML"]
    assert amp["dose_unidade"] == "1000MG"
    assert amp["unidades"] == 100
    assert amp["teto_unitario"] == pytest.approx(2.0)


def test_tabela_de_tetos_agrupa_e_guarda_o_maior(cmed_df):
    tetos = cmed.tabela_de_tetos(cmed.preparar(cmed_df))
    dip = tetos[(tetos.principio == "DIPIRONA") & (tetos.dose_unidade == "500MG")].iloc[0]
    assert dip["n_apresentacoes"] == 2
    assert dip["teto_unitario_max"] == pytest.approx(0.20)
    assert dip["teto_unitario_mediano"] == pytest.approx(0.15)
    assert dip["ref_apresentacao"] == "500 MG COM CT BL AL PLAS TRANS X 10"
    assert set(dip["substancias_cmed"]) == {"DIPIRONA MONOIDRATADA", "DIPIRONA SODICA"}
    assert not tetos["principio"].str.contains("CAFEINA").any()  # associação fica de fora


def test_falha_sem_colunas_de_preco(cmed_df):
    with pytest.raises(ValueError):
        cmed.preparar(cmed_df.drop(columns=[c for c in cmed_df.columns if c.startswith("PMVG")]))
