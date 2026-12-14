"""Sondagem temporária dos formatos das fontes de dados (roda no GitHub Actions)."""
import json, re, urllib.request, io, csv, sys

UA = {"User-Agent": "fairrx-probe/0.1", "Accept": "*/*"}

def get(url, limit=None):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read(limit) if limit else r.read()
        return r.status, dict(r.headers), data

def section(t):
    print("\n" + "=" * 20, t, "=" * 20, flush=True)

def tryit(name, fn):
    section(name)
    try:
        fn()
    except Exception as e:
        print("ERRO:", repr(e))

def anvisa_csv():
    st, h, d = get("https://dados.anvisa.gov.br/dados/TA_PRECO_MEDICAMENTO.csv", 6000)
    print(st, h.get("Content-Type"), h.get("Content-Length"))
    print(d.decode("latin-1")[:4000])

def cmed_page():
    st, h, d = get("https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/cmed/precos")
    html = d.decode("utf-8", "ignore")
    for m in sorted(set(re.findall(r'href="([^"]+\.(?:xls|xlsx|csv|zip|pdf)[^"]*)"', html, re.I)))[:40]:
        print(m)

def pncp_contratacoes():
    url = ("https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao?dataInicial=20261101"
           "&dataFinal=20261103&codigoModalidadeContratacao=6&pagina=1&tamanhoPagina=50")
    st, h, d = get(url)
    j = json.loads(d)
    print({k: v for k, v in j.items() if k != "data"})
    first = j["data"][0]
    print(json.dumps(first, ensure_ascii=False, indent=1)[:3000])
    meds = [c for c in j["data"] if re.search(r"medicament|farmac", c.get("objetoCompra", ""), re.I)]
    print("medicamentos na pagina:", len(meds))
    for c in meds[:5]:
        print(c["orgaoEntidade"]["cnpj"], c["anoCompra"], c["sequencialCompra"], c["objetoCompra"][:120])
    if meds:
        c = meds[0]
        base = f"https://pncp.gov.br/api/pncp/v1/orgaos/{c['orgaoEntidade']['cnpj']}/compras/{c['anoCompra']}/{c['sequencialCompra']}"
        st, h, d = get(base + "/itens?pagina=1&tamanhoPagina=10")
        itens = json.loads(d)
        print("ITENS tipo:", type(itens).__name__)
        print(json.dumps(itens[:2] if isinstance(itens, list) else itens, ensure_ascii=False, indent=1)[:3000])
        lst = itens if isinstance(itens, list) else itens.get("data", [])
        for it in lst[:5]:
            if it.get("temResultado"):
                st, h, d = get(base + f"/itens/{it['numeroItem']}/resultados")
                print("RESULTADO:", json.dumps(json.loads(d), ensure_ascii=False, indent=1)[:2000])
                break

def compras_preco():
    url = "https://dadosabertos.compras.gov.br/modulo-material/4_consultarItemMaterial?pagina=1&tamanhoPagina=10&codigoGrupo=65&codigoClasse=6505"
    st, h, d = get(url)
    print(d.decode()[:3000])

def compras_pesquisa():
    url = "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=10&codigoItemCatalogo=267639"
    st, h, d = get(url)
    print(d.decode()[:3000])

tryit("ANVISA CSV", anvisa_csv)
tryit("CMED PAGE", cmed_page)
tryit("PNCP", pncp_contratacoes)
tryit("CATMAT 6505", compras_preco)
tryit("PESQUISA PRECO", compras_pesquisa)
