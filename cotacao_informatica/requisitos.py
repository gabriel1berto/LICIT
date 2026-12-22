#!/usr/bin/env python3
"""requisitos.py — Trava do ✅: o item só é ✅ quando TODO requisito mensurável/técnico do TR tem comprovação no
produto (nome, ficha, texto) ou num critério que o criterios.py conferiu (OK).

Origem (22/dez/2026, incidente Lagoa do Carro): o criterios.py só confere o que sabe ler e ignorava em silêncio o
resto — "220 V", "autonomia mínima de 24 horas", "banco externo LiFePO4" passaram batidos e um nobreak 115 V de
minutos de autonomia saiu ✅. Regra do usuário: "só marque ✅ os itens que atenderem a TODOS os critérios".

Requisito sem comprovação => não é ✅ (vira ⚠️ e é listado). Garantia e cor não bloqueiam (nunca vêm no nome do
produto; são confirmadas com o vendedor — mesma regra de "dúvida leve" do casar.py, 13/dez/2026).
"""
import re
import unicodedata


def _n(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return s.replace(",", ".")


def _num(x: str) -> float:
    x = x.replace(".", "") if re.fullmatch(r"\d{1,3}(\.\d{3})+", x) else x   # 3.200 -> 3200
    return float(x)


# grandeza -> (regex sobre texto normalizado, conversão p/ unidade base)
GRANDEZAS = {
    "potência (VA)": (r"(\d+(?:\.\d+)?)\s*(kva|va)\b", lambda v, u: v * 1000 if u == "kva" else v),
    "potência (W)": (r"(\d+(?:\.\d+)?)\s*(kw|w)\b", lambda v, u: v * 1000 if u == "kw" else v),
    "autonomia": (r"(\d+(?:\.\d+)?)\s*(horas?|h|minutos?|min)\b",
                  lambda v, u: v * 60 if u.startswith("h") else v),
    "capacidade": (r"(\d+(?:\.\d+)?)\s*(tb|gb)\b", lambda v, u: v * 1000 if u == "tb" else v),
    "tela": (r"(\d{2}(?:\.\d)?)\s*(\"|''|pol\b|polegadas)", lambda v, u: v),
    "frequência (Hz)": (r"(\d+(?:\.\d+)?)\s*(hz)\b", lambda v, u: v),
    "resolução (DPI)": (r"(\d+(?:\.\d+)?)\s*(dpi)\b", lambda v, u: v),
}
TENSAO = r"\b(110|115|120|127|220|230)\s*v\b"
# termos técnicos que, se o TR exige, o produto precisa citar (sinônimos aceitos)
TERMOS = {
    "lítio/LiFePO4": r"litio|lifepo4|li-?ion|lithium",
    "banco de baterias externo": r"bateria[s]? extern|banco de bateria|expans[aã]o de bateria|modulo de bateria",
    "online/dupla conversão": r"\bon-?line\b|dupla convers",
    "senoidal": r"senoidal|sine",
    "NDI": r"\bndi\b",
    "PoE": r"\bpoe\b",
    "Bluetooth": r"bluetooth|\bbt\b",
    "sem fio": r"sem fio|wireless|2\.4 ?ghz",
    "IPS": r"\bips\b",
    "curvo": r"\bcurv",
    "USB-C": r"usb-?c\b|type-?c",
}
LEVES = ("garantia", "cor ")


def exigidos(spec: str) -> list[tuple[str, object]]:
    """Requisitos que o TR pede (puro): [(nome, valor_minimo|conjunto|True)]."""
    t = _n(spec)
    out = []
    for nome, (rx, conv) in GRANDEZAS.items():
        vals = [conv(_num(m.group(1)), m.group(2)) for m in re.finditer(rx, t)]
        if vals:
            out.append((nome, max(vals)))   # o maior mencionado é o mais exigente (conservador)
    tens = sorted({int(m.group(1)) for m in re.finditer(TENSAO, t)})
    if tens and not re.search(r"bivolt|110\s*/\s*220|127\s*/\s*220|full range|automatic", t):
        out.append(("tensão", set(tens)))
    for nome, rx in TERMOS.items():
        if re.search(rx, t):
            out.append((nome, True))
    return out


def faltando(spec: str, produto: dict, oks: list[str]) -> list[str]:
    """Requisitos do TR sem comprovação no produto nem em critério OK (puro). Lista vazia = pode ser ✅."""
    p = _n(" ".join([produto.get("nome") or "", produto.get("texto") or "",
                     " ".join(f"{k} {v}" for k, v in (produto.get("specs") or {}).items())]))
    ok_txt = _n(" ".join(oks))
    falta = []
    for nome, alvo in exigidos(spec):
        if nome in TERMOS:
            if not re.search(TERMOS[nome], p):
                falta.append(nome)
            continue
        if nome == "tensão":
            tens_p = {int(m.group(1)) for m in re.finditer(TENSAO, p)}
            bivolt = bool(re.search(r"bivolt|full range|100\s*-\s*240|110\s*/\s*220|127\s*/\s*220", p))
            if not (bivolt or alvo & tens_p):
                falta.append(f"tensão {'/'.join(map(str, sorted(alvo)))} V")
            continue
        rx, conv = GRANDEZAS[nome]
        vals_p = [conv(_num(m.group(1)), m.group(2)) for m in re.finditer(rx, p)]
        if nome == "tela":
            atende = any(abs(v - alvo) <= 1 for v in vals_p)
        else:
            atende = any(v >= alvo for v in vals_p)
        # comprovação alternativa: o criterios.py conferiu esse número (OK) — ex.: autonomia lida da ficha
        if not atende and not re.search(rf"\b{alvo:g}\b", ok_txt):
            falta.append(f"{nome} ≥ {alvo:g}")
    return falta
