#!/usr/bin/env python3
"""
cadastro_compras.py — Cadastra e SALVA no Compras.gov.br as propostas dos itens "Cotado" da aba Cotação
(decisão do usuário 22–23/dez/2026, CLAUDE.md §19 "Robô de cadastro"). Sem IA: Python + Playwright.

Disparo: caixinha "Status do processo" linha 4 (hoje EJ4) — marcar = aprovação do usuário pra subir TODOS os
itens com status "Cotado". A tarefa de 1 min (leitor_tr.py) chama rodada(); resumo na célula à direita (EK4).
Só roda com o Chrome do Compras aberto e logado (porta 9333, perfil .compras_profile) — login, gov.br e
captcha são sempre humanos.

Por item (travas em selecionar(), nada vai ao portal se falhar): status "Cotado", Link Portal do Compras.gov
(compra=<id>), nº do item, preço de referência (BZ) > 0, Fornecedor Escolhido com ✅ no bloco dele,
encerramento hoje ou depois, edital sem ⛔ Lote/global. Valor = BZ (o lance desce depois, na disputa);
Marca e Modelo = "Conforme TR" (decisão 23/dez/2026 — risco conhecido: pregoeiro pode exigir marca real).

No portal (por compra): menu "Todas as compras" → busca UASG + nº → Acompanhar → Termo "Marcar todas" +
Confirmar → ME/EPP Sim (+ equidade/integridade Sim no pregão) → por item: valor, marca, modelo, Salvar →
relê o que ficou salvo. Igual = status "Cadastrado"; senão o status fica "Cotado" e o motivo vai na nota da
célula + no resumo. Nunca entra em grupo. Item que já tem proposta salva com o mesmo valor = só confirma.

Uso:
    python cadastro_compras.py --simular        # só lista o que subiria (sem portal)
    python cadastro_compras.py --ensaio         # portal: preenche tudo, NÃO salva
    python cadastro_compras.py                  # portal: cadastra e salva
"""
import argparse
import datetime as dt
import os
import re
import sys
from collections import OrderedDict

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

ABA = "Cotação"
COL_STATUS = "Status do processo"
LINHA_BOTAO = 4                      # caixinha na linha 4 da coluna de status
COTADO, CADASTRADO = "Cotado", "Cadastrado"
MARCA = MODELO = "Conforme TR"
CDP = "http://127.0.0.1:9333"
# 1ºs 10 cadastros acompanhados pelo Claude Code (usuário, 23/dez/2026): a tarefa de 1 min não roda o robô,
# só avisa; quem roda é a sessão do Claude, que corrige o código a cada erro. Desligar depois dos 10.
ACOMPANHADO = True
AGUARDANDO = "⏳ aguardando acompanhamento do Claude Code"
# nome no "Fornecedor Escolhido" -> cabeçalho do bloco dele na Cotação (a 1ª coluna do bloco traz ✅/⚠️)
BLOCO = {"Get": "GET", "GET": "GET", "TS": "TS", "Mazer": "Mazer", "Oderço": "Oderco", "Hayamax": "Hayamax / Hynix",
         "Multilaser": "Multilaser", "Coletek": "Coletek", "Concórdia": "Concórdia", "Whale": "Whale",
         "CR Energia": "CR Energia", "JBR": "JBR"}


# ---- puro ----

def parse_compra(link: str) -> dict | None:
    """compra=<UASG 6><modalidade 2><nº 5><ano 4> do Link Portal (ex. 53210105018202026 -> UASG 532101,
    pregão (05), 01820/2026). Busca do portal usa nº 5 dígitos + ano ('018202026')."""
    m = re.search(r"[?&]compra=(\d{6})(\d{2})(\d{5})(\d{4})\b", link or "")
    if not m or "cnetmobile" not in link:
        return None
    uasg, mod, num, ano = m.groups()
    return {"id": "".join(m.groups()), "uasg": uasg, "modalidade": mod, "numero": num, "ano": ano,
            "busca": num + ano, "rotulo": f"{int(num)}/{ano}", "pregao": mod == "05"}


def valor_reais(txt) -> float | None:
    """'R$ 1.520' / '1.520,50' / '519' -> float; vazio/zero/ilegível -> None."""
    s = re.sub(r"[^\d,.-]", "", str(txt or ""))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 else None


def _data(txt) -> dt.date | None:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", str(txt or "").strip())
    return dt.date(int(m[3]), int(m[2]), int(m[1])) if m else None


