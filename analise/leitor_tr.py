#!/usr/bin/env python3
"""
leitor_tr.py — Leitura do TR dos editais pedidos na aba "Editais" (spec
docs/specs/2026-12-16-coletor-informatica-design.md §5 / §5.1). Roda NESTE PC, pelo Agendador do
Windows; o Claude Code (assinatura do usuário, sem API paga) só lê os documentos e devolve JSON.

Pedido = linha da aba com a caixinha "▶ Ler TR" marcada OU Decisão = "Ler TR", e tr_status =
'pendente' no banco. Para cada pedido:
  1. baixa os documentos do PNCP (mesma extração do analisa_edital.py, com marcador de página);
     sem arquivo -> 'sem TR'; extração insuficiente (CLAUDE.md §7.7) -> 'ilegível'
  2. `claude -p` sem ferramentas, sem MCP, sem hooks, com ANTHROPIC_API_KEY removida do ambiente
     (senão a leitura iria pra API paga)
  3. validador determinístico: schema fechado, rótulo só da lista, itens = itens de interesse, todo
     valor com trecho que EXISTE no texto extraído. Inválido -> 'rejeitado', nada gravado
  4. grava editais (flags/entrega/pagamento/modelo_proposta/tr_status='lido') e itens
     (julgamento/lote/spec_tr/spec_fonte) numa transação
No fim, se algo mudou, roda o publicar_informatica (atualiza M–P da aba).

Status diferente de 'pendente' não é relido sozinho: use --id para forçar.
Trabalho de cada leitura (texto, resposta, motivo) fica em analise/.leituras_tr/ (gitignorado).

Uso:
    python analise/leitor_tr.py                 # processa os pedidos (até --max)
    python analise/leitor_tr.py --simular       # só lista os pedidos
    python analise/leitor_tr.py --id 16782211000163-1-000074/2026   # força 1 edital
Env: DATABASE_URL, PLANILHA_COLETOR_ID (.env); GOOGLE_SA_FILE (padrão: sa-publicar.json na raiz).
"""

import argparse
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(AQUI)
sys.path.insert(0, REPO)
sys.path.insert(0, AQUI)

PASTA = os.path.join(AQUI, ".leituras_tr")
TRAVA = os.path.join(PASTA, "leitor.lock")
TRAVA_VELHA_S = 3 * 3600
PROMPT = os.path.join(AQUI, "leitor_tr_prompt.md")
MAX_CHARS = 600_000            # ~150k tokens enviados ao Claude; acima disso seleciona (ver selecionar())
TIMEOUT_CLAUDE_S = 20 * 60
MODELO = "sonnet"              # consome menos do limite da assinatura; o validador barra trecho inventado
COL_BOTAO, COL_DECISAO, COL_COTAR, COL_COTADO = "▶ Ler TR", "Decisão", "▶ Cotar", "▶ Cotado"  # pelo começo do nome

ROTULOS = ("⛔ Atestado", "⛔ Amostra", "⚠️ Amostra opcional", "⛔ Lote/global", "⚠️ Lote? conferir",
           "⛔ Instalação/serviço", "⚠️ TR ≠ PNCP")
JULGAMENTOS = ("item", "lote", "global")
MIN_TRECHO, MAX_TRECHO = 15, 300


class Rejeitado(Exception):
    """Resposta do Claude fora do contrato — nada é gravado."""


# ---- Validador (puro) ----

def _norm(s: str) -> str:
    """Minúsculas, tudo que não é letra/dígito vira 1 espaço (quebra de linha do PDF não atrapalha)."""
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


def _checa_trecho(trecho, texto_norm: str, onde: str) -> None:
    if not isinstance(trecho, str) or not trecho.strip():
        raise Rejeitado(f"{onde}: trecho ausente")
    t = _norm(trecho)
    if not (MIN_TRECHO <= len(t) <= MAX_TRECHO + 50):
        raise Rejeitado(f"{onde}: trecho com {len(t)} caracteres (aceito {MIN_TRECHO}–{MAX_TRECHO})")
    if t not in texto_norm:
        raise Rejeitado(f"{onde}: trecho não existe no documento: {trecho[:80]!r}")


def _chaves(obj, esperadas: set, onde: str) -> None:
    if not isinstance(obj, dict):
        raise Rejeitado(f"{onde}: esperado objeto")
    if set(obj) != esperadas:
        raise Rejeitado(f"{onde}: campos {sorted(obj)} ≠ {sorted(esperadas)}")


