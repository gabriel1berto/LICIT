/* content.js — sala de disputa do Compras.gov.br.
 * Padrão: MODO SOMBRA (lê, calcula o lance que daria, mostra selo, grava log).
 * Compra ARMADA no popup: envia o lance, mas SÓ pela função enviar(), e só se L.travaEnvio() liberar.
 * Seletores (data-test) mapeados na tela real em 18/dez/2026 (Pregão 873/2026 UASG 943001,
 * Dispensas 321 e 323/2026). Regra de negócio: CLAUDE.md §19.
 */
(function () {
  "use strict";
  const L = self.LancesLib;
  const SEL = {
    card: ".cp-itens-disputa",
    situacao: '[data-test="situacao-item"]',
    melhor: '[data-test="valor-geral"]',
    meu: '[data-test="valor-fornec"]',
    status: "i[title]",
    titulo: ".cp-texto-item-08",
    campo: '[data-test="lance"]',
    botao: '[data-test="btn-enviar-lance"]',
  };
  const compra = new URLSearchParams(location.search).get("compra") || "?";
  const minhaAba = Math.random().toString(36).slice(2);
  const ultima = {};          // chave -> assinatura do último log
  const ultimoLance = {};     // chave -> ms do último envio
  const envios = [];          // ms dos envios desta compra (limite por minuto)
  let cfg = { pisos: {}, pisos_planilha: {}, pisos_ts: 0, armado: {}, confirmar50: false };
  let enviando = false;
  let souDono = false;

  const carregar = () => chrome.storage.local.get(
    { pisos: {}, pisos_planilha: {}, pisos_ts: 0, armado: {}, confirmar50: false, rearmar: {} }, (r) => { cfg = r; });
  carregar();
  chrome.storage.onChanged.addListener(carregar);

  // ---- sessão: mede, detecta a queda, avisa e rearma depois do login HUMANO.
  // O robô NÃO mantém a sessão viva (sem reload, ping ou atividade simulada) — CLAUDE.md §19; ponto em aberto
  // registrado no README ("Histórico e pendências"). ----
  const ehDisputa = /\/fornecedor\/disputa/.test(location.pathname);
  // extensão recarregada (↻) com a aba aberta: este script fica órfão e todo chrome.* lança
  // "Extension context invalidated" (visto 18/dez, 1 erro/s por aba + 1 por movimento do mouse).
  const extensaoViva = () => { try { return !!(chrome.runtime && chrome.runtime.id); } catch (_) { return false; } };
  const EVENTOS = ["mousedown", "mousemove", "keydown", "wheel", "touchstart"];
  let ultimaMarca = 0;
  const marcarAtividade = (ev) => {
    if (!ev.isTrusted || Date.now() - ultimaMarca < 10000) return; // só interação real do usuário
    if (!extensaoViva()) return orfao();
    ultimaMarca = Date.now();
    chrome.storage.local.set({ ultima_atividade: ultimaMarca }).catch(() => {});
  };
  EVENTOS.forEach((t) => addEventListener(t, marcarAtividade, { passive: true, capture: true }));

  function registrarSessao(linha) {
    chrome.storage.local.get({ log_sessao: [] }, (r) => {
      r.log_sessao.push({ ts: new Date().toISOString(), compra, item: "*", ...linha });
      if (r.log_sessao.length > 2000) r.log_sessao.splice(0, r.log_sessao.length - 2000);
      chrome.storage.local.set({ log_sessao: r.log_sessao });
    });
  }

  // rótulo da compra pro popup ("UASG 986969 - Dispensa 321/2026 · órgão"), lido do cabeçalho da sala
  let rotuloSalvo = "";
  function salvarRotulo() {
    const r = L.rotuloCompra(compra, document.body ? document.body.innerText.slice(0, 1500) : "");
    if (r === rotuloSalvo) return;
    rotuloSalvo = r;
    chrome.storage.local.set({ [`rotulo_${compra}`]: r });
  }

  if (ehDisputa) {
    const nav = (performance.getEntriesByType("navigation")[0] || {}).type || "?";
    chrome.storage.local.set({ ultimo_carregamento: Date.now() });
    registrarSessao({ acao: "CARREGOU", motivo: `navegação: ${nav}` }); // "reload" = F5 manual
  }

  let avisouQueda = false;
  function verificarSessao() {
    const caiu = L.sessaoCaiu({ path: location.pathname, texto: document.body ? document.body.innerText.slice(0, 3000) : "",
      nCards: document.querySelectorAll(SEL.card).length });
    if (!caiu) return false;
    if (!avisouQueda) {
      avisouQueda = true;
      chrome.storage.local.get({ armado: {}, rearmar: {}, ultima_atividade: 0, ultimo_carregamento: 0 }, (r) => {
        const agora = Date.now();
        const armadas = Object.keys(r.armado);
        const rearmar = { ...r.rearmar };
        for (const c of armadas) rearmar[c] = agora;
        const min = (t) => (t ? Math.round((agora - t) / 60000) + " min" : "?");
        chrome.storage.local.set({ armado: {}, rearmar });
        registrarSessao({ acao: "LOGOUT", motivo: `sem atividade humana há ${min(r.ultima_atividade)}; ` +
          `último carregamento da sala há ${min(r.ultimo_carregamento)}; desarmadas: ${armadas.join(", ") || "nenhuma"}` });
        chrome.runtime.sendMessage({ tipo: "sessaoCaiu", armadas });
      });
      let n = 0;
      setInterval(() => { document.title = (n++ % 2 ? "🔴" : "⚠️") + " SESSÃO CAIU — faça login"; }, 1000);
    }
    return true;
  }

  function talvezRearmar() {
    if (!L.deveRearmar({ rearmar: cfg.rearmar, compra, pisosTs: cfg.pisos_ts, agora: Date.now() })) return;
    const armado = { ...cfg.armado, [compra]: Date.now() };
    const rearmar = { ...cfg.rearmar };
    delete rearmar[compra];
    chrome.storage.local.set({ armado, rearmar });
    registrarSessao({ acao: "REARMOU", motivo: "sessão voltou (login humano) — compra estava armada antes da queda" });
  }

  function contador() {
    const fim = L.fimDoPeriodo(document.body ? document.body.innerText.slice(0, 4000) : "");
    const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric",
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date())
      .filter((x) => x.type !== "literal").map((x) => [x.type, +x.value]));
    return L.faltaTexto(fim, { ano: p.year, mes: p.month, dia: p.day, hora: p.hour, min: p.minute });
  }

  // ---- trava "1 aba por compra": dono renova a cada 1 s; outra aba só assume se o dono sumir por 4 s ----
  function heartbeat() {
    const k = `dono_${compra}`;
    chrome.storage.local.get({ [k]: null }, (r) => {
      const d = r[k];
      if (!d || d.aba === minhaAba || Date.now() - d.ts > 4000) {
        chrome.storage.local.set({ [k]: { aba: minhaAba, ts: Date.now() } });
        souDono = true;
      } else souDono = false;
    });
  }

  function lerCard(card) {
    const q = (s) => card.querySelector(s);
    const spans = q(SEL.titulo) ? [...q(SEL.titulo).querySelectorAll("span")].map((s) => s.textContent.trim()) : [];
    const txt = card.innerText || "";
    return {
      item: spans[0] || "",
      descricao: spans.slice(1).join(" "),
      situacao: q(SEL.situacao) ? q(SEL.situacao).textContent : "",
      statusTitle: [...card.querySelectorAll(SEL.status)].map((i) => i.getAttribute("title")).filter(Boolean).join(" "),
      melhorTxt: q(SEL.melhor) ? q(SEL.melhor).textContent : null,
      meuTxt: q(SEL.meu) ? q(SEL.meu).textContent : null,
      intervaloTxt: (txt.match(/Intervalo m[ií]nimo entre lances:[^\n]*/i) || [""])[0],
      tempoTxt: (txt.match(/Tempo restante\s*\n?\s*[\d:]+/i) || [""])[0],
    };
  }

  const armada = () => !!cfg.armado[compra];
  let ultimoDesarme = ""; // mostrado no selo: o usuário vê por que o robô parou sem abrir o log (18/dez)
  function desarmar(motivo) {
    const armado = { ...cfg.armado };
    delete armado[compra];
    ultimoDesarme = `desarmou ${new Date().toLocaleTimeString("pt-BR").slice(0, 5)}: ${motivo}`;
    chrome.storage.local.set({ armado });
    registrar({ ts: new Date().toISOString(), compra, item: "*", acao: "DESARMOU", motivo });
  }

  function selo(card, d, piso, fonte, trava) {
    let el = card.querySelector(":scope > .b2g-sombra");
    if (!el) {
      el = document.createElement("div");
      el.className = "b2g-sombra";
      // cartão do item é flex: o selo ocupa a linha inteira pra não empurrar o título (visto 18/dez)
      el.style.cssText = "font:12px/1.4 sans-serif;padding:4px 8px;margin:4px;border-radius:4px;border:1px dashed #555;" +
        "flex:0 0 100%;width:100%;box-sizing:border-box;display:flex;gap:8px;align-items:center";
      el.innerHTML = '<span class="b2g-txt"></span><button class="b2g-desarmar" style="display:none">DESARMAR</button>';
      el.querySelector(".b2g-desarmar").addEventListener("click", () => desarmar("botão DESARMAR no selo"));
      card.prepend(el);
    }
    const arm = armada();
    el.style.background = arm ? "#f8d7da" : { lance: "#fff3cd", parar: "#f8d7da", nada: "#e2e3e5" }[d.acao];
    el.style.borderStyle = arm ? "solid" : "dashed";
    el.querySelector(".b2g-desarmar").style.display = arm ? "" : "none";
    const pisoTxt = piso ? `piso R$ ${L.formatarBRL(piso)} (${fonte})` : "SEM PISO";
    const modo = arm ? "🔴 ARMADO" : "🤖 SOMBRA";
    const acao = d.acao === "lance" ? `${arm ? "lança" : "lançaria"} R$ ${L.formatarBRL(d.valor)} (${d.motivo})`
      : `${d.acao === "parar" ? (arm ? "PAROU" : "PARARIA") : "nada"} — ${d.motivo}`;
    const tempo = d.tempo ? `tempo restante ${d.tempo}` : contador();
    el.querySelector(".b2g-txt").textContent = `${modo}: ${acao} · ${pisoTxt}${tempo ? " · ⏱ " + tempo : ""}` +
      `${arm && trava && !trava.ok && d.acao === "lance" ? " · ⏸ " + trava.motivo : ""}` +
      `${!arm && ultimoDesarme ? " · ⛔ " + ultimoDesarme : ""}`;
  }

  function registrar(linha) {
    const k = `log_${compra}`;
    chrome.storage.local.get({ [k]: [] }, (r) => {
      const log = r[k];
      log.push(linha);
      if (log.length > 5000) log.splice(0, log.length - 5000);
      chrome.storage.local.set({ [k]: log, [`vistos_${compra}`]: Date.now() });
    });
  }

  const esperar = async (cond, ms) => {
    const fim = Date.now() + ms;
    while (Date.now() < fim) { const v = cond(); if (v) return v; await new Promise((r) => setTimeout(r, 100)); }
    return null;
  };
  const botaoDoDialogo = (dlg, rotulo) => [...dlg.querySelectorAll("button")].find((b) => new RegExp(rotulo, "i").test(b.textContent));

  /** ÚNICO caminho que preenche/clica. Chamado só depois de travaEnvio().ok. Retorna motivo de falha ou null. */
  async function enviar(card, valor) {
    const campo = card.querySelector(SEL.campo);
    const botao = card.querySelector(SEL.botao);
    if (!campo || !botao) return "campo ou botão de lance não achado";
    // O campo é um PrimeNG InputNumber: só aceita tecla a tecla (keydown/keypress). "Colar" texto
    // (execCommand insertText) mostra o número mas NÃO atualiza o formulário (fica ng-pristine) —
    // 1º teste armado, 18/dez: escreveu 19,97 e o portal não registrou. Testado na tela real: tecla a
    // tecla vira "19,9700" + ng-dirty.
    // keyCode/which/charCode NO CONSTRUTOR: content script roda em mundo isolado; defineProperty depois de
    // criar o evento só vale aqui dentro — a página recebia keyCode 0 e ignorava (log 18/dez: campo leu "").
    const tecla = (tipo, key, code) => campo.dispatchEvent(new KeyboardEvent(tipo,
      { key, keyCode: code, which: code, charCode: tipo === "keypress" ? code : 0, bubbles: true, cancelable: true }));
    const limparCampo = () => { campo.focus(); campo.setSelectionRange(0, campo.value.length); tecla("keydown", "Backspace", 8); };
    limparCampo();
    for (const ch of L.textoCampo(valor)) {
      const down = ch === "," ? 188 : ch.charCodeAt(0);
      tecla("keydown", ch, down);
      tecla("keypress", ch, ch === "," ? 44 : ch.charCodeAt(0));
      tecla("keyup", ch, down);
    }
    await new Promise((r) => setTimeout(r, 300));
    const lido = L.parseBRL(campo.value);
    // trava: releitura (18/dez o campo mostrou R$ 75 quando outro valor tinha sido digitado)
    if (lido === null || Math.round(lido * 100) !== Math.round(valor * 100)) {
      limparCampo();
      return `campo leu "${campo.value}" ≠ ${L.formatarBRL(valor)}`;
    }
    // trava: o formulário do portal tem que ter registrado o valor (senão o clique envia vazio)
    if (!campo.classList.contains("ng-dirty")) {
      limparCampo();
      return "portal não registrou o valor digitado (campo continua ng-pristine)";
    }
    botao.click();
    const dlg = await esperar(() => document.querySelector('[role="dialog"]'), 2500);
    if (dlg) {
      const txt = dlg.innerText || "";
      const aviso50 = /inferior a 50%/i.test(txt);
      const confirmar = aviso50 && cfg.confirmar50 ? botaoDoDialogo(dlg, "^\\s*confirmar\\s*$") : null;
      if (confirmar) confirmar.click();
      else {
        const cancelar = botaoDoDialogo(dlg, "^\\s*cancelar\\s*$") || dlg.querySelector('button[aria-label="Close"]');
        if (cancelar) cancelar.click();
        return aviso50 ? "aviso 'inferior a 50% do estimado' (confirmação automática desligada)" : `diálogo inesperado: ${txt.slice(0, 120)}`;
      }
    }
    const ok = await esperar(() => {
      const m = card.querySelector(SEL.meu);
      return m && Math.round((L.parseBRL(m.textContent) || 0) * 100) === Math.round(valor * 100);
    }, 6000);
    return ok ? null : "lance não apareceu como 'meu valor' em 6 s";
  }

  async function ciclo() {
    if (verificarSessao() || !ehDisputa) return;
    talvezRearmar();
    salvarRotulo();
    heartbeat();
    const agora = Date.now();
    while (envios.length && agora - envios[0] > 60000) envios.shift();
    for (const card of document.querySelectorAll(SEL.card)) {
      const e = L.estadoItem(lerCard(card));
      if (!e.item) continue;
      const k = L.chave(compra, e.item);
      const daPlanilha = cfg.pisos_planilha[k];
      const piso = daPlanilha || cfg.pisos[k];
      const fonte = daPlanilha ? "planilha" : cfg.pisos[k] ? "manual" : null;
      const d = L.decidir(e, piso);
      const trava = L.travaEnvio({ armado: armada(), decisao: d, piso, pisoFonte: fonte, pisoTs: cfg.pisos_ts,
        souDonoDaAba: souDono, enviando, ultimoLanceItemMs: ultimoLance[k], lancesUltimoMinuto: envios.length, agora });
      selo(card, { ...d, tempo: e.tempo }, piso, fonte, trava);
      const sig = L.assinatura(e, d) + "|" + armada();
      if (ultima[k] !== sig) {
        ultima[k] = sig;
        registrar({ ts: new Date().toISOString(), compra, item: e.item, situacao: e.situacao, status: e.status,
          melhor: e.melhor, meu: e.meu, intervalo: e.intervalo ?? e.intervaloPct, piso: piso ?? null,
          acao: armada() ? d.acao : `sombra:${d.acao}`, valor_sugerido: d.valor, motivo: d.motivo });
      }
      if (!trava.ok) continue;
      enviando = true;
      ultimoLance[k] = Date.now();
      envios.push(Date.now());
      const falha = await enviar(card, d.valor);
      enviando = false;
      registrar({ ts: new Date().toISOString(), compra, item: e.item, situacao: e.situacao, status: e.status,
        melhor: e.melhor, meu: e.meu, piso, acao: falha ? "FALHOU" : "ENVIOU", valor_sugerido: d.valor, motivo: falha || d.motivo });
      if (falha) { desarmar(`item ${e.item}: ${falha}`); return; }
      return; // 1 envio por ciclo; o próximo ciclo relê a tela
    }
  }

  // órfão: para o ciclo, tira os ouvintes de atividade e pede F5 no selo
  function orfao() {
    clearInterval(timer);
    EVENTOS.forEach((t) => removeEventListener(t, marcarAtividade, { capture: true }));
    for (const el of document.querySelectorAll(".b2g-sombra")) {
      el.style.background = "#ffe08a";
      const t = el.querySelector(".b2g-txt");
      if (t) t.textContent = "⚠️ Robô de lances atualizado — dê F5 nesta aba (este selo está parado)";
      const b = el.querySelector(".b2g-desarmar");
      if (b) b.style.display = "none";
    }
  }

  let rodando = false;
  const timer = setInterval(async () => {
    if (!extensaoViva()) return orfao();
    if (rodando) return;
    rodando = true;
    try { await ciclo(); } catch (e) { if (!extensaoViva()) orfao(); else console.warn("[robô de lances]", e); } finally { rodando = false; }
  }, 1000);
})();
