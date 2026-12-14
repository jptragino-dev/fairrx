"""Cruza as compras com os tetos da CMED e classifica cada item comprado."""

from __future__ import annotations

import pandas as pd

from fairrx.transform import normalizacao as nz
from fairrx.transform.cmed import CHAVE

# Classificações possíveis de cada item comprado, da mais grave para a menos grave
ACIMA_DO_TETO = "ACIMA_DO_TETO"          # pagou mais que o teto legal da CMED: indício de irregularidade
ACIMA_DO_MERCADO = "ACIMA_DO_MERCADO"    # dentro do teto, mas 3x ou mais a mediana paga por outros órgãos
ERRO_DE_UNIDADE = "PROVAVEL_ERRO_DE_UNIDADE"  # 10x acima do teto ou do mercado: quase sempre o preço da
                                              # caixa lançado como preço da unidade
DENTRO_DO_TETO = "DENTRO_DO_TETO"
SEM_REFERENCIA = "SEM_REFERENCIA"        # não foi possível achar o medicamento equivalente na CMED

TOLERANCIA = 0.01      # 1%: absorve arredondamentos de centavos
LIMITE_MERCADO = 3.0
LIMITE_ERRO_UNIDADE = 10.0
MIN_COMPRAS_MERCADO = 5


def preparar_compras(compras: pd.DataFrame) -> pd.DataFrame:
    df = compras.copy()
    df["principio"] = df["nomePdm"].map(nz.principio_ativo)
    df["associacao"] = df["nomePdm"].map(nz.eh_associacao) | df["descricaoItem"].map(nz.eh_associacao)
    df["forma"] = [nz.forma_da_compra(s, d) for s, d in zip(df["siglaUnidadeFornecimento"], df["descricaoItem"],
                                                           strict=True)]
    doses = df["descricaoItem"].map(nz.dose_do_catmat)
    capacidade = pd.to_numeric(df["capacidadeUnidadeFornecimento"], errors="coerce")
    volume = capacidade.where(df["siglaUnidadeMedida"].map(nz.limpar).eq("ML") & capacidade.gt(0))
    df["dose_unidade"] = [_dose_compra(d, f, v) for d, f, v in zip(doses, df["forma"], volume, strict=True)]
    df["precoUnitario"] = pd.to_numeric(df["precoUnitario"], errors="coerce")
    df["quantidade"] = pd.to_numeric(df["quantidade"], errors="coerce")
    return df


def _dose_compra(dose: nz.Dose | None, forma: str | None, volume: float | None) -> str | None:
    if dose is None or forma is None:
        return None
    if dose.por_ml:
        if forma != nz.INJETAVEL or volume is None or pd.isna(volume):
            return None
        return nz.Dose(round(dose.valor * volume, 4), dose.unidade).chave()
    return dose.chave()


def classificar(compras: pd.DataFrame, tetos: pd.DataFrame) -> pd.DataFrame:
    """Junta compras e tetos, calcula as métricas e classifica cada item."""
    df = compras.merge(tetos, on=CHAVE, how="left")
    df.loc[df["associacao"], "teto_unitario_max"] = pd.NA
    chave_ok = df["forma"].notna() & df["dose_unidade"].notna() & ~df["associacao"]
    preco_ok = df["precoUnitario"].gt(0)

    # Sinal 1: teto legal da CMED
    df["razao_teto"] = df["precoUnitario"] / df["teto_unitario_max"]
    tem_ref = df["teto_unitario_max"].notna() & preco_ok

    # Sinal 2, independente da CMED: quanto os outros órgãos pagaram pelo mesmo produto
    validos = df[chave_ok & preco_ok]
    grupo = validos.groupby(CHAVE)["precoUnitario"]
    df["mediana_mercado"] = grupo.transform("median").reindex(df.index)
    df["n_compras_mercado"] = grupo.transform("size").reindex(df.index)
    df["razao_mercado"] = (df["precoUnitario"] / df["mediana_mercado"]).where(
        df["n_compras_mercado"].ge(MIN_COMPRAS_MERCADO)
    )

    acima_teto = tem_ref & df["razao_teto"].gt(1 + TOLERANCIA)
    acima_mercado = df["razao_mercado"].ge(LIMITE_MERCADO)
    erro_unidade = df["razao_teto"].ge(LIMITE_ERRO_UNIDADE) | df["razao_mercado"].ge(LIMITE_ERRO_UNIDADE)

    df["status"] = SEM_REFERENCIA
    df.loc[tem_ref, "status"] = DENTRO_DO_TETO
    df.loc[acima_mercado & chave_ok & preco_ok, "status"] = ACIMA_DO_MERCADO
    df.loc[acima_teto, "status"] = ACIMA_DO_TETO
    df.loc[(acima_teto | acima_mercado) & erro_unidade, "status"] = ERRO_DE_UNIDADE
    df["motivo"] = _motivos(df)

    qtd = df["quantidade"].fillna(0)
    df["sobrepreco_vs_teto"] = ((df["precoUnitario"] - df["teto_unitario_max"]) * qtd).where(
        df["status"].eq(ACIMA_DO_TETO), 0.0
    )
    df["excesso_vs_mercado"] = ((df["precoUnitario"] - df["mediana_mercado"]) * qtd).where(
        df["status"].isin([ACIMA_DO_TETO, ACIMA_DO_MERCADO]), 0.0
    )

    # Confiança do casamento com a CMED: ALTA quando o nome do PDM (com o sal) aparece igual na CMED
    pdm_limpo = df["nomePdm"].map(nz.limpar)
    mesmo_sal = pd.Series(
        [isinstance(subs, list) and nome in subs for nome, subs in zip(pdm_limpo, df["substancias_cmed"], strict=True)],
        index=df.index,
    )
    df["confianca"] = pd.NA
    df.loc[tem_ref, "confianca"] = "MEDIA"
    df.loc[tem_ref & mesmo_sal & df["forma"].ne(nz.INJETAVEL), "confianca"] = "ALTA"  # injetáveis variam mais
    return df


