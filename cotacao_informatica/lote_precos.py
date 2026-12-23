#!/usr/bin/env python3
"""
lote_precos.py — Atualiza o preço do dia dos fornecedores com login (Mazer, Hayamax) e mostra o
andamento na célula U1 da aba Editais (planilha de cotação de informática).

Disparo (decisão do usuário 22/dez/2026):
- tarefa do Agendador "LICIT - Lote de preços", todo dia 06:00 (PC desligado -> roda ao ligar);
- à mão: `python cotacao_informatica/lote_precos.py`. (T1 da aba Editais é o botão da COTAÇÃO, não deste lote;
  a cotação mostra em U1 a data do preço de cada fornecedor.)
Sem IA: só os scrapers precos_mazer.py / precos_hayamax.py. Sessão expirada não trava o resto: o
fornecedor fica com o preço anterior e U1 avisa pra logar (`python <script> --login`).
GET/TS Shara não têm preço no site (vendedor cota) — fora do lote.

Uso: python cotacao_informatica/lote_precos.py
"""
import datetime as dt
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(AQUI)
PASTA = os.path.join(REPO, "analise", ".leituras_tr")
TRAVA = os.path.join(PASTA, "lote_precos.lock")
TRAVA_VELHA_S = 3 * 3600
COL_COTAR = "▶ Cotar"   # status = linha 1 da coluna seguinte à ▶ Cotar (achada pelo cabeçalho, linha 2)
# (nome, script, padrão do resumo final no stdout)
LOTE = [("Mazer", "precos_mazer.py", r"(\d+) com preço"),
        ("Hayamax", "precos_hayamax.py", r"(\d+) disponíveis c/ preço"),
        ("Oderço", "catalogo_oderco.py", r"(\d+) com preço"),
        ("Concórdia", "catalogo_concordia.py", r"(\d+) com preço"),
        ("JBR", "catalogo_jbr.py", r"jbr: (\d+) produtos")]   # varejo KaBuM, público (23/dez/2026)
TIMEOUT_S = 90 * 60


# fornecedor -> opção de login sem janela com a senha do .env (Oderço e Concórdia logam dentro do próprio script)
AUTO_LOGIN = {"Mazer": "--login-auto", "Hayamax": "--login-auto"}


def _rodar(py: str, args: list[str]) -> tuple[int, str]:
    try:
        r = subprocess.run([py, *args], cwd=AQUI, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=TIMEOUT_S, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "timeout"


def resumo(nome: str, rc: int, saida: str, padrao: str) -> str:
    """Texto curto do resultado de 1 fornecedor (puro)."""
    if re.search(r"sess[ãa]o .*expirada|sem sess[ãa]o", saida, re.I):
        return f"{nome} ⚠️ login expirou"
    m = re.search(padrao, saida)
    if rc == 0 and m:
        return f"{nome} ✅ {m.group(1)} c/ preço"
    return f"{nome} ❌ erro (ver lote_precos.txt)"


def texto_final(quando, partes: list[str]) -> str:
    """U1 no fim: quem foi atualizado e quem deu problema (puro)."""
    ok = [p.replace(" ✅ ", " (").replace(" c/ preço", " c/ preço)") for p in partes if " ✅ " in p]
    ruim = [p.replace(" ⚠️ ", " — ").replace(" ❌ ", " — ") for p in partes if " ✅ " not in p]
    txt = f"preços de {quando:%d/%m %H:%M} · ✅ atualizados: {', '.join(ok) or 'nenhum'}"
    if ruim:
        txt += f" · ⚠️ com problema: {'; '.join(ruim)}"
        if any("login" in r for r in ruim):
            txt += r" (logar: python cotacao_informatica\precos_<fornecedor>.py --login)"
    return txt


def _planilha():
    import gspread
    from dotenv import load_dotenv
    load_dotenv(os.path.join(REPO, ".env"))
    sa = os.environ.get("GOOGLE_SA_FILE") or os.path.join(REPO, "sa-publicar.json")
    gc = gspread.service_account(filename=sa, http_client=gspread.BackOffHTTPClient)
    return gc.open_by_key(os.environ["PLANILHA_COLETOR_ID"]).worksheet("Editais")


def status(ws, texto: str) -> None:
    try:
        cab = [str(c).strip() for c in ws.row_values(2)]
        i = next((k for k, c in enumerate(cab) if c.startswith(COL_COTAR)), None)
        if i is None:
            print("status: coluna ▶ Cotar não encontrada", flush=True)
            return
        ws.update(range_name=_letra(i + 1) + "1", values=[[texto]], value_input_option="RAW")
    except Exception as e:   # status é informativo: não derruba o lote
        print(f"status U1 falhou: {e}", flush=True)


def _letra(i0: int) -> str:
    s, n = "", i0 + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _travar() -> bool:
    os.makedirs(PASTA, exist_ok=True)
    if os.path.exists(TRAVA) and dt.datetime.now().timestamp() - os.path.getmtime(TRAVA) > TRAVA_VELHA_S:
        os.remove(TRAVA)
    try:
        os.close(os.open(TRAVA, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except FileExistsError:
        return False


def em_andamento() -> bool:
    return os.path.exists(TRAVA) and dt.datetime.now().timestamp() - os.path.getmtime(TRAVA) <= TRAVA_VELHA_S


def main():
    os.makedirs(PASTA, exist_ok=True)
    log = open(os.path.join(PASTA, "lote_precos.txt"), "a", encoding="utf-8")
    if sys.stdout is None:   # pythonw (Agendador)
        sys.stdout = sys.stderr = log
    if not _travar():
        print("lote já em andamento — saindo", flush=True)
        return
    try:
        ws = _planilha()
        ini = dt.datetime.now()
        partes = []
        py = os.path.join(os.path.dirname(sys.executable), "python.exe")
        for nome, script, padrao in LOTE:
            status(ws, f"⏳ atualizando desde {ini:%d/%m %H:%M} · {nome}" + (" · " + " · ".join(partes) if partes else ""))
            rc, saida = _rodar(py, [script])
            r = resumo(nome, rc, saida, padrao)
            # sessão caiu: login automático com a senha do .env e 1 nova tentativa (sem captcha/burla)
            if "login expirou" in r and AUTO_LOGIN.get(nome):
                rc_l, saida_l = _rodar(py, [script, AUTO_LOGIN[nome]])
                log.write(f"\n=== {dt.datetime.now():%d/%m %H:%M} {nome} login automático rc={rc_l}\n{saida_l[-1000:]}\n")
                if rc_l == 0:
                    rc, saida = _rodar(py, [script])
                    r = resumo(nome, rc, saida, padrao)
            log.write(f"\n=== {dt.datetime.now():%d/%m %H:%M} {nome} rc={rc}\n{saida[-3000:]}\n")
            log.flush()
            partes.append(r)
        status(ws, texto_final(dt.datetime.now(), partes))
    finally:
        os.remove(TRAVA)


if __name__ == "__main__":
    main()
