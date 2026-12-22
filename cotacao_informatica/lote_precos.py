#!/usr/bin/env python3
"""
lote_precos.py — Atualiza o preço do dia dos fornecedores com login (Mazer, Hayamax) e mostra o
andamento na célula U1 da aba Editais (planilha de cotação de informática).

Disparo (decisão do usuário 22/dez/2026):
- tarefa do Agendador "LICIT - Lote de preços", todo dia 06:00 (PC desligado -> roda ao ligar);
- caixinha T1 da aba Editais ("▶ Atualizar preços"): o leitor_tr.py (a cada ciclo) vê T1 marcada e
  dispara este script em segundo plano; no fim, T1 é desmarcada aqui.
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
CEL_BOTAO, CEL_STATUS = "T1", "U1"
# (nome, script, padrão do resumo final no stdout)
LOTE = [("Mazer", "precos_mazer.py", r"(\d+) com preço"),
        ("Hayamax", "precos_hayamax.py", r"(\d+) disponíveis c/ preço")]
TIMEOUT_S = 90 * 60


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
    return gspread.service_account(filename=sa).open_by_key(os.environ["PLANILHA_COLETOR_ID"]).worksheet("Editais")


def status(ws, texto: str) -> None:
    try:
        ws.update(range_name=CEL_STATUS, values=[[texto]], value_input_option="RAW")
    except Exception as e:   # status é informativo: não derruba o lote
        print(f"status U1 falhou: {e}", flush=True)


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
            try:
                r = subprocess.run([py, script], cwd=AQUI, capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=TIMEOUT_S, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                saida, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
            except subprocess.TimeoutExpired:
                saida, rc = "timeout", -1
            log.write(f"\n=== {dt.datetime.now():%d/%m %H:%M} {nome} rc={rc}\n{saida[-3000:]}\n")
            log.flush()
            partes.append(resumo(nome, rc, saida, padrao))
        status(ws, texto_final(dt.datetime.now(), partes))
        ws.update(range_name=CEL_BOTAO, values=[[False]], value_input_option="RAW")
    finally:
        os.remove(TRAVA)


if __name__ == "__main__":
    main()
