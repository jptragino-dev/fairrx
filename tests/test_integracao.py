"""Testes contra as APIs reais. Não rodam por padrão: `pytest -m integration`.

Servem para descobrir cedo quando o governo muda o formato de alguma fonte.
"""

from datetime import date, timedelta

import pytest

from fairrx.extract import cmed, compras
from fairrx.http import TIMEOUT, criar_sessao

pytestmark = pytest.mark.integration


def test_pagina_da_cmed_tem_planilha_pmvg():
    sessao = criar_sessao()
    html = sessao.get(cmed.PAGINA_CMED, timeout=TIMEOUT).text
    assert "lista_pmvg" in cmed.achar_link_pmvg(html)


def test_api_de_compras_devolve_campos_esperados():
    sessao = criar_sessao()
    catalogo = compras.listar_pdms(sessao)
    assert "DIPIRONA SODICA" in catalogo
    fim = date.today()
    itens = compras.compras_do_pdm(sessao, catalogo["DIPIRONA SODICA"], fim - timedelta(days=60), fim)
    assert itens, "nenhuma compra de dipirona nos últimos 60 dias"
    faltando = set(compras.COLUNAS) - set(itens[0])
    assert not faltando, f"campos sumiram da API: {faltando}"
