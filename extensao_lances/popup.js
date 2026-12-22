/* popup.js — conectar Google (pisos da planilha), armar/desarmar por compra, log. */
(function () {
  "use strict";
  const L = self.LancesLib;
  const $ = (id) => document.getElementById(id);
  const fmt = (v) => (v === null || v === undefined ? "—" : L.formatarBRL(v));

  function render(d) {
    $("planilha").value = d.planilha || "19gwI3KxjlIaUOWwq77DgxfWoSPixPJ0e4B_EMybeLh0";
    $("confirmar50").checked = !!d.confirmar50;
    const nPisos = Object.keys(d.pisos_planilha || {}).length;
    const idade = d.pisos_ts ? Math.round((Date.now() - d.pisos_ts) / 60000) : null;
    $("statusPisos").textContent = d.pisos_erro ? `⚠️ ${d.pisos_erro}`
      : d.pisos_ts ? `${nPisos} pisos lidos há ${idade} min (${d.pisos_pulos || 0} linhas sem link/piso)` : "Ainda não conectado.";

    const compras = Object.keys(d).filter((k) => k.startsWith("log_") && k !== "log_sessao").map((k) => k.slice(4));
    const logout = (d.log_sessao || []).filter((l) => l.acao === "LOGOUT").slice(-1)[0];
    if (logout) $("statusPisos").textContent += ` · último logout: ${logout.ts.slice(11, 16)} UTC (${logout.motivo})`;
    if (!compras.length) return;
    const lista = $("lista");
    lista.innerHTML = "";
    lista.classList.remove("muted");
    for (const c of compras) {
      const ultimo = {};
      for (const l of d[`log_${c}`] || []) if (l.item !== "*") ultimo[l.item] = l;
      const arm = !!(d.armado || {})[c];
      const div = document.createElement("div");
      const rotulo = d[`rotulo_${c}`] || L.rotuloCompra(c, "");
      div.innerHTML = `<b title="compra ${c}"></b> — <span class="${arm ? "armado" : ""}">${arm ? "🔴 ARMADA" : "sombra"}</span> ` +
        `<button data-c="${c}">${arm ? "Desarmar" : "ARMAR"}</button>`;
      div.querySelector("b").textContent = rotulo; // textContent: nome do órgão vem da página, não vira HTML
      div.querySelector("button").onclick = () => alternar(c, !arm);
      const t = document.createElement("table");
      t.innerHTML = "<tr><th>Item</th><th>Melhor</th><th>Meu</th><th>Piso</th><th>Último</th></tr>";
      for (const [item, l] of Object.entries(ultimo)) {
        const k = L.chave(c, item);
        const pp = (d.pisos_planilha || {})[k];
        const tr = document.createElement("tr");
        tr.innerHTML = `<td>${item}</td><td>${fmt(l.melhor)}</td><td>${fmt(l.meu)}</td>` +
          `<td>${pp ? fmt(pp) + " (planilha)" : "<span class='muted'>sem piso na planilha</span>"}</td>` +
          `<td>${l.acao}${l.valor_sugerido ? " " + fmt(l.valor_sugerido) : ""}</td>`;
        t.appendChild(tr);
      }
      div.appendChild(t);
      lista.appendChild(div);
    }
  }

  const recarregar = () => chrome.storage.local.get(null, render);

  function alternar(c, armar) {
    chrome.storage.local.get({ armado: {}, pisos_ts: 0 }, (r) => {
      if (armar && (!r.pisos_ts || Date.now() - r.pisos_ts > L.LIMITE.pisoMaxIdadeMs)) {
        $("statusPisos").textContent = "⚠️ Atualize os pisos da planilha antes de armar.";
        return;
      }
      if (armar) r.armado[c] = Date.now(); else delete r.armado[c];
      chrome.storage.local.set({ armado: r.armado }, recarregar);
    });
  }

  $("desarmarTudo").onclick = () => chrome.storage.local.set({ armado: {} }, recarregar);
  $("confirmar50").onchange = (e) => chrome.storage.local.set({ confirmar50: e.target.checked });
  $("planilha").onchange = (e) => chrome.storage.local.set({ planilha: e.target.value.trim() });
  $("conectar").onclick = () => {
    $("statusPisos").textContent = "Lendo a planilha…";
    chrome.storage.local.set({ planilha: $("planilha").value.trim() }, () =>
      chrome.runtime.sendMessage({ tipo: "atualizarPisos", interativo: true }, recarregar));
  };

  $("exportar").onclick = () => {
    chrome.storage.local.get(null, (d) => {
      const linhas = Object.keys(d).filter((k) => k.startsWith("log_")).flatMap((k) => d[k]);
      const url = URL.createObjectURL(new Blob(["﻿" + L.csv(linhas)], { type: "text/csv" }));
      Object.assign(document.createElement("a"), { href: url, download: `lances_${Date.now()}.csv` }).click();
    });
  };
  $("limpar").onclick = () => chrome.storage.local.get(null, (d) =>
    chrome.storage.local.remove(Object.keys(d).filter((k) => k.startsWith("log_") || k.startsWith("vistos_")), recarregar));

  recarregar();
})();
