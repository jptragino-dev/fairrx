"""Extração da lista de preços da CMED (Anvisa) com o PMVG.

A CMED publica todo mês uma planilha "Lista PMVG" com o Preço Fábrica (PF) e o
Preço Máximo de Venda ao Governo (PMVG) de cada apresentação de medicamento, para
cada alíquota de ICMS. O nome do arquivo muda a cada publicação, então primeiro
lemos a página oficial e pegamos o link mais recente.
"""

from __future__ import annotations

import io
import logging
import re
from pathlib import Path

import openpyxl
import pandas as pd
import requests

from fairrx.http import TIMEOUT, criar_sessao

log = logging.getLogger(__name__)

PAGINA_CMED = "https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos"
BASE_GOV = "https://www.gov.br"
ABA = "Lista PMVG"


def achar_link_pmvg(html: str) -> str:
    """Devolve o link da planilha PMVG mais recente encontrada no HTML da página."""
    links = re.findall(r'href="([^"]*lista_pmvg_(\d{8})_\d+\.xlsx[^"]*)"', html, flags=re.I)
    if not links:
        raise RuntimeError("Nenhuma planilha PMVG encontrada na página da CMED")
    link, _data = max(links, key=lambda par: par[1])  # o nome traz a data AAAAMMDD
    return link if link.startswith("http") else BASE_GOV + link


def ler_planilha(conteudo: bytes) -> pd.DataFrame:
    """Lê a aba de preços. Todos os valores ficam como texto: a conversão é feita na transformação."""
    wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True)
    ws = wb[ABA]
    ws.reset_dimensions()  # a planilha declara um tamanho errado; sem isso o openpyxl para cedo
    linhas = ws.iter_rows(values_only=True)
    cabecalho = None
    for linha in linhas:
        if linha and linha[0] and str(linha[0]).strip().upper().startswith("SUBST"):
            cabecalho = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(linha)]
            break
    if cabecalho is None:
        raise RuntimeError(f"Cabeçalho não encontrado na aba {ABA!r}")
    n = len(cabecalho)
    # algumas linhas vêm sem as últimas células vazias: completamos até o tamanho do cabeçalho
    dados = [(list(linha) + [None] * n)[:n] for linha in linhas if linha and linha[0]]
    df = pd.DataFrame(dados, columns=cabecalho).astype("string")
    log.info("CMED: %d apresentações lidas", len(df))
    return df


def extrair(destino: Path, sessao: requests.Session | None = None) -> Path:
    """Baixa a lista PMVG mais recente e grava em CSV. Devolve o caminho do arquivo."""
    sessao = sessao or criar_sessao()
    pagina = sessao.get(PAGINA_CMED, timeout=TIMEOUT)
    pagina.raise_for_status()
    link = achar_link_pmvg(pagina.text)
    log.info("CMED: baixando %s", link)
    resp = sessao.get(link, timeout=TIMEOUT * 3)
    resp.raise_for_status()
    df = ler_planilha(resp.content)
    df["arquivo_origem"] = link.split("/arquivos/")[-1].split("/")[0]
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False)
    return destino
