#!/usr/bin/env python3
"""
coletor_paralelos.py -- Coleta Fase 1 pra vertical "Editais Paralelos" (produtos
adjacentes a pneu, mesmo canal de venda). Espelha coletor_pncp.py 1:1 (mesma API,
mesma logica de paginacao/retomada), so muda o termo de busca e o schema Postgres
de destino (pecas.* em vez de public.*, mesmo padrao de separacao usado pra
oncologia.* -- ver CLAUDE.md Anexo B).

Comeca so' com Oleo Lubrificante (13/ago/2026, pedido usuario, achado do
market-scan-2026: R$21,1mi, 46,0% monopolio local -- mais aberto que o
benchmark pneu 49,1% no mesmo grao de medida). Termo fixo por enquanto --
quando expandir pra mais produtos, TERMO_BUSCA vira lista (mesmo padrao
vocabulario_termos que oncologia ja usa pra multi-termo).

Uso:
    python coletor_paralelos.py                  # roda ate esgotar todas as UFs
    python coletor_paralelos.py --status          # so mostra progresso
    python coletor_paralelos.py --uf SP           # roda so uma UF (teste/depuracao)
"""

import argparse
import json
import logging
import os
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg2
from curl_cffi import requests
from dotenv import load_dotenv

load_dotenv()

LOG_PATH = Path(__file__).parent / "coletor_paralelos.log"

TODAS_UFS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
]

TERMO_BUSCA = "Óleo Lubrificante"

PERIODO_INICIO = "2025-01-01"
PERIODO_FIM = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")

TAM_PAGINA = 50
PAUSA_ENTRE_PAGINAS = 2.5
PAUSA_APOS_ERRO_BASE = 20.0
MAX_TENTATIVAS_POR_PAGINA = 6
ESPACO_MINIMO_MB = 200

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Referer": "https://pncp.gov.br/",
}

BASE_URL = "https://pncp.gov.br/api/search/"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("coletor_paralelos")

from filtro_paralelos import classificar_paralelo


def conectar_db() -> tuple[psycopg2.extensions.connection, psycopg2.extensions.cursor]:
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    return con, con.cursor()


def dentro_do_periodo(data_publicacao: str) -> bool:
    if not data_publicacao:
        return False
    data = data_publicacao[:10]
    return PERIODO_INICIO <= data <= PERIODO_FIM


def upsert_edital(cur: psycopg2.extensions.cursor, item: dict, uf: str) -> None:
    titulo = item.get("title")
    descricao = item.get("description")
    cur.execute("""
        INSERT INTO pecas.editais (
            numero_controle_pncp, uf, modalidade_licitacao_id, modalidade_licitacao_nome,
            municipio_nome, orgao_nome, orgao_cnpj, unidade_nome, titulo, descricao,
            ano, numero_sequencial, data_publicacao_pncp, data_atualizacao_pncp,
            situacao_nome, valor_global, tem_resultado, item_url, classificacao,
            termo_busca, dentro_periodo_alvo, json_bruto, coletado_em
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT(numero_controle_pncp) DO UPDATE SET
            data_atualizacao_pncp = excluded.data_atualizacao_pncp,
            situacao_nome = excluded.situacao_nome,
            valor_global = excluded.valor_global,
            tem_resultado = excluded.tem_resultado,
            json_bruto = excluded.json_bruto,
            coletado_em = excluded.coletado_em
    """, (
        item.get("numero_controle_pncp"), uf,
        item.get("modalidade_licitacao_id"), item.get("modalidade_licitacao_nome"),
        item.get("municipio_nome"), item.get("orgao_nome"), item.get("orgao_cnpj"),
        item.get("unidade_nome"), titulo, descricao,
        item.get("ano"), item.get("numero_sequencial"),
        item.get("data_publicacao_pncp"), item.get("data_atualizacao_pncp"),
        item.get("situacao_nome"), item.get("valor_global"), bool(item.get("tem_resultado")),
        item.get("item_url"), classificar_paralelo(titulo, descricao), TERMO_BUSCA,
        dentro_do_periodo(item.get("data_publicacao_pncp")),
        json.dumps(item, ensure_ascii=False),
        datetime.now(timezone.utc).isoformat(),
    ))


def carregar_fila(con, cur, uf: str) -> tuple[int, bool]:
    cur.execute("SELECT proxima_pagina, concluida FROM pecas.filas WHERE uf=%s", (uf,))
    row = cur.fetchone()
    if row is None:
        cur.execute(
            "INSERT INTO pecas.filas (uf, proxima_pagina, concluida, atualizado_em) VALUES (%s, 1, FALSE, %s)",
            (uf, datetime.now(timezone.utc).isoformat()),
        )
        con.commit()
        return 1, False
    return row[0], bool(row[1])


def salvar_progresso_fila(con, cur, uf: str, proxima_pagina: int, total_esperado: int | None, concluida: bool) -> None:
    cur.execute("""
        UPDATE pecas.filas SET proxima_pagina=%s, total_esperado=COALESCE(%s, total_esperado),
                                concluida=%s, atualizado_em=%s
        WHERE uf=%s
    """, (proxima_pagina, total_esperado, concluida, datetime.now(timezone.utc).isoformat(), uf))
    con.commit()


