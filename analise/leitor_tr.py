#!/usr/bin/env python3
"""
leitor_tr.py — Leitura do TR dos editais pedidos na aba "Editais" (spec
docs/specs/2026-12-16-coletor-informatica-design.md §5 / §5.1). Roda NESTE PC, pelo Agendador do
Windows; o Claude Code (assinatura do usuário, sem API paga) só lê os documentos e devolve JSON.

Pedido = linha da aba com a caixinha "▶ Ler TR" marcada (ou ▶ Cotar sem TR lido), e tr_status =
'pendente' no banco. Para cada pedido:
  1. baixa os documentos do PNCP (mesma extração do analisa_edital.py, com marcador de página);
     sem arquivo -> 'sem TR'; extração insuficiente (CLAUDE.md §7.7) -> 'ilegível'
  2. `claude -p` sem ferramentas, sem MCP, sem hooks, com ANTHROPIC_API_KEY removida do ambiente
     (senão a leitura iria pra API paga)
  3. validador determinístico: schema fechado, rótulo só da lista, itens = itens de interesse, todo
     valor com trecho que EXISTE no texto extraído. Formato inválido -> 1 nova tentativa com o motivo;
     inválido de novo -> 'rejeitado', nada gravado. Trecho que não confere -> só aquele campo cai
     ('incompleto')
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
COL_BOTAO, COL_COTAR = "▶ Ler TR", "▶ Cotar"  # coluna achada pelo começo do nome

ROTULOS = ("⛔ Atestado", "⛔ Amostra", "⚠️ Amostra opcional", "⛔ Lote/global", "⚠️ Lote? conferir",
           "⛔ Instalação/serviço", "⚠️ TR ≠ PNCP")
JULGAMENTOS = ("item", "lote", "global")
AVISO_TR_ESCANEADO = "⚠️ TR escaneado — conferir"   # posto pelo script (não pelo Claude), fora da lista fechada
MIN_TRECHO, MAX_TRECHO = 15, 300
NAO_CONFIRMADO = "⚠️ conferir no TR"   # valor cujo trecho não foi achado no documento: não entra, vira aviso


class Rejeitado(Exception):
    """Resposta do Claude fora do contrato — nada é gravado."""


# ---- Validador (puro) ----

def _norm(s: str) -> str:
    """Minúsculas, tudo que não é letra/dígito vira 1 espaço (quebra de linha do PDF não atrapalha)."""
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


def _erro_trecho(trecho, texto_norm: str, onde: str) -> str | None:
    """Motivo do trecho não valer (None = vale)."""
    if not isinstance(trecho, str) or not trecho.strip():
        return f"{onde}: trecho ausente"
    t = _norm(trecho)
    if not (MIN_TRECHO <= len(t) <= MAX_TRECHO + 50):
        return f"{onde}: trecho com {len(t)} caracteres (aceito {MIN_TRECHO}–{MAX_TRECHO})"
    if t not in texto_norm:
        return f"{onde}: trecho não existe no documento: {trecho[:80]!r}"
    return None


def _chaves(obj, esperadas: set, onde: str) -> None:
    """Campo faltando derruba; campo a mais é ignorado (ninguém lê — caso 31846900000188-1-000019,
    22/dez/2026: um "fonte" extra no item rejeitava a leitura inteira)."""
    if not isinstance(obj, dict):
        raise Rejeitado(f"{onde}: esperado objeto")
    if esperadas - set(obj):
        raise Rejeitado(f"{onde}: faltam campos {sorted(esperadas - set(obj))}")


def _texto_opc(v, onde: str):
    if v is not None and (not isinstance(v, str) or not v.strip()):
        raise Rejeitado(f"{onde}: esperado texto ou null")
    return v.strip() if v else None


def validar(resp, texto: str, itens_interesse: list[int]) -> dict:
    """Confere a resposta contra o contrato do prompt e devolve os dados prontos pra gravar.

    Formato errado derruba tudo (Rejeitado). Trecho que não confere derruba só aquele campo: o valor não entra
    (vira NAO_CONFIRMADO / spec vazia) e o motivo vai em campos["avisos"] -> status 'incompleto' (23/dez/2026).
    Exceção: flag e julgamento lote/global sem prova ficam (lado restritivo — no máximo deixam de cotar)."""
    tn = _norm(texto)
    _chaves(resp, {"entrega", "pagamento", "modelo_proposta", "habilitacao_flags", "itens"}, "raiz")
    avisos = []

    campos = {}
    for c in ("entrega", "pagamento"):
        o = resp[c]
        _chaves(o, {"valor", "trecho", "fonte"}, c)
        valor = _texto_opc(o["valor"], f"{c}.valor")
        if valor and (erro := _erro_trecho(o["trecho"], tn, c)):
            avisos.append(erro)
            valor = NAO_CONFIRMADO
        campos[c] = valor or "TR não informa"

    mp = resp["modelo_proposta"]
    _chaves(mp, {"valor", "trecho", "fonte"}, "modelo_proposta")
    if not isinstance(mp["valor"], bool):
        raise Rejeitado("modelo_proposta.valor: esperado true/false")
    campos["modelo_proposta"] = mp["valor"]
    if mp["valor"] and (erro := _erro_trecho(mp["trecho"], tn, "modelo_proposta")):
        avisos.append(erro)
        campos["modelo_proposta"] = None

    if not isinstance(resp["habilitacao_flags"], list):
        raise Rejeitado("habilitacao_flags: esperado lista")
    flags = []
    for i, f in enumerate(resp["habilitacao_flags"]):
        _chaves(f, {"rotulo", "trecho", "fonte"}, f"habilitacao_flags[{i}]")
        if f["rotulo"] not in ROTULOS:
            raise Rejeitado(f"habilitacao_flags[{i}]: rótulo fora da lista: {f['rotulo']!r}")
        if erro := _erro_trecho(f["trecho"], tn, f"habilitacao_flags[{i}]"):
            avisos.append(erro + " (flag mantida)")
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
            if erro := _erro_trecho(it["trecho_julgamento"], tn, f"{onde}.julgamento"):
                avisos.append(erro)
                if julg == "item":          # "item" sem prova não vale; lote/global sem prova fica (restritivo)
                    julg = None
        lote = _texto_opc(it["numero_lote"], f"{onde}.numero_lote")
        # nº de lote com julgamento "item"/nulo = contradição: vale o mais restritivo (casos 47784477000179-1-000130
        # e 01594522000121-1-000035, 22/dez/2026 — antes rejeitava a leitura inteira)
        if lote and julg not in ("lote", "global"):
            julg = "lote"
        spec = _texto_opc(it["spec_tr"], f"{onde}.spec_tr")
        fonte = _texto_opc(it["spec_fonte"], f"{onde}.spec_fonte")
        if spec:
            if not fonte:
                raise Rejeitado(f"{onde}: spec_tr sem spec_fonte")
            if erro := _erro_trecho(it["trecho_spec"], tn, f"{onde}.spec"):
                avisos.append(erro)
                spec = None                 # sem spec o item não é cotado
        itens[n] = {"julgamento": julg, "numero_lote": lote, "spec_tr": spec,
                    "spec_fonte": fonte if spec else "TR não informa"}
    faltam, sobram = set(itens_interesse) - set(itens), set(itens) - set(itens_interesse)
    if faltam or sobram:
        raise Rejeitado(f"itens: faltam {sorted(faltam)}, sobram {sorted(sobram)}")
    campos["itens"] = itens
    # Item de interesse por lote/global sempre aponta ⛔ Lote/global (spec §4.1), mesmo se o Claude esquecer.
    if any(x["julgamento"] in ("lote", "global") for x in itens.values()) and "⛔ Lote/global" not in flags:
        flags.append("⛔ Lote/global")
    # e o contrário: edital com ⛔ Lote/global não pode deixar item como "item" (contradição = vale o mais restritivo;
    # caso Dispensa 490/2026 INPE, 22/dez/2026: grupo de 7 itens lido como "item" e cotado)
    if "⛔ Lote/global" in flags:
        for x in itens.values():
            if x["julgamento"] in (None, "item"):
                x["julgamento"] = "lote"
    campos["avisos"] = avisos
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


def pedidos_da_aba(cabecalho: list, dados: list[list], col: str = COL_BOTAO) -> list[str]:
    """IDs das linhas com a caixinha `col` marcada; coluna pelo nome (coluna Decisão removida em 22/dez/2026)."""
    pos = {str(c).strip(): i for i, c in reversed(list(enumerate(cabecalho)))}
    i_bt = pos.get(col, next((i for n, i in sorted(pos.items(), key=lambda x: x[1]) if n.startswith(col)), None))
    i_id = pos.get("ID")
    if i_id is None:
        return []
    ids = []
    for r in dados:
        cel = lambda i: str(r[i]).strip() if i is not None and i < len(r) else ""  # noqa: E731
        if cel(i_id) and cel(i_bt).upper() == "TRUE":
            ids.append(cel(i_id))
    return list(dict.fromkeys(ids))


# ---- Documentos ----

def _extrair_pdf_paginado(nome: str, content: bytes) -> tuple[bool, str]:
    """Texto do PDF com marcador por página ([arquivo p.N]) pra citação. PyMuPDF (~60x mais rápido que o
    pdfplumber: 7 MB em 1 s x 69 s, 22/dez/2026); relação de itens segue no pdfplumber, que preserva as colunas
    das tabelas (mesma regra do analisa_edital)."""
    tabelas = "relacao" in nome.lower() or "itens" in nome.lower()
    try:
        partes = []
        if tabelas:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for k, pg in enumerate(pdf.pages, 1):
                    linhas = [f"[{nome} p.{k}]"]
                    for tbl in pg.extract_tables():
                        for row in tbl:
                            cel = [c.strip() if c else "" for c in row]
                            if any(cel):
                                linhas.append(" | ".join(cel))
                    t = pg.extract_text()
                    if t:
                        linhas.append(t)
                    partes.append("\n".join(linhas))
        else:
            import pymupdf
            with pymupdf.open(stream=content, filetype="pdf") as doc:
                for k, pg in enumerate(doc, 1):
                    t = pg.get_text().strip()
                    partes.append(f"[{nome} p.{k}]" + (f"\n{t}" if t else ""))
        texto = "\n".join(partes)
    except Exception as e:
        return False, f"=== {nome} — erro na extração: {e} ==="
    ok = len(re.sub(r"\[[^\]]* p\.\d+\]", "", texto).strip()) > 20
    return ok, f"=== {nome} ===\n" + texto


MIN_CHARS_PAGINA = 40   # abaixo disso, na média, a página é imagem (PDF escaneado)


def escaneado(texto: str) -> bool:
    """Documento PDF extraído sem texto de verdade (imagem): média < MIN_CHARS_PAGINA por página (puro)."""
    paginas = len(re.findall(r"(?m)^\[[^\]\n]* p\.\d+\]$", texto))
    if not paginas:
        return False
    corpo = re.sub(r"(?m)^\[[^\]\n]* p\.\d+\]$|^=== .* ===$", "", texto)
    return len(corpo.strip()) / paginas < MIN_CHARS_PAGINA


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
                       env=env, timeout=TIMEOUT_CLAUDE_S, cwd=PASTA,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))   # sem janela "claude" no Windows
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
    entrada = montar_entrada(edital, itens, enviado)
    numeros = [x["numero_item"] for x in itens]
    saida = chamar_claude(entrada)
    _salvar(pasta, "resposta.txt", saida)
    try:
        dados = validar(extrair_json(saida), texto, numeros)
    except Rejeitado as e:
        # 1 nova tentativa mostrando o motivo (23/dez/2026: 4 rejeições em 22 leituras)
        log(f"{id_}: rejeitado na 1ª tentativa — {e}; tentando de novo")
        saida = chamar_claude(f"{entrada}\n\n## Correção\nSua resposta anterior foi recusada pelo validador: {e}\n"
                              "Devolva o JSON completo de novo, corrigido, seguindo as regras duras.")
        _salvar(pasta, "resposta2.txt", saida)
        try:
            dados = validar(extrair_json(saida), texto, numeros)
        except Rejeitado as e2:
            marcar_status(con, id_, "rejeitado")
            _salvar(pasta, "motivo.txt", f"1ª: {e}\n2ª: {e2}")
            log(f"{id_}: rejeitado — {e2}")
            return "rejeitado"
    # TR em imagem não é lido (sem OCR): avisa em vez de passar em silêncio (caso linha 117, 22/dez/2026)
    if any(prioridade(nome) == 0 and escaneado(t) for nome, t in docs) and AVISO_TR_ESCANEADO not in dados["habilitacao_flags"]:
        dados["habilitacao_flags"].append(AVISO_TR_ESCANEADO)
    # Nenhum item com especificação = faltou o TR de verdade (ex.: PNCP só tem o aviso) -> 'incompleto' (⚠️).
    # Trecho que não conferiu (campo descartado) também -> 'incompleto', motivo em motivo.txt e no log.
    status = "lido" if any(x["spec_tr"] for x in dados["itens"].values()) and not dados["avisos"] else "incompleto"
    gravar(con, id_, dados, status)
    if dados["avisos"]:
        _salvar(pasta, "motivo.txt", "\n".join(dados["avisos"]))
    log(f"{id_}: {status} em {time.time() - t0:.0f}s — flags {dados['habilitacao_flags']}, "
        f"{sum(1 for x in dados['itens'].values() if x['spec_tr'])}/{len(itens)} itens com spec"
        + (f" — descartado: {'; '.join(dados['avisos'])}" if dados["avisos"] else ""))
    return status


# ---- Coluna "▶ Cotar" da aba Editais: pedido do usuário + estado escrito pelo robô (22/dez/2026) ----
PEDIDO, AGUARDANDO, LENDO, FILA, COTANDO = "▶ Cotar", "⏳ aguardando TR", "🔄 lendo TR", "⏳ na fila", "🔄 cotando"
EM_ANDAMENTO = (PEDIDO, "TRUE", AGUARDANDO, LENDO, FILA, COTANDO)   # COTANDO parado = rodada caiu: refaz


def estado_cotar(valor: str, tr_status: str | None) -> str:
    """Estado da coluna ▶ Cotar pra um pedido em andamento, dado o tr_status do banco (puro)."""
    if tr_status == "lido":
        return FILA
    if tr_status in (None, "pendente"):
        return AGUARDANDO
    return f"⚠️ erro: TR {tr_status}"


def _col(cab: list, nome: str) -> int | None:
    """Coluna cujo cabeçalho é `nome` ou começa com ele."""
    cab = [str(c).strip() for c in cab]
    return cab.index(nome) if nome in cab else next((i for i, c in enumerate(cab) if c.startswith(nome)), None)


class ColunaCotar:
    """Lê os pedidos da coluna ▶ Cotar e escreve o estado de cada linha (linha achada pelo ID)."""

    def __init__(self, sh, todas: list[list]):
        import publicar_informatica as P
        self.sh, self.P = sh, P
        cab = todas[P.LINHA_CABECALHO - 1] if len(todas) >= P.LINHA_CABECALHO else []
        i_id, self.i_t = _col(cab, "ID"), _col(cab, COL_COTAR)
        self.valor, self.linha = {}, {}
        if i_id is None or self.i_t is None:
            return
        for n, r in enumerate(todas[P.LINHA_CABECALHO:], P.LINHA_CABECALHO + 1):
            id_ = str(r[i_id]).strip() if len(r) > i_id else ""
            v = str(r[self.i_t]).strip() if len(r) > self.i_t else ""
            if id_ and v in EM_ANDAMENTO:
                self.valor[id_], self.linha[id_] = v, n

    def ids(self, *estados) -> list[str]:
        return [i for i, v in self.valor.items() if not estados or v in estados]

    def escrever(self, novos: dict[str, str]) -> None:
        mud = {i: v for i, v in novos.items() if i in self.linha and self.valor.get(i) != v}
        if not mud:
            return
        P = self.P
        self.sh.values_batch_update({"valueInputOption": "RAW", "data": [
            {"range": f"{P.ABA}!{P._letra(self.i_t)}{self.linha[i]}", "values": [[v]]} for i, v in mud.items()]})
        self.valor.update(mud)
        for i, v in list(self.valor.items()):   # ✅/⚠️ saem do acompanhamento
            if v not in EM_ANDAMENTO:
                del self.valor[i]


def tr_status_de(con, ids: list[str]) -> dict[str, str]:
    if not ids:
        return {}
    with con.cursor() as cur:
        cur.execute("SELECT numero_controle_pncp, tr_status FROM informatica.editais "
                    "WHERE numero_controle_pncp = ANY(%s)", (ids,))
        return dict(cur.fetchall())


def cotar(con, sh, todas: list[list], col: ColunaCotar) -> None:
    """Botão T1: cota as linhas "⏳ na fila" (TR lido) — cotacao_informatica/inserir_cotacao.py. Cada linha
    passa por 🔄 cotando e termina em ✅ cotado / ⚠️ erro. T1 só desmarca quando nada mais espera leitura do TR;
    resumo em U1 (editais, fornecedores ok / com problema, idade do preço)."""
    import datetime as dt
    if col.i_t is None:
        return
    # botão = linha 1 da coluna ▶ Cotar; status = linha 1 da coluna seguinte (seguem a coluna se ela mudar de lugar)
    t1 = str(todas[0][col.i_t]).strip().upper() if todas and len(todas[0]) > col.i_t else ""
    if t1 != "TRUE":
        return
    import publicar_informatica as P
    sys.path.insert(0, os.path.join(REPO, "cotacao_informatica"))
    import inserir_cotacao as C
    import gspread
    fila = col.ids(FILA)
    editais = {}
    if fila:
        with con.cursor() as cur:
            cur.execute("SELECT * FROM informatica.editais WHERE numero_controle_pncp = ANY(%s)", (fila,))
            cols = [d[0] for d in cur.description]
            editais = {e["numero_controle_pncp"]: e for e in (dict(zip(cols, x)) for x in cur.fetchall())}
    catalogos, gc = C.carregar_catalogos(), None
    cotados, erros = [], {n: set() for n, _, _ in C.FORNECEDORES}
    for id_ in fila:
        if "⛔ Lote/global" in (editais[id_].get("habilitacao_flags") or []):
            col.escrever({id_: "⚠️ bloqueado: lote/grupo — não cotado"})
            log(f"cotar {id_}: bloqueado — edital em lote/grupo (⛔ Lote/global)")
            continue
        col.escrever({id_: COTANDO})
        with con.cursor() as cur:
            cur.execute("SELECT numero_item, categoria, quantidade, unidade_medida, valor_unitario_estimado, spec_tr, julgamento "
                        "FROM informatica.itens WHERE numero_controle_pncp = %s AND categoria IS NOT NULL "
                        "ORDER BY numero_item", (id_,))
            itens = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
        try:
            gc = gc or (gspread.service_account_from_dict(json.loads(os.environ["GOOGLE_SA_JSON"]),
                                                          http_client=gspread.BackOffHTTPClient)
                        if os.environ.get("GOOGLE_SA_JSON")
                        else gspread.service_account(filename=os.environ["GOOGLE_SA_FILE"], http_client=gspread.BackOffHTTPClient))
            falhas = C.inserir(sh, gc, editais[id_], itens, catalogos, log=log)
            for nome, msg in falhas.items():
                erros.setdefault(nome, set()).add(msg)
            if "Cotação" in falhas:
                col.escrever({id_: f"⚠️ erro: {falhas['Cotação'][:60]}"})
            elif falhas:   # fornecedor falhou: não é ✅; escolher ▶ Cotar de novo completa (cada destino confere o que tem)
                col.escrever({id_: f"⚠️ parcial: falhou {', '.join(falhas)} — escolha ▶ Cotar de novo"})
            else:
                col.escrever({id_: f"✅ cotado {dt.datetime.now():%d/%m %H:%M}"})
                cotados.append(id_)
        except Exception as ex:
            erros.setdefault("Cotação", set()).add(f"{type(ex).__name__}: {str(ex)[:120]}")
            col.escrever({id_: f"⚠️ erro: {type(ex).__name__}"})
            log(f"cotar {id_}: erro — {type(ex).__name__}: {str(ex)[:300]}")
    esperando = col.ids(AGUARDANDO, LENDO)
    agora = dt.datetime.now()
    if fila:
        u1 = C.texto_u1(agora, cotados, esperando, erros, catalogos, f"{agora:%Y-%m-%d}")
    else:
        u1 = f"cotação {agora:%d/%m %H:%M} · " + (f"{len(esperando)} esperando leitura do TR — cota assim que ler"
                                                   if esperando else "nada marcado em ▶ Cotar")
    botao, status = f"{P._letra(col.i_t)}1", f"{P._letra(col.i_t + 1)}1"
    dados = [{"range": f"{P.ABA}!{status}", "values": [[u1]]}]
    if not esperando:
        dados.append({"range": f"{P.ABA}!{botao}", "values": [[False]]})
    sh.values_batch_update({"valueInputOption": "RAW", "data": dados})
    log(f"botão T1: {u1}" + (" (T1 segue marcado: há TR por ler)" if esperando else ""))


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
                if ler_um(con, args.id) != "ausente":
                    P.publicar()
                return
            sh = P.abrir_planilha()
            todas = sh.worksheet(P.ABA).get_all_values()
            col = ColunaCotar(sh, todas)
            pedidos = pedidos_da_aba(todas[P.LINHA_CABECALHO - 1] if len(todas) >= P.LINHA_CABECALHO else [],
                                     todas[P.LINHA_CABECALHO:])
            st = tr_status_de(con, list(dict.fromkeys(pedidos + col.ids())))
            # ▶ Cotar puxa a leitura do TR (opção B, 22/dez/2026): pedido sem TR lido entra na fila de leitura
            col.escrever({i: estado_cotar(col.valor[i], st.get(i)) for i in col.ids()})
            ids = [i for i in dict.fromkeys(col.ids(AGUARDANDO) + pedidos) if st.get(i) == "pendente"]
            print(f"{len(pedidos)} pedido(s) Ler TR, {len(col.ids())} em ▶ Cotar, {len(ids)} TR a ler", flush=True)
            if args.simular:
                print("\n".join(ids), flush=True)
                return
            for id_ in ids[:args.max]:
                col.escrever({id_: LENDO})
                try:
                    if ler_um(con, id_) != "ausente":
                        P.publicar()   # cada edital aparece na aba assim que termina, sem esperar a rodada
                except Exception as e:   # erro de infraestrutura: fica 'pendente', tenta na próxima rodada
                    con.rollback()
                    log(f"{id_}: erro, fica pendente — {type(e).__name__}: {str(e)[:300]}")
                col.escrever({id_: estado_cotar(PEDIDO, tr_status_de(con, [id_]).get(id_))})
            # T1 é relido: o usuário pode ter clicado durante as leituras
            cotar(con, sh, sh.worksheet(P.ABA).get_all_values(), col)
            # caixinha EJ4 da Cotação (Status do processo, linha 4): robô de cadastro no Compras.gov.br (23/dez/2026)
            try:
                sys.path.insert(0, os.path.join(REPO, "cotacao_informatica"))
                import cadastro_compras
                cadastro_compras.rodada(sh, con, log=log)
            except Exception as e:
                log(f"cadastro Compras.gov: erro — {type(e).__name__}: {str(e)[:300]}")
        finally:
            con.close()
    finally:
        os.remove(TRAVA)


if __name__ == "__main__":
    main()