def _col(cab: list, nome: str) -> int | None:
    return next((i for i, c in enumerate(cab) if str(c).strip().startswith(nome)), None)


def selecionar(cab: list, linhas: list[list], primeira: int, hoje: dt.date, lotes: set[str] = frozenset()):
    """Itens 'Cotado' prontos pra subir e os barrados.
    linhas = dados a partir da linha `primeira` (1-based); lotes = Links PNCP de edital com ⛔ Lote/global.
    Devolve (prontos, barrados): prontos = [{linha, compra, item, valor, ...}], barrados = [(linha, motivo)]."""
    c = {k: _col(cab, k) for k in ("Encerramento", "Link PNCP", "Link Portal", "Item", "Preço referência do edital",
                                   "Fornecedor Escolhido", COL_STATUS)}
    falta = [k for k, v in c.items() if v is None]
    if falta:
        raise ValueError(f"colunas não achadas na Cotação: {falta}")
    pegar = lambda r, k: str(r[c[k]]).strip() if len(r) > c[k] else ""   # noqa: E731
    prontos, barrados = [], []
    for n, r in enumerate(linhas, primeira):
        if pegar(r, COL_STATUS) != COTADO:
            continue
        compra = parse_compra(pegar(r, "Link Portal"))
        item = pegar(r, "Item")
        valor = valor_reais(pegar(r, "Preço referência do edital"))
        esc = pegar(r, "Fornecedor Escolhido")
        enc = _data(pegar(r, "Encerramento"))
        i_bloco = _col(cab, BLOCO.get(esc, "\x00")) if esc else None
        flag = str(r[i_bloco]).strip() if i_bloco is not None and len(r) > i_bloco else ""
        if not compra:
            motivo = "sem Link Portal do Compras.gov.br (compra=…)"
        elif not item.isdigit():
            motivo = "sem nº do item"
        elif valor is None:
            motivo = "sem preço de referência (BZ)"
        elif not esc:
            motivo = "sem Fornecedor Escolhido"
        elif i_bloco is None:
            motivo = f"fornecedor escolhido {esc!r} sem bloco na Cotação"
        elif not flag.startswith("✅"):
            motivo = f"{esc} não atende todos os critérios ({flag or 'sem flag'}) — só sobe com ✅"
        elif enc is None or enc < hoje:
            motivo = "encerramento passado ou ilegível"
        elif pegar(r, "Link PNCP") in lotes:
            motivo = "edital em lote/grupo (⛔ Lote/global) — não cadastra"
        else:
            prontos.append({"linha": n, "compra": compra, "item": int(item), "valor": valor,
                            "marca": MARCA, "modelo": MODELO, "fornecedor": esc})
            continue
        barrados.append((n, motivo))
    return prontos, barrados


def por_compra(prontos: list[dict]) -> "OrderedDict[str, list[dict]]":
    """Agrupa por compra (1 entrada no portal por compra), itens em ordem."""
    g = OrderedDict()
    for p in sorted(prontos, key=lambda x: (x["compra"]["id"], x["item"])):
        g.setdefault(p["compra"]["id"], []).append(p)
    return g


def item_repetido(prontos: list[dict]) -> list[tuple[int, str]]:
    """Mesmo item da mesma compra em 2 linhas = não sobe nenhuma das duas (qual valor vale?)."""
    vistos, rep = {}, set()
    for p in prontos:
        k = (p["compra"]["id"], p["item"])
        if k in vistos:
            rep.update({vistos[k], p["linha"]})
        vistos[k] = p["linha"]
    return [(n, "item repetido na Cotação (mesma compra) — conferir") for n in sorted(rep)]


def texto_resumo(agora: dt.datetime, ok: list, barrados: list, erros: list) -> str:
    t = f"cadastro {agora:%d/%m %H:%M} · ✅ {len(ok)} cadastrado(s)"
    if barrados:
        t += f" · ⏭ {len(barrados)} barrado(s) (ver nota)"
    if erros:
        t += f" · ⚠️ {len(erros)} erro(s): " + "; ".join(f"L{n} {m}" for n, m in erros[:3])
    return t


# ---- portal (Playwright no Chrome do usuário, porta 9333) ----
# Seletores vistos ao vivo em 20/nov e 22/dez/2026 (CLAUDE.md §19); calibrar na 1ª rodada (--ensaio).

class Parar(Exception):
    """Situação que exige humano (captcha, sessão caída, tela inesperada): para a rodada inteira."""


