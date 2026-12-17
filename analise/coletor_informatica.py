#!/usr/bin/env python3
"""
coletor_informatica.py — Coleta editais ABERTOS e FUTUROS de informática (periféricos
foco GET) via API de busca do PNCP, mais os itens de cada edital.

Espelha coletor_pecas.py (mesma API de busca, mesmo rate-limit/backoff, lista de
termos), grava em schema `informatica` (isolado — ver schema_informatica.sql).
Diferença deliberada vs peças: coleta também os ITENS (endpoint pncp/v1 .../itens),
porque a pergunta do radar é "a GET cobre esse edital inteiro?" — só dá pra
responder item a item (filtro_informatica.py). Categoria/cobertura são calculadas na
leitura, não gravadas.

Abertos e futuros: busca com status=recebendo_proposta (inclui edital publicado com
abertura de proposta ainda no futuro — data_inicio_vigencia > agora).

Etapas:
  1. Busca por termo → upsert em informatica.editais (termos acumulam).
  2. Itens só dos editais ainda sem itens, não-Leilão, com prazo no futuro.
  3. (--varredura) Varredura por DATA, sem termo: lista toda dispensa/pregão com proposta
     aberta (API de consulta), baixa os itens dos ainda não vistos e grava o edital se
     algum item for de informática (filtro_informatica.categoria_item). Fecha o buraco
     da busca por termo, que só olha o objeto: "aquisição de materiais diversos" com
     mouse/RAM dentro não aparecia (achado 09/dez/2026). Edital sem informática fica em
     informatica.varredura_vistos pra não ser baixado de novo.
  4. (--enriquecer) Campos do Coletor (spec 16/dez/2026): UASG, esfera, CAPAG, portal, modo de disputa, ME/EPP; itens com NCM, CATMAT, critério e categoria-foco.

Coleta diária: .github/workflows/informatica_coletor.yml (etapa 1, 2x/dia),
informatica_itens.yml (etapas 2 e 4, a cada 3h, rodadas curtas) e
informatica_varredura.yml (etapa 3).

Uso:
    python coletor_informatica.py                  # busca + itens
    python coletor_informatica.py --termo Nobreak  # só 1 termo (teste)
    python coletor_informatica.py --so-itens        # pula a busca
    python coletor_informatica.py --so-busca        # só a etapa 1, sem itens
    python coletor_informatica.py --max-itens 200   # teto de editais na etapa 2
    python coletor_informatica.py --so-itens --ufs CE,PE,BA  # prioriza UFs nos itens
    python coletor_informatica.py --varredura --dias 15 --max-varredura 3000  # só a etapa 3
    python coletor_informatica.py --enriquecer --max-enriquecer 400 --prazo-min 45  # só a etapa 4
"""

import argparse
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import execute_values
from curl_cffi import requests
from dotenv import load_dotenv

from campos_informatica import campos_edital, campos_item, me_epp_resumo
from filtro_informatica import categoria_item

load_dotenv()

BASE_URL = "https://pncp.gov.br/api/search/"
ITENS_URL = "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/itens"
CONSULTA_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
COMPRA_URL = "https://pncp.gov.br/api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}"
# Compra de bem: pregão eletrônico (6), pregão presencial (7), dispensa (8).
MODALIDADES_VARREDURA = (8, 6, 7)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Referer": "https://pncp.gov.br/",
}

TAM_PAGINA = 50
STATUS_BUSCA = "recebendo_proposta"
# "Monitor" tinha 1.846 abertos no país em 19/nov/2026 (37 páginas) — teto com folga.
MAX_PAGINAS_POR_TERMO = 60
TAM_PAGINA_ITENS = 500
PAUSA_ENTRE_PAGINAS = 2.5
PAUSA_ENTRE_TERMOS = 1.5
PAUSA_ENTRE_ITENS = 1.2
MAX_TENTATIVAS = 4

# Linhas do catálogo GET (19/nov/2026) + termos amplos que trazem kit de periférico.
TERMOS = [
    "Nobreak",
    "No-break",
    "Estabilizador",
    "Monitor",
    "Teclado",
    "Mouse",
    "Headset",
    "Webcam",
    "Projetor",
    "SSD",
    "Computador",
    "Equipamentos de informática",
    "Material de informática",
    "Periféricos de informática",
]


