#!/usr/bin/env python3
"""precos_mazer.py — Preço logado da Mazer para os produtos do catálogo (catalogo_mazer.json).

Preço = "Preço c/ST" (todos os impostos + ST recolhida pela Mazer), o menor entre os CDs com
estoque > 0. Produto esgotado (sem tabela de preço) fica com preco = None. Grava no próprio
catálogo: preco, estoque ("CD:qtd,..."), preco_data.

Sessão: perfil próprio em cotacao_informatica/.mazer_profile (gitignorado) + sessao.json com os
cookies da sessão (o cookie de login da Mazer é de sessão, some ao fechar o navegador). Login é
humano: `--login` abre o Chrome, você entra no site e a janela fecha sozinha. Nenhuma senha fica
em arquivo. Sessão expirada no servidor = o script para e pede `--login` de novo.

Uso:
  python precos_mazer.py --login                  # 1x, ou quando a sessão expirar
  python precos_mazer.py                          # todos os produtos do catálogo
  python precos_mazer.py --links lista.txt        # só os links da lista (1 por linha)
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

from comum import DADOS

BASE = "https://www.mazer.com.br"
PERFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".mazer_profile")
# cookie de login da Mazer é de sessão (sem validade): o perfil sozinho perde o login ao fechar.
# storage_state guarda também os cookies de sessão; vale até o servidor expirar a sessão.
ESTADO = os.path.join(PERFIL, "sessao.json")
CATALOGO = os.path.join(DADOS, "catalogo_mazer.json")
PAUSA = 0.35


def num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def ler_tabela(h: str):
    """[(cd, estoque, preco_cst)] da tabela 'Preço s/ST | Preço c/ST'; [] se esgotado."""
    m = re.search(r"<table.*?Pre[çc]o s/ST.*?</table>", h, re.S | re.I)
    if not m:
        return []
    out = []
    for tr in re.findall(r"<tr.*?</tr>", m.group(0), re.S | re.I)[1:]:
        td = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td.*?</td>", tr, re.S | re.I)]
        if len(td) >= 6 and re.fullmatch(r"[\d.]+", td[1] or "x") and re.fullmatch(r"[\d.]+,\d{2}", td[5] or "x"):
            out.append((td[0], int(td[1].replace(".", "")), num(td[5])))
    return out


def login():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE)
        pg.bring_to_front()
        print("Faça login na janela aberta. Aguardando até 10 min...", flush=True)
        for _ in range(200):
            time.sleep(3)
            try:
                if re.search(r"logoff", pg.content(), re.I):
                    ctx.storage_state(path=ESTADO)
                    print("Login OK — sessão salva.", flush=True)
                    break
            except Exception:
                pass
        else:
            print("Login não detectado.", file=sys.stderr)
        ctx.close()


def coletar(links: list[str]) -> dict:
    res = {}
    with sync_playwright() as p:
        if not os.path.exists(ESTADO):
            raise SystemExit("Sem sessão Mazer — rode: python precos_mazer.py --login")
        nav = p.chromium.launch(headless=True, channel="chrome")
        ctx = nav.new_context(storage_state=ESTADO)
        for i, u in enumerate(links, 1):
            url = u if u.startswith("http") else BASE + u
            try:
                h = ctx.request.get(url, timeout=60000).text()
            except Exception as e:
                print("erro", url, e, file=sys.stderr)
                continue
            if not re.search(r"logoff", h, re.I):
                nav.close()
                raise SystemExit("Sessão Mazer expirada — rode: python precos_mazer.py --login")
            ok = [r for r in ler_tabela(h) if r[1] > 0]
            res[url] = {"preco": min(r[2] for r in ok) if ok else None,
                        "estoque": ",".join(f"{cd}:{q}" for cd, q, _ in ok)}
            if i % 25 == 0:
                print(f"{i}/{len(links)} — com preço: {sum(1 for v in res.values() if v['preco'])}", flush=True)
            time.sleep(PAUSA)
        nav.close()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--links", help="arquivo com 1 link de produto por linha (padrão: catálogo inteiro)")
    a = ap.parse_args()
    if a.login:
        return login()
    cat = json.load(open(CATALOGO, encoding="utf-8"))
    links = [l.strip() for l in open(a.links, encoding="utf-8") if l.strip()] if a.links else [p["link"] for p in cat]
    res = coletar(links)
    hoje = datetime.date.today().isoformat()
    n = 0
    for p in cat:
        r = res.get(p["link"])
        if r is not None:
            p.update(preco=r["preco"], estoque=r["estoque"], preco_data=hoje)
            n += 1
    json.dump(cat, open(CATALOGO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"catálogo atualizado: {n} produtos, {sum(1 for v in res.values() if v['preco'])} com preço (resto esgotado)")


if __name__ == "__main__":
    main()