def resetar_fila(con, cur, ufs_alvo: list[str]) -> None:
    cur.execute(
        "UPDATE pecas.filas SET proxima_pagina=1, concluida=FALSE, atualizado_em=%s WHERE uf = ANY(%s)",
        (datetime.now(timezone.utc).isoformat(), ufs_alvo),
    )
    con.commit()
    log.info(f"Fila resetada pra {len(ufs_alvo)} UF(s) -- proximo run reescaneia do zero.")


def espaco_livre_mb() -> float:
    return shutil.disk_usage(Path(__file__).parent).free / 1_000_000


def aguardar_espaco_em_disco() -> None:
    while espaco_livre_mb() < ESPACO_MINIMO_MB:
        log.warning(f"Espaco livre abaixo de {ESPACO_MINIMO_MB}MB. Pausando 2min.")
        time.sleep(120)


def buscar_pagina(uf: str, pagina: int) -> dict:
    params = {
        "q": TERMO_BUSCA, "pagina": pagina, "tam_pagina": TAM_PAGINA,
        "status": "todos", "ufs": uf, "tipos_documento": "edital",
    }
    espera = PAUSA_APOS_ERRO_BASE
    for tentativa in range(1, MAX_TENTATIVAS_POR_PAGINA + 1):
        try:
            r = requests.get(BASE_URL, params=params, headers=HEADERS,
                              timeout=30, impersonate="chrome120", verify=False)
            if r.status_code == 200:
                return r.json()
            log.warning(f"{uf} pag {pagina}: HTTP {r.status_code} (tentativa {tentativa}/{MAX_TENTATIVAS_POR_PAGINA})")
        except Exception as e:
            log.warning(f"{uf} pag {pagina}: erro '{e}' (tentativa {tentativa}/{MAX_TENTATIVAS_POR_PAGINA})")
        time.sleep(espera)
        espera *= 1.6
    raise RuntimeError(f"Falhou {MAX_TENTATIVAS_POR_PAGINA}x em {uf} pag {pagina} -- abortando essa UF, sigo pras outras.")


def coletar(ufs_alvo: list[str], reset: bool = False) -> None:
    con, cur = conectar_db()
    log.info(
        f"Iniciando coleta -- {len(ufs_alvo)} UFs, termo='{TERMO_BUSCA}', "
        f"periodo alvo {PERIODO_INICIO} a {PERIODO_FIM}."
    )
    if reset:
        resetar_fila(con, cur, ufs_alvo)

    for uf in ufs_alvo:
        aguardar_espaco_em_disco()
        pagina, concluida = carregar_fila(con, cur, uf)
        if concluida:
            log.info(f"{uf}: ja concluida, pulando.")
            continue

        log.info(f"{uf}: retomando da pagina {pagina}")
        while True:
            aguardar_espaco_em_disco()
            try:
                dados = buscar_pagina(uf, pagina)
            except RuntimeError as e:
                log.error(str(e))
                break

            itens = dados.get("items", [])
            total = dados.get("total")

            if not itens:
                log.info(f"{uf}: concluida em {total or 0} registros (pagina {pagina} vazia).")
                salvar_progresso_fila(con, cur, uf, pagina, total, concluida=True)
                break

            n_no_periodo = 0
            for item in itens:
                upsert_edital(cur, item, uf)
                if dentro_do_periodo(item.get("data_publicacao_pncp")):
                    n_no_periodo += 1
            con.commit()

            log.info(f"{uf}: pagina {pagina} ok ({len(itens)} itens, {n_no_periodo} no periodo, total_uf={total})")
            salvar_progresso_fila(con, cur, uf, pagina + 1, total, concluida=False)
            pagina += 1
            time.sleep(PAUSA_ENTRE_PAGINAS)

    cur.execute("SELECT COUNT(*) FROM pecas.editais")
    n_total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM pecas.editais WHERE dentro_periodo_alvo=TRUE")
    n_periodo = cur.fetchone()[0]
    log.info(f"Coleta concluida. {n_total} editais unicos ({n_periodo} dentro do periodo) no Supabase.")
    cur.close()
    con.close()


def mostrar_status() -> None:
    con, cur = conectar_db()
    print(f"Espaco livre em disco: {espaco_livre_mb():.0f}MB\n")
    cur.execute("SELECT COUNT(*) FROM pecas.editais")
    n_total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM pecas.editais WHERE dentro_periodo_alvo=TRUE")
    n_periodo = cur.fetchone()[0]
    print(f"Editais coletados: {n_total} ({n_periodo} dentro do periodo {PERIODO_INICIO} a {PERIODO_FIM})\n")

    print("Por classificacao (dentro do periodo alvo):")
    cur.execute("""
        SELECT classificacao, COUNT(*) FROM pecas.editais WHERE dentro_periodo_alvo=TRUE
        GROUP BY classificacao ORDER BY 2 DESC
    """)
    for classe, n in cur.fetchall():
        print(f"  {classe:26} {n}")
    print()

    print(f"{'UF':4} {'Prox. pagina':13} {'Total esperado':15} {'Concluida'}")
    cur.execute("SELECT uf, proxima_pagina, total_esperado, concluida FROM pecas.filas ORDER BY uf")
    for uf, pag, total, conc in cur.fetchall():
        print(f"{uf:4} {pag:13} {str(total or '?'):15} {'sim' if conc else 'nao'}")
    cur.close()
    con.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--uf", type=str, default=None)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    if args.status:
        mostrar_status()
    else:
        alvo = [args.uf.upper()] if args.uf else TODAS_UFS
        coletar(alvo, reset=args.reset)
