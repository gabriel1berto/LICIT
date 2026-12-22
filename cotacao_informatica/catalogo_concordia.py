#!/usr/bin/env python3
"""catalogo_concordia.py — Catálogo + preço logado da Concórdia (www.concordia.inf.br).

Preço = "Por: R$ X à vista no boleto ou Pix" do card, logado com o CNPJ (padrão da aba "Cotação - Concórdia":
"Preço Concórdia (R$, logado CNPJ, à vista)"). Saída: dados/catalogo_concordia.json, mesmo formato dos outros
catálogos (categoria pelo nome; sem ficha técnica — o criterios.py lê o nome).

Resultado da busca = cards dentro de `.showcase__slide`; os `.product` do menu suspenso (main-menu) são vitrine
fixa e aparecem em toda busca — ignorados. Sessão no perfil .concordia_profile (gitignorado); se cair, tenta o
login automático com CONCORDIA_EMAIL / CONCORDIA_PASSWORD do .env (autorizado pelo usuário, 22/dez/2026) e, sem
sucesso, para e pede `--login` (login humano numa janela). Chrome fora da área visível da tela; nunca imprime
o valor digitado em erro de preenchimento.

Uso: python catalogo_concordia.py            # coleta tudo
     python catalogo_concordia.py --termo nobreak
     python catalogo_concordia.py --login    # abre o Chrome pra logar à mão
"""
import argparse
import datetime
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

from catalogo_oderco import _seguro, categoria
from comum import salvar

BASE = "https://www.concordia.inf.br"
BUSCA = BASE + "/loja/busca.php?palavra_busca={termo}&pg={pg}"
PERFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".concordia_profile")
ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
TERMOS = ["nobreak", "estabilizador", "monitor", "teclado", "mouse", "kit teclado mouse", "headset",
          "fone de ouvido", "webcam", "ssd", "memoria", "pen drive", "hd externo"]
MAX_PAGINAS = 30
ARGS_CHROME = ["--window-position=-32000,-32000"]
INDISPONIVEL = re.compile(r"indispon|esgotad|avise-me|sem estoque", re.I)


def ler_card(texto: str, nome: str, link: str) -> dict | None:
    """Produto a partir do card (puro). Preço = 'Por: R$ X à vista'; sem ele, o 1º R$ do card."""
    t = re.sub(r"\s+", " ", texto)
    nome = re.sub(r"\s+", " ", nome or "").strip()
    if not nome:
        return None
    m = re.search(r"Por:\s*R\$\s*([\d.]+,\d{2})", t) or re.search(r"R\$\s*([\d.]+,\d{2})", t)
    preco = float(m.group(1).replace(".", "").replace(",", ".")) if m and not INDISPONIVEL.search(t) else None
    return {"fornecedor": "Concórdia", "sku": link, "nome": nome, "categoria": categoria(nome), "link": link,
            "preco": preco, "specs": {}, "texto": nome}


def logado(pg) -> bool:
    return bool(pg.query_selector("a[href*='logout']"))


def login_auto(pg) -> bool:
    from dotenv import dotenv_values
    env = {**dotenv_values(ENV), **os.environ}
    pg.goto(BASE + "/my-account/login", timeout=60000)
    pg.wait_for_timeout(5000)
    if logado(pg):
        return True
    usuario = pg.locator("input[type=email], input[name*=email], input[name*=login], input[name*=cnpj]").first
    senha = pg.locator("input[type=password]").first
    ok = (_seguro(usuario.fill, env.get("CONCORDIA_EMAIL") or "")
          and _seguro(senha.fill, env.get("CONCORDIA_PASSWORD") or ""))
    if ok:
        _seguro(senha.press, "Enter")
        pg.wait_for_timeout(8000)
        pg.goto(BASE, timeout=60000)
        pg.wait_for_timeout(4000)
    return logado(pg)


def login_humano():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE + "/my-account/login")
        print("Faça login na janela aberta. Aguardando até 10 min...", flush=True)
        for _ in range(200):
            time.sleep(3)
            try:
                if logado(pg):
                    print("Login OK — sessão salva no perfil.", flush=True)
                    break
            except Exception:
                pass
        ctx.close()


def coletar(termos: list[str]) -> list[dict]:
    os.makedirs(PERFIL, exist_ok=True)
    vistos: dict[str, dict] = {}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome", args=ARGS_CHROME)
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE, timeout=60000)
        pg.wait_for_timeout(4000)
        if not logado(pg) and not login_auto(pg):
            ctx.close()
            raise SystemExit("Sessão Concórdia expirada — rode: python catalogo_concordia.py --login")
        for termo in termos:
            antes = len(vistos)
            for n in range(1, MAX_PAGINAS + 1):
                pg.goto(BUSCA.format(termo=termo.replace(" ", "+"), pg=n), timeout=60000)
                pg.wait_for_timeout(4000)
                novos = 0
                for card in pg.query_selector_all(".showcase__slide .product"):
                    el = card.query_selector("[class*=product__name], [class*=product__title], h2, h3")
                    a = card.query_selector("a[href]")
                    # text_content: cards fora da área visível do carrossel têm o texto oculto (inner_text vazio)
                    prod = ler_card(card.text_content() or "", el.text_content() if el else "",
                                    a.get_attribute("href") if a else "")
                    if prod and prod["link"] and prod["link"] not in vistos:
                        vistos[prod["link"]] = prod
                        novos += 1
                if not novos:
                    break
            print(f"{termo}: +{len(vistos) - antes} produtos (total {len(vistos)})", flush=True)
        ctx.close()
    hoje = datetime.date.today().isoformat()
    return [dict(p, preco_data=hoje) for p in vistos.values() if p["categoria"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--termo", action="append", help="busca só estes termos (padrão: TERMOS)")
    ap.add_argument("--login", action="store_true", help="abre o Chrome pra logar à mão")
    a = ap.parse_args()
    if a.login:
        return login_humano()
    out = coletar(a.termo or TERMOS)
    salvar("concordia", out)
    print(f"catálogo Concórdia: {len(out)} produtos, {sum(1 for x in out if x['preco'])} com preço")


if __name__ == "__main__":
    main()