def _texto_opc(v, onde: str):
    if v is not None and (not isinstance(v, str) or not v.strip()):
        raise Rejeitado(f"{onde}: esperado texto ou null")
    return v.strip() if v else None


def validar(resp, texto: str, itens_interesse: list[int]) -> dict:
    """Confere a resposta contra o contrato do prompt e devolve os dados prontos pra gravar."""
    tn = _norm(texto)
    _chaves(resp, {"entrega", "pagamento", "modelo_proposta", "habilitacao_flags", "itens"}, "raiz")

    campos = {}
    for c in ("entrega", "pagamento"):
        o = resp[c]
        _chaves(o, {"valor", "trecho", "fonte"}, c)
        valor = _texto_opc(o["valor"], f"{c}.valor")
        if valor:
            _checa_trecho(o["trecho"], tn, c)
        campos[c] = valor or "TR não informa"

    mp = resp["modelo_proposta"]
    _chaves(mp, {"valor", "trecho", "fonte"}, "modelo_proposta")
    if not isinstance(mp["valor"], bool):
        raise Rejeitado("modelo_proposta.valor: esperado true/false")
    if mp["valor"]:
        _checa_trecho(mp["trecho"], tn, "modelo_proposta")
    campos["modelo_proposta"] = mp["valor"]

    if not isinstance(resp["habilitacao_flags"], list):
        raise Rejeitado("habilitacao_flags: esperado lista")
    flags = []
    for i, f in enumerate(resp["habilitacao_flags"]):
        _chaves(f, {"rotulo", "trecho", "fonte"}, f"habilitacao_flags[{i}]")
        if f["rotulo"] not in ROTULOS:
            raise Rejeitado(f"habilitacao_flags[{i}]: rótulo fora da lista: {f['rotulo']!r}")
        _checa_trecho(f["trecho"], tn, f"habilitacao_flags[{i}]")
        if f["rotulo"] not in flags:
            flags.append(f["rotulo"])
    campos["habilitacao_flags"] = flags

    if not isinstance(resp["itens"], list):
        raise Rejeitado("itens: esperado lista")
    itens = {}
    for k, it in enumerate(resp["itens"]):
        onde = f"itens[{k}]"
        _chaves(it, {"numero_item", "julgamento", "numero_lote", "trecho_julgamento",
                     "spec_tr", "trecho_spec", "spec_fonte"}, onde)
        n = it["numero_item"]
        if not isinstance(n, int) or isinstance(n, bool):
            raise Rejeitado(f"{onde}: numero_item não é inteiro")
        if n in itens:
            raise Rejeitado(f"{onde}: item {n} repetido")
        julg = it["julgamento"]
        if julg is not None:
            if julg not in JULGAMENTOS:
                raise Rejeitado(f"{onde}: julgamento {julg!r} fora de {JULGAMENTOS}")
            _checa_trecho(it["trecho_julgamento"], tn, f"{onde}.julgamento")
        lote = _texto_opc(it["numero_lote"], f"{onde}.numero_lote")
        if lote and julg != "lote":
            raise Rejeitado(f"{onde}: numero_lote sem julgamento por lote")
        spec = _texto_opc(it["spec_tr"], f"{onde}.spec_tr")
        fonte = _texto_opc(it["spec_fonte"], f"{onde}.spec_fonte")
        if spec:
            if not fonte:
                raise Rejeitado(f"{onde}: spec_tr sem spec_fonte")
            _checa_trecho(it["trecho_spec"], tn, f"{onde}.spec")
        itens[n] = {"julgamento": julg, "numero_lote": lote, "spec_tr": spec,
                    "spec_fonte": fonte if spec else "TR não informa"}
    faltam, sobram = set(itens_interesse) - set(itens), set(itens) - set(itens_interesse)
    if faltam or sobram:
        raise Rejeitado(f"itens: faltam {sorted(faltam)}, sobram {sorted(sobram)}")
    campos["itens"] = itens
    # Item de interesse por lote/global sempre aponta ⛔ Lote/global (spec §4.1), mesmo se o Claude esquecer.
    if any(x["julgamento"] in ("lote", "global") for x in itens.values()) and "⛔ Lote/global" not in flags:
        flags.append("⛔ Lote/global")
    return campos


