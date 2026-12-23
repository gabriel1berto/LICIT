#!/usr/bin/env python3
"""catalogo_jbr.py — Nobreaks JBR (JBR Energy) com preço de VAREJO da KaBuM.

JBR não tem site/portal de revenda localizado (13/dez/2026): só aparece no varejo (KaBuM,
Mercado Livre). Preço = "price" da KaBuM (cheio, sem o desconto PIX) — é REFERÊNCIA de varejo,
não preço de compra (mesmo tratamento da Multilaser: marcar 💲 na cotação). A busca da KaBuM
traz o catálogo no JSON __NEXT_DATA__ (nome, preço, disponibilidade, código).

Uso: python catalogo_jbr.py
"""
import datetime as dt
import json
import re

from comum import baixar, salvar

BUSCA = "https://www.kabum.com.br/busca/nobreak-jbr"


def main():
    h = baixar(BUSCA) or ""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        raise SystemExit("KaBuM mudou o layout (sem __NEXT_DATA__)")
    data = json.loads(m.group(1))["props"]["pageProps"]["data"]
    if isinstance(data, str):   # até 13/dez/2026 vinha como texto JSON; em 23/dez já vem objeto
        data = json.loads(data)
    dados = data["catalogServer"]["data"]
    prods = []
    for x in dados:
        if "jbr" not in (x.get("manufacturer") or {}).get("name", "").lower():
            continue
        nome = x["name"]
        prods.append({"fornecedor": "JBR (KaBuM varejo)", "categoria": "Nobreak" if "nobreak" in nome.lower() else "Estabilizador",
                      "sku": str(x["code"]), "nome": nome, "marca": "JBR",
                      "link": f"https://www.kabum.com.br/produto/{x['code']}/{x.get('friendlyName', '')}",
                      "preco": x.get("price") if x.get("available") else None, "preco_data": dt.date.today().isoformat(),
                      "specs": {}, "texto": nome})
        print(f"{'R$ %8.2f' % x['price'] if x.get('available') else 'esgotado  '}  {nome[:80]}")
    print("salvo:", salvar("jbr", prods), len(prods), "produtos")


if __name__ == "__main__":
    main()
