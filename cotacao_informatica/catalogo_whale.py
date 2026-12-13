#!/usr/bin/env python3
"""catalogo_whale.py — Catálogo Whale Electronics (headset e webcam, especialista em licitação).

Fonte: https://www.whaleelectronics.com.br (Wix). A vitrine lista os produtos e cada página
tem "ESPECIFICAÇÕES TÉCNICAS" em texto corrido (Impedância: 32 Ohm, Conexão: USB 2.0...).
Site não mostra preço: cotação é por contato (mesmo fluxo da GET). Sem preço no catálogo, a
busca em 2 etapas cai na ordem por aderência e o vendedor cota o modelo sugerido.

Uso: python catalogo_whale.py
"""
import re
import time

from comum import PAUSA, baixar, salvar, texto_plano

BASE = "https://www.whaleelectronics.com.br"


def categoria(nome: str) -> str | None:
    n = nome.lower()
    if "headset" in n or re.match(r"wh\d", n):
        return "Headset/Fone"
    if "webcam" in n or re.match(r"ww\d", n):
        return "Webcam"
    return None


def ficha(url: str) -> tuple[str, dict, str]:
    h = baixar(url) or ""
    t = texto_plano(h, " ")
    t = re.sub(r"\s+", " ", t)
    m = re.search(r"([^|]{0,40}?\b(?:Headset|Webcam|WH|WW)\s?[A-Z]{0,2}\d)\s*\|\s*WHALE", t, re.I)
    nome = (m.group(1).strip() if m else url.rsplit("/", 1)[-1]).replace("-", " ")
    esp = t.split("ESPECIFICA", 1)[1] if "ESPECIFICA" in t.upper() else t
    esp = re.split(r"(?i)\bfacebook\b|\binstagram\b|©|bottom of page", esp)[0]
    specs = {}
    for k, v in re.findall(r"([A-ZÁÉÍÓÚÂÊÔÃÕÇa-záéíóúâêôãõç][\wÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç /°]{2,40}?):\s*([^:]{1,80}?)(?=\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç /°]{2,40}?:|$)", esp):
        specs[k.strip()] = v.strip()
    return nome, specs, (t.split("ESPECIFICA")[0][-600:] + " " + esp)[:2000]


def main():
    home = baixar(BASE + "/") or ""
    links = sorted(set(re.findall(BASE.replace(".", r"\.") + r"/product-page/[a-z0-9\-]+", home)))
    prods = []
    for u in links:
        nome, specs, texto = ficha(u)
        cat = categoria(nome) or categoria(u.rsplit("/", 1)[-1])
        if not cat:
            continue
        prods.append({"fornecedor": "Whale", "categoria": cat, "sku": u.rsplit("/", 1)[-1], "nome": nome,
                      "marca": "Whale", "link": u, "specs": specs, "texto": texto})
        print(f"{cat:13} {nome:20} {len(specs)} atributos", flush=True)
        time.sleep(PAUSA)
    print("salvo:", salvar("whale", prods), len(prods), "produtos")


if __name__ == "__main__":
    main()
