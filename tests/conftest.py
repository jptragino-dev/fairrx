"""Dados de exemplo pequenos, montados a partir de linhas reais da CMED e do Compras.gov.br."""

import pandas as pd
import pytest

ALIQUOTAS = ["0%", "12 %", "17 %", "18 %", "20 %", "22 %"]


def linha_cmed(substancia, apresentacao, pf, pmvg, cap="Não", produto="PRODUTO", laboratorio="LAB"):
    """Uma apresentação da lista CMED. pf/pmvg são o preço da embalagem na maior alíquota."""
    linha = {
        "SUBSTÂNCIA": substancia,
        "LABORATÓRIO": laboratorio,
        "CÓDIGO GGREM": "000000000000000",
        "PRODUTO": produto,
        "APRESENTAÇÃO": apresentacao,
        "CAP": cap,
    }
    # alíquotas menores têm preço menor; o teto usado é o da maior alíquota
    for i, aliq in enumerate(ALIQUOTAS):
        fator = 1 - 0.02 * (len(ALIQUOTAS) - 1 - i)
        linha[f"PF {aliq}"] = f"{pf * fator:.2f}".replace(".", ",")
        linha[f"PF {aliq}  ALC"] = "1,00"
        linha[f"PMVG {aliq}"] = f"{pmvg * fator:.2f}".replace(".", ",")
    return linha


@pytest.fixture
def cmed_df():
    return pd.DataFrame(
        [
            # Dipirona 500 mg comprimido: duas marcas, teto unitário 0,10 e 0,20
            linha_cmed("DIPIRONA MONOIDRATADA", "500 MG COM CT BL AL PLAS TRANS X 100", pf=10.0, pmvg=8.0),
            linha_cmed("DIPIRONA SÓDICA", "500 MG COM CT BL AL PLAS TRANS X 10", pf=2.0, pmvg=1.6),
            # Losartana 50 mg no CAP: o teto é o PMVG (0,50), não o PF (1,00)
            linha_cmed("LOSARTANA POTÁSSICA", "50 MG COM REV CT BL AL PLAS TRANS X 30", pf=30.0, pmvg=15.0,
                       cap="Sim"),
            # Dipirona injetável: 500 mg/mL x 2 mL = 1000 mg por ampola, teto 2,00 por ampola
            linha_cmed("DIPIRONA", "500 MG/ML SOL INJ CX 100 AMP VD AMB X 2 ML", pf=200.0, pmvg=160.0),
            # Associação: fica fora
            linha_cmed("DIPIRONA;CAFEÍNA", "500 MG + 50 MG COM CT BL X 20", pf=5.0, pmvg=4.0),
        ]
    ).astype("string")


def item_compra(i, pdm, descricao, sigla, preco, quantidade=100, uasg="1", fornecedor="F1", capacidade=0.0,
                unidade_medida=None):
    return {
        "idCompraItem": f"{i:022d}", "idCompra": "1", "dataCompra": "2026-10-01", "dataResultado": "2026-10-02",
        "forma": "SISRP", "modalidade": "5", "codigoPdm": "1", "nomePdm": pdm, "codigoItemCatalogo": "1",
        "descricaoItem": descricao, "descricaoDetalhadaItem": descricao, "siglaUnidadeFornecimento": sigla,
        "nomeUnidadeFornecimento": sigla, "capacidadeUnidadeFornecimento": str(capacidade),
        "siglaUnidadeMedida": unidade_medida, "quantidade": str(quantidade), "precoUnitario": str(preco),
        "marca": "MARCA", "niFornecedor": fornecedor, "nomeFornecedor": f"Fornecedor {fornecedor}",
        "codigoUasg": uasg, "nomeUasg": f"Órgão {uasg}", "nomeOrgao": f"Órgão {uasg}", "estado": "SP",
        "municipio": "SÃO PAULO", "esfera": "M", "poder": "E", "objetoCompra": "Aquisição de medicamentos",
    }


@pytest.fixture
def compras_df():
    dip = ("DIPIRONA SÓDICA", "DIPIRONA SÓDICA, DOSAGEM: 500 MG", "COMPR")
    itens = [item_compra(i, *dip, preco=0.05, uasg=str(i)) for i in range(1, 7)]  # mercado: 0,05
    itens += [
        item_compra(10, *dip, preco=0.18, uasg="10", fornecedor="F2"),    # 3,6x mercado, dentro do teto
        item_compra(11, *dip, preco=0.30, uasg="11", fornecedor="F3"),    # acima do teto (0,20)
        item_compra(12, *dip, preco=5.00, uasg="12"),                     # preço de caixa: erro de unidade
        item_compra(13, "LOSARTANA POTÁSSICA", "LOSARTANA POTÁSSICA, DOSAGEM: 50 MG", "COMPR", preco=0.60),
        item_compra(14, "DIPIRONA SÓDICA", "DIPIRONA SÓDICA, DOSAGEM: 500 MG/ML, APRESENTAÇÃO: SOLUÇÃO INJETÁVEL",
                    "AM", preco=1.00, capacidade=2.0, unidade_medida="ML"),
        item_compra(15, "DIPIRONA SÓDICA", "DIPIRONA SÓDICA, DOSAGEM: 500 MG/ML, SOLUÇÃO ORAL (GOTAS)", "FR",
                    preco=1.50),
        item_compra(16, "PARACETAMOL", "PARACETAMOL, COMPOSIÇÃO: ASSOCIADO À CODEÍNA, DOSAGEM: 500 MG + 30 MG",
                    "COMPR", preco=0.50),
    ]
    return pd.DataFrame(itens).astype("string")
