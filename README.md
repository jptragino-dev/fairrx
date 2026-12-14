# 💊 FairRx

[![CI](https://github.com/jptragino-dev/fairrx/actions/workflows/ci.yml/badge.svg)](https://github.com/jptragino-dev/fairrx/actions/workflows/ci.yml)
[![pipeline](https://github.com/jptragino-dev/fairrx/actions/workflows/pipeline.yml/badge.svg)](https://github.com/jptragino-dev/fairrx/actions/workflows/pipeline.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

**Detector de possível sobrepreço em compras públicas de medicamentos.**

O FairRx cruza o que prefeituras, estados e órgãos federais **pagaram** por medicamentos
(API de dados abertos do Compras.gov.br) com o **preço máximo permitido por lei** (lista
PMVG da CMED/Anvisa). Ele também compara cada compra com o que **outros órgãos pagaram pelo
mesmo produto**. O pipeline roda sozinho todo mês e publica os resultados neste repositório.

🌐 **[Site do projeto](https://jptragino-dev.github.io/fairrx/)** · 📄 **[Relatório mais recente](resultados/RELATORIO.md)**

---

## O problema

Todo medicamento vendido ao governo tem um teto de preço definido pela CMED. Mesmo assim,
fiscalizar isso é difícil:

- as compras e a tabela de preços usam **descrições diferentes** para o mesmo remédio;
- a compra é registrada **por comprimido ou ampola**, e a CMED publica o preço **da caixa**;
- o teto muda com a alíquota de ICMS e com a lista do CAP (Coeficiente de Adequação de Preços).

O FairRx resolve esse casamento automaticamente e aponta onde vale a pena olhar.

## Primeiros resultados

Primeira execução: 14/12/2026, com 31 medicamentos de uso amplo no SUS e compras dos últimos 180 dias.
Os números abaixo são dessa data; o [relatório](resultados/RELATORIO.md) traz sempre a execução mais recente.

| | |
|---|---|
| Itens de compra analisados | **10.607** (R$ 722 mi, como informado pelos órgãos) |
| Itens com referência confiável na CMED | **62,6%** |
| Quanto os órgãos pagam do teto da CMED (mediana) | **5,6%** |
| Compras **acima do teto legal** | **10** itens (R$ 37,7 mil acima do teto) |
| Compras **3× ou mais acima do mercado** | **268** itens (R$ 658 mil acima da mediana) |
| Prováveis **erros de unidade** nos dados públicos | **174** itens |

**O que os dados mostram:**

- **O teto da CMED quase nunca é o problema.** Ele é tão alto que a mediana das compras paga
  cerca de 6% dele. O sinal mais útil é a comparação com o que **outros órgãos pagaram**.
- **Padrões aparecem por órgão.** Na primeira execução, um único município concentrou mais da metade
  do excesso estimado, com vários medicamentos diferentes do mesmo fornecedor entre 3,4× e 9,6× a
  mediana nacional. Isso é um indício que justifica olhar o processo de compra, não uma conclusão.
- **Os dados públicos têm erros de cadastro.** Comprimidos registrados a R$ 15 (o preço da caixa)
  distorcem qualquer pesquisa de preço que use essa base sem tratamento.

## Como funciona

```mermaid
flowchart LR
    A[CMED / Anvisa<br>lista PMVG .xlsx] --> C
    B[Compras.gov.br<br>API pesquisa de preço] --> C
    C[Extração<br>Python + requests] --> D[Normalização<br>princípio ativo, dose,<br>forma, unidades]
    D --> E[Casamento<br>compra ↔ CMED]
    E --> F[Classificação<br>teto legal + mercado]
    F --> G[(PostgreSQL<br>tabelas + visões)]
    F --> H[resultados/<br>relatório e CSVs]
    H --> I[Painel<br>Streamlit]
```

1. **Extração.** Baixa a lista PMVG mais recente (o link muda todo mês, então é descoberto na
   página da Anvisa) e as compras de cada medicamento monitorado ([config/medicamentos.yml](config/medicamentos.yml)).
2. **Normalização.** Transforma `"DIPIRONA SÓDICA, DOSAGEM: 500 MG"` + unidade `COMPRIMIDO` e
   `"500 MG COM CT BL AL PLAS TRANS X 240"` na mesma chave `(DIPIRONA, 500MG, SÓLIDO ORAL)`
   e calcula quantas unidades há em cada caixa (`CX 50 BL X 10` = 500 comprimidos).
3. **Teto unitário.** Para cada apresentação: PMVG se o produto está no CAP, senão Preço Fábrica,
   na maior alíquota de ICMS, dividido pelo número de unidades. Entre apresentações equivalentes,
   fica o **maior** teto: só aparece como acima do teto quem pagou mais do que a marca mais cara permitida.
4. **Classificação** de cada item comprado:

   | Status | Regra | Leitura |
   |---|---|---|
   | `ACIMA_DO_TETO` | preço > teto unitário (+1%) | pagou mais que o máximo legal |
   | `ACIMA_DO_MERCADO` | preço ≥ 3× a mediana de outros órgãos | legal, mas merece explicação |
   | `PROVAVEL_ERRO_DE_UNIDADE` | ≥ 10× o teto ou o mercado | quase sempre o preço da caixa lançado como unidade |
   | `DENTRO_DO_TETO` | demais itens com referência | sem indício |
   | `SEM_REFERENCIA` | sem equivalente confiável | fora da análise, com o motivo registrado |

5. **Carga e publicação.** Grava tudo no PostgreSQL (com visões analíticas), gera o
   [relatório](resultados/RELATORIO.md) e atualiza a pasta `resultados/`.

## Limitações (leia antes de usar os resultados)

- **Indício não é prova.** Um caso marcado precisa ser conferido no processo de compra.
- **Fora do escopo por enquanto:** associações de princípios ativos, soluções orais e outros
  produtos vendidos em frasco, pomadas e fórmulas manipuladas. O motivo de cada item ignorado
  fica registrado na coluna `motivo`.
- **Injetáveis** têm confiança `MEDIA`: volume e concentração variam mais entre fontes.
- O teto usa a **maior alíquota de ICMS** e não considera desonerações específicas. É uma escolha
  conservadora, que deixa passar alguns casos para não acusar quem está dentro da lei.
- A fonte das compras é o Compras.gov.br (governo federal e entes que usam o sistema). Compras
  publicadas só no PNCP por outros sistemas ainda não entram.

## Como rodar

### Com Docker (mais simples)

```bash
docker compose up --build
# depois:
docker compose exec db psql -U fairrx -c "select * from fairrx.vw_por_estado"
```

### Localmente

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

fairrx extrair --dias 180   # baixa CMED + compras para data/raw
fairrx analisar             # gera data/output
fairrx carregar --db-url postgresql+psycopg://usuario:senha@localhost:5432/fairrx

streamlit run app/painel.py  # painel com os resultados de resultados/
```

### Testes

```bash
pytest                    # testes de unidade (sem internet)
pytest -m integration     # confere se as APIs do governo mudaram de formato
```

O teste de carga no banco roda quando a variável `FAIRRX_TEST_DB_URL` aponta para um PostgreSQL
de teste. No CI, ele usa um container do PostgreSQL.

## Estrutura

```
src/fairrx/
├── extract/        # CMED (xlsx) e Compras.gov.br (API paginada)
├── transform/
│   ├── normalizacao.py   # texto → princípio ativo, dose, forma, unidades
│   ├── cmed.py           # tabela de tetos unitários
│   └── analise.py        # casamento, classificação, rankings
├── load/           # PostgreSQL + views.sql
├── relatorio.py    # relatório em Markdown
├── pipeline.py     # orquestra a análise
└── cli.py          # comando `fairrx`
app/painel.py       # painel Streamlit
site/index.html     # site público (GitHub Pages), lê resultados/dados.json
resultados/         # atualizado todo mês pelo GitHub Actions
```

## Stack

Python · pandas · requests · PostgreSQL · SQLAlchemy · Streamlit · Docker · GitHub Actions · pytest · ruff

## Fontes

- [CMED: listas de preços de medicamentos](https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos) (Anvisa)
- [API de dados abertos do Compras.gov.br](https://dadosabertos.compras.gov.br/swagger-ui/index.html), módulo de pesquisa de preço

Quer entender cada decisão do projeto? Veja o [guia técnico](docs/GUIA.md).
