#!/usr/bin/env python3
"""precos_hayamax.py — Catálogo + preço logado da Hayamax (loja B2B loja.hayamax.com.br).

A loja monta a vitrine por JavaScript, então a coleta abre cada categoria num navegador
(Playwright/Chrome) já logado e lê os cards: nome, código, link, preço e disponibilidade.
Saída: dados/catalogo_hayamax.json (mesmo formato dos outros catálogos + preco/preco_data).

Sessão: igual ao precos_mazer.py — `--login` abre o Chrome, login humano (sem senha em
arquivo), a sessão vai para .hayamax_profile/sessao.json (gitignorado).

Uso:
  python precos_hayamax.py --login
  python precos_hayamax.py --explorar        # lista categorias e nº de produtos (não grava)
  python precos_hayamax.py                   # coleta as categorias de CATEGORIAS
"""
import argparse
import datetime
import json
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

from comum import DADOS

BASE = "https://loja.hayamax.com.br"
PERFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".hayamax_profile")
ESTADO = os.path.join(PERFIL, "sessao.json")
SAIDA = os.path.join(DADOS, "catalogo_hayamax.json")
LOGADO = re.compile(r"B2G SUPPLY", re.I)
# categorias da loja que têm produto das nossas linhas (levantado com --explorar, 13/dez/2026);
# a categoria do filtro sai do NOME do produto (categoria_nome), não da árvore da loja
CATEGORIAS = ["informatica-perifericos-headsets-e-fones", "informatica-perifericos-kits-mouse-e-teclado",
              "informatica-perifericos-mouses", "informatica-perifericos-teclados", "informatica-perifericos-webcams",
              "informatica-perifericos-armazenamento", "informatica-hardware-monitores",
              "casa-materiais-eletricos-protecao-e-armazenamento-de-energia"]


def categoria_nome(nome: str) -> str | None:
    n = nome.lower()
    if re.search(r"mouse ?pad|suporte|cabo|adaptador|hub|bateria|carregador|filtro de linha|regua|tomada", n):
        return None
    if re.match(r"(kit|combo)", n) or re.match(r"(mini )?(mouse|teclado)", n):
        return "Teclado/Mouse"
    if re.match(r"(headset|fone|headphone)", n):
        return "Headset/Fone"
    if re.match(r"(webcam|web cam|camera web)", n):
        return "Webcam"
    if re.match(r"(nobreak|no-break|no break)", n):
        return "Nobreak"
    if re.match(r"estabilizador", n):
        return "Estabilizador"
    if re.match(r"monitor", n):
        return "Monitor"
    if re.match(r"(ssd|memoria|memória|pen ?drive|hd externo)", n):
        return "Armazenamento"
    return None


def login():
    os.makedirs(PERFIL, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE + "/entrar-cliente")
        pg.bring_to_front()
        print("Faça login na janela aberta. Aguardando até 10 min...", flush=True)
        for _ in range(200):
            time.sleep(3)
            try:
                if LOGADO.search(pg.content()):
                    ctx.storage_state(path=ESTADO)
                    print("Login OK — sessão salva.", flush=True)
                    break
            except Exception:
                pass
        else:
            print("Login não detectado.", file=sys.stderr)
        ctx.close()


