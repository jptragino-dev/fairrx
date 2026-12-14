import json, re, urllib.request, io, time, urllib.parse, collections

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) fairrx/0.1", "Accept": "application/json, */*"}
def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read()
def tryit(name, fn):
    print("\n" + "=" * 20, name, "=" * 20, flush=True)
    try: fn()
    except Exception as e: print("ERRO:", repr(e), getattr(e, "read", lambda: b"")()[:300])

def pmvg():
    import openpyxl
    d = get("https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos/arquivos/lista_pmvg_20261209_150724390.xlsx/@@download/file")
    wb = openpyxl.load_workbook(io.BytesIO(d), read_only=True); ws = wb["Lista PMVG"]; ws.reset_dimensions()
    n = 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i < 4: print(i, list(row))
        n = i
    print("total linhas", n)

PDMS = {}
def pdms():
    page = 1
    while True:
        j = json.loads(get(f"https://dadosabertos.compras.gov.br/modulo-material/3_consultarPdmMaterial?pagina={page}&tamanhoPagina=500&codigoClasse=6505"))
        for r in j["resultado"]:
            PDMS[r["nomePdm"]] = r["codigoPdm"]
        if j["paginasRestantes"] == 0: break
        page += 1
    print("PDMs na classe 6505:", len(PDMS), "paginas", page)
    for k in ["DIPIRONA", "AMOXICILINA", "LOSARTANA", "INSULINA", "OMEPRAZOL", "METFORMINA", "PARACETAMOL", "CEFTRIAXONA", "ENOXAPARINA"]:
        print(k, {n: c for n, c in PDMS.items() if k in n})

def pesquisa():
    code = next(c for n, c in PDMS.items() if n.startswith("DIPIRONA"))
    u = f"https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=500&tipo=codigoPdm&codigo={code}&dataCompraInicio=2026-06-01"
    t = time.time(); j = json.loads(get(u)); print("tempo", round(time.time() - t, 1), "total", j["totalRegistros"], "paginas", j["totalPaginas"])
    rs = j["resultado"]
    print(json.dumps(rs[0], ensure_ascii=False, indent=1))
    print(collections.Counter((r["siglaUnidadeFornecimento"], r["nomeUnidadeFornecimento"], r["capacidadeUnidadeFornecimento"], r["siglaUnidadeMedida"]) for r in rs).most_common(15))
    print(collections.Counter(r["descricaoItem"] for r in rs).most_common(10))
    print(collections.Counter((r["esfera"], r["estado"]) for r in rs).most_common(10))
    for r in rs[:15]:
        print(r["precoUnitario"], r["quantidade"], r["siglaUnidadeFornecimento"], r["marca"], "|", (r["descricaoDetalhadaItem"] or "")[:120])

tryit("PMVG", pmvg)
tryit("PDMS", pdms)
tryit("PESQUISA", pesquisa)
