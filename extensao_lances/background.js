/* background.js — lê os pisos direto da aba "Cotação" (Google Sheets API, só leitura) a cada 5 min.
 * Login: chrome.identity com a conta Google do Chrome (escopo spreadsheets.readonly).
 * Grava em storage: pisos_planilha {"compra|item": piso}, pisos_ts, pisos_erro, pisos_pulos.
 */
importScripts("lib.js");
const L = self.LancesLib;

const PLANILHA_PADRAO = ""; // ID da planilha de cotação: colar no popup (repo público — sem ID no código)
const ABA = "Cotação";

async function token(interativo) {
  const r = await chrome.identity.getAuthToken({ interactive: !!interativo });
  return typeof r === "string" ? r : r && r.token;
}

async function atualizarPisos(interativo) {
  const { planilha } = await chrome.storage.local.get({ planilha: PLANILHA_PADRAO });
  try {
    if (!planilha) throw new Error("sem planilha — cole o ID da planilha de cotação no popup");
    const t = await token(interativo);
    if (!t) throw new Error("sem login Google — abra o popup e clique em Conectar");
    const url = `https://sheets.googleapis.com/v4/spreadsheets/${encodeURIComponent(planilha)}/values/` +
      `${encodeURIComponent(ABA)}?valueRenderOption=UNFORMATTED_VALUE&dateTimeRenderOption=SERIAL_NUMBER`;
    const resp = await fetch(url, { headers: { Authorization: `Bearer ${t}` } });
    if (resp.status === 401) { await chrome.identity.removeCachedAuthToken({ token: t }); throw new Error("login expirado — clique em Conectar"); }
    if (!resp.ok) throw new Error(`Sheets API ${resp.status}: ${(await resp.text()).slice(0, 200)}`);
    const { values } = await resp.json();
    const { pisos, pulos } = L.pisosDaPlanilha(values || []);
    await chrome.storage.local.set({ pisos_planilha: pisos, pisos_ts: Date.now(), pisos_erro: null, pisos_pulos: pulos.length });
    return { ok: true, n: Object.keys(pisos).length, pulos: pulos.length };
  } catch (e) {
    // pisos antigos continuam no storage, mas travaEnvio recusa piso com mais de 15 min
    await chrome.storage.local.set({ pisos_erro: String(e.message || e) });
    return { ok: false, erro: String(e.message || e) };
  }
}

chrome.runtime.onInstalled.addListener(() => chrome.alarms.create("pisos", { periodInMinutes: 5 }));
chrome.runtime.onStartup.addListener(() => chrome.alarms.create("pisos", { periodInMinutes: 5 }));
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "pisos") atualizarPisos(false); });

chrome.runtime.onMessage.addListener((msg, _sender, responder) => {
  if (msg && msg.tipo === "atualizarPisos") {
    atualizarPisos(!!msg.interativo).then(responder);
    return true; // resposta assíncrona
  }
  if (msg && msg.tipo === "sessaoCaiu") {
    const n = (msg.armadas || []).length;
    chrome.notifications.create("sessao", {
      type: "basic", iconUrl: "icone48.png", priority: 2, requireInteraction: true,
      title: "Compras.gov: sessão caiu — faça login",
      message: n ? `${n} compra(s) desarmada(s). Depois do login, abra a sala de disputa: o robô rearma sozinho.`
        : "Nenhuma compra estava armada.",
    });
  }
});
