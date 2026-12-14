# Guia técnico do FairRx

Este guia explica **por que** cada parte do projeto é do jeito que é. A ideia é que, depois de
ler, você consiga defender qualquer decisão numa entrevista. No fim há uma lista de perguntas
prováveis, com respostas.

---

## 1. O problema em uma frase

> Medicamentos vendidos ao governo têm preço máximo definido em lei, mas ninguém confere isso
> em escala, porque as compras e a tabela de preços não "conversam".

Repare que o problema real **não é calcular** se um preço está acima do teto (isso é uma
divisão). O problema é **descobrir qual é o teto de cada compra**. Quase todo o trabalho do
projeto está aí, e é isso que o torna interessante para engenharia de dados.

## 2. As fontes de dados

### CMED (teto)

- A Anvisa publica todo mês a planilha **Lista PMVG** com ~27 mil apresentações.
- Cada linha tem: substância, laboratório, produto, apresentação (texto livre abreviado), se está
  no **CAP**, e preços **PF** (Preço Fábrica) e **PMVG** para cada alíquota de ICMS.
- **Regra legal:** em vendas ao governo, o limite é o PMVG para produtos da lista do CAP e o PF
  para os demais. Isso está no cabeçalho da própria planilha. O código aplica essa regra em
  `transform/cmed.py`.

Detalhes que deram trabalho, e são boas histórias para entrevista:

- **O nome do arquivo muda todo mês** (`lista_pmvg_20261209_150724390.xlsx`). Em vez de fixar
  a URL, o extrator lê a página da Anvisa e escolhe o arquivo com a data mais recente.
- **A planilha declara um tamanho errado.** O `openpyxl` em modo leitura parava em 33 linhas.
  A solução foi chamar `ws.reset_dimensions()`.
- **Linhas com tamanhos diferentes:** algumas linhas vêm sem as últimas células vazias e quebravam
  o `DataFrame`. Hoje elas são completadas até o tamanho do cabeçalho.
- **Preços em formato brasileiro com asterisco** (`7663,54*`, em que o `*` marca isenção de ICMS).

### Compras.gov.br (o que foi pago)

- API de dados abertos, módulo **pesquisa de preço** (`/modulo-pesquisa-preco/1_consultarMaterial`).
- Cada registro é um item comprado com: código e descrição do **CATMAT**, unidade de
  fornecimento, preço unitário, quantidade, marca, fornecedor, órgão, UF e data.

### Por que não o PNCP?

A ideia inicial era usar o PNCP (Portal Nacional de Contratações Públicas). Antes de escrever o
pipeline, fiz **sondagens** nas APIs (pelo GitHub Actions, já que o ambiente de desenvolvimento
não acessava sites do governo). O resultado:

| Critério | PNCP | Compras.gov.br (pesquisa de preço) |
|---|---|---|
| Descrição do item | texto livre do órgão | descrição **padronizada do CATMAT** |
| Achar compras de medicamento | busca textual instável (conexões derrubadas) | filtro por **PDM** (tipo de material) |
| Preço homologado | outra chamada por item | já vem no registro |
| Unidade de fornecimento | texto livre (`un`) | sigla + capacidade (`AM`, 2 `ML`) |

O CATMAT já resolve metade do casamento: `"DIPIRONA SÓDICA, DOSAGEM: 500 MG"` é muito mais
previsível que `"Dipirona 500mg cx c/ 10 cp - marca X"`. O custo é a cobertura: entram só
compras registradas no Compras.gov.br. **Isso está documentado como limitação**, e o PNCP é o
próximo passo natural.

### Uma armadilha descoberta testando

Nas sondagens, a mesma consulta de dipirona devolveu **6.836** registros sem filtro de data e
**6.836** com `dataCompraInicio`: a API simplesmente ignorava o parâmetro quando enviado sozinho.
Com `dataCompraInicio` **e** `dataCompraFim`, vieram 708.

Em vez de depender desse comportamento, que não está documentado, o extrator baixa tudo por PDM e
**filtra a data localmente**. Na execução real, o filtro local deu os mesmos 708 itens da consulta
com as duas datas, o que confirmou a abordagem. O teste `test_paginacao_e_filtro_de_data` garante
que o filtro continua sendo local.

> **Lição para entrevista:** não confie no filtro de uma API sem validar a contagem. Compare os
> totais entre caminhos diferentes.

## 3. Arquitetura

```
extrair  →  data/raw/*.csv        (dados brutos, sem transformação)
analisar →  data/output/*.csv     (normaliza, casa, classifica)
carregar →  PostgreSQL            (tabelas + visões)
```

- **Etapas separadas e idempotentes.** Dá para rodar `analisar` várias vezes sobre os mesmos
  dados brutos sem baixar tudo de novo. Isso acelerou muito o desenvolvimento.
- **Camada bruta guardada como veio.** Se a regra de casamento mudar, basta reprocessar.
  É o mesmo princípio das camadas bronze/prata/ouro de um *data lake*.
