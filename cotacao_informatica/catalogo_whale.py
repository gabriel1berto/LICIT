#!/usr/bin/env python3
"""catalogo_whale.py — Catálogo Whale Electronics (headset, webcam, monitor, teclado, mouse, HD externo).

Lista pelo sitemap (14/dez/2026): a home só mostrava parte dos produtos e o catálogo antigo
ficou só com headset/webcam — monitor/teclado/mouse/HD da Whale nunca entravam na busca.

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
    if "monitor" in n or re.match(r"wmm", n):
        return "Monitor"
    if re.search(r"teclado|mouse|\bwt\d|\bwm\d|kit", n):
        return "Teclado/Mouse"
    if re.search(r"hd externo|ssd|\bwhd(?!mi)", n):
        return "Armazenamento"
    return None


def ficha(url: str) -> tuple[str, dict, str]:
    h = baixar(url) or ""
    t = texto_plano(h, " ")
    t = re.sub(r"\s+", " ", t)
    m = re.search(r"([^|]{0,40}?\b(?:Headset|Webcam|Monitor|Teclado|Mouse|HD Externo|WH|WW|WMM|WT|WM|WHD)\s?[A-Z]{0,3}[\d,.]+)\s*\|\s*WHALE", t, re.I)
    nome = (m.group(1).strip() if m else url.rsplit("/", 1)[-1]).replace("-", " ")
    esp = t.split("ESPECIFICA", 1)[1] if "ESPECIFICA" in t.upper() else t
    esp = re.split(r"(?i)\bfacebook\b|\binstagram\b|©|bottom of page", esp)[0]
    specs = {}
    for k, v in re.findall(r"([A-ZÁÉÍÓÚÂÊÔÃÕÇa-záéíóúâêôãõç][\wÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç /°]{2,40}?):\s*([^:]{1,80}?)(?=\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç /°]{2,40}?:|$)", esp):
        specs[k.strip()] = v.strip()
    return nome, specs, (t.split("ESPECIFICA")[0][-600:] + " " + esp)[:2000]


def main():
    sm = baixar(BASE + "/sitemap.xml") or ""
    subs = [u for u in re.findall(r"<loc>([^<]+)</loc>", sm) if "product" in u] or [BASE + "/sitemap.xml"]
    links = sorted({u for x in subs for u in re.findall(r"<loc>([^<]+/product-page/[^<]+)</loc>", baixar(x) or "")})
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