def conectar_db():
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    return con, con.cursor()


def _get_json(url: str, params: dict, rotulo: str):
    espera = 8.0
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS,
                             timeout=30, impersonate="chrome120", verify=False)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (204, 404):
                return None
            print(f"  [{rotulo}] HTTP {r.status_code} (tentativa {tentativa})", file=sys.stderr)
        except Exception as e:
            print(f"  [{rotulo}] erro '{e}' (tentativa {tentativa})", file=sys.stderr)
        time.sleep(espera)
        espera *= 1.6
    return None


def buscar_termo(termo: str) -> tuple[list[dict], int]:
    achados, total_api = [], 0
    for pagina in range(1, MAX_PAGINAS_POR_TERMO + 1):
        data = _get_json(BASE_URL, {
            "q": termo, "pagina": pagina, "tam_pagina": TAM_PAGINA,
            "status": STATUS_BUSCA, "tipos_documento": "edital",
        }, f"{termo} pág {pagina}") or {}
        total_api = data.get("total", total_api) or 0
        itens = data.get("items", [])
        if not itens:
            break
        achados.extend(it for it in itens if it.get("numero_controle_pncp"))
        if pagina * TAM_PAGINA >= total_api:
            break
        time.sleep(PAUSA_ENTRE_PAGINAS)
    return achados, total_api