def extrair_json(saida: str):
    """Objeto JSON da resposta (tolera cerca ```json e texto em volta)."""
    i, j = saida.find("{"), saida.rfind("}")
    if i < 0 or j <= i:
        raise Rejeitado("resposta sem JSON")
    try:
        return json.loads(saida[i:j + 1])
    except json.JSONDecodeError as e:
        raise Rejeitado(f"JSON inválido: {e}")


def parse_id(id_: str) -> tuple[str, int, int]:
    """'16782211000163-1-000074/2026' -> ('16782211000163', 2026, 74)."""
    m = re.fullmatch(r"(\d{14})-\d+-(\d+)/(\d{4})", id_.strip())
    if not m:
        raise ValueError(f"ID fora do padrão: {id_!r}")
    return m.group(1), int(m.group(3)), int(m.group(2))


def pedidos_da_aba(cabecalho: list, dados: list[list], col: str = COL_BOTAO, decisao: bool = True) -> list[str]:
    """IDs das linhas com a caixinha `col` marcada (ou Decisão = 'Ler TR', se `decisao`); coluna pelo nome."""
    pos = {str(c).strip(): i for i, c in reversed(list(enumerate(cabecalho)))}
    i_bt = pos.get(col, next((i for n, i in sorted(pos.items(), key=lambda x: x[1]) if n.startswith(col)), None))
    i_id, i_dec = pos.get("ID"), pos.get(COL_DECISAO) if decisao else None
    if i_id is None:
        return []
    ids = []
    for r in dados:
        cel = lambda i: str(r[i]).strip() if i is not None and i < len(r) else ""  # noqa: E731
        if cel(i_id) and (cel(i_bt).upper() == "TRUE" or cel(i_dec) == "Ler TR"):
            ids.append(cel(i_id))
    return list(dict.fromkeys(ids))


# ---- Documentos ----

def _extrair_pdf_paginado(nome: str, content: bytes) -> tuple[bool, str]:
    """Igual ao _extrair_pdf do analisa_edital, mas marca cada página ([arquivo p.N]) pra citação."""
    import pdfplumber
    try:
        partes = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            tabelas = "relacao" in nome.lower() or "itens" in nome.lower()
            for k, pg in enumerate(pdf.pages, 1):
                linhas = [f"[{nome} p.{k}]"]
                if tabelas:
                    for tbl in pg.extract_tables():
                        for row in tbl:
                            cel = [c.strip() if c else "" for c in row]
                            if any(cel):
                                linhas.append(" | ".join(cel))
                t = pg.extract_text()
                if t:
                    linhas.append(t)
                partes.append("\n".join(linhas))
        texto = "\n".join(partes)
    except Exception as e:
        return False, f"=== {nome} — erro na extração: {e} ==="
    ok = len(re.sub(r"\[[^\]]* p\.\d+\]", "", texto).strip()) > 20
    return ok, f"=== {nome} ===\n" + texto


# Ordem de prioridade quando os documentos não cabem (usuário, 22/dez/2026: "principalmente TR e modelo de
# precificação"). Nome do arquivo, sem acento/caixa; o 1º padrão que casar define a prioridade.
PRIORIDADE_DOC = [
    (0, r"termo de refer|\btr\b|projeto basico"),
    (1, r"modelo|proposta|precifica|planilha|anexo"),
    (2, r"edital|aviso|dispensa|pregao"),
    (3, r"minuta|contrato|\bata\b"),
    (4, r"esclarec|impugna|errata|retifica"),
    (9, r"estudo tecnico|\betp\b|mapa de risco|pesquisa|cotac|orcament|\bdfd\b|parecer|autoriza|portaria|despacho"),
]
TERMOS_PAGINA = r"entreg|pagament|prazo|julgament|lote|atestad|amostra|habilita|instala|proposta|modelo|garantia|especifica"
PAGINAS_INICIAIS = 3


