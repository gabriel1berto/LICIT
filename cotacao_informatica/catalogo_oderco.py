#!/usr/bin/env python3
"""catalogo_oderco.py — Catálogo + preço logado da Oderço (www.oderco.com.br, loja Magento B2B).

Preço = o que o portal mostra logado: "Valores com IPI + ST (Caso Houver)", por CD (PR/ES). Produto sem botão
"Adicionar" = indisponível (preco None, como esgotado na Mazer). Saída: dados/catalogo_oderco.json, mesmo formato
dos outros catálogos (categoria pelo nome; sem ficha técnica — o criterios.py lê o nome, CLAUDE.md §19).

Site atrás de Cloudflare: Chrome headless é bloqueado; Chrome normal passa sem desafio. Por isso abre o Chrome
de verdade, fora da área visível da tela (sem janela pro usuário). NÃO contorna desafio/captcha: se aparecer,
para e avisa. Login automático com ODERCO_EMAIL (é o CNPJ) / ODERCO_PASSWORD do .env (autorizado pelo usuário,
22/dez/2026); erro de preenchimento nunca imprime o valor digitado.

Uso: python catalogo_oderco.py            # coleta tudo (busca por termo, todas as páginas)
     python catalogo_oderco.py --termo nobreak
"""
import argparse
import datetime
import os
import re
import sys

from playwright.sync_api import sync_playwright

from comum import salvar

BASE = "https://www.oderco.com.br"
PERFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".oderco_profile")
ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
TERMOS = ["nobreak", "estabilizador", "monitor", "teclado", "mouse", "kit teclado mouse", "headset",
          "fone de ouvido", "webcam", "ssd", "memoria ram", "pen drive", "hd externo"]
MAX_PAGINAS = 40
ARGS_CHROME = ["--window-position=-32000,-32000"]   # janela fora da tela


def categoria(nome: str) -> str | None:
    """Categoria do catálogo pelo nome do produto (mesma regra das rodadas manuais de dez/2026)."""
    n = nome.lower()
    # acessório só quando o nome COMEÇA com ele ("NOBREAK ... 8 TOMADAS" não é régua de tomada)
    if re.match(r"(suporte|cabo |pedestal|bra[cç]o|mouse ?pad|cart[aã]o|leitor|hub|adaptador|case |bateria|"
                r"carregador|filtro de linha|r[eé]gua|tablet|celular|smartphone|gamepad|controle)", n):
        return None
    if re.match(r"(mouse|mini mouse|teclado)", n) or (re.match(r"(kit|combo)", n) and re.search(r"teclado|mouse", n)):
        return "Teclado/Mouse"   # "KIT 4 PANOS DE LIMPEZA" não é kit teclado+mouse (achado 22/dez/2026)
    if re.match(r"(fone|headset|headphone)", n):
        return "Headset/Fone"
    if re.match(r"(webcam|web cam|c[aâ]mera web)", n):
        return "Webcam"
    if re.match(r"(nobreak|no-break|no break)", n):
        return "Nobreak"
    if re.match(r"estabilizador", n):
        return "Estabilizador"
    if re.match(r"monitor", n):
        return "Monitor"
    if re.match(r"(ssd|mem[oó]ria|pen ?drive|hd externo|hd ext)", n):
        return "Armazenamento"
    return None


