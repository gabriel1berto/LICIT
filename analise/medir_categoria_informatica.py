#!/usr/bin/env python3
"""
medir_categoria_informatica.py — Mede o impacto de mudança no filtro de informática
na base inteira ANTES de aplicar (CLAUDE.md §7.15).

Sem argumentos: só leitura. Compara a categoria-foco que a regra ATUAL dá com a coluna
gravada `informatica.itens.categoria` (ou, se a coluna ainda não existir / estiver vazia,
com a regra antiga recalculada a partir do git: `--ref <commit>`), e imprime a tabela
de mudanças com exemplos.

    python medir_categoria_informatica.py --ref origin/main   # antes de criar a coluna
    python medir_categoria_informatica.py                     # contra a coluna gravada
    python medir_categoria_informatica.py --desde 2026-12-01  # só editais com fim de vigência >= data
    python medir_categoria_informatica.py --aplicar           # grava categoria (gate do usuário; em lote)
"""
import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

from filtro_informatica import categoria_foco

load_dotenv()


def _carregar_regra_antiga(ref: str):
    """Importa filtro_informatica.py de um commit antigo como módulo separado."""
    # encoding explícito: sem ele o Windows decodifica com cp1252 e quebra no UTF-8 do fonte
    src = subprocess.check_output(["git", "show", f"{ref}:analise/filtro_informatica.py"], encoding="utf-8")
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(src)
    try:
        spec = importlib.util.spec_from_file_location("filtro_antigo", f.name)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        os.unlink(f.name)
    if hasattr(mod, "categoria_foco"):
        return mod.categoria_foco
    # ref anterior à Task 1: aplica o mapa novo por cima da categoria_item antiga
    import filtro_informatica as novo
    def antiga(desc):
        orig = novo.categoria_item
        novo.categoria_item = mod.categoria_item
        try:
            return novo.categoria_foco(desc)
        finally:
            novo.categoria_item = orig
    return antiga


def linhas_mudadas(linhas, nova_fn) -> list[tuple]:
    """linhas: (ncp, numero_item, descricao, categoria gravada). Devolve (ncp, numero_item, nova)
    só das que a regra nova muda — é o que o --aplicar precisa gravar."""
    saida = []
    for ncp, num, desc, velha in linhas:
        nova = nova_fn(desc)
        if nova != velha:
            saida.append((ncp, num, nova))
    return saida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", help="commit da regra antiga (quando a coluna categoria ainda não existe)")
    ap.add_argument("--aplicar", action="store_true", help="grava a categoria nova (só com aprovação)")
    ap.add_argument("--desde", metavar="YYYY-MM-DD",
                    help="só itens de editais com data_fim_vigencia >= data (mede e aplica)")
    args = ap.parse_args()
    if args.aplicar and args.ref:
        ap.error("--aplicar não combina com --ref: aplicar compara com a coluna gravada")

    con = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = con.cursor()
    filtro, params = "", ()
    if args.desde:
        filtro = (" WHERE numero_controle_pncp IN (SELECT numero_controle_pncp FROM informatica.editais"
                  " WHERE data_fim_vigencia >= %s)")
        params = (args.desde,)
    if args.ref:
        antiga = _carregar_regra_antiga(args.ref)
        cur.execute("SELECT numero_controle_pncp, numero_item, descricao FROM informatica.itens" + filtro, params)
        linhas = [(n, i, d, antiga(d)) for n, i, d in cur.fetchall()]
    else:
        cur.execute("SELECT numero_controle_pncp, numero_item, descricao, categoria FROM informatica.itens"
                    + filtro, params)
        linhas = cur.fetchall()

    mudancas = Counter()
    exemplos = defaultdict(list)
    novas = []
    for ncp, num, desc, velha in linhas:
        nova = categoria_foco(desc)
        novas.append(nova)
        if nova != velha:
            mudancas[(velha, nova)] += 1
            if len(exemplos[(velha, nova)]) < 5:
                exemplos[(velha, nova)].append((desc or "")[:90])

    total_velha = sum(1 for *_, v in linhas if v)
    total_nova = sum(1 for n in novas if n)
    print(f"itens na base: {len(linhas)} · com categoria antes: {total_velha} · depois: {total_nova}")
    for (velha, nova), n in mudancas.most_common():
        print(f"\n{velha} -> {nova}: {n}")
        for ex in exemplos[(velha, nova)]:
            print(f"    · {ex}")

    if args.aplicar:
        mudadas = linhas_mudadas(linhas, categoria_foco)
        if mudadas:
            # 1 UPDATE só, a partir de tabela temporária (não 1 ida ao banco por item)
            cur.execute("CREATE TEMP TABLE tmp_cat (ncp text, num int, cat text) ON COMMIT DROP")
            psycopg2.extras.execute_values(cur, "INSERT INTO tmp_cat (ncp, num, cat) VALUES %s",
                                           mudadas, page_size=5000)
            cur.execute("UPDATE informatica.itens i SET categoria = t.cat FROM tmp_cat t "
                        "WHERE i.numero_controle_pncp = t.ncp AND i.numero_item = t.num")
        con.commit()
        print(f"\ngravado: {len(mudadas)} itens (de {len(linhas)} medidos)")
    con.close()


if __name__ == "__main__":
    sys.exit(main())