- **CSV em vez de Parquet** nesta versão: menos dependências e arquivos legíveis no GitHub.
  Com volumes maiores, o certo seria Parquet (colunar, comprimido e com tipos).

### Orquestração: por que GitHub Actions e não Airflow?

O pipeline roda **uma vez por mês**, tem **três etapas em sequência** e leva minutos.
Airflow exigiria um servidor ligado o tempo todo (agendador, banco de metadados, *workers*)
para algo que um `cron` resolve. O GitHub Actions dá agendamento, logs, histórico, segredos e
artefatos de graça.

Airflow passaria a valer a pena com muitas fontes, dependências entre DAGs, *backfill* por data
ou *retries* por tarefa. Saber dizer **quando não usar** uma ferramenta conta pontos.

## 4. Normalização: o coração do projeto

Arquivo: `src/fairrx/transform/normalizacao.py`. O objetivo é chegar, dos dois lados, à mesma
chave `(princípio ativo, dose por unidade, forma)`.

### Princípio ativo

`"LOSARTANA POTÁSSICA"`, `"CLORIDRATO DE METFORMINA"` e `"DIPIRONA MONOIDRATADA"` têm sais e
graus de hidratação que mudam o nome, mas não o remédio. O código remove acentos e uma lista de
sais (`SAIS`), sobrando `LOSARTANA`, `METFORMINA`, `DIPIRONA`.

Quando o sal da compra aparece **igual** na CMED, a confiança é `ALTA`; quando só o nome base
bate, é `MEDIA`.

### Dose

Regex que entende `500 MG`, `1 G` (vira 1000 mg), `25 MCG`, `500 MG/ML`, `40 MG/0,4 ML`
(vira 100 mg/mL) e `UI`. Tudo é convertido para mg, para que `1 G` e `1000 MG` sejam iguais.

### Forma farmacêutica

- **Compra:** vem da unidade de fornecimento (`COMPR`, `CAPS`, `AM`, `FR-AM`...).
- **CMED:** vem da abreviação na apresentação (`COM`, `CAP`, `SOL INJ`...).
- **Liberação modificada** (`LIB PROL`, "liberação controlada") é um grupo separado: um
  comprimido de liberação prolongada é mais caro e não pode ser comparado com o comum. Esse
  problema apareceu nos dados reais: carbamazepina de liberação controlada estava sendo marcada
  como acima do teto do comprimido comum.
- **Conflitos são descartados:** se a descrição diz "SOLUÇÃO ORAL" e a unidade é "COMPRIMIDO",
  o cadastro está errado, e comparar geraria lixo.

### Unidades na embalagem

A CMED dá o preço da **caixa**; a compra, da **unidade**. Exemplos que o código trata:

| Apresentação | Unidades |
|---|---|
| `500 MG COM CT BL AL PLAS TRANS X 240` | 240 |
| `500 MG CAP DURA CX 50 BL AL PLAS INC X 10` | 50 × 10 = 500 |
| `500 MG/ML SOL INJ CX 100 AMP VD AMB X 2 ML` | 100 ampolas (de 2 mL) |
| `1 G PO SOL INJ IV CT FA VD TRANS` | 1 frasco-ampola |

Para injetáveis, a dose vira **mg por ampola** (`500 mg/mL × 2 mL = 1000 mg`), porque é assim
que o CATMAT costuma descrever (`DOSAGEM: 1 G`).

## 5. Classificação: dois sinais

### Sinal 1: teto legal (CMED)

Entre as apresentações equivalentes, uso o **maior** teto unitário. Por quê?

> Se existe uma marca que pode legalmente custar R$ 0,20 o comprimido, um órgão que pagou
> R$ 0,18 por outra marca não fez nada ilegal. Usar o teto mais alto evita falsos positivos.

Pelo mesmo motivo, uso a **maior alíquota de ICMS**. A troca é consciente: alguns casos reais
deixam de ser marcados, mas o que é marcado é forte.

### Sinal 2: mercado

Os dados reais mostraram que **o teto da CMED é muito alto**: na mediana, os órgãos pagam cerca
de 6% dele. Ou seja, quase ninguém passa do teto, e ainda assim há compras pagando 5 vezes o
que todo mundo paga.

Por isso o segundo sinal compara o preço com a **mediana** paga por outros órgãos pelo mesmo
produto. Uso a mediana, e não a média, porque a média seria puxada pelos próprios erros e
sobrepreços. Exijo pelo menos 5 compras para calcular, e marco a partir de **3×** a mediana.

### Erro de unidade

Um comprimido a R$ 15 quando o mercado paga R$ 0,18 quase sempre é **o preço da caixa lançado
como unidade**. Se tudo isso fosse tratado como sobrepreço, o relatório ficaria cheio de falsos
positivos. A regra (≥ 10× o teto ou o mercado) separa esses casos em
`PROVAVEL_ERRO_DE_UNIDADE`, o que também é um achado útil sobre **qualidade dos dados públicos**.

