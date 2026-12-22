/* lib.js — funções puras do robô de lances (sem DOM), usadas pelo content script, pelo
 * background, pelo popup e pelos testes (node --test extensao_lances/test/).
 *
 * Modo sombra (padrão): calcula o lance que daria e registra em log.
 * Modo armado (por compra, ligado no popup): envia, só se travaEnvio() liberar.
 * Regra de lance (usuário, 18/dez/2026): perdendo -> melhor valor − 1 centavo (ou o intervalo
 * mínimo do edital, o que for maior), nunca abaixo do piso do item.
 */
(function (root) {
  "use strict";

  function parseBRL(txt) {
    if (txt === null || txt === undefined) return null;
    let s = String(txt).replace(/[R$\s ]/g, "");
    if (!s || !/^[\d.,]+$/.test(s)) return null;
    if (s.includes(",")) {
      if ((s.match(/,/g) || []).length > 1) return null;
      s = s.replace(/\./g, "").replace(",", ".");
    } else if ((s.match(/\./g) || []).length > 1 || /^\d{1,3}(\.\d{3})+$/.test(s)) {
      s = s.replace(/\./g, "");
    }
    const v = Number(s);
    return Number.isFinite(v) ? v : null;
  }

  function formatarBRL(v) {
    const [int, dec] = Number(v).toFixed(2).split(".");
    return int.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + dec;
  }

  // centavos inteiros: evita 71.00 - 0.01 = 70.99000000000001
  const cent = (v) => Math.round(v * 100);

  /** Estado do item a partir dos textos crus lidos da tela (content.js só extrai strings). */
  function estadoItem(t) {
    const status = /perdend/i.test(t.statusTitle || "") ? "perdendo"
      : /(ganhand|vencend|melhor)/i.test(t.statusTitle || "") ? "ganhando" : "desconhecido";
    // intervalo vem em R$ ("R$ 0,0100", pregão 873/2026) ou em % do lance ("0,10%", dispensa 323/2026)
    const it = t.intervaloTxt || "";
    const intervalo = parseBRL((it.match(/R\$\s*([\d.,]+)/) || [])[1]);
    const intervaloPct = intervalo === null ? parseBRL((it.match(/([\d.,]+)\s*%/) || [])[1]) : null;
    const tempo = ((t.tempoTxt || "").match(/(\d{1,2}:\d{2}(?::\d{2})?)/) || [])[1] || null;
    return {
      item: (t.item || "").trim(),
      descricao: (t.descricao || "").trim(),
      situacao: (t.situacao || "").trim(),
      status,
      melhor: parseBRL(t.melhorTxt),
      meu: parseBRL(t.meuTxt),
      intervalo,
      intervaloPct,
      intervaloIlegivel: !!it && intervalo === null && intervaloPct === null,
      tempo,
    };
  }

  /**
   * Decide o que o robô FARIA. Retorna {acao, valor, motivo}.
   * acao: "nada" | "lance" | "parar"
   */
  function decidir(e, piso) {
    if (!/aberta/i.test(e.situacao)) return { acao: "nada", valor: null, motivo: `etapa "${e.situacao || "?"}" não é aberta` };
    if (e.melhor === null) return { acao: "nada", valor: null, motivo: "melhor valor ilegível" };
    if (e.status === "ganhando") return { acao: "nada", valor: null, motivo: "ganhando" };
    if (e.status === "desconhecido") return { acao: "nada", valor: null, motivo: "status ganhando/perdendo ilegível" };
    if (piso === null || piso === undefined || !(piso > 0)) return { acao: "nada", valor: null, motivo: "sem piso configurado" };
    if (e.intervaloIlegivel) return { acao: "nada", valor: null, motivo: "intervalo mínimo ilegível" };
    // intervalo em % incide sobre o lance que se quer cobrir: arredonda PRA CIMA (nunca fica abaixo do mínimo)
    const passoDe = (base) => e.intervaloPct !== null && e.intervaloPct !== undefined
      ? Math.max(1, Math.ceil(cent(base) * e.intervaloPct / 100))
      : Math.max(1, cent(e.intervalo || 0.01));
    const passo = passoDe(e.melhor);
    let alvo = cent(e.melhor) - passo;
    // lance novo também tem que ficar abaixo do meu último lance, respeitando o intervalo
    if (e.meu !== null) alvo = Math.min(alvo, cent(e.meu) - passoDe(e.meu));
    if (alvo < cent(piso)) return { acao: "parar", valor: null, motivo: `próximo lance R$ ${formatarBRL(alvo / 100)} < piso R$ ${formatarBRL(piso)}` };
    return { acao: "lance", valor: alvo / 100, motivo: `melhor R$ ${formatarBRL(e.melhor)} − R$ ${formatarBRL(passo / 100)}` };
  }

  /** Chave estável do item: compra + nº do item. */
  const chave = (compra, item) => `${compra}|${item}`;

  /** Linha de log só muda quando o estado relevante muda (evita 1 linha por segundo). */
  function assinatura(e, d) {
    return [e.status, e.melhor, e.meu, e.situacao, d.acao, d.valor].join("|");
  }

  function csv(linhas) {
    const cab = ["ts", "compra", "item", "situacao", "status", "melhor", "meu", "intervalo", "piso", "acao", "valor_sugerido", "motivo"];
    const esc = (v) => `"${String(v === null || v === undefined ? "" : v).replace(/"/g, '""')}"`;
    return [cab.join(";")].concat(linhas.map((l) => cab.map((c) => esc(l[c])).join(";"))).join("\n");
  }

  // ---------- pisos direto da planilha (port de cotacao_informatica/pisos_lances.py — mesmos casos de teste) ----------
  const COL = { piso: "P minimo de edital (15%)", link: "Link Portal", item: "Item", enc: "Encerramento" };

  function dataBR(v) {
    // Sheets UNFORMATTED: data = serial (dias desde 30/12/1899), texto = "dd/mm/aaaa hh:mm"
    if (typeof v !== "number") return String(v === null || v === undefined ? "" : v);
    const d = new Date(Date.UTC(1899, 11, 30) + Math.round(v * 86400000));
    const p = (n) => String(n).padStart(2, "0");
    return `${p(d.getUTCDate())}/${p(d.getUTCMonth() + 1)}/${d.getUTCFullYear()} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
  }

  /** linhas = values da aba Cotação (valueRenderOption=UNFORMATTED_VALUE). -> {pisos:{"compra|item":v}, pulos:[...]} */
  function pisosDaPlanilha(linhas, data) {
    const h = linhas.slice(0, 20).findIndex((r) => r && String(r[0] || "").startsWith("Ref. edital"));
    if (h < 0) throw new Error("aba Cotação: cabeçalho 'Ref. edital…' não encontrado");
    const cab = linhas[h].map((c) => String(c).trim());
    const falta = Object.values(COL).filter((c) => !cab.includes(c));
    if (falta.length) throw new Error(`aba Cotação sem coluna(s): ${falta.join(", ")}`);
    const ix = Object.fromEntries(Object.entries(COL).map(([k, c]) => [k, cab.indexOf(c)]));
    const pisos = {}, pulos = [];
    linhas.slice(h + 1).forEach((r, i) => {
      const n = h + 2 + i;
      const g = (k) => (ix[k] < r.length ? r[ix[k]] : "");
      if (!r.length || !r[0]) return;
      if (data && !dataBR(g("enc")).startsWith(data)) return;
      const m = String(g("link")).match(/compra=(\d+)/);
      const item = String(g("item")).trim();
      const v = g("piso");
      if (!m) return pulos.push(`linha ${n}: sem link do Compras.gov.br`);
      if (!item) return pulos.push(`linha ${n}: sem nº do item`);
      if (typeof v !== "number" || !(v > 0)) return pulos.push(`linha ${n}: piso vazio/não numérico`);
      const k = `${m[1]}|${item}`;
      let piso = Math.ceil(Math.round(v * 1e6) / 1e4) / 100; // arredonda PRA CIMA no centavo (5595,599 -> 5595,60)
      if (k in pisos && pisos[k] !== piso) { pulos.push(`linha ${n}: ${k} duplicado com piso diferente — usando o MAIOR`); piso = Math.max(piso, pisos[k]); }
      pisos[k] = piso;
    });
    return { pisos, pulos };
  }

  // ---------- travas do envio real (fase 2) ----------
  const LIMITE = { intervaloItemMs: 3000, lancesPorMinuto: 10, pisoMaxIdadeMs: 15 * 60 * 1000 };

  /**
   * Só libera envio se TODAS as travas passarem. s = {armado, decisao, piso, pisoFonte, pisoTs,
   * souDonoDaAba, enviando, ultimoLanceItemMs, lancesUltimoMinuto, agora}
   */
  function travaEnvio(s) {
    if (!s.armado) return { ok: false, motivo: "compra não armada (modo sombra)" };
    if (!s.decisao || s.decisao.acao !== "lance") return { ok: false, motivo: "sem lance a dar" };
    if (s.pisoFonte !== "planilha") return { ok: false, motivo: "piso não veio da planilha" };
    if (!(s.piso > 0) || s.decisao.valor < s.piso) return { ok: false, motivo: "lance abaixo do piso" };
    if (!s.pisoTs || s.agora - s.pisoTs > LIMITE.pisoMaxIdadeMs) return { ok: false, motivo: "pisos desatualizados (>15 min)" };
    if (!s.souDonoDaAba) return { ok: false, motivo: "outra aba já opera esta compra" };
    if (s.enviando) return { ok: false, motivo: "envio em andamento" };
    if (s.agora - (s.ultimoLanceItemMs || 0) < LIMITE.intervaloItemMs) return { ok: false, motivo: "aguardando intervalo entre lances do item" };
    if ((s.lancesUltimoMinuto || 0) >= LIMITE.lancesPorMinuto) return { ok: false, motivo: "limite de lances/min atingido" };
    return { ok: true, motivo: "ok" };
  }

  // ---------- sessão (usuário 18/dez: o portal desloga após tempo parado e pede login de novo) ----------
  // O robô NÃO mantém a sessão viva (F5/ping/atividade simulada burlariam o controle de inatividade do
  // portal): mede, detecta a queda -> desarma tudo + avisa, e rearma depois que o humano loga de novo.
  function sessaoCaiu({ path, texto, nCards }) {
    if (/acesso-nao-autorizado|\/login\b/i.test(path || "")) return true;
    if (nCards > 0) return false;
    return /acesso n[aã]o autorizado|sess[aã]o (pode ter )?expirad|efetuar login|fa[cç]a (o )?login/i.test(texto || "");
  }

  /** Rearme depois do login: só compra que estava armada quando a sessão caiu, com pisos frescos, até 12 h depois. */
  function deveRearmar({ rearmar, compra, pisosTs, agora }) {
    const quando = (rearmar || {})[compra];
    if (!quando || agora - quando > 12 * 3600000) return false;
    return !!pisosTs && agora - pisosTs <= LIMITE.pisoMaxIdadeMs;
  }

  /** Fim da fase de lances lido do cabeçalho da dispensa ("Período para envio de lances: 18/12/2026 08:00 até 14:00"). */
  function fimDoPeriodo(texto) {
    const m = (texto || "").match(/Per[ií]odo para envio de lances:\s*(\d{2})\/(\d{2})\/(\d{4})\s+\d{2}:\d{2}(?::\d{2})?\s*at[eé]\s*(?:(\d{2})\/(\d{2})\/(\d{4})\s+)?(\d{2}):(\d{2})/i);
    if (!m) return null;
    const [dd, mm, aa] = m[4] ? [m[4], m[5], m[6]] : [m[1], m[2], m[3]];
    return { ano: +aa, mes: +mm, dia: +dd, hora: +m[7], min: +m[8] }; // horário de Brasília, como na tela
  }

  /** "faltam 1h05" / "faltam 4 min" a partir do fim (hora de Brasília) e do "agora" em Brasília. */
  function faltaTexto(fim, agoraBR) {
    if (!fim) return "";
    const alvo = Date.UTC(fim.ano, fim.mes - 1, fim.dia, fim.hora, fim.min);
    const agora = Date.UTC(agoraBR.ano, agoraBR.mes - 1, agoraBR.dia, agoraBR.hora, agoraBR.min);
    const min = Math.round((alvo - agora) / 60000);
    if (min < 0) return "período encerrado";
    return min >= 60 ? `faltam ${Math.floor(min / 60)}h${String(min % 60).padStart(2, "0")}` : `faltam ${min} min`;
  }

  // ---------- rótulo da compra no popup ("UASG 986969 - Dispensa 321/2026") ----------
  // nº da compra = UASG (6) + modalidade (2: 05 pregão, 06 dispensa — CLAUDE.md/memória) + nº (5) + ano (4)
  const MODALIDADE = { "05": "Pregão", "06": "Dispensa", "07": "Inexigibilidade", "03": "Concorrência" };

  function rotuloCompra(compra, textoPagina) {
    const t = textoPagina || "";
    const m = String(compra || "").match(/^(\d{6})(\d{2})(\d{5})(\d{4})$/);
    const tit = t.match(/(Preg[aã]o|Dispensa|Concorr[eê]ncia|Inexigibilidade)[^\n]*?N[°ºo]\s*(\d+\/\d{4})/i);
    const uasg = t.match(/UASG\s*(\d{6})\s*-\s*([^\n]+)/i);
    const cod = uasg ? uasg[1] : m ? m[1] : null;
    const tipo = tit ? tit[1].replace(/^./, (c) => c.toUpperCase()) : m ? MODALIDADE[m[2]] || `modalidade ${m[2]}` : null;
    const num = tit ? tit[2] : m ? `${Number(m[3])}/${m[4]}` : null;
    if (!cod || !tipo || !num) return `Compra ${compra}`;
    const orgao = uasg ? uasg[2].trim().slice(0, 45) : "";
    return `UASG ${cod} - ${tipo} ${num}${orgao ? " · " + orgao : ""}`;
  }

  /** Texto do campo em formato que a máscara aceita: sem milhar, vírgula decimal (5595.6 -> "5595,60"). */
  const textoCampo = (v) => Number(v).toFixed(2).replace(".", ",");

  const API = { parseBRL, formatarBRL, estadoItem, decidir, chave, assinatura, csv,
    dataBR, pisosDaPlanilha, travaEnvio, textoCampo, LIMITE, sessaoCaiu, deveRearmar, fimDoPeriodo, faltaTexto, rotuloCompra };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else root.LancesLib = API;
})(typeof self !== "undefined" ? self : this);
