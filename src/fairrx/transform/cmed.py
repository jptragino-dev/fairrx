"""Transforma a lista da CMED em uma tabela de tetos por unidade.

Para cada apresentação calculamos o teto legal da embalagem e o dividimos pelo
número de unidades (comprimidos, ampolas...). Depois agrupamos as apresentações
equivalentes (mesmo princípio ativo, dose e forma) e guardamos o MAIOR teto
unitário do grupo.

Por que o maior? Porque é a comparação mais conservadora: se um órgão pagou
mais do que o teto da marca mais cara permitida, o indício é forte. Assim
evitamos acusar uma compra só porque existia uma marca mais barata.
"""

from __future__ import annotations

import re

import pandas as pd

from fairrx.transform import normalizacao as nz

# Colunas de preço por alíquota de ICMS. As colunas "ALC" (Área de Livre Comércio) e
# "Sem Impostos" ficam de fora: valem só em casos específicos e são sempre menores.
_RE_COL_PF = re.compile(r"^PF \d+(,\d+)? ?%$")
_RE_COL_PMVG = re.compile(r"^PMVG \d+(,\d+)? ?%$")


def _colunas(df: pd.DataFrame, regex: re.Pattern) -> list[str]:
    return [c for c in df.columns if regex.match(re.sub(r"\s+", " ", c.strip()))]


def preparar(cmed: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por apresentação, com a chave de comparação e o teto unitário."""
    cols_pf, cols_pmvg = _colunas(cmed, _RE_COL_PF), _colunas(cmed, _RE_COL_PMVG)
    if not cols_pf or not cols_pmvg:
        raise ValueError("Colunas de PF/PMVG não encontradas na lista da CMED")

    df = pd.DataFrame(
        {
            "substancia": cmed["SUBSTÂNCIA"].map(nz.limpar),
            "laboratorio": cmed["LABORATÓRIO"],
            "produto": cmed["PRODUTO"],
            "apresentacao": cmed["APRESENTAÇÃO"].map(nz.limpar),
            "ggrem": cmed["CÓDIGO GGREM"],
            "cap": cmed["CAP"].map(nz.limpar).eq("SIM"),
        }
    )
    df["principio"] = df["substancia"].map(nz.principio_ativo)
    df["associacao"] = df["substancia"].map(nz.eh_associacao)
    df["forma"] = df["apresentacao"].map(nz.forma_da_apresentacao)
    doses = df["apresentacao"].map(nz.ler_dose)
    df["unidades"] = [nz.unidades_na_embalagem(a, f) for a, f in zip(df["apresentacao"], df["forma"], strict=True)]
    df["volume_ml"] = df["apresentacao"].map(nz.volume_ml)
    df["dose_unidade"] = [
        _dose_por_unidade(d, f, v) for d, f, v in zip(doses, df["forma"], df["volume_ml"], strict=True)
    ]

    pf = cmed[cols_pf].apply(lambda s: s.map(nz.preco_br)).astype(float).max(axis=1)
    pmvg = cmed[cols_pmvg].apply(lambda s: s.map(nz.preco_br)).astype(float).max(axis=1)
    # Regra da CMED: o PMVG vale para os medicamentos da lista do CAP;
    # para os demais, o limite nas vendas ao governo é o Preço Fábrica.
    df["pf_embalagem"] = pf
    df["pmvg_embalagem"] = pmvg
    df["teto_embalagem"] = pmvg.where(df["cap"], pf)
    df["teto_unitario"] = df["teto_embalagem"] / df["unidades"]
    return df


def _dose_por_unidade(dose: nz.Dose | None, forma: str | None, volume: float | None) -> str | None:
    """Chave da dose em cada unidade vendida.

    Para injetáveis, "500 MG/ML ... X 2 ML" vira 1000 mg por ampola, que é como o
    CATMAT costuma comparar ("DOSAGEM: 1 G" em frasco-ampola).
    """
    if dose is None or forma is None:
        return None
    if dose.por_ml:
        if forma != nz.INJETAVEL or not volume:
            return None
        return nz.Dose(round(dose.valor * volume, 4), dose.unidade).chave()
    return dose.chave()


CHAVE = ["principio", "dose_unidade", "forma"]


def tabela_de_tetos(apresentacoes: pd.DataFrame) -> pd.DataFrame:
    """Agrupa apresentações equivalentes e calcula os tetos unitários do grupo."""
    validas = apresentacoes[
        ~apresentacoes["associacao"]
        & apresentacoes["forma"].notna()
        & apresentacoes["dose_unidade"].notna()
        & apresentacoes["teto_unitario"].gt(0)
    ]
    idx_max = validas.groupby(CHAVE)["teto_unitario"].idxmax()
    grupos = validas.groupby(CHAVE).agg(
        teto_unitario_max=("teto_unitario", "max"),
        teto_unitario_mediano=("teto_unitario", "median"),
        n_apresentacoes=("teto_unitario", "size"),
        substancias_cmed=("substancia", lambda s: sorted(set(s))),
    )
    ref = validas.loc[idx_max, CHAVE + ["produto", "laboratorio", "apresentacao", "ggrem", "cap"]].set_index(CHAVE)
    ref.columns = [f"ref_{c}" for c in ref.columns]
    return grupos.join(ref).reset_index()
