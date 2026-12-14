"""Cruza as compras com os tetos da CMED e classifica cada item comprado."""

from __future__ import annotations

import pandas as pd

from fairrx.transform import normalizacao as nz
from fairrx.transform.cmed import CHAVE

# Classificações possíveis de cada item comprado
SEM_REFERENCIA = "SEM_REFERENCIA"        # não foi possível achar o medicamento equivalente na CMED
DENTRO_DO_TETO = "DENTRO_DO_TETO"
ACIMA_DO_TETO = "ACIMA_DO_TETO"          # indício de sobrepreço: precisa de conferência humana
ERRO_DE_UNIDADE = "PROVAVEL_ERRO_DE_UNIDADE"  # preço 10x acima: quase sempre preço da caixa lançado como unidade

TOLERANCIA = 0.01      # 1%: absorve arredondamentos de centavos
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
    """Junta compras e tetos e calcula as métricas de cada item."""
    df = compras.merge(tetos, on=CHAVE, how="left")
    df.loc[df["associacao"], "teto_unitario_max"] = pd.NA

    df["razao_teto"] = df["precoUnitario"] / df["teto_unitario_max"]
    excesso = (df["precoUnitario"] - df["teto_unitario_max"]).clip(lower=0)
    df["status"] = SEM_REFERENCIA
    tem_ref = df["teto_unitario_max"].notna() & df["precoUnitario"].gt(0)
    df.loc[tem_ref, "status"] = DENTRO_DO_TETO
    df.loc[tem_ref & df["razao_teto"].gt(1 + TOLERANCIA), "status"] = ACIMA_DO_TETO
    df.loc[tem_ref & df["razao_teto"].ge(LIMITE_ERRO_UNIDADE), "status"] = ERRO_DE_UNIDADE
    df["sobrepreco_estimado"] = (excesso * df["quantidade"]).where(df["status"].eq(ACIMA_DO_TETO), 0.0)

    # Confiança do casamento: ALTA quando o nome do PDM (com o sal) aparece igual na CMED
    pdm_limpo = df["nomePdm"].map(nz.limpar)
    mesmo_sal = [isinstance(subs, list) and nome in subs for nome, subs in zip(pdm_limpo, df["substancias_cmed"],
                                                                                 strict=True)]
    df["confianca"] = pd.NA
    df.loc[tem_ref, "confianca"] = "MEDIA"
    df.loc[tem_ref & pd.Series(mesmo_sal, index=df.index), "confianca"] = "ALTA"
    df.loc[tem_ref & df["forma"].eq(nz.INJETAVEL), "confianca"] = "MEDIA"  # injetáveis têm mais variações

    # Segundo sinal, independente da CMED: comparação com o que outros órgãos pagaram
    grupo = df.groupby(CHAVE, dropna=False)["precoUnitario"]
    df["mediana_mercado"] = grupo.transform("median")
    df["n_compras_mercado"] = grupo.transform("size")
    df["razao_mercado"] = (df["precoUnitario"] / df["mediana_mercado"]).where(
        df["n_compras_mercado"].ge(MIN_COMPRAS_MERCADO) & df["dose_unidade"].notna() & df["forma"].notna()
    )
    return df


def resumo(df: pd.DataFrame) -> dict:
    """Números gerais da execução, para o README e o painel."""
    por_status = df["status"].value_counts().to_dict()
    acima = df[df["status"].eq(ACIMA_DO_TETO)]
    com_ref = df[df["status"].ne(SEM_REFERENCIA)]
    return {
        "itens_analisados": int(len(df)),
        "itens_com_referencia_cmed": int(len(com_ref)),
        "taxa_de_casamento": round(len(com_ref) / len(df), 4) if len(df) else 0.0,
        "por_status": {k: int(v) for k, v in por_status.items()},
        "valor_total_comprado": round(float((df["precoUnitario"] * df["quantidade"]).sum()), 2),
        "sobrepreco_estimado_total": round(float(acima["sobrepreco_estimado"].sum()), 2),
        "orgaos_com_indicio": int(acima["codigoUasg"].nunique()),
        "fornecedores_com_indicio": int(acima["niFornecedor"].nunique()),
    }
