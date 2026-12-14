"""Extração das compras de medicamentos pela API de dados abertos do Compras.gov.br.

Usamos o módulo "pesquisa de preço", que devolve cada item comprado com:
código CATMAT, descrição padronizada, unidade de fornecimento, preço unitário,
quantidade, marca, fornecedor e órgão comprador.

A busca é feita por PDM (o "tipo" de material no catálogo CATMAT, por exemplo
"DIPIRONA SÓDICA"), dentro da classe 6505 "DROGAS E MEDICAMENTOS".
"""

from __future__ import annotations

import logging
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from fairrx.http import TIMEOUT, criar_sessao

log = logging.getLogger(__name__)

API = "https://dadosabertos.compras.gov.br"
CLASSE_MEDICAMENTOS = 6505
TAMANHO_PAGINA = 500  # máximo aceito pela API

COLUNAS = [
    "idCompraItem", "idCompra", "dataCompra", "dataResultado", "forma", "modalidade",
    "codigoPdm", "nomePdm", "codigoItemCatalogo", "descricaoItem", "descricaoDetalhadaItem",
    "siglaUnidadeFornecimento", "nomeUnidadeFornecimento", "capacidadeUnidadeFornecimento",
    "siglaUnidadeMedida", "quantidade", "precoUnitario", "marca",
    "niFornecedor", "nomeFornecedor", "codigoUasg", "nomeUasg", "nomeOrgao",
    "estado", "municipio", "esfera", "poder", "objetoCompra",
]


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).upper().strip()


def _paginar(sessao: requests.Session, caminho: str, params: dict) -> list[dict]:
    resultados, pagina = [], 1
    while True:
        resp = sessao.get(f"{API}{caminho}", params={**params, "pagina": pagina}, timeout=TIMEOUT)
        resp.raise_for_status()
        corpo = resp.json()
        resultados.extend(corpo.get("resultado", []))
        if not corpo.get("paginasRestantes"):
            return resultados
        pagina += 1


def listar_pdms(sessao: requests.Session) -> dict[str, int]:
    """Todos os PDMs da classe de medicamentos: {nome sem acento: código}."""
    registros = _paginar(
        sessao,
        "/modulo-material/3_consultarPdmMaterial",
        {"codigoClasse": CLASSE_MEDICAMENTOS, "tamanhoPagina": TAMANHO_PAGINA},
    )
    return {_sem_acento(r["nomePdm"]): int(r["codigoPdm"]) for r in registros}


def resolver_pdms(nomes: list[str], catalogo: dict[str, int]) -> dict[str, int]:
    """Troca os nomes da configuração pelos códigos PDM. Nomes desconhecidos geram aviso."""
    achados = {}
    for nome in nomes:
        chave = _sem_acento(nome)
        if chave in catalogo:
            achados[nome] = catalogo[chave]
        else:
            parecidos = [n for n in catalogo if n.startswith(chave.split()[0])][:5]
            log.warning("PDM %r não encontrado. Parecidos: %s", nome, parecidos)
    return achados


def compras_do_pdm(sessao: requests.Session, codigo_pdm: int, inicio: date, fim: date) -> list[dict]:
    """Itens comprados de um PDM com dataCompra entre `inicio` e `fim`.

    O filtro de data é aplicado aqui, e não na API. Nos testes, a API ignorou `dataCompraInicio`
    quando ele foi enviado sozinho: devolveu os mesmos 6.836 registros de dipirona, com ou sem o
    filtro. Baixar tudo e filtrar localmente não depende desse comportamento, e o resultado (708
    itens em 180 dias) bateu com a consulta que usa as duas datas.
    """
    registros = _paginar(
        sessao,
        "/modulo-pesquisa-preco/1_consultarMaterial",
        {
            "tipo": "codigoPdm",
            "codigo": codigo_pdm,
            "codigoClasse": CLASSE_MEDICAMENTOS,
            "tamanhoPagina": TAMANHO_PAGINA,
        },
    )
    ini, fi = inicio.isoformat(), fim.isoformat()
    return [r for r in registros if ini <= (r.get("dataCompra") or "")[:10] <= fi]


def extrair(
    nomes: list[str], inicio: date, fim: date, destino: Path, sessao: requests.Session | None = None
) -> Path:
    sessao = sessao or criar_sessao()
    pdms = resolver_pdms(nomes, listar_pdms(sessao))
    log.info("Compras: %d de %d medicamentos encontrados no CATMAT", len(pdms), len(nomes))

    def baixar(item: tuple[str, int]) -> list[dict]:
        nome, codigo = item
        registros = compras_do_pdm(sessao, codigo, inicio, fim)
        log.info("Compras: %-25s %6d itens", nome, len(registros))
        return registros

    with ThreadPoolExecutor(max_workers=4) as pool:
        todos = [r for lote in pool.map(baixar, pdms.items()) for r in lote]

    df = pd.DataFrame(todos)
    for col in COLUNAS:
        if col not in df:
            df[col] = None
    df = df[COLUNAS].drop_duplicates(subset=["idCompraItem", "niFornecedor"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False)
    log.info("Compras: %d itens gravados em %s", len(df), destino)
    return destino
