import json, re, urllib.request, io, time, urllib.parse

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
        print("ERRO:", repr(e), getattr(e, "read", lambda: b"")()[:300])

def pmvg():
    import openpyxl
    st, h, d = get("https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos/arquivos/lista_pmvg_20261209_150724390.xlsx/@@download/file")
    wb = openpyxl.load_workbook(io.BytesIO(d), read_only=True); ws = wb.active; ws.reset_dimensions()
    print(wb.sheetnames)
    n = 0
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if 32 <= i <= 50:
            print(i, [str(c)[:40] if c is not None else None for c in row])
        n = i
    print("total linhas", n)

def material_paths():
    st, h, d = get("https://dadosabertos.compras.gov.br/v3/api-docs")
    j = json.loads(d)
    for p, v in j["paths"].items():
        if "material" in p.lower():
            print(p, [x["name"] for m in v.values() for x in m.get("parameters", [])])

def catmat_dipirona():
    # tenta achar PDM pelo nome
    for u in ["https://dadosabertos.compras.gov.br/modulo-material/3_consultarPdmMaterial?pagina=1&tamanhoPagina=20&codigoClasse=6505&nomePdm=DIPIRONA",
              "https://dadosabertos.compras.gov.br/modulo-material/4_consultarItemMaterial?pagina=1&tamanhoPagina=20&codigoClasse=6505&descricaoItem=DIPIRONA"]:
        try:
            st, h, d = get(u); print(u); print(d.decode()[:2500])
        except Exception as e:
            print(u, e)

def pesquisa():
    for q in [{"tipo": "codigoItemCatalogo", "codigo": "267639"}, {"tipo": "codigoItemCatalogo", "codigo": "271747"},
              {"tipo": "codigoItemCatalogo", "codigo": "391003"}]:
        u = "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=10&" + urllib.parse.urlencode(q)
        try:
            st, h, d = get(u); j = json.loads(d)
            print(u, j.get("totalRegistros")); print(json.dumps(j.get("resultado", [])[:2], ensure_ascii=False, indent=1)[:3000])
        except Exception as e:
            print(u, e, getattr(e, "read", lambda: b"")()[:300])

def pncp_meds():
    st, h, d = get("https://pncp.gov.br/api/search/?q=%22aquisi%C3%A7%C3%A3o%20de%20medicamentos%22&tipos_documento=edital&ordenacao=-data&pagina=1&tam_pagina=10&status=encerradas")
    j = json.loads(d); print("total", j.get("total"))
    for c in j["items"][:10]:
        print(c["orgao_cnpj"], c["ano"], c["numero_sequencial"], c["uf"], c["esfera_id"], c["tem_resultado"], c["description"][:100])
    for c in j["items"]:
        if not c["tem_resultado"]: continue
        base = f"https://pncp.gov.br/api/pncp/v1/orgaos/{c['orgao_cnpj']}/compras/{c['ano']}/{c['numero_sequencial']}"
        st, h, d = get(base + "/itens?pagina=1&tamanhoPagina=50"); itens = json.loads(d)
        print("COMPRA", base, len(itens))
        for it in itens[:25]:
            print("  >", it["numeroItem"], it.get("descricao", "")[:140], "|", it.get("unidadeMedida"), "|", it.get("valorUnitarioEstimado"), "|", it.get("catalogoCodigoItem"), it.get("ncmNbsCodigo"), it.get("temResultado"))
        res = [i for i in itens if i.get("temResultado")]
        if res:
            st, h, d = get(base + f"/itens/{res[0]['numeroItem']}/resultados")
            r = json.loads(d)[0]
            print({k: r[k] for k in r if k in ("valorUnitarioHomologado", "quantidadeHomologada", "niFornecedor", "nomeRazaoSocialFornecedor", "dataResultado", "situacaoCompraItemResultadoNome")})
            break

tryit("PMVG", pmvg)
tryit("MATERIAL PATHS", material_paths)
tryit("CATMAT", catmat_dipirona)
tryit("PESQUISA", pesquisa)
tryit("PNCP MEDS", pncp_meds)
