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


def login_auto() -> bool:
    """Login sem janela com MAZER_EMAIL / MAZER_PASSWORD do .env (lote diário, 22/dez/2026). Captcha ou
    senha errada = False (não tenta contornar; o lote avisa em U1 e fica o login humano `--login`)."""
    from dotenv import dotenv_values
    env = {**dotenv_values(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")), **os.environ}
    usuario, senha = env.get("MAZER_EMAIL"), env.get("MAZER_PASSWORD")
    if not usuario or not senha:
        print("login automático: MAZER_EMAIL/MAZER_PASSWORD ausentes no .env", file=sys.stderr)
        return False
    os.makedirs(PERFIL, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=True, channel="chrome")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE, timeout=60000)
        if not re.search(r"logoff", pg.content(), re.I):
            pg.fill("#credential-username", usuario)
            pg.fill("#credential-password", senha)
            pg.click("input[name=top_login]")
            pg.wait_for_timeout(6000)
        ok = bool(re.search(r"logoff", pg.content(), re.I))
        if ok:
            ctx.storage_state(path=ESTADO)
        ctx.close()
    print("login automático Mazer: " + ("OK — sessão salva" if ok else "falhou (captcha ou senha?)"), flush=True)
    return ok


def coletar(links: list[str], workers: int = 4) -> dict:
    """HTTP direto c/ os cookies da sessão (requests), 4 em paralelo: 2x mais rápido que o navegador
    e preço idêntico (benchmark 13/dez/2026: 44 -> 88 págs/min, 40/40 preços iguais; 8 workers não ganha)."""
    import requests
    from concurrent.futures import ThreadPoolExecutor
    if not os.path.exists(ESTADO):
        raise SystemExit("Sem sessão Mazer — rode: python precos_mazer.py --login")
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
    for c in json.load(open(ESTADO, encoding="utf-8"))["cookies"]:
        if "mazer" in c["domain"]:
            s.cookies.set(c["name"], c["value"], domain=c["domain"], path=c.get("path", "/"))
    res, expirou = {}, []

    def um(u):
        url = u if u.startswith("http") else BASE + u
        if expirou:
            return
        for tent in range(3):
            try:
                h = s.get(url, timeout=60).text
                break
            except Exception as e:
                if tent == 2:
                    print("erro", url, e, file=sys.stderr)
                    return
                time.sleep(2)
        if not re.search(r"logoff", h, re.I):
            expirou.append(url)
            return
        ok = [r for r in ler_tabela(h) if r[1] > 0]
        res[url] = {"preco": min(r[2] for r in ok) if ok else None, "estoque": ",".join(f"{cd}:{q}" for cd, q, _ in ok),
                    "precos_cd": {cd: pr for cd, q, pr in ok}}  # preço varia por CD (até 21%, média 3,3%: 13/dez)
        if len(res) % 50 == 0:
            print(f"{len(res)}/{len(links)} — com preço: {sum(1 for v in res.values() if v['preco'])}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(um, links))
    if expirou:
        raise SystemExit("Sessão Mazer expirada — rode: python precos_mazer.py --login")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--login-auto", action="store_true", help="login sem janela com as credenciais do .env")
    ap.add_argument("--links", help="arquivo com 1 link de produto por linha (padrão: catálogo inteiro)")
    a = ap.parse_args()
    if a.login:
        return login()
    if a.login_auto:
        sys.exit(0 if login_auto() else 1)
    cat = json.load(open(CATALOGO, encoding="utf-8"))
    links = [l.strip() for l in open(a.links, encoding="utf-8") if l.strip()] if a.links else [p["link"] for p in cat]
    res = coletar(links)
    hoje = datetime.date.today().isoformat()
    n = 0
    for p in cat:
        r = res.get(p["link"])
        if r is not None:
            p.update(preco=r["preco"], estoque=r["estoque"], precos_cd=r.get("precos_cd", {}), preco_data=hoje)
            n += 1
    json.dump(cat, open(CATALOGO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"catálogo atualizado: {n} produtos, {sum(1 for v in res.values() if v['preco'])} com preço (resto esgotado)")


if __name__ == "__main__":
    main()
