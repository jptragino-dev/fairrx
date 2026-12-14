"""Normalização de textos de medicamentos.

O mesmo remédio aparece escrito de formas diferentes em cada fonte:

* CATMAT (compras):  "DIPIRONA SÓDICA, DOSAGEM: 500 MG" + unidade "COMPRIMIDO"
* CMED (preços):     substância "DIPIRONA MONOIDRATADA",
                     apresentação "500 MG COM CT BL AL PLAS TRANS X 240"

Este módulo transforma os dois lados em uma chave comum:
(princípio ativo, dose, forma farmacêutica) e calcula quantas unidades
(comprimidos, ampolas...) existem em cada embalagem da CMED. Só assim dá para
comparar o preço pago por comprimido com o teto por comprimido.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------


def limpar(texto: object) -> str:
    """Maiúsculas, sem acento e com espaços simples. None vira texto vazio."""
    if texto is None or (isinstance(texto, float) and texto != texto):  # NaN
        return ""
    s = unicodedata.normalize("NFKD", str(texto))
    s = "".join(c for c in s if not unicodedata.combining(c)).upper()
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------
# Princípio ativo
# ---------------------------------------------------------------------------

# Sais, ésteres e graus de hidratação. Eles mudam o nome, mas não o princípio ativo:
# "LOSARTANA POTÁSSICA" e "LOSARTANA" são o mesmo medicamento para esta análise.
SAIS = {
    "SODICA", "SODICO", "SODIO", "POTASSICA", "POTASSICO", "POTASSIO", "CALCICA", "CALCICO", "CALCIO",
    "MAGNESICA", "MAGNESIO", "CLORIDRATO", "DICLORIDRATO", "BROMIDRATO", "MALEATO", "BESILATO", "MESILATO",
    "SULFATO", "FOSFATO", "ACETATO", "SUCCINATO", "TARTARATO", "HEMITARTARATO", "CITRATO", "FUMARATO",
    "HEMIFUMARATO", "VALERATO", "PROPIONATO", "DIPROPIONATO", "NITRATO", "LACTATO", "GLUCONATO", "OXALATO",
    "DISSODICO", "DISSODICA", "TROMETAMOL", "BENZATINA", "PROCAINA", "ESTOLATO", "ESTEARATO", "PAMOATO",
    "MONOIDRATADO", "MONOIDRATADA", "MONOHIDRATADO", "MONOHIDRATADA", "DI-HIDRATADO", "DI-HIDRATADA",
    "DIIDRATADO", "DIIDRATADA", "TRI-HIDRATADO", "TRI-HIDRATADA", "TRIIDRATADO", "TRIIDRATADA",
    "SESQUI-HIDRATADO", "SESQUIIDRATADO", "HEMI-HIDRATADO", "HEMIIDRATADO", "ANIDRO", "ANIDRA", "HIDRATADO",
    "HIDRATADA", "BASE", "DE", "DA", "DO",
}


def principio_ativo(nome: object) -> str:
    """Nome base do princípio ativo, sem sal nem hidratação.

    >>> principio_ativo("Losartana Potássica")
    'LOSARTANA'
    >>> principio_ativo("CLORIDRATO DE METFORMINA")
    'METFORMINA'
    """
    palavras = re.split(r"[\s,]+", limpar(nome))
    return " ".join(p for p in palavras if p and p not in SAIS)


def eh_associacao(nome: object) -> bool:
    """Mais de um princípio ativo: "DIPIRONA + CAFEÍNA", "A;B" (CMED), "OMEPRAZOL/AMOXICILINA".

    A barra só conta entre palavras longas, para não confundir com unidades como "MG/ML".
    """
    texto = limpar(nome)
    return bool(re.search(r"[+;]|ASSOCIAD|[A-Z]{4,}\s*/\s*[A-Z]{4,}", texto))


# ---------------------------------------------------------------------------
# Dose
# ---------------------------------------------------------------------------

_FATOR_MG = {"MCG": 0.001, "UG": 0.001, "MG": 1.0, "G": 1000.0}
_NUM = r"(\d+(?:[.,]\d+)?)"
_RE_DOSE = re.compile(_NUM + r"\s*(MCG|UG|MG|G|UI|U)\b(?:\s*/\s*" + _NUM + r"?\s*(ML|G)\b)?")


@dataclass(frozen=True)
class Dose:
    """Dose padronizada. `valor` em mg (ou UI). `por_ml` indica concentração (mg/mL)."""

    valor: float
    unidade: str  # "MG" ou "UI"
    por_ml: bool = False

    def chave(self) -> str:
        sufixo = "/ML" if self.por_ml else ""
        return f"{self.valor:g}{self.unidade}{sufixo}"


def _num(txt: str) -> float:
    return float(txt.replace(",", "."))


def ler_dose(texto: object) -> Dose | None:
    """Primeira dose encontrada no texto, convertida para mg (ou UI).

    "500 MG" -> 500 mg; "1 G" -> 1000 mg; "500 MG/ML" -> 500 mg/mL;
    "40 MG/0,4 ML" -> 100 mg/mL.
    """
    m = _RE_DOSE.search(limpar(texto))
    if not m:
        return None
    valor, unidade, divisor, por = m.groups()
    if unidade in ("UI", "U"):
        base, unidade_final = _num(valor), "UI"
    else:
        base, unidade_final = _num(valor) * _FATOR_MG[unidade], "MG"
    if por == "ML":
        base = base / (_num(divisor) if divisor else 1.0)
        return Dose(round(base, 4), unidade_final, por_ml=True)
    if por == "G":  # mg/g de pomadas e cremes: fora do escopo, mas não confundir com mg
        return None
    return Dose(round(base, 4), unidade_final)


def dose_do_catmat(descricao: object) -> Dose | None:
    """Dose a partir da descrição padronizada do CATMAT ("..., DOSAGEM: 500 MG, ...")."""
    texto = limpar(descricao)
    m = re.search(r"(?:DOSAGEM|CONCENTRACAO|CONCENTRACOES)\s*:?\s*([^,]+)", texto)
    return ler_dose(m.group(1) if m else texto)


# ---------------------------------------------------------------------------
# Forma farmacêutica
# ---------------------------------------------------------------------------

SOLIDO_ORAL = "SOLIDO_ORAL"
SOLIDO_ORAL_LM = "SOLIDO_ORAL_LIB_MODIFICADA"  # liberação prolongada/controlada: preço diferente do comum
INJETAVEL = "INJETAVEL"

# Unidade de fornecimento do CATMAT -> grupo de forma
UNIDADES_COMPRAS = {
    "COMPR": SOLIDO_ORAL, "COMP": SOLIDO_ORAL, "CP": SOLIDO_ORAL, "CAPS": SOLIDO_ORAL, "CAP": SOLIDO_ORAL,
    "DRAG": SOLIDO_ORAL, "DRG": SOLIDO_ORAL,
    "AM": INJETAVEL, "AMP": INJETAVEL, "FA": INJETAVEL, "FR-AM": INJETAVEL, "FRAMP": INJETAVEL, "SER": INJETAVEL,
}

# Formas citadas na descrição do CATMAT que contradizem a unidade de fornecimento.
# Ex.: "SOLUÇÃO ORAL" comprada em "COMPRIMIDO" é erro de cadastro: não dá para comparar.
_NAO_SOLIDO = re.compile(
    r"SOLUCAO|SUSPENSAO|XAROPE|GOTAS|ELIXIR|EMULSAO|INJETAVEL|CREME|POMADA|\bGEL\b|COLIRIO|SPRAY|AEROSSOL"
)
_NAO_INJETAVEL = re.compile(r"\bORAL\b|XAROPE|GOTAS|COMPRIMIDO|CAPSULA|CREME|POMADA")
# Fórmulas manipuladas não têm preço na CMED
_MANIPULADO = re.compile(r"MANIPULAD")

# Abreviações da CMED logo depois da dose
_FORMA_CMED = [
    (re.compile(r"\b(COM|COMP|CPR|DRG|CAP|CAPS)\b"), SOLIDO_ORAL),
    (re.compile(r"\b(SOL|SUS|EMU|PO|PÓ|PO LIOF)\b.*\bINJ\b"), INJETAVEL),
]

# Formas sólidas que não são equivalentes a um comprimido comum e ficam fora da análise
_EXCLUIR_SOLIDO = re.compile(
    r"\b(EFEV|EFERVESCENTE|MAST|MASTIGAVEL|DISP|DISPERSIVEL|SUBL|SUBLINGUAL|ORODISP|VAG|VAGINAL)\b"
)
# Liberação modificada: comparada só com outras apresentações de liberação modificada
_LIB_MODIFICADA_CMED = re.compile(r"\bLIB (PROL|CONT|RETARD|MODIF|ESTEND|REPET|LENTA)")
_LIB_MODIFICADA_CATMAT = re.compile(
    r"LIBERACAO (PROLONGADA|CONTROLADA|MODIFICADA|ESTENDIDA|RETARDADA|LENTA|REPETIDA)|\bRETARD\b"
)


def forma_da_compra(sigla_unidade: object, descricao: object = "") -> str | None:
    """Grupo de forma do item comprado, pela unidade de fornecimento."""
    grupo = UNIDADES_COMPRAS.get(limpar(sigla_unidade))
    texto = limpar(descricao)
    if grupo is None or _MANIPULADO.search(texto):
        return None
    if grupo == SOLIDO_ORAL:
        if _EXCLUIR_SOLIDO.search(texto) or _NAO_SOLIDO.search(texto):
            return None
        if _LIB_MODIFICADA_CATMAT.search(texto):
            return SOLIDO_ORAL_LM
    if grupo == INJETAVEL and _NAO_INJETAVEL.search(texto):
        return None
    return grupo


def forma_da_apresentacao(apresentacao: object) -> str | None:
    texto = limpar(apresentacao)
    for regex, grupo in _FORMA_CMED:
        if regex.search(texto):
            if grupo == SOLIDO_ORAL:
                if _EXCLUIR_SOLIDO.search(texto):
                    return None
                if _LIB_MODIFICADA_CMED.search(texto):
                    return SOLIDO_ORAL_LM
            return grupo
    return None


# ---------------------------------------------------------------------------
# Quantidade de unidades na embalagem da CMED
# ---------------------------------------------------------------------------

_RE_X_FINAL = re.compile(r"\bX\s*(\d+(?:[.,]\d+)?)\s*(ML|G|L)?\s*(?:\(.*\))?\s*$")
_RE_CAIXA = re.compile(r"\b(?:CT|CX|CJ|EMB|DISPLAY)\s+(\d+)\s+(?:BL|STR|STRIP|ENV|FR|BLT|BLS|CART)\b")
_RE_AMPOLAS = re.compile(r"\b(?:CT|CX|CJ|EMB)\s+(?:C/\s*)?(\d+)\s+(?:AMP|FA|SER|FR AMP|FRASCO AMPOLA)\b")
_RE_SEM_NUMERO = re.compile(r"\b(?:CT|CX|CJ|EMB)\s+(?:C/\s*)?(?:AMP|FA|SER|FR AMP)\b")
_RE_VOLUME = re.compile(r"\bX\s*(\d+(?:[.,]\d+)?)\s*ML\b")


def unidades_na_embalagem(apresentacao: object, forma: str | None) -> float | None:
    """Quantas unidades vendáveis existem na embalagem.

    Sólido oral: "CT BL AL PLAS TRANS X 30" -> 30; "CX 50 BL AL PLAS INC X 10" -> 500.
    Injetável:   "CX 100 AMP VD AMB X 2 ML" -> 100; "CT FA VD TRANS" -> 1.
    """
    texto = re.sub(r"\(.*?\)", " ", limpar(apresentacao))  # remove "(EMB HOSP)", "(EMB FRAC)" etc.
    texto = re.sub(r"\s+", " ", texto).strip()
    if forma in (SOLIDO_ORAL, SOLIDO_ORAL_LM):
        m = _RE_X_FINAL.search(texto)
        if not m or m.group(2):  # "X 100 ML" não é contagem de comprimidos
            return None
        total = _num(m.group(1))
        caixa = _RE_CAIXA.search(texto)
        if caixa:
            total *= int(caixa.group(1))
        return total
    if forma == INJETAVEL:
        m = _RE_AMPOLAS.search(texto)
        if m:
            return float(m.group(1))
        if _RE_SEM_NUMERO.search(texto):
            return 1.0
        return None
    return None


def volume_ml(apresentacao: object) -> float | None:
    """Volume de cada ampola/frasco, quando informado ("... X 2 ML")."""
    m = _RE_VOLUME.search(limpar(apresentacao))
    return _num(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# Preço em formato brasileiro
# ---------------------------------------------------------------------------


def preco_br(valor: object) -> float | None:
    """'1.234,56*' -> 1234.56. O asterisco da CMED marca isenção de ICMS."""
    s = limpar(valor).replace("*", "").strip()
    if not s or s in ("-", "NAN"):
        return None
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None