def _sem_acento(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def prioridade(nome: str) -> int:
    n = _sem_acento(nome).replace("_", " ")
    return next((p for p, rx in PRIORIDADE_DOC if re.search(rx, n)), 5)


def _paginas(texto: str) -> list[str]:
    """Quebra o texto de um documento nos marcadores [arquivo p.N]; docx/outros = 1 bloco só."""
    partes = [p for p in re.split(r"(?m)^(?=\[[^\]\n]* p\.\d+\]$)", texto) if p.strip()]
    if len(partes) > 1 and not partes[0].startswith("["):   # cabeçalho "=== arquivo ===" vai junto da p.1
        partes[:2] = [partes[0] + partes[1]]
    return partes


def selecionar(docs: list[tuple[str, str]], palavras_itens: list[str], limite: int = MAX_CHARS) -> tuple[str, str]:
    """Texto enviado ao Claude. Tudo, se couber. Senão: documentos por prioridade; o que não couber inteiro
    entra só com as páginas iniciais + as que citam termo-chave ou item de interesse. Devolve (texto, nota)."""
    if sum(len(t) for _, t in docs) <= limite:
        return "\n\n".join(t for _, t in docs), ""
    rx_itens = re.compile("|".join(re.escape(w) for w in palavras_itens if len(w) >= 4) or "$^", re.I)
    rx_termos = re.compile(TERMOS_PAGINA, re.I)
    saida, usado, notas = [], 0, []
    for nome, t in sorted(docs, key=lambda d: prioridade(d[0])):
        if prioridade(nome) == 9:   # ETP, mapa de riscos, pesquisa de preço…: fora quando não cabe tudo
            notas.append(f"{nome}: fora")
            continue
        if usado + len(t) <= limite:
            saida.append(t)
            usado += len(t)
            continue
        pags = _paginas(t)
        escolhidas = [p for k, p in enumerate(pags)
                      if k < PAGINAS_INICIAIS or rx_itens.search(_sem_acento(p)) or rx_termos.search(_sem_acento(p))]
        parcial = []
        for p in escolhidas:
            if usado + len(p) > limite:
                break
            parcial.append(p)
            usado += len(p)
        if parcial:
            saida.append("\n".join(parcial))
        notas.append(f"{nome}: {len(parcial)} de {len(pags)} página(s)")
    nota = "Documentos grandes: enviado só parte — " + "; ".join(notas)
    return "\n\n".join(saida) + f"\n\n[{nota}]", nota


def baixar(id_: str) -> list[tuple[str, str]]:
    """(nome, texto) de cada documento do edital. Levanta SemTR / ExtracaoInsuficiente."""
    import analisa_edital as A
    A._extrair_pdf = _extrair_pdf_paginado   # PDF sem extensão no nome cai aqui
    A.EXTRATORES[".pdf"] = _extrair_pdf_paginado   # .pdf vai pelo dicionário (montado no import)
    cnpj, ano, seq = parse_id(id_)
    if not A.pncp_get(f"{cnpj}/compras/{ano}/{seq:06d}/arquivos"):
        raise SemTR("PNCP não tem arquivo para o edital")
    _, _, textos = A.baixar_documentos(cnpj, ano, seq)
    return textos


class SemTR(Exception):
    pass


# ---- Claude ----

def claude_exe() -> str:
    exe = os.path.join(os.environ.get("APPDATA", ""), "npm", "node_modules", "@anthropic-ai",
                       "claude-code", "bin", "claude.exe")
    if not os.path.exists(exe):
        raise RuntimeError(f"claude.exe não encontrado em {exe}")
    return exe


def chamar_claude(entrada: str) -> str:
    # Sem ANTHROPIC_API_KEY: o Claude Code usa a assinatura (OAuth). Com ela, cobraria na API.
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    cmd = [claude_exe(), "-p", "--model", MODELO, "--tools", "", "--no-session-persistence", "--strict-mcp-config",
           "--settings", json.dumps({"disableAllHooks": True}), "--output-format", "json"]
    r = subprocess.run(cmd, input=entrada, capture_output=True, text=True, encoding="utf-8",
                       env=env, timeout=TIMEOUT_CLAUDE_S, cwd=PASTA)
    if r.returncode != 0:
        raise RuntimeError(f"claude rc={r.returncode}: {(r.stderr or r.stdout)[:500]}")
    env_json = json.loads(r.stdout)
    if env_json.get("is_error"):
        raise RuntimeError(f"claude erro: {str(env_json.get('result'))[:500]}")
    return env_json.get("result") or ""


def montar_entrada(edital: dict, itens: list[dict], texto: str) -> str:
    prompt = open(PROMPT, encoding="utf-8").read()
    lista = "\n".join(f"- numero_item {x['numero_item']}: {x['categoria']} · {x['quantidade']} "
                      f"{x['unidade_medida'] or ''} · PNCP: {x['descricao']}" for x in itens)
    return (f"{prompt}\n\n## Edital\n{edital['numero_controle_pncp']} — {edital['orgao_nome']} "
            f"({edital['municipio_nome']}/{edital['uf']}) · {edital['modalidade_licitacao_nome']}\n"
            f"Objeto (PNCP): {edital['descricao'] or edital['titulo']}\n\n"
            f"## Itens de interesse (lista do PNCP)\n{lista}\n\n## Documentos\n{texto}")


# ---- Banco ----

def _con():
    import psycopg2
    return psycopg2.connect(os.environ["DATABASE_URL"])


def carregar(cur, id_: str):
    cur.execute("SELECT numero_controle_pncp, orgao_nome, municipio_nome, uf, modalidade_licitacao_nome, "
                "titulo, descricao, tr_status FROM informatica.editais WHERE numero_controle_pncp = %s", (id_,))
    r = cur.fetchone()
    if not r:
        return None, []
    edital = dict(zip([d[0] for d in cur.description], r))
    cur.execute("SELECT numero_item, categoria, quantidade, unidade_medida, descricao FROM informatica.itens "
                "WHERE numero_controle_pncp = %s AND categoria IS NOT NULL ORDER BY numero_item", (id_,))
    itens = [dict(zip([d[0] for d in cur.description], x)) for x in cur.fetchall()]
    return edital, itens


def marcar_status(con, id_: str, status: str) -> None:
    with con.cursor() as cur:
        cur.execute("UPDATE informatica.editais SET tr_status = %s, tr_lido_em = now() "
                    "WHERE numero_controle_pncp = %s", (status, id_))
    con.commit()


def gravar(con, id_: str, d: dict, status: str = "lido") -> None:
    with con.cursor() as cur:
        cur.execute("""UPDATE informatica.editais SET habilitacao_flags = %s, entrega = %s, pagamento = %s,
                       modelo_proposta = %s, tr_status = %s, tr_lido_em = now()
                       WHERE numero_controle_pncp = %s""",
                    (d["habilitacao_flags"], d["entrega"], d["pagamento"], d["modelo_proposta"], status, id_))
        for n, it in d["itens"].items():
            cur.execute("""UPDATE informatica.itens SET julgamento = %s, numero_lote = %s, spec_tr = %s,
                           spec_fonte = %s WHERE numero_controle_pncp = %s AND numero_item = %s""",
                        (it["julgamento"], it["numero_lote"], it["spec_tr"], it["spec_fonte"], id_, n))
    con.commit()


# ---- Orquestração ----

def _pasta_edital(id_: str) -> str:
    p = os.path.join(PASTA, re.sub(r"[^\w-]", "_", id_))
    os.makedirs(p, exist_ok=True)
    return p


def _salvar(pasta: str, nome: str, conteudo: str) -> None:
    with open(os.path.join(pasta, nome), "w", encoding="utf-8") as f:
        f.write(conteudo)


def log(msg: str) -> None:
    linha = f"{dt.datetime.now():%d/%m %H:%M:%S} {msg}"
    print(linha, flush=True)
    with open(os.path.join(PASTA, "log.txt"), "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def ler_um(con, id_: str) -> str:
    """Processa 1 edital; devolve o status final gravado."""
    import analisa_edital as A
    pasta = _pasta_edital(id_)
    with con.cursor() as cur:
        edital, itens = carregar(cur, id_)
    if not edital:
        log(f"{id_}: não está no banco — ignorado")
        return "ausente"
    if not itens:
        log(f"{id_}: sem item de interesse — ignorado")
        return "ausente"
    try:
        docs = baixar(id_)
    except SemTR as e:
        marcar_status(con, id_, "sem TR")
        _salvar(pasta, "motivo.txt", str(e))
        log(f"{id_}: sem TR")
        return "sem TR"
    except A.ExtracaoInsuficiente as e:
        marcar_status(con, id_, "ilegível")
        _salvar(pasta, "motivo.txt", str(e))
        log(f"{id_}: ilegível — {e}")
        return "ilegível"
    texto = "\n\n".join(t for _, t in docs)   # completo: o validador confere os trechos contra ele
    _salvar(pasta, "texto.txt", texto)
    palavras = [_sem_acento(w) for x in itens for w in [x["categoria"] or ""] + (x["descricao"] or "").split()[:3]]
    enviado, nota = selecionar(docs, palavras)
    if nota:
        _salvar(pasta, "enviado.txt", enviado)
        log(f"{id_}: {nota}")
    t0 = time.time()
    saida = chamar_claude(montar_entrada(edital, itens, enviado))
    _salvar(pasta, "resposta.txt", saida)
    try:
        dados = validar(extrair_json(saida), texto, [x["numero_item"] for x in itens])
    except Rejeitado as e:
        marcar_status(con, id_, "rejeitado")
        _salvar(pasta, "motivo.txt", str(e))
        log(f"{id_}: rejeitado — {e}")
        return "rejeitado"
    # Nenhum item com especificação = faltou o TR de verdade (ex.: PNCP só tem o aviso) -> 'incompleto' (⚠️).
    status = "lido" if any(x["spec_tr"] for x in dados["itens"].values()) else "incompleto"
    gravar(con, id_, dados, status)
    log(f"{id_}: {status} em {time.time() - t0:.0f}s — flags {dados['habilitacao_flags']}, "
        f"{sum(1 for x in dados['itens'].values() if x['spec_tr'])}/{len(itens)} itens com spec")
    return status


def cotar(con, sh, todas: list[list]) -> None:
    """Botão T1 da aba Editais: cota os editais marcados em "▶ Cotar" (cotacao_informatica/inserir_cotacao.py).
    Só edital com TR lido; o resto espera. No fim: ▶ Cotado marcado / ▶ Cotar desmarcado em cada linha
    cotada, resumo em U1 (editais, fornecedores ok / com problema, idade do preço) e T1 desmarcado."""
    import datetime as dt
    import publicar_informatica as P
    t1 = str(todas[0][19]).strip().upper() if todas and len(todas[0]) > 19 else ""
    if t1 != "TRUE":
        return
    cab = todas[P.LINHA_CABECALHO - 1] if len(todas) >= P.LINHA_CABECALHO else []
    ids = pedidos_da_aba(cab, todas[P.LINHA_CABECALHO:], COL_COTAR, decisao=False)
    sys.path.insert(0, os.path.join(REPO, "cotacao_informatica"))
    import inserir_cotacao as C
    import gspread
    editais = {}
    if ids:
        with con.cursor() as cur:
            cur.execute("SELECT * FROM informatica.editais WHERE numero_controle_pncp = ANY(%s)", (ids,))
            cols = [d[0] for d in cur.description]
            editais = {e["numero_controle_pncp"]: e for e in (dict(zip(cols, x)) for x in cur.fetchall())}
    catalogos, gc = C.carregar_catalogos(), None
    cotados, aguardando, erros = [], [], {n: set() for n, _, _ in C.FORNECEDORES}
    for id_ in ids:
        e = editais.get(id_)
        if not e or e.get("tr_status") != "lido":
            aguardando.append(id_)
            continue
        with con.cursor() as cur:
            cur.execute("SELECT numero_item, categoria, quantidade, unidade_medida, valor_unitario_estimado, spec_tr "
                        "FROM informatica.itens WHERE numero_controle_pncp = %s AND categoria IS NOT NULL "
                        "ORDER BY numero_item", (id_,))
            itens = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
        try:
            gc = gc or (gspread.service_account_from_dict(json.loads(os.environ["GOOGLE_SA_JSON"]))
                        if os.environ.get("GOOGLE_SA_JSON") else gspread.service_account(filename=os.environ["GOOGLE_SA_FILE"]))
            falhas = C.inserir(sh, gc, e, itens, catalogos, log=log)
            for nome, msg in falhas.items():
                erros.setdefault(nome, set()).add(msg)
            if "Cotação" not in falhas:
                marcar_cotado(sh, cab, todas, id_)
                cotados.append(id_)
        except Exception as ex:
            erros.setdefault("Cotação", set()).add(f"{type(ex).__name__}: {str(ex)[:120]}")
            log(f"cotar {id_}: erro — {type(ex).__name__}: {str(ex)[:300]}")
    agora = dt.datetime.now()
    u1 = (C.texto_u1(agora, cotados, aguardando, erros, catalogos, f"{agora:%Y-%m-%d}") if ids
          else f"cotação {agora:%d/%m %H:%M} · nada marcado em ▶ Cotar")
    sh.values_batch_update({"valueInputOption": "RAW", "data": [
        {"range": f"{P.ABA}!U1", "values": [[u1]]}, {"range": f"{P.ABA}!T1", "values": [[False]]}]})
    log(f"botão T1: {u1}")


def _col(cab: list, nome: str) -> int | None:
    """Coluna cujo cabeçalho é `nome` ou começa com ele ("▶ Cotar" não pega "▶ Cotado")."""
    cab = [str(c).strip() for c in cab]
    return cab.index(nome) if nome in cab else next((i for i, c in enumerate(cab) if c.startswith(nome)), None)


def marcar_cotado(sh, cab: list, todas: list[list], id_: str) -> None:
    """Cotação concluída: marca ▶ Cotado e desmarca ▶ Cotar na linha do edital (linha achada pelo ID)."""
    import publicar_informatica as P
    i_id, i_cotar, i_cotado = _col(cab, "ID"), _col(cab, COL_COTAR), _col(cab, COL_COTADO)
    if i_id is None or i_cotar is None:
        return
    for k, r in enumerate(todas[P.LINHA_CABECALHO:], P.LINHA_CABECALHO + 1):
        if len(r) > i_id and str(r[i_id]).strip() == id_:
            dados = [{"range": f"{P.ABA}!{P._letra(i_cotar)}{k}", "values": [[False]]}]
            if i_cotado is not None:
                dados.append({"range": f"{P.ABA}!{P._letra(i_cotado)}{k}", "values": [[True]]})
            sh.values_batch_update({"valueInputOption": "RAW", "data": dados})
            return


def _travar() -> bool:
    os.makedirs(PASTA, exist_ok=True)
    if os.path.exists(TRAVA) and time.time() - os.path.getmtime(TRAVA) > TRAVA_VELHA_S:
        os.remove(TRAVA)
    try:
        os.close(os.open(TRAVA, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except FileExistsError:
        return False


def main():
    os.makedirs(PASTA, exist_ok=True)
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):   # console cp1252 quebrava no "⛔"
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if sys.stdout is None:   # pythonw.exe (Agendador, sem janela): saída vai pra arquivo
        sys.stdout = sys.stderr = open(os.path.join(PASTA, "saida.txt"), "a", encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv(os.path.join(REPO, ".env"))
    os.environ.setdefault("GOOGLE_SA_FILE", os.path.join(REPO, "sa-publicar.json"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="só lista os pedidos")
    ap.add_argument("--id", help="força a leitura deste edital (qualquer tr_status)")
    ap.add_argument("--max", type=int, default=3, help="máximo de editais por rodada")
    args = ap.parse_args()

    if not _travar():
        print("outra rodada em andamento — saindo", flush=True)
        return
    try:
        import publicar_informatica as P
        con = _con()
        try:
            if args.id:
                ids = [args.id]
            else:
                sh = P.abrir_planilha()
                todas = sh.worksheet(P.ABA).get_all_values()
                pedidos = pedidos_da_aba(todas[P.LINHA_CABECALHO - 1] if len(todas) >= P.LINHA_CABECALHO else [],
                                         todas[P.LINHA_CABECALHO:])
                with con.cursor() as cur:
                    cur.execute("SELECT numero_controle_pncp FROM informatica.editais "
                                "WHERE numero_controle_pncp = ANY(%s) AND tr_status = 'pendente'", (pedidos,))
                    pendentes = {r[0] for r in cur.fetchall()}
                ids = [i for i in pedidos if i in pendentes]
                print(f"{len(pedidos)} pedido(s) na aba, {len(ids)} pendente(s)", flush=True)
            if args.simular:
                print("\n".join(ids), flush=True)
                return
            for id_ in ids[:args.max]:
                try:
                    if ler_um(con, id_) != "ausente":
                        P.publicar()   # cada edital aparece na aba assim que termina, sem esperar a rodada
                except Exception as e:   # erro de infraestrutura: fica 'pendente', tenta na próxima rodada
                    con.rollback()
                    log(f"{id_}: erro, fica pendente — {type(e).__name__}: {str(e)[:300]}")
            if not args.id:
                cotar(con, sh, todas)
        finally:
            con.close()
    finally:
        os.remove(TRAVA)


if __name__ == "__main__":
    main()