class Portal:
    URL_COMPRAS = "comprasnet-web/seguro/fornecedor/compras"

    def __init__(self, page, ensaio: bool, log=print):
        self.pg, self.ensaio, self.log = page, ensaio, log

    def _texto(self) -> str:
        return re.sub(r"\s+", " ", self.pg.evaluate("document.body.innerText") or "")

    def _checar_humano(self):
        t = self._texto().lower()
        if "hcaptcha" in (self.pg.content() or "").lower() and "não sou um robô" in t:
            raise Parar("captcha na tela — resolva no Chrome do Compras e marque a caixinha de novo")
        if "entrar com gov.br" in t:
            raise Parar("sessão caiu — faça login no Chrome do Compras e marque a caixinha de novo")

    def _clicar_texto(self, rotulo: str, raiz=None, exato=True, timeout=8000) -> bool:
        loc = (raiz or self.pg).get_by_role("button", name=rotulo, exact=exato)
        try:
            loc.first.wait_for(state="visible", timeout=timeout)
        except Exception:
            return False
        loc.first.click()
        return True

    def abrir_compra(self, c: dict):
        """Só pelo menu/aba "Todas as compras" (link direto dá "acesso não autorizado"); voltar (go_back) pode."""
        pg = self.pg
        if self.URL_COMPRAS not in pg.url and "cadastro-propostas" in pg.url:
            pg.go_back()
            pg.wait_for_timeout(2500)
        self._checar_humano()
        if self.URL_COMPRAS not in pg.url:
            raise Parar("Chrome do Compras fora da tela 'Compras' — abra pelo menu Compras → "
                        "Licitação e Dispensa (novo) e marque a caixinha de novo")
        pg.get_by_role("tab", name=re.compile("Todas as compras")).first.click()
        pg.wait_for_timeout(1500)
        for rotulo, valor in (("Unidade compradora", c["uasg"]), ("Número da compra", c["busca"])):
            campo = pg.locator("label", has_text=rotulo).first.locator("xpath=..").locator("input").first
            campo.fill("")
            campo.type(valor, delay=40)
        self._clicar_texto("Pesquisar")
        card = pg.locator("app-card-compra, app-card-item-compra").filter(has_text=f"N° {c['rotulo']}") \
            .filter(has_text=c["uasg"]).first
        try:
            card.wait_for(state="visible", timeout=15000)
        except Exception:
            self._checar_humano()
            raise RuntimeError(f"compra {c['uasg']} {c['rotulo']} não achada na busca")
        card.locator("button[aria-label*='companhar'], button[aria-label*='articipar'], "
                     "button[title*='companhar'], button[title*='articipar']").first.click()
        pg.wait_for_url(re.compile("cadastro-propostas"), timeout=30000)
        pg.wait_for_timeout(2500)
        self._checar_humano()

    def aceitar_termo_e_declarar(self, pregao: bool):
        """Termo ("Marcar todas" + Confirmar) e declarações ME/EPP (+ equidade/integridade no pregão).
        Já aceito = não aparece, segue. Autorização do usuário: 20/nov e 22/dez/2026."""
        pg = self.pg
        if self._clicar_texto("Marcar todas", exato=False, timeout=4000):
            pg.wait_for_timeout(500)
            if not self._clicar_texto("Confirmar", timeout=4000):
                raise RuntimeError("termo: botão Confirmar não apareceu")
            pg.wait_for_timeout(2500)
        sims = ["btn-declarar-sim-meepp"] + (["btn-declarar-sim-equidade-genero",
                                              "btn-declarar-sim-programaintegridade"] if pregao else [])
        for d in sims:
            b = pg.locator(f"[data-test={d}]")
            if b.count() and b.first.is_visible():
                b.first.click()
                pg.wait_for_timeout(400)
        b = pg.locator("[data-test=btn-aceitar-declaracoes]")
        if b.count() and b.first.is_visible():
            b.first.click()
            pg.wait_for_timeout(2000)

    def _bloco_item(self, n: int):
        """Bloco do item n (paginado de 10 em 10). Grupo ('GRUPO …') nunca é aberto."""
        pg = self.pg
        for _ in range(30):
            blocos = pg.locator("app-identificacao-item")
            for k in range(blocos.count()):
                b = blocos.nth(k)
                t = re.sub(r"\s+", " ", b.inner_text())
                if re.search(r"\bGRUPO\b", t, re.I):
                    continue
                if re.match(rf"^\s*{n}\b", t):
                    return b.locator("xpath=ancestor::*[.//*[@data-test='btn-expandir-proposta']][1]")
            prox = pg.locator("button[aria-label*='róxima'], .p-paginator-next").first
            if not prox.count() or not prox.is_enabled():
                return None
            prox.click()
            pg.wait_for_timeout(1500)
        return None

    def cadastrar_item(self, p: dict) -> str:
        """Preenche e salva 1 item; devolve '' (ok) ou o motivo. Confere antes e relê depois de salvar."""
        bloco = self._bloco_item(p["item"])
        if bloco is None:
            return "item não achado na compra (ou é de grupo)"
        exp = bloco.locator("[data-test=btn-expandir-proposta]").first
        if exp.count():
            exp.click()
            self.pg.wait_for_timeout(1200)
        campos = {"input-valor-proposta": f"{p['valor']:.2f}".replace(".", ","),
                  "input-marca-fabricante": p["marca"], "input-modelo-versao": p["modelo"]}
        for d, val in campos.items():
            el = bloco.locator(f"[data-test={d}]").first
            if not el.count():
                return f"campo {d} não achado"
            if d == "input-valor-proposta" and valor_reais(el.input_value()) == p["valor"]:
                continue        # já salvo com o mesmo valor (rodada anterior)
            el.fill("")
            el.type(val, delay=30)
        lidos = {d: (bloco.locator(f"[data-test={d}]").first.input_value() or "").strip() for d in campos}
        if valor_reais(lidos["input-valor-proposta"]) != p["valor"] or lidos["input-marca-fabricante"] != p["marca"] \
                or lidos["input-modelo-versao"] != p["modelo"]:
            return f"campos não conferem antes de salvar: {lidos}"
        if self.ensaio:
            self.log(f"  [ensaio] item {p['item']}: preencheria {campos} — NÃO salvo")
            return "ensaio (não salvo)"
        if not self._clicar_texto("Salvar", raiz=bloco, exato=False):
            return "botão Salvar não achado"
        self.pg.wait_for_timeout(2500)
        self._checar_humano()
        t = re.sub(r"\s+", " ", bloco.inner_text())
        if re.search(r"erro|inválid|obrigatóri", t, re.I):
            return f"portal recusou: {t[:120]}"
        relido = valor_reais(bloco.locator("[data-test=input-valor-proposta]").first.input_value())
        if relido != p["valor"]:
            return f"depois de salvar o valor lido é {relido} (esperado {p['valor']})"
        return ""