def _motivos(df: pd.DataFrame) -> pd.Series:
    """Explica por que um item ficou sem referência. Transparência sobre o que NÃO foi analisado."""
    motivo = pd.Series(pd.NA, index=df.index, dtype="object")
    sem_teto = df["teto_unitario_max"].isna() & df["status"].eq(SEM_REFERENCIA)
    motivo[sem_teto] = "sem apresentação equivalente na CMED"
    motivo[sem_teto & df["dose_unidade"].isna()] = "dose não identificada"
    motivo[sem_teto & df["forma"].isna()] = "forma/unidade fora do escopo (ex.: frasco, manipulado)"
    motivo[df["associacao"]] = "associação de princípios ativos (fora do escopo)"
    motivo[df["precoUnitario"].isna() | df["precoUnitario"].le(0)] = "preço inválido"
    return motivo


def resumo(df: pd.DataFrame) -> dict:
    """Números gerais da execução, para o README e o painel."""
    por_status = df["status"].value_counts().to_dict()
    acima = df[df["status"].eq(ACIMA_DO_TETO)]
    mercado = df[df["status"].isin([ACIMA_DO_TETO, ACIMA_DO_MERCADO])]
    com_ref = df[df["teto_unitario_max"].notna()]
    return {
        "itens_analisados": int(len(df)),
        "itens_com_referencia_cmed": int(len(com_ref)),
        "taxa_de_casamento": round(len(com_ref) / len(df), 4) if len(df) else 0.0,
        "por_status": {k: int(v) for k, v in por_status.items()},
        "sem_referencia_por_motivo": {k: int(v) for k, v in df["motivo"].value_counts().items()},
        "valor_total_comprado": round(float((df["precoUnitario"] * df["quantidade"]).sum()), 2),
        "sobrepreco_vs_teto_total": round(float(acima["sobrepreco_vs_teto"].sum()), 2),
        "excesso_vs_mercado_total": round(float(mercado["excesso_vs_mercado"].sum()), 2),
        "orgaos_com_indicio": int(mercado["codigoUasg"].nunique()),
        "fornecedores_com_indicio": int(mercado["niFornecedor"].nunique()),
        "razao_mediana_preco_teto": round(float(com_ref["razao_teto"].median()), 4) if len(com_ref) else None,
    }


def ranking(df: pd.DataFrame, chave: list[str]) -> pd.DataFrame:
    """Agrupa os indícios por órgão ou fornecedor: padrões repetidos pesam mais que um caso isolado."""
    base = df[df["status"].ne(SEM_REFERENCIA)].copy()
    base["com_indicio"] = base["status"].isin([ACIMA_DO_TETO, ACIMA_DO_MERCADO])
    base["valor_item"] = base["precoUnitario"] * base["quantidade"]
    r = base.groupby(chave, dropna=False).agg(
        itens_analisados=("status", "size"),
        itens_com_indicio=("com_indicio", "sum"),
        itens_acima_do_teto=("status", lambda s: int(s.eq(ACIMA_DO_TETO).sum())),
        medicamentos_com_indicio=("principio", lambda s: s[base.loc[s.index, "com_indicio"]].nunique()),
        valor_comprado=("valor_item", "sum"),
        excesso_vs_mercado=("excesso_vs_mercado", "sum"),
        sobrepreco_vs_teto=("sobrepreco_vs_teto", "sum"),
    )
    r = r[r["itens_com_indicio"].gt(0)].reset_index()
    r["percentual_itens_com_indicio"] = (r["itens_com_indicio"] / r["itens_analisados"]).round(4)
    return r.sort_values("excesso_vs_mercado", ascending=False)
