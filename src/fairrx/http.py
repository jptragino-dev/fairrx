"""Sessão HTTP compartilhada, com novas tentativas automáticas.

As APIs do governo costumam devolver erros 5xx ou derrubar a conexão quando estão
sobrecarregadas. Em vez de tratar isso em cada chamada, a sessão tenta de novo com
espera crescente (backoff exponencial).
"""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "fairrx/0.1 (+https://github.com/jptragino-dev/fairrx)"
TIMEOUT = 120


def criar_sessao(tentativas: int = 5) -> requests.Session:
    retry = Retry(
        total=tentativas,
        connect=tentativas,
        read=tentativas,
        backoff_factor=2,  # espera 2s, 4s, 8s, 16s...
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    sessao = requests.Session()
    sessao.headers["User-Agent"] = USER_AGENT
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=8)
    sessao.mount("https://", adapter)
    sessao.mount("http://", adapter)
    return sessao
