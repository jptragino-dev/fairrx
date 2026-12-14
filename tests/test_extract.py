from datetime import date

import pandas as pd
import pytest

from fairrx.extract import cmed, compras


class RespostaFalsa:
    def __init__(self, json=None, text=""):
        self._json, self.text = json, text

    def raise_for_status(self):
        pass

    def json(self):
        return self._json


class SessaoFalsa:
    """Simula a API paginada do Compras.gov.br sem acessar a internet."""

    def __init__(self, paginas):
        self.paginas, self.chamadas = paginas, []

    def get(self, url, params=None, timeout=None):
        self.chamadas.append((url, dict(params or {})))
        pagina = params["pagina"]
        return RespostaFalsa(
            {"resultado": self.paginas[pagina - 1], "paginasRestantes": len(self.paginas) - pagina}
        )


def test_achar_link_pmvg_pega_o_mais_recente():
    html = (
        '<a href="/anvisa/x/arquivos/lista_pmvg_20261109_1.xlsx/@@download/file">nov</a>'
        '<a href="/anvisa/x/arquivos/lista_pmc_20261209_2.xlsx/@@download/file">pmc</a>'
        '<a href="/anvisa/x/arquivos/lista_pmvg_20261209_2.xlsx/@@download/file">dez</a>'
    )
    assert cmed.achar_link_pmvg(html) == "https://www.gov.br/anvisa/x/arquivos/lista_pmvg_20261209_2.xlsx/@@download/file"


def test_achar_link_pmvg_sem_planilha():
    with pytest.raises(RuntimeError):
        cmed.achar_link_pmvg("<html>nada aqui</html>")


def test_paginacao_e_filtro_de_data():
    paginas = [
        [{"idCompraItem": "1", "dataCompra": "2026-10-01"}, {"idCompraItem": "2", "dataCompra": "2025-01-01"}],
        [{"idCompraItem": "3", "dataCompra": "2026-11-30T00:00:00"}],
    ]
    sessao = SessaoFalsa(paginas)
    itens = compras.compras_do_pdm(sessao, 17708, date(2026, 6, 1), date(2026, 12, 1))
    assert [i["idCompraItem"] for i in itens] == ["1", "3"]  # o de 2025 fica fora
    assert len(sessao.chamadas) == 2
    assert sessao.chamadas[0][1]["codigo"] == 17708
    assert "dataCompraInicio" not in sessao.chamadas[0][1]  # o filtro de data é local, não da API


def test_resolver_pdms_ignora_acento_e_avisa_desconhecidos(caplog):
    catalogo = {"DIPIRONA SODICA": 17708, "LOSARTANA POTASSICA": 8922}
    achados = compras.resolver_pdms(["Dipirona Sódica", "REMEDIO INVENTADO"], catalogo)
    assert achados == {"Dipirona Sódica": 17708}
    assert "REMEDIO INVENTADO" in caplog.text


def test_ler_planilha_acha_o_cabecalho(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.title = "Cabeçalho"
    ws = wb.create_sheet("Lista PMVG")
    ws.append(["SUBSTÂNCIA", "APRESENTAÇÃO", "PF 0%"])
    ws.append(["DIPIRONA", "500 MG COM CT X 10", "1,00"])
    ws.append(["LOSARTANA", "50 MG COM CT X 30"])  # linha mais curta que o cabeçalho
    arquivo = tmp_path / "lista.xlsx"
    wb.save(arquivo)
    df = cmed.ler_planilha(arquivo.read_bytes())
    assert list(df.columns) == ["SUBSTÂNCIA", "APRESENTAÇÃO", "PF 0%"]
    assert len(df) == 2
    assert pd.isna(df.loc[1, "PF 0%"])