def conectar():
    """(playwright, página do Compras.gov) no Chrome do usuário (porta 9333) — ou Parar."""
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        nav = pw.chromium.connect_over_cdp(CDP, timeout=5000)
    except Exception:
        pw.stop()
        raise Parar("Chrome do Compras fechado — abra-o (porta 9333), faça login e marque a caixinha de novo")
    pg = next((x for c in nav.contexts for x in c.pages if "cnetmobile" in x.url), None)
    if pg is None:
        pw.stop()
        raise Parar("nenhuma aba do Compras.gov.br aberta no Chrome do Compras")
    return pw, pg


# ---- planilha / banco ----

def lotes_do_banco(con) -> set[str]:
    """Links PNCP (formato da Cotação) dos editais com ⛔ Lote/global."""
    from inserir_cotacao import link_pncp
    with con.cursor() as cur:
        cur.execute("SELECT orgao_cnpj, ano, numero_sequencial FROM informatica.editais "
                    "WHERE '⛔ Lote/global' = ANY(habilitacao_flags)")
        return {link_pncp({"orgao_cnpj": a, "ano": b, "numero_sequencial": c}) for a, b, c in cur.fetchall()}


def _letra(i: int) -> str:
    from inserir_cotacao import _letra as L
    return L(i)


def botao(v: list, cab: list) -> tuple[int, bool]:
    """(coluna de status, caixinha da linha 4 marcada?)."""
    i = _col(cab, COL_STATUS)
    r = v[LINHA_BOTAO - 1] if len(v) >= LINHA_BOTAO else []
    return i, len(r) > i and str(r[i]).strip().upper() == "TRUE"