def _int_ou_none(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def upsert_edital(cur, item: dict, termo: str) -> None:
    cur.execute("""
        INSERT INTO informatica.editais (
            numero_controle_pncp, uf, codigo_ibge, municipio_nome, orgao_nome, orgao_cnpj,
            unidade_nome, modalidade_licitacao_nome, titulo, descricao, ano, numero_sequencial,
            srp, link_sistema_origem, data_publicacao_pncp, data_inicio_vigencia,
            data_fim_vigencia, situacao_nome, cancelado, valor_total_estimado, termos, coletado_em
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ARRAY[%s],%s)
        ON CONFLICT (numero_controle_pncp) DO UPDATE SET
            data_inicio_vigencia = EXCLUDED.data_inicio_vigencia,
            data_fim_vigencia = EXCLUDED.data_fim_vigencia,
            situacao_nome = EXCLUDED.situacao_nome,
            cancelado = EXCLUDED.cancelado,
            valor_total_estimado = EXCLUDED.valor_total_estimado,
            link_sistema_origem = EXCLUDED.link_sistema_origem,
            termos = ARRAY(SELECT DISTINCT unnest(informatica.editais.termos || EXCLUDED.termos)),
            coletado_em = EXCLUDED.coletado_em
    """, (
        item.get("numero_controle_pncp"), item.get("uf"), _int_ou_none(item.get("codigo_ibge")),
        item.get("municipio_nome"), item.get("orgao_nome"), item.get("orgao_cnpj"),
        item.get("unidade_nome"), item.get("modalidade_licitacao_nome"),
        item.get("title"), item.get("description"),
        str(item.get("ano") or ""), str(item.get("numero_sequencial") or ""),
        item.get("srp"), item.get("link_sistema_origem") or None,
        item.get("data_publicacao_pncp"), item.get("data_inicio_vigencia"),
        item.get("data_fim_vigencia"), item.get("situacao_nome"), item.get("cancelado"),
        # valor_global vem nulo no search API pra edital (achado 05/out/2026, coletor_pecas.py)
        item.get("valor_total_estimado") or item.get("valor_global"),
        termo, datetime.now(timezone.utc).isoformat(),
    ))


def coletar_busca(con, cur, termos: list[str]) -> None:
    for termo in termos:
        achados, total_api = buscar_termo(termo)
        for it in achados:
            upsert_edital(cur, it, termo)
        cur.execute("""
            INSERT INTO informatica.vocabulario_termos (termo, total_ultima_busca, ultima_busca_em)
            VALUES (%s, %s, now())
            ON CONFLICT (termo) DO UPDATE SET total_ultima_busca = EXCLUDED.total_ultima_busca,
                                               ultima_busca_em = now()
        """, (termo, total_api))
        con.commit()
        print(f"'{termo}': total_api={total_api}, gravados={len(achados)}", flush=True)
        time.sleep(PAUSA_ENTRE_TERMOS)


def buscar_itens(cnpj: str, ano: str, seq: str) -> list[dict] | None:
    todos, pagina = [], 1
    while True:
        data = _get_json(ITENS_URL.format(cnpj=cnpj, ano=ano, seq=seq),
                         {"pagina": pagina, "tamanhoPagina": TAM_PAGINA_ITENS},
                         f"itens {cnpj}/{ano}/{seq}")
        if data is None:
            return todos if pagina > 1 else None
        todos.extend(data)
        if len(data) < TAM_PAGINA_ITENS:
            return todos
        pagina += 1
        time.sleep(PAUSA_ENTRE_ITENS)


def coletar_itens(con, cur, max_editais: int | None, ufs: list[str] | None = None) -> None:
    cur.execute("""
        SELECT numero_controle_pncp, orgao_cnpj, ano, numero_sequencial
        FROM informatica.editais
        WHERE itens_coletados_em IS NULL
          AND COALESCE(cancelado, FALSE) = FALSE
          AND COALESCE(modalidade_licitacao_nome, '') NOT ILIKE 'Leil%%'
          AND data_fim_vigencia > to_char(now() AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM-DD"T"HH24:MI')
          AND (%(ufs)s IS NULL OR uf = ANY(%(ufs)s))
        ORDER BY data_fim_vigencia
    """ + (f" LIMIT {int(max_editais)}" if max_editais else ""), {"ufs": ufs})
    pendentes = cur.fetchall()
    print(f"Itens: {len(pendentes)} edital(is) pendente(s)", flush=True)
    for i, (ncp, cnpj, ano, seq) in enumerate(pendentes, 1):
        itens = buscar_itens(cnpj, ano, seq)
        if itens is None:
            print(f"  {i}/{len(pendentes)} {ncp}: sem resposta, tenta na próxima rodada", flush=True)
            time.sleep(PAUSA_ENTRE_ITENS)
            continue
        gravar_itens(cur, ncp, itens)
        cur.execute("UPDATE informatica.editais SET itens_coletados_em = now() WHERE numero_controle_pncp = %s",
                    (ncp,))
        con.commit()
        if i % 25 == 0 or i == len(pendentes):
            print(f"  {i}/{len(pendentes)} editais com itens", flush=True)
        time.sleep(PAUSA_ENTRE_ITENS)


def gravar_itens(cur, ncp: str, itens: list[dict]) -> None:
    """Upsert de todos os itens do edital em UMA ida ao banco (execute_values).

    Dedup por numeroItem (fica o último): o ON CONFLICT DO UPDATE falha se duas
    linhas do mesmo comando têm a mesma chave. numeroItem nulo é pulado (PK)."""
    por_numero = {}
    for x in itens:
        if x.get("numeroItem") is not None:
            por_numero[x["numeroItem"]] = x
    if not por_numero:
        return
    linhas = []
    for x in por_numero.values():
        f = campos_item(x)
        linhas.append((
            ncp, x.get("numeroItem"), x.get("descricao"), x.get("quantidade"),
            x.get("unidadeMedida"), x.get("valorUnitarioEstimado"), x.get("valorTotal"),
            x.get("materialOuServicoNome"), x.get("tipoBeneficioNome"), x.get("orcamentoSigiloso"),
            f["ncm"], f["catmat"], f["categoria"], f["criterio"], f["tem_resultado"],
        ))
    execute_values(cur, """
        INSERT INTO informatica.itens (
            numero_controle_pncp, numero_item, descricao, quantidade, unidade_medida,
            valor_unitario_estimado, valor_total, material_ou_servico, beneficio_nome,
            orcamento_sigiloso, ncm, catmat, categoria, criterio, tem_resultado
        ) VALUES %s
        ON CONFLICT (numero_controle_pncp, numero_item) DO UPDATE SET
            descricao = EXCLUDED.descricao, ncm = EXCLUDED.ncm, catmat = EXCLUDED.catmat, categoria = EXCLUDED.categoria,
            criterio = EXCLUDED.criterio, tem_resultado = EXCLUDED.tem_resultado
    """, linhas, page_size=1000)


# ---- Etapa 4: enriquecer (campos do Coletor que a busca por termo não traz) ----

_COLS_EDITAL = ("uasg", "esfera", "capag", "portal", "modo_disputa", "srp", "me_epp_resumo")


def carregar_capag(cur) -> tuple[dict, dict]:
    """(município ibge->nota, uf->nota) das tabelas capag.* (importadas 1x, importar_capag.py)."""
    cur.execute("SELECT codigo_ibge, capag FROM capag.municipios")
    mun = {int(c): n for c, n in cur.fetchall() if str(c).isdigit()}
    cur.execute("SELECT uf, capag FROM capag.estados")
    uf = dict(cur.fetchall())
    return mun, uf


def gravar_campos_edital(cur, ncp: str, campos: dict) -> None:
    cols = [c for c in _COLS_EDITAL if c in campos]
    sets = ", ".join(f"{c} = %s" for c in cols)
    cur.execute(f"UPDATE informatica.editais SET {sets}, enriquecido_em = now() WHERE numero_controle_pncp = %s",
                [campos[c] for c in cols] + [ncp])


# Disjuntor: 20 editais seguidos sem resposta da API = API fora, não adianta insistir.
MAX_SEM_RESPOSTA = 20


def _sql_fila_enriquecer(max_editais: int | None) -> str:
    """Fila do enriquecer = recorte da planilha: aberto, não cancelado, não-SRP,
    Dispensa/Pregão Eletrônico (Leilão fora) e com algum item de categoria-foco.
    Obs.: itens.categoria só existe pra itens gravados após a coluna (ou com backfill);
    edital cujos itens nunca foram regravados fica fora da fila até o backfill."""
    return """
        SELECT e.numero_controle_pncp, e.orgao_cnpj, e.ano, e.numero_sequencial
        FROM informatica.editais e
        WHERE e.enriquecido_em IS NULL
          AND COALESCE(e.cancelado, FALSE) = FALSE
          AND COALESCE(e.srp, FALSE) = FALSE
          AND (e.modalidade_licitacao_nome ILIKE 'Dispensa%%'
               OR e.modalidade_licitacao_nome ILIKE 'Preg%%Eletr%%')
          AND e.data_fim_vigencia > to_char(now() AT TIME ZONE 'America/Sao_Paulo', 'YYYY-MM-DD"T"HH24:MI')
          AND EXISTS (SELECT 1 FROM informatica.itens i
                      WHERE i.numero_controle_pncp = e.numero_controle_pncp AND i.categoria IS NOT NULL)
        ORDER BY e.data_fim_vigencia
    """ + (f" LIMIT {int(max_editais)}" if max_editais else "")


def _deve_parar(sem_resposta_seguidas: int, inicio: float, agora: float, prazo_min: int | None) -> str | None:
    """Motivo pra interromper o loop do enriquecer, ou None."""
    if sem_resposta_seguidas >= MAX_SEM_RESPOSTA:
        return f"{sem_resposta_seguidas} editais seguidos sem resposta da API"
    if prazo_min is not None and (agora - inicio) >= prazo_min * 60:
        return f"prazo de {prazo_min} min esgotado"
    return None


def enriquecer(con, cur, max_editais: int | None, prazo_min: int | None = None) -> None:
    """Editais do recorte da planilha ainda sem campos do Coletor: 1 chamada à API de
    consulta (edital) + itens de novo (NCM/CATMAT/critério/categoria). Commit por edital.
    Para por prazo (relógio) ou disjuntor (API sem resposta)."""
    capag_mun, capag_uf = carregar_capag(cur)
    cur.execute(_sql_fila_enriquecer(max_editais))
    fila = cur.fetchall()
    print(f"enriquecer: {len(fila)} edital(is) pendente(s)", flush=True)
    inicio, sem_resposta = time.time(), 0
    for i, (ncp, cnpj, ano, seq) in enumerate(fila, 1):
        motivo = _deve_parar(sem_resposta, inicio, time.time(), prazo_min)
        if motivo:
            print(f"enriquecer: parando em {i - 1}/{len(fila)}: {motivo}", flush=True)
            break
        c = _get_json(COMPRA_URL.format(cnpj=cnpj, ano=ano, seq=seq), {}, f"compra {ncp}")
        if c is None:  # sem consulta do edital, nem baixa os itens
            sem_resposta += 1
            time.sleep(PAUSA_ENTRE_ITENS)
            continue
        itens = buscar_itens(cnpj, ano, seq)
        if itens is None:
            sem_resposta += 1
            time.sleep(PAUSA_ENTRE_ITENS)
            continue  # sem resposta: tenta na próxima rodada
        sem_resposta = 0
        gravar_itens(cur, ncp, itens)
        campos = campos_edital(c, capag_mun, capag_uf)
        campos["me_epp_resumo"] = me_epp_resumo([x.get("tipoBeneficioNome") for x in itens])
        gravar_campos_edital(cur, ncp, campos)
        con.commit()
        if i % 50 == 0 or i == len(fila):
            print(f"  {i}/{len(fila)} enriquecidos", flush=True)
        time.sleep(PAUSA_ENTRE_ITENS)


# ---- Etapa 3: varredura por data (sem termo) ----

def listar_abertos(dias: int) -> list[dict]:
    """Toda contratação das MODALIDADES_VARREDURA com proposta aberta até hoje+dias."""
    agora = datetime.now(timezone(timedelta(hours=-3)))
    data_final = (agora + timedelta(days=dias)).strftime("%Y%m%d")
    corte = agora.strftime("%Y-%m-%dT%H:%M")
    abertos = []
    for mod in MODALIDADES_VARREDURA:
        pagina, total_pag = 1, 1
        while pagina <= total_pag:
            data = _get_json(CONSULTA_URL, {"dataFinal": data_final, "codigoModalidadeContratacao": mod,
                                            "pagina": pagina, "tamanhoPagina": TAM_PAGINA},
                             f"varredura mod {mod} pág {pagina}")
            if data is None:
                # página que não respondeu: segue (o edital reaparece na próxima rodada)
                print(f"  mod {mod} pág {pagina}: sem resposta, pulada", file=sys.stderr)
            else:
                total_pag = data.get("totalPaginas") or total_pag
                abertos.extend(c for c in data.get("data") or []
                               if (c.get("dataEncerramentoProposta") or "") >= corte)
            pagina += 1
            time.sleep(PAUSA_ENTRE_PAGINAS)
        print(f"varredura: modalidade {mod} -> {total_pag} pág, acumulado {len(abertos)}", flush=True)
    return abertos


def upsert_edital_consulta(cur, c: dict) -> None:
    """Mesmo upsert do search API, a partir do registro da API de consulta."""
    o, u = c.get("orgaoEntidade") or {}, c.get("unidadeOrgao") or {}
    upsert_edital(cur, {
        "numero_controle_pncp": c["numeroControlePNCP"], "uf": u.get("ufSigla"),
        "codigo_ibge": u.get("codigoIbge"), "municipio_nome": u.get("municipioNome"),
        "orgao_nome": o.get("razaoSocial"), "orgao_cnpj": o.get("cnpj"),
        "unidade_nome": u.get("nomeUnidade"), "modalidade_licitacao_nome": c.get("modalidadeNome"),
        "title": f"{c.get('modalidadeNome')} nº {c.get('numeroCompra')}/{c.get('anoCompra')}",
        "description": c.get("objetoCompra"), "ano": c.get("anoCompra"),
        "numero_sequencial": c.get("sequencialCompra"), "srp": c.get("srp"),
        "link_sistema_origem": c.get("linkSistemaOrigem"),
        "data_publicacao_pncp": c.get("dataPublicacaoPncp"),
        "data_inicio_vigencia": c.get("dataAberturaProposta"),
        "data_fim_vigencia": c.get("dataEncerramentoProposta"),
        "situacao_nome": c.get("situacaoCompraNome"), "cancelado": False,
        "valor_total_estimado": c.get("valorTotalEstimado"),
    }, "varredura")


def coletar_varredura(con, cur, dias: int, max_editais: int | None) -> None:
    abertos = listar_abertos(dias)
    capag_mun, capag_uf = carregar_capag(cur)
    cur.execute("""
        SELECT numero_controle_pncp FROM informatica.editais WHERE itens_coletados_em IS NOT NULL
        UNION SELECT numero_controle_pncp FROM informatica.varredura_vistos
    """)
    vistos = {r[0] for r in cur.fetchall()}
    fila = sorted({c["numeroControlePNCP"]: c for c in abertos
                   if c.get("numeroControlePNCP") not in vistos}.values(),
                  key=lambda c: c.get("dataEncerramentoProposta") or "")
    if max_editais:
        fila = fila[:max_editais]
    print(f"varredura: {len(abertos)} abertos, {len(fila)} ainda não vistos nesta rodada", flush=True)
    achados = 0
    for i, c in enumerate(fila, 1):
        o = c.get("orgaoEntidade") or {}
        itens = buscar_itens(o.get("cnpj"), str(c.get("anoCompra")), str(c.get("sequencialCompra")))
        if itens is None:
            time.sleep(PAUSA_ENTRE_ITENS)
            continue  # sem resposta: não marca como visto, tenta na próxima rodada
        cats = {categoria_item(x.get("descricao")) for x in itens} - {None}
        if cats:
            upsert_edital_consulta(cur, c)
            gravar_itens(cur, c["numeroControlePNCP"], itens)
            campos = campos_edital(c, capag_mun, capag_uf)
            campos["me_epp_resumo"] = me_epp_resumo([x.get("tipoBeneficioNome") for x in itens])
            gravar_campos_edital(cur, c["numeroControlePNCP"], campos)
            cur.execute("UPDATE informatica.editais SET itens_coletados_em = now() WHERE numero_controle_pncp = %s",
                        (c["numeroControlePNCP"],))
            achados += 1
        cur.execute("""
            INSERT INTO informatica.varredura_vistos (numero_controle_pncp, tem_informatica, n_itens, categorias)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (numero_controle_pncp) DO UPDATE SET tem_informatica = EXCLUDED.tem_informatica,
                n_itens = EXCLUDED.n_itens, categorias = EXCLUDED.categorias, verificado_em = now()
        """, (c["numeroControlePNCP"], bool(cats), len(itens), sorted(cats)))
        con.commit()
        if i % 100 == 0 or i == len(fila):
            print(f"  {i}/{len(fila)} verificados, {achados} com informática", flush=True)
        time.sleep(PAUSA_ENTRE_ITENS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--termo", help="rodar só 1 termo (teste)")
    ap.add_argument("--so-itens", action="store_true", help="pula a busca, só coleta itens pendentes")
    ap.add_argument("--so-busca", action="store_true", help="só a busca por termo, sem a etapa de itens")
    ap.add_argument("--max-itens", type=int, help="teto de editais na etapa de itens")
    ap.add_argument("--ufs", help="só itens dessas UFs, ex: CE,PE,BA (prioriza uma região na carga)")
    ap.add_argument("--varredura", action="store_true",
                    help="só a etapa 3: varre toda dispensa/pregão aberto por data e lê os itens")
    ap.add_argument("--dias", type=int, default=15, help="varredura: encerramento até hoje+N dias")
    ap.add_argument("--max-varredura", type=int, help="varredura: teto de editais verificados por rodada")
    ap.add_argument("--enriquecer", action="store_true",
                    help="só a etapa 4: campos do Coletor (UASG, CAPAG, portal, NCM...) do recorte da planilha (abertos)")
    ap.add_argument("--max-enriquecer", type=int, help="enriquecer: teto de editais por rodada")
    ap.add_argument("--prazo-min", type=int, help="enriquecer: para depois de N minutos de relógio")
    args = ap.parse_args()

    con, cur = conectar_db()
    if args.enriquecer:
        try:
            enriquecer(con, cur, args.max_enriquecer, args.prazo_min)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            print(f"conexão caiu no enriquecer ({e}); resto fica pra próxima rodada", file=sys.stderr)
        con.close()
        return
    if args.varredura:
        try:
            coletar_varredura(con, cur, args.dias, args.max_varredura)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            print(f"conexão caiu na varredura ({e}); resto fica pra próxima rodada", file=sys.stderr)
        con.close()
        return
    if not args.so_itens:
        coletar_busca(con, cur, [args.termo] if args.termo else TERMOS)
    if args.so_busca:
        con.close()
        return
    try:
        ufs = [u.strip().upper() for u in args.ufs.split(",")] if args.ufs else None
        coletar_itens(con, cur, args.max_itens, ufs)
    except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
        # conexão longa com o Supabase cai às vezes — o que já foi gravado fica (commit
        # por edital), o resto entra na próxima rodada.
        print(f"conexão caiu na etapa de itens ({e}); resto fica pra próxima rodada", file=sys.stderr)
    con.close()


if __name__ == "__main__":
    main()