### Padrões pesam mais que casos isolados

`ranking_orgaos.csv` agrupa por órgão. Um item fora da curva pode ser erro; **9 de 14 itens** do
mesmo órgão, com o mesmo fornecedor, é um padrão. Esse tipo de leitura transforma uma lista de
alertas em algo que um auditor consegue usar.

## 6. Banco de dados

- **Schema `fairrx`**, recriado a cada carga (*full refresh*). Como os dados são recalculados do
  zero todo mês, não há o que mesclar. Para guardar histórico, o próximo passo seria uma coluna
  `execucao_em` e carga incremental.
- **Visões** (`load/views.sql`): `vw_indicios`, `vw_por_estado`, `vw_preco_vs_teto`. Elas deixam
  as perguntas de negócio prontas para um Metabase ou Superset.
- **Dois bugs reais na carga:**
  1. `idCompraItem` tem 22 dígitos e estourava o `BIGINT`. Identificadores agora são lidos como
     texto. Regra geral: **identificador não é número**, mesmo que só tenha dígitos.
  2. `to_sql(method="multi")` com 5.000 linhas × 35 colunas passava de **65.535 parâmetros**, o
     limite do PostgreSQL por comando. O lote caiu para 1.000 linhas.

## 7. Testes

| Tipo | Onde | O que garante |
|---|---|---|
| Unidade | `test_normalizacao.py` | regex de dose, forma, unidades, sais e preço BR |
| Regra de negócio | `test_cmed.py`, `test_analise.py` | CAP→PMVG, maior teto, cada status |
| Extração | `test_extract.py` | paginação, filtro de data e planilha, com HTTP falso |
| Ponta a ponta | `test_pipeline.py` | arquivos gerados, relatório e painel abrindo sem erro |
| Banco | `test_postgres.py` | carga, tipos, idempotência e visões (PostgreSQL real no CI) |
| Integração | `test_integracao.py` | as APIs do governo ainda têm o formato esperado |

As *fixtures* (`conftest.py`) foram montadas com **textos reais** das fontes, porque os bugs
aparecem justamente nos formatos estranhos. O teste de integração roda antes de cada execução
mensal: se o governo mudar uma coluna, o pipeline falha cedo e com uma mensagem clara, em vez de
publicar números errados.

## 8. O que eu faria a seguir

1. **PNCP como segunda fonte de compras**, com casamento de texto livre (TF-IDF ou *embeddings*)
   e o CATMAT como gabarito para treinar e validar.
2. **Teto por UF**, aplicando a alíquota de ICMS de cada estado em vez da maior.
3. **Histórico**: carga incremental e série temporal por órgão e fornecedor.
4. **Mais formas**: soluções orais em frasco (precisa normalizar volume) e associações.
5. **Parquet + DuckDB** na camada intermediária, se o volume crescer.

## 9. Perguntas prováveis de entrevista

**"Qual foi a parte mais difícil?"**
O casamento entre as fontes, principalmente a unidade. A CMED vende caixa; a compra é por
comprimido. Tive que interpretar a apresentação (`CX 50 BL X 10` = 500 unidades) e, nos
injetáveis, converter concentração × volume em dose por ampola.

**"Como você sabe que o resultado está certo?"**
De três formas: testes com textos reais das fontes; checagem dos dados reais (a mediana do
preço pago fica em ~6% do teto, o que é coerente com compras públicas em escala); e leitura dos
casos marcados, que foi o que revelou o problema da liberação controlada e os erros de unidade.
Também deixo explícito o que **não** foi analisado (coluna `motivo`).

**"Por que o teto mais alto e não o mais baixo?"**
Porque o objetivo é apontar indícios, não acusar. O mais alto garante que quem foi marcado pagou
mais do que **qualquer** marca poderia cobrar. É uma troca consciente entre precisão e cobertura.

**"E os falsos positivos?"**
São tratados em camadas: forma incompatível é descartada, erro de unidade vai para um status
próprio, a confiança é marcada, e o relatório diz em destaque que é indício e não prova.

**"Por que não usou Airflow / Spark / dbt?"**
Pelo tamanho do problema: dezenas de milhares de linhas por mês e três etapas. pandas resolve em
segundos e o GitHub Actions agenda de graça. Eu usaria Spark com volumes que não cabem em
memória, Airflow com muitas dependências entre tarefas, e dbt se as transformações estivessem
no banco (as visões SQL são um começo nessa direção).

**"Como o pipeline se comporta se uma API cair?"**
A sessão HTTP tenta de novo com espera crescente (2, 4, 8, 16 s) em erros 429/5xx. Se mesmo
assim falhar, o job falha e não publica nada: é melhor não atualizar do que publicar dados
pela metade. O teste de integração detecta mudanças de formato antes da extração.

**"Que impacto isso tem?"**
O relatório aponta quanto foi pago acima do mercado e em quais órgãos isso se repete. Isso é
exatamente o tipo de triagem que tribunais de contas e jornalistas de dados fazem manualmente.
