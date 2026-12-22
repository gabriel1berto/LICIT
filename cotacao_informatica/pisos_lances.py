#!/usr/bin/env python3
"""pisos_lances.py — Piso de lance por item para o robô de lances (extensao_lances/).

Piso = coluna "P minimo de edital (15%)" da aba "Cotação" (regra do usuário, 18/dez/2026),
arredondado PRA CIMA no centavo (nunca abaixo de 15%). Colunas achadas pelo NOME do cabeçalho:
a planilha ganha colunas com frequência (entre 17 e 18/dez a coluna do piso andou de DI para DL).

Chave = "<nº da compra>|<nº do item>", igual à extensão: nº da compra sai do parâmetro
`compra=` do "Link Portal" (Compras.gov.br). Linha sem link do Compras.gov, sem item ou sem
piso numérico fica de fora (listada como pulada).

Só LÊ a planilha. Saída: dados/pisos_lances.json (importar no popup da extensão).

Uso:
  python pisos_lances.py <spreadsheet_id> [--data 18/12/2026]
"""
import argparse
import json
import math
import os
import re
import sys

import gspread

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados", "pisos_lances.json")
COL_PISO = "P minimo de edital (15%)"
COL_LINK = "Link Portal"
COL_ITEM = "Item"
COL_ENC = "Encerramento"


def data_br(v) -> str:
    """Encerramento vem como serial do Sheets (UNFORMATTED, ex. 46374.333) ou texto 'dd/mm/aaaa hh:mm'."""
    if isinstance(v, (int, float)):
        import datetime
        return (datetime.datetime(1899, 12, 30) + datetime.timedelta(days=v)).strftime("%d/%m/%Y %H:%M")
    return str(v)


def pisos(linhas: list[list[str]], data: str | None = None) -> tuple[dict, list[str]]:
    """linhas = valores da aba (UNFORMATTED). Retorna ({chave: piso}, [motivos de pulo])."""
    h = next((i for i, r in enumerate(linhas[:20]) if r and str(r[0]).startswith("Ref. edital")), None)
    if h is None:
        raise SystemExit("aba Cotação: cabeçalho 'Ref. edital…' não encontrado nas 20 primeiras linhas")
    cab = [str(c).strip() for c in linhas[h]]
    falta = [c for c in (COL_PISO, COL_LINK, COL_ITEM, COL_ENC) if c not in cab]
    if falta:
        raise SystemExit(f"aba Cotação sem coluna(s) {falta} — conferir nome do cabeçalho")
    ix = {c: cab.index(c) for c in (COL_PISO, COL_LINK, COL_ITEM, COL_ENC)}
    out, pulos = {}, []
    for n, r in enumerate(linhas[h + 1:], start=h + 2):
        g = lambda c: r[ix[c]] if ix[c] < len(r) else ""
        if not r or not r[0]:
            continue
        if data and not data_br(g(COL_ENC)).startswith(data):
            continue
        m = re.search(r"compra=(\d+)", str(g(COL_LINK)))
        item = str(g(COL_ITEM)).strip()
        piso = g(COL_PISO)
        if not m:
            pulos.append(f"linha {n}: sem link do Compras.gov.br")
            continue
        if not item:
            pulos.append(f"linha {n}: sem nº do item")
            continue
        if not isinstance(piso, (int, float)) or piso <= 0:
            pulos.append(f"linha {n}: piso vazio/não numérico ({piso!r})")
            continue
        k = f"{m.group(1)}|{item}"
        v = math.ceil(round(piso * 100, 6)) / 100
        if k in out and out[k] != v:
            pulos.append(f"linha {n}: {k} duplicado com piso diferente ({out[k]} x {v}) — usando o MAIOR")
            v = max(v, out[k])
        out[k] = v
    return out, pulos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spreadsheet_id")
    ap.add_argument("--data", help="só itens com Encerramento começando por esta data (ex. 18/12/2026)")
    a = ap.parse_args()
    gc = gspread.oauth(credentials_filename=os.path.join(REPO, "credentials.json"),
                       authorized_user_filename=os.path.join(REPO, "token.json"))
    linhas = gc.open_by_key(a.spreadsheet_id).worksheet("Cotação").get_all_values(value_render_option="UNFORMATTED_VALUE")
    out, pulos = pisos(linhas, a.data)
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    json.dump({"pisos": out}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in sorted(out.items()):
        print(f"{k}  R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    for p in pulos:
        print("pulado:", p, file=sys.stderr)
    print(f"{len(out)} pisos -> {SAIDA}")


if __name__ == "__main__":
    main()
