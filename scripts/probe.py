import json, re, urllib.request, io, time

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) fairrx/0.1", "Accept": "application/json, */*"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.status, dict(r.headers), r.read()

def tryit(name, fn):
    print("\n" + "=" * 20, name, "=" * 20, flush=True)
    try:
        fn()
    except Exception as e:
        print("ERRO:", repr(e))

def pmvg():
    import openpyxl
    st, h, d = get("https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos/arquivos/lista_pmvg_20261209_150724390.xlsx/@@download/file")
    wb = openpyxl.load_workbook(io.BytesIO(d), read_only=True); ws = wb.active; ws.reset_dimensions()
    hdr = None; n = 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if hdr is None and row and row[0] and str(row[0]).startswith("SUBST"):
            hdr = i; print("HEADER", i, list(row)); continue
        if hdr is not None:
            n += 1
            if n <= 3: print(list(row))
    print("linhas de dados", n)

def swagger():
    st, h, d = get("https://dadosabertos.compras.gov.br/v3/api-docs")
    j = json.loads(d)
    for p in ["/modulo-pesquisa-preco/1_consultarMaterial", "/modulo-pesquisa-preco/2_consultarMaterialDetalhe"]:
        for m in j["paths"][p].values():
            for x in m.get("parameters", []):
                print(p, x["name"], x.get("required"), x.get("description"), x.get("schema"))

def pesquisa():
    for u in ["https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=10&codigoItemCatalogo=271747",
              "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/2_consultarMaterialDetalhe?pagina=1&tamanhoPagina=10&codigoItemCatalogo=271747",
              "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=10&codigoItemCatalogo=267639&dataCompraInicio=2026-01-01"]:
        try:
            st, h, d = get(u); print(u); print(d.decode()[:3000])
        except Exception as e:
            print(u, e, getattr(e, "read", lambda: b"")()[:500])

def pncp_search():
    for attempt in range(3):
        try:
            st, h, d = get("https://pncp.gov.br/api/search/?q=medicamentos&tipos_documento=edital&ordenacao=-data&pagina=1&tam_pagina=5&status=encerradas")
            break
        except Exception as e:
            print("tentativa", attempt, e); time.sleep(5)
    else:
        return
    j = json.loads(d)
    print(list(j.keys()), j.get("total"))
    items = j.get("items", [])
    print(json.dumps(items[:1], ensure_ascii=False, indent=1)[:2000])
    for c in items[:5]:
        cnpj, ano, seq = c.get("orgao_cnpj"), c.get("ano"), c.get("numero_sequencial")
        base = f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}"
        st, h, d = get(base + "/itens?pagina=1&tamanhoPagina=50")
        itens = json.loads(d)
        res = [i for i in itens if i.get("temResultado")]
        print("compra", cnpj, ano, seq, "itens", len(itens), "com resultado", len(res))
        if res:
            print(json.dumps(res[0], ensure_ascii=False, indent=1)[:2500])
            st, h, d = get(base + f"/itens/{res[0]['numeroItem']}/resultados")
            print("RESULTADO", json.dumps(json.loads(d), ensure_ascii=False, indent=1)[:2000])
            for it in res[:15]:
                print("  >", it.get("descricao", "")[:150], "|", it.get("unidadeMedida"), "|", it.get("valorUnitarioEstimado"))
            return

tryit("PMVG", pmvg)
tryit("SWAGGER", swagger)
tryit("PESQUISA", pesquisa)
tryit("PNCP SEARCH", pncp_search)
