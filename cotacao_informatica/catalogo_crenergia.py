#!/usr/bin/env python3
"""catalogo_crenergia.py — Catálogo CR Energia (fabricante de nobreak/estabilizador, Caxias do Sul/RS).

Marca que MAIS venceu em nobreak/estabilizador nos últimos 12 meses (aba Fornecedores).
Fonte: https://www.crenergia.com.br — página por linha (/produtos/<linha>/<id>) com links
/produto/<modelo>/<id>; a ficha é texto corrido (ENTRADA, SAÍDA, Potência, Forma de onda...).
Site não mostra preço: orçamento por e-mail (vendas@crenergia.com.br) — mesmo fluxo da GET.

Uso: python catalogo_crenergia.py
"""
import re
import time

from comum import PAUSA, baixar, salvar, texto_plano

BASE = "https://www.crenergia.com.br/"
LINHAS = {"produtos/nobreaks-senoidais/1": "Nobreak", "produtos/nobreaks-interativos/2": "Nobreak",
          "produtos/estabilizadores-monof%C3%A1sicos/3": "Estabilizador"}  # trifásico (4) e autotrafo (5) fora do escopo


def ficha(url: str) -> str:
    t = re.sub(r"\s+", " ", texto_plano(baixar(url) or "", " "))
    i = t.find("1. ")
    return t[i if i >= 0 else 0:][:2500]


def main():
    prods, vistos = [], set()
    for linha, cat in LINHAS.items():
        for rel in sorted(set(re.findall(r'href="([^"]*produto/[^"]+)"', baixar(BASE + linha) or ""))):
            url = rel if rel.startswith("http") else BASE + rel.lstrip("/")
            if url in vistos:
                continue
            vistos.add(url)
            modelo = re.sub(r"-linha-profissional|-$", "", url.rstrip("/").split("/")[-2]).replace("-", " ").upper().strip()
            texto = ficha(url)
            prods.append({"fornecedor": "CR Energia", "categoria": cat, "sku": url.rstrip("/").split("/")[-1],
                          "nome": f"{'NOBREAK' if cat == 'Nobreak' else 'ESTABILIZADOR'} CR ENERGIA {modelo}",
                          "marca": "CR Energia", "link": url, "specs": {}, "texto": texto})
            print(f"{cat:13} {modelo:28} {len(texto)} chars", flush=True)
            time.sleep(PAUSA)
    print("salvo:", salvar("crenergia", prods), len(prods), "produtos")


if __name__ == "__main__":
    main()