def login_auto() -> bool:
    """Login sem janela (Chrome fora da tela) com HAYAMAX_EMAIL (é o CNPJ) / HAYAMAX_PASSWORD do .env — página
    /entrar-cliente (mudou em dez/2026). Autorizado pelo usuário 22/dez/2026; erro de preenchimento nunca imprime
    o valor digitado. Sessão salva em ESTADO (storage_state) pro coletar()."""
    from dotenv import dotenv_values
    env = {**dotenv_values(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")), **os.environ}

    def seguro(f, *a):
        try:
            f(*a)
            return True
        except Exception as e:   # mensagem do Playwright repete o valor digitado (senha): nunca imprimir
            print(f"login automático Hayamax: falha ao preencher ({type(e).__name__})", file=sys.stderr)
            return False

    os.makedirs(PERFIL, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome",
                                                   args=["--window-position=-32000,-32000"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE + "/entrar-cliente", timeout=60000)
        pg.wait_for_timeout(5000)
        if not LOGADO.search(pg.content()):
            ok = (seguro(pg.locator("input[name='customer[stcd1]']").first.fill, env.get("HAYAMAX_EMAIL") or "")
                  and seguro(pg.locator("input[name='customer[password]']").first.fill, env.get("HAYAMAX_PASSWORD") or ""))
            if ok:
                seguro(pg.get_by_role("button", name=re.compile(r"^Entrar$")).first.click)
                pg.wait_for_timeout(9000)
        logado = bool(LOGADO.search(pg.content()))
        if logado:
            ctx.storage_state(path=ESTADO)
        ctx.close()
    print("login automático Hayamax: " + ("OK — sessão salva" if logado else "falhou"), flush=True)
    return logado


def _abrir(p):
    if not os.path.exists(ESTADO):
        raise SystemExit("Sem sessão Hayamax — rode: python precos_hayamax.py --login")
    nav = p.chromium.launch(headless=True, channel="chrome")
    return nav, nav.new_context(storage_state=ESTADO)


def _ir(pg, url):
    """Página nunca fica 'networkidle' (scripts de rastreamento): espera o documento e os cards."""
    pg.goto(url, wait_until="domcontentloaded", timeout=90000)
    try:
        pg.wait_for_function(r"() => /C[óo]d\.\s*\d+|Nenhum produto|n[ãa]o encontrad/i.test(document.body.innerText)", timeout=20000)
    except Exception:
        pass
    pg.wait_for_timeout(1500)


def cards(pg) -> list[dict]:
    """Lê os cards da vitrine renderizada (cada card tem 'Cód. N' e um link de produto)."""
    return pg.evaluate(r"""() => {
      const out = [];
      for (const e of document.querySelectorAll('*')) {
        if (e.children.length || !/C[óo]d\.\s*\d+/.test(e.textContent)) continue;
        // sobe até o bloco do card: 1 só "Cód." e com preço (R$) ou "Indisponível"
        let c = e, card = null;
        for (let i = 0; i < 10 && c; i++) {
          c = c.parentElement; if (!c) break;
          const tx = c.innerText || '';
          if ((tx.match(/C[óo]d\.\s*\d+/g) || []).length > 1) break;
          if (c.querySelector('a[href]') && /R\$\s?[1-9][\d.]*,\d{2}|indispon/i.test(tx)) { card = c; break; }
        }
        c = card;
        if (!c) continue;
        const t = c.innerText.replace(/\s+/g, ' ');
        const a = [...c.querySelectorAll('a[href]')].find(x => x.textContent.trim().length > 8) || c.querySelector('a[href]');
        const pr = (t.match(/R\$\s?([1-9][\d.]*,\d{2})/) || [])[1] || null;
        out.push({cod: (e.textContent.match(/\d+/) || [''])[0], nome: a ? a.textContent.trim() : '', link: a ? a.href : '',
                  preco: pr, indisponivel: !(pr && /(?<![Ii]n)[Dd]ispon[íi]vel\s+[A-Z]{2,3}/.test(t)),
                  cds: (t.match(/(?<![Ii]n)[Dd]ispon[íi]vel\s+([A-Z]{2,3})/g) || []).map(x => x.split(/\s+/).pop()).join(','),
                  texto: t.slice(0, 400)});
      }
      return out;
    }""")


def ler_categoria(pg, caminho: str) -> list[dict]:
    todos, vistos = [], set()
    for n in range(1, 40):
        _ir(pg, f"{BASE}/categoria/{caminho}" + (f"?p={n}" if n > 1 else ""))
        if not LOGADO.search(pg.content()):
            raise SystemExit("Sessão Hayamax expirada — rode: python precos_hayamax.py --login")
        novos = [c for c in cards(pg) if c["cod"] and c["cod"] not in vistos]
        if not novos:
            break
        for c in novos:
            vistos.add(c["cod"])
        todos += novos
        time.sleep(0.5)
    return todos


def explorar():
    with sync_playwright() as p:
        nav, ctx = _abrir(p)
        pg = ctx.new_page()
        _ir(pg, BASE + "/categoria/informatica")
        cats = pg.evaluate("""() => [...new Set([...document.querySelectorAll('a[href*="/categoria/"]')]
                                .map(a => a.href.split('/categoria/')[1].split('?')[0]))]""")
        alvo = [c for c in cats if re.search(r"informatica|head|fone|microfone|webcam|perif|mouse|teclad|nobreak|energia|pen|memoria|armazen", c)]
        print(f"{len(alvo)} categorias candidatas")
        for c in alvo:
            cs = ler_categoria(pg, c)
            disp = [x for x in cs if not x["indisponivel"] and x["preco"]]
            ex = "; ".join(f"{x['nome'][:40]} R$ {x['preco']}" for x in disp[:2])
            print(f"{c[:70]:70} | {len(cs):4} produtos | {len(disp):4} disponíveis c/ preço | {ex}", flush=True)
        nav.close()


def coletar():
    hoje = datetime.date.today().isoformat()
    out = []
    with sync_playwright() as p:
        nav, ctx = _abrir(p)
        pg = ctx.new_page()
        vistos = set()
        for caminho in CATEGORIAS:
            for c in ler_categoria(pg, caminho):
                cat = categoria_nome(c["nome"])
                if not cat or c["cod"] in vistos:
                    continue
                vistos.add(c["cod"])
                out.append({"fornecedor": "Hayamax", "categoria": cat, "sku": c["cod"], "nome": c["nome"], "link": c["link"],
                            "preco": None if c["indisponivel"] or not c["preco"] else float(c["preco"].replace(".", "").replace(",", ".")),
                            "estoque": c["cds"], "preco_data": hoje, "specs": {}, "texto": c["texto"]})
            print(caminho, "ok", flush=True)
        nav.close()
    json.dump(out, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"catálogo Hayamax: {len(out)} produtos, {sum(1 for x in out if x['preco'])} disponíveis c/ preço")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--login-auto", action="store_true", help="login sem janela com as credenciais do .env")
    ap.add_argument("--explorar", action="store_true")
    a = ap.parse_args()
    if a.login_auto:
        sys.exit(0 if login_auto() else 1)
    login() if a.login else explorar() if a.explorar else coletar()
