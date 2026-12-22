"""texto_curto.py — Resume a nota "o que o vendedor precisa consultar" (coluna de conferir das abas de
fornecedor) em formato curto, só o necessário (pedido do usuário 14/dez/2026):
  "Sem similar — cotar equivalente" · "Não atende: tomadas 6 (pede ≥8)" · "Confirmar: garantia ≥12m, DisplayPort"
  · "Gamer: preferir modelo de entrada" · 'Confirmar: TR aceita 27" (pede 24")'.
Uso como módulo: curto(texto_longo). CLI: python texto_curto.py entrada.json saida.json"""
import json, re, sys
sys.stdout.reconfigure(encoding="utf-8")
NOMES = {"garantia (meses)": "garantia", "entrada DisplayPort": "DisplayPort", "resolução 1080p": "1080p",
         "tempo de resposta (ms)": "tempo de resposta", "leitura (MB/s)": "leitura", "gravação (MB/s)": "gravação",
         "nº de tomadas": "tomadas", "potência (VA)": "", "capacidade (GB)": "capacidade", "tamanho da tela": "tela",
         "garantia on-site": "garantia on-site", "online/dupla conversão": "online dupla conversão",
         "tensão de saída": "saída", "tensão de entrada": "tensão de entrada"}
UN = {"garantia (meses)": "m", "leitura (MB/s)": " MB/s", "gravação (MB/s)": " MB/s", "potência (VA)": " VA",
      "capacidade (GB)": " GB", "tempo de resposta (ms)": " ms"}
SEP = r"; (?=[a-zA-Zéêçãõº/()+ 0-9-]+:)"


def num(s):
    return re.sub(r"\.0$", "", s)


def confirmar(parte):
    k, _, d = parte.partition(":")
    k = k.strip()
    n = NOMES.get(k, k)
    m = re.search(r'pede ([\d.]+) a [\d.]+", produto ([\d.]+)"', d)
    if k == "tamanho da tela" and m:
        return f'TR aceita {num(m.group(2))}" (pede {num(m.group(1))}")'
    m = re.search(r"pede ([≥≤]) ?([\d.,]+)", d)
    return f"{n} {m.group(1)}{m.group(2)}{UN.get(k, '')}" if m else n


def falha(parte):
    k, _, d = parte.partition(":")
    k = k.strip()
    n = NOMES.get(k, k)
    m = re.search(r"pede ([≥≤]) ?([\d.,]+)\s*\S*, produto ([\d.,]+)", d)
    if m:
        return f"{n} {num(m.group(3))}{UN.get(k, '')} (pede {m.group(1)}{num(m.group(2))})".strip()
    m = re.search(r'pede ([\d.]+) a [\d.]+", produto ([\d.]+)"', d)
    if m:
        return f'tela {num(m.group(2))}" (pede {num(m.group(1))}")'
    m = re.search(r"saída '([^']*)'.*?produto só '([^']*)'", d)
    if m:
        return f"saída só {m.group(2)} (pede {m.group(1)})"
    if "produto não é kit" in d:
        return "não é kit"
    if "produto não é teclado" in d:
        return "não é teclado"
    if "teclado comum" in d:
        return "não é teclado ampliado"
    return n


def curto(t):
    if not t:
        return None
    if "sem similar" in t:
        return "Sem similar — cotar equivalente"
    m = re.search(r"falha em: (.*)\)$", t)
    if m:
        return "Não atende: " + "; ".join(falha(p) for p in re.split(SEP, m.group(1)))
    out = []
    if t.startswith("Sugestão é linha gamer"):
        out.append("Gamer: preferir modelo de entrada")
        t = t.split(". ", 1)[1] if ". " in t else ""
    if "ficha sem dados" in t:
        out.append("Confirmar specs do TR")
        t = ""
    if t.startswith("Confirmar "):
        out.append("Confirmar: " + ", ".join(confirmar(p) for p in re.split(SEP, t[len("Confirmar "):])))
    return ". ".join(out)


if __name__ == "__main__":
    raw = json.load(open(sys.argv[1], encoding="utf-8"))
    res = [[curto(r[0] if r else "")] for r in raw]
    json.dump(res, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
    for r, c in zip(raw, res):
        if r:
            print(c[0])