def ler_card(texto: str, link: str) -> dict | None:
    """Produto a partir do texto renderizado do card (puro). Ex.: 'SKU: CP210586 NOBREAK SMS ... R$ 899,90 PR
    Valores com IPI + ST ... Adicionar'."""
    t = re.sub(r"\s+", " ", texto).strip()
    m_sku = re.search(r"SKU:\s*(\S+)", t)
    m_preco = re.search(r"R\$\s*([\d.]+,\d{2})\s*([A-Z]{2})?", t)
    nome = t
    if m_sku:
        nome = t[m_sku.end():]
    if m_preco:
        nome = nome[:nome.find("R$")] if "R$" in nome else nome
    nome = re.sub(r"^-?\d+,\d+%\s*", "", nome).replace("Ver Preço", "").strip(" -")
    if not nome:
        return None
    # promoção com contagem regressiva troca o botão "Adicionar" pelo cronômetro: disponível é ter preço e
    # nenhum aviso de falta (achado 22/dez/2026: 44 de 67 nobreaks saíam sem preço com a regra "Adicionar")
    disponivel = bool(m_preco) and not re.search(r"Avise|Indispon|Esgotad|Ver Pre[cç]o", t, re.I)
    preco = float(m_preco.group(1).replace(".", "").replace(",", ".")) if (m_preco and disponivel) else None
    return {"fornecedor": "Oderço", "sku": m_sku.group(1) if m_sku else link, "nome": nome,
            "categoria": categoria(nome), "link": link, "preco": preco,
            "estoque": (m_preco.group(2) or "") if (m_preco and disponivel) else "",
            "specs": {}, "texto": nome}


def _seguro(f, *a) -> bool:
    try:
        f(*a)
        return True
    except Exception as e:   # nunca imprimir a mensagem: o Playwright repete o valor digitado (senha)
        print(f"login: falha ao preencher ({type(e).__name__})", file=sys.stderr)
        return False


def _bloqueado(pg) -> bool:
    return bool(re.search(r"Attention Required|Just a moment", pg.title()))


def logar(pg) -> bool:
    from dotenv import dotenv_values
    env = {**dotenv_values(ENV), **os.environ}
    pg.goto(BASE + "/customer/account/login", timeout=60000)
    pg.wait_for_timeout(4000)
    if _bloqueado(pg):
        print("Cloudflare pediu verificação — não contornado; logar à mão uma vez no Chrome", file=sys.stderr)
        return False
    if "/customer/account/login" not in pg.url:   # já logado (perfil persistente)
        return True
    f = pg.locator("form:has(#cnpj)").first
    ok = (_seguro(f.locator("#cnpj").fill, env.get("ODERCO_EMAIL") or "")
          and _seguro(f.locator("input[type=password]").first.fill, env.get("ODERCO_PASSWORD") or ""))
    if ok:
        _seguro(f.locator("button[type=submit]").first.click)
        pg.wait_for_timeout(9000)
    return ok and "/customer/account/login" not in pg.url


def coletar(termos: list[str]) -> list[dict]:
    os.makedirs(PERFIL, exist_ok=True)
    vistos: dict[str, dict] = {}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, headless=False, channel="chrome", args=ARGS_CHROME)
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not logar(pg):
            ctx.close()
            raise SystemExit("Sessão Oderço expirada — login automático falhou (ver .env / Cloudflare)")
        for termo in termos:
            antes = len(vistos)
            for n in range(1, MAX_PAGINAS + 1):
                pg.goto(f"{BASE}/catalogsearch/result/?q={termo.replace(' ', '+')}&p={n}", timeout=60000)
                pg.wait_for_timeout(5000)
                if _bloqueado(pg):
                    ctx.close()
                    raise SystemExit("Cloudflare pediu verificação no meio da coleta — parado (não contornado)")
                novos = 0
                for card in pg.query_selector_all("li.product-item"):
                    a = card.query_selector("a.product-item-link")
                    prod = ler_card(card.inner_text() or "", a.get_attribute("href") if a else "")
                    if prod and prod["sku"] not in vistos:
                        vistos[prod["sku"]] = prod
                        novos += 1
                if not novos:   # página repetida ou vazia = fim da busca
                    break
            print(f"{termo}: +{len(vistos) - antes} produtos (total {len(vistos)})", flush=True)
        ctx.close()
    hoje = datetime.date.today().isoformat()
    out = [dict(p, preco_data=hoje) for p in vistos.values() if p["categoria"]]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--termo", action="append", help="busca só estes termos (padrão: TERMOS)")
    a = ap.parse_args()
    out = coletar(a.termo or TERMOS)
    salvar("oderco", out)
    print(f"catálogo Oderço: {len(out)} produtos, {sum(1 for x in out if x['preco'])} com preço")


if __name__ == "__main__":
    main()
