import pytest

from fairrx.transform import normalizacao as nz


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Losartana Potássica", "LOSARTANA"),
        ("CLORIDRATO DE METFORMINA", "METFORMINA"),
        ("DIPIRONA MONOIDRATADA", "DIPIRONA"),
        ("FOSFATO DISSÓDICO DE DEXAMETASONA", "DEXAMETASONA"),
        ("AMOXICILINA TRI-HIDRATADA", "AMOXICILINA"),
        ("  omeprazol  ", "OMEPRAZOL"),
    ],
)
def test_principio_ativo_remove_sais(entrada, esperado):
    assert nz.principio_ativo(entrada) == esperado


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("DIPIRONA + CAFEÍNA", True),
        ("21-ACETATO DE DEXAMETASONA;CLOTRIMAZOL", True),
        ("OMEPRAZOL/AMOXICILINA/CLARITROMICINA", True),
        ("AMOXICILINA, PRINCÍPIO ATIVO: ASSOCIADA COM CLAVULANATO", True),
        ("DIPIRONA SÓDICA, DOSAGEM: 500 MG/ML", False),  # a barra de MG/ML não é associação
        ("LOSARTANA POTÁSSICA", False),
    ],
)
def test_eh_associacao(texto, esperado):
    assert nz.eh_associacao(texto) is esperado


@pytest.mark.parametrize(
    ("texto", "chave"),
    [
        ("500 MG", "500MG"),
        ("1 G", "1000MG"),
        ("25 MCG", "0.025MG"),
        ("500 MG/ML", "500MG/ML"),
        ("40 MG/0,4 ML", "100MG/ML"),
        ("100 UI/ML", "100UI/ML"),
        ("0,5 MG", "0.5MG"),
    ],
)
def test_ler_dose(texto, chave):
    assert nz.ler_dose(texto).chave() == chave


def test_ler_dose_ignora_mg_por_grama_e_texto_sem_dose():
    assert nz.ler_dose("10 MG/G CREM DERM") is None
    assert nz.ler_dose("SOL INJ CX 50 BOLS") is None


def test_dose_do_catmat_usa_o_campo_dosagem():
    assert nz.dose_do_catmat("DIPIRONA SÓDICA, DOSAGEM: 500 MG").chave() == "500MG"
    assert nz.dose_do_catmat("DIPIRONA SÓDICA, CONCENTRAÇÃO: 1 G").chave() == "1000MG"
    assert nz.dose_do_catmat("TRAMADOL, DOSAGEM: 50 MG/ML, FORMA: SOLUÇÃO INJETÁVEL").chave() == "50MG/ML"


@pytest.mark.parametrize(
    ("sigla", "descricao", "forma"),
    [
        ("COMPR", "DIPIRONA SÓDICA, DOSAGEM: 500 MG", nz.SOLIDO_ORAL),
        ("CAPS", "AMOXICILINA, DOSAGEM: 500 MG", nz.SOLIDO_ORAL),
        ("COMPR", "CARBAMAZEPINA, DOSAGEM: 400 MG, APRESENTAÇÃO: LIBERAÇÃO CONTROLADA", nz.SOLIDO_ORAL_LM),
        ("AM", "DIPIRONA SÓDICA, DOSAGEM: 500 MG/ML, APRESENTAÇÃO: SOLUÇÃO INJETÁVEL", nz.INJETAVEL),
        ("FR-AM", "CEFTRIAXONA, CONCENTRAÇÃO: 1 G, PÓ P/ SOLUÇÃO INJETÁVEL", nz.INJETAVEL),
        # erro de cadastro: líquido comprado como comprimido -> não comparável
        ("COMPR", "PARACETAMOL, DOSAGEM: 200 MG/ML, APRESENTAÇÃO: SOLUÇÃO ORAL", None),
        ("COMPR", "CAPTOPRIL, 20 MG/ML, FORMULAÇÃO ESPECIALMENTE MANIPULADA", None),
        ("FR", "DIPIRONA SÓDICA, DOSAGEM: 500 MG/ML, SOLUÇÃO ORAL (GOTAS)", None),
        (None, "PARACETAMOL, DOSAGEM COMPRIMIDO: 500 MG", None),
    ],
)
def test_forma_da_compra(sigla, descricao, forma):
    assert nz.forma_da_compra(sigla, descricao) == forma


@pytest.mark.parametrize(
    ("apresentacao", "forma", "unidades"),
    [
        ("500 MG COM CT BL AL PLAS TRANS X 240", nz.SOLIDO_ORAL, 240),
        ("50 MG COM REV CT BL AL AL X 30", nz.SOLIDO_ORAL, 30),
        ("500 MG CAP DURA CX 50 BL AL PLAS INC X 10", nz.SOLIDO_ORAL, 500),
        ("400 MG COM LIB PROL CT BL AL PLAS PVC/PE/PVDC TRANS X 60", nz.SOLIDO_ORAL_LM, 60),
        ("500 MG COM CT ENV AL X 500 (EMB HOSP)", nz.SOLIDO_ORAL, 500),
        ("500 MG/ML SOL INJ CX 100 AMP VD AMB X 2 ML", nz.INJETAVEL, 100),
        ("1 G PO SOL INJ IV CT FA VD TRANS", nz.INJETAVEL, 1),
        ("500 MG/ML SOL OR CT FR GOT PLAS OPC X 10 ML", None, None),
        ("10 MG/G CREM DERM CT BG AL X 40 G", None, None),
        ("500 MG COM EFEV CT 2 STR X 8", None, None),
    ],
)
def test_forma_e_unidades_da_cmed(apresentacao, forma, unidades):
    assert nz.forma_da_apresentacao(apresentacao) == forma
    if forma:
        assert nz.unidades_na_embalagem(apresentacao, forma) == unidades


def test_volume_ml():
    assert nz.volume_ml("500 MG/ML SOL INJ CX 100 AMP VD AMB X 2 ML") == 2
    assert nz.volume_ml("4 MG/ML SOL INJ CT FA X 2,5 ML") == 2.5
    assert nz.volume_ml("500 MG COM CT BL X 30") is None


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("1.234,56", 1234.56), ("27,44", 27.44), ("7663,54*", 7663.54), ("", None), (None, None), ("-", None)],
)
def test_preco_br(valor, esperado):
    assert nz.preco_br(valor) == esperado