def rodada(sh, con, ensaio: bool = False, simular: bool = False, forcar: bool = False, log=print) -> None:
    """Uma rodada: lê a Cotação, aplica as travas, cadastra por compra, escreve status/nota/resumo."""
    from inserir_cotacao import linha_cabecalho
    ws = sh.worksheet(ABA)
    v = ws.get_all_values()
    h = linha_cabecalho(v)
    cab = v[h]
    i_st, marcado = botao(v, cab)
    if not (marcado or forcar or simular):
        return
    if ACOMPANHADO and not (forcar or simular):
        cel = f"{_letra(i_st + 1)}{LINHA_BOTAO}"
        if str(v[LINHA_BOTAO - 1][i_st + 1] if len(v[LINHA_BOTAO - 1]) > i_st + 1 else "").strip() != AGUARDANDO:
            ws.update([[AGUARDANDO]], cel)
        return
    prontos, barrados = selecionar(cab, v[h + 1:], h + 2, dt.date.today(), lotes_do_banco(con))
    rep = item_repetido(prontos)
    if rep:
        linhas_rep = {n for n, _ in rep}
        prontos = [p for p in prontos if p["linha"] not in linhas_rep]
        barrados += rep
    grupos = por_compra(prontos)
    log(f"{len(prontos)} item(ns) pronto(s) em {len(grupos)} compra(s); {len(barrados)} barrado(s)")
    for n, m in barrados:
        log(f"  barrado L{n}: {m}")
    if simular:
        for its in grupos.values():
            c = its[0]["compra"]
            log(f"  compra UASG {c['uasg']} nº {c['rotulo']} ({'pregão' if c['pregao'] else 'dispensa'}): "
                + ", ".join(f"it {p['item']} R$ {p['valor']:.2f} (L{p['linha']})" for p in its))
        return
    col = _letra(i_st)
    resumo_cel = f"{_letra(i_st + 1)}{LINHA_BOTAO}"
    agora = lambda: dt.datetime.now().strftime("%d/%m %H:%M")   # noqa: E731
    notas = {f"{col}{n}": f"Robô de cadastro {agora()}: {m}" for n, m in barrados}
    ok, erros = [], []
    if grupos:
        ws.update([[f"🔄 cadastrando {len(prontos)} item(ns)…"]], resumo_cel)
        try:
            pw, pg = conectar()
        except Parar as e:
            ws.update([[f"⚠️ {e}"]], resumo_cel)
            log(f"parado: {e}")
            return
        portal = Portal(pg, ensaio, log)
        try:
            for its in grupos.values():
                c = its[0]["compra"]
                log(f"compra UASG {c['uasg']} nº {c['rotulo']}: {len(its)} item(ns)")
                try:
                    portal.abrir_compra(c)
                    portal.aceitar_termo_e_declarar(c["pregao"])
                except Parar:
                    raise
                except Exception as e:
                    erros += [(p["linha"], f"compra {c['rotulo']}: {type(e).__name__}: {str(e)[:80]}") for p in its]
                    continue
                for p in its:
                    try:
                        motivo = portal.cadastrar_item(p)
                    except Parar:
                        raise
                    except Exception as e:
                        motivo = f"{type(e).__name__}: {str(e)[:80]}"
                    if motivo == "":
                        ok.append(p)
                        ws.update([[CADASTRADO]], f"{col}{p['linha']}")
                        notas[f"{col}{p['linha']}"] = (f"Cadastrado pelo robô {agora()}: item {p['item']}, "
                                                       f"R$ {p['valor']:.2f}, marca/modelo {p['marca']}")
                    elif not (ensaio and motivo.startswith("ensaio")):
                        erros.append((p["linha"], motivo))
                        notas[f"{col}{p['linha']}"] = f"Robô de cadastro {agora()}: {motivo}"
        except Parar as e:
            erros.append((0, str(e)))
        finally:
            pw.stop()
    if notas:
        ws.insert_notes(notas)
    txt = texto_resumo(dt.datetime.now(), ok, barrados, erros) + (" · ENSAIO (nada salvo)" if ensaio else "")
    ws.update([[txt]], resumo_cel)
    if marcado and not ensaio:
        ws.update([[False]], f"{col}{LINHA_BOTAO}")     # desmarca: a próxima rodada só com novo clique
    log(txt)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="só lista o que subiria (sem portal)")
    ap.add_argument("--ensaio", action="store_true", help="portal: preenche tudo, NÃO salva")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(os.path.join(AQUI, "..", ".env"))
    os.environ.setdefault("GOOGLE_SA_FILE", os.path.join(AQUI, "..", "sa-publicar.json"))
    sys.path.insert(0, os.path.join(AQUI, "..", "analise"))
    import psycopg2
    import publicar_informatica as P
    con = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        rodada(P.abrir_planilha(), con, ensaio=args.ensaio, simular=args.simular, forcar=True)
    finally:
        con.close()


if __name__ == "__main__":
    main()
