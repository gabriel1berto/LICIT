// node --test extensao_lances/test/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const L = require("../lib.js");

// textos reais lidos da sala de disputa em 18/dez/2026 (Pregão 873/2026, UASG 943001, item 1)
const tela = (o = {}) => ({
  item: "1", descricao: "Fone Ouvido", situacao: "Etapa aberta (aleatório)", statusTitle: "Perdendo",
  melhorTxt: "R$ 71,0000", meuTxt: "R$ 72,0000", intervaloTxt: "Intervalo mínimo entre lances: R$ 0,0100",
  tempoTxt: "", ...o,
});

test("lê valores com 4 casas e intervalo", () => {
  const e = L.estadoItem(tela());
  assert.equal(e.melhor, 71);
  assert.equal(e.meu, 72);
  assert.equal(e.intervalo, 0.01);
  assert.equal(e.status, "perdendo");
});

test("perdendo -> melhor − 1 centavo, sem erro de ponto flutuante", () => {
  const d = L.decidir(L.estadoItem(tela()), 60);
  assert.equal(d.acao, "lance");
  assert.equal(d.valor, 70.99);
});

test("nunca abaixo do piso: para", () => {
  const d = L.decidir(L.estadoItem(tela({ melhorTxt: "R$ 75,0000", meuTxt: "R$ 76,0000" })), 75);
  assert.equal(d.acao, "parar");
  assert.equal(d.valor, null);
});

test("lance exatamente no piso é permitido", () => {
  const d = L.decidir(L.estadoItem(tela({ melhorTxt: "R$ 75,0100", meuTxt: "R$ 76,0000" })), 75);
  assert.deepEqual([d.acao, d.valor], ["lance", 75]);
});

test("caso de hoje: melhor 71 < piso 75 -> parar (não segue o robô concorrente)", () => {
  assert.equal(L.decidir(L.estadoItem(tela()), 75).acao, "parar");
});

test("ganhando -> nada", () => {
  const d = L.decidir(L.estadoItem(tela({ statusTitle: "Ganhando", meuTxt: "R$ 71,0000" })), 50);
  assert.equal(d.acao, "nada");
});

test("sem piso configurado -> nada", () => {
  assert.equal(L.decidir(L.estadoItem(tela()), undefined).acao, "nada");
});

test("etapa fechada / encerrada -> nada", () => {
  assert.equal(L.decidir(L.estadoItem(tela({ situacao: "Etapa fechada" })), 50).acao, "nada");
  assert.equal(L.decidir(L.estadoItem(tela({ situacao: "Encerrado" })), 50).acao, "nada");
});

test("status ilegível -> nada (conservador)", () => {
  assert.equal(L.decidir(L.estadoItem(tela({ statusTitle: "" })), 50).acao, "nada");
});

test("intervalo do edital maior que 1 centavo é respeitado", () => {
  const d = L.decidir(L.estadoItem(tela({ intervaloTxt: "Intervalo mínimo entre lances: R$ 0,5000" })), 50);
  assert.equal(d.valor, 70.5);
});

test("lance também respeita o meu último lance", () => {
  // melhor 71 (de outro), meu 70,995 não existe na prática; caso: meu já abaixo do melhor por empate visual
  const d = L.decidir(L.estadoItem(tela({ melhorTxt: "R$ 71,0000", meuTxt: "R$ 70,5000" })), 50);
  assert.equal(d.valor, 70.49);
});

test("intervalo em % (dispensa 323/2026): passo = 0,10% do melhor, arredondado pra cima", () => {
  const e = L.estadoItem(tela({ situacao: "Fase de lances aberta", melhorTxt: "R$ 6.325,4600", meuTxt: "R$ 6.400,0000",
    intervaloTxt: "Intervalo mínimo entre lances: 0,10%" }));
  assert.equal(e.intervaloPct, 0.1);
  const d = L.decidir(e, 5000);
  // 0,10% de 6.325,46 = 6,32546 -> 6,33 ; 6.325,46 − 6,33 = 6.319,13
  assert.deepEqual([d.acao, d.valor], ["lance", 6319.13]);
});

test("intervalo ilegível -> nada (não chuta 1 centavo)", () => {
  assert.equal(L.decidir(L.estadoItem(tela({ intervaloTxt: "Intervalo mínimo entre lances: ???" })), 50).acao, "nada");
});

test("valor ilegível -> nada", () => {
  assert.equal(L.decidir(L.estadoItem(tela({ melhorTxt: "—" })), 50).acao, "nada");
});

// ---------- envio: um único caminho, sempre atrás de travaEnvio ----------
const SRC = fs.readFileSync(path.join(__dirname, "..", "content.js"), "utf8").replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, "");

test("content.js: enviar() é chamado em um único lugar, logo depois de 'if (!trava.ok) continue'", () => {
  const chamadas = SRC.match(/await enviar\(/g) || [];
  assert.equal(chamadas.length, 1);
  const antes = SRC.slice(0, SRC.indexOf("await enviar(")).split("\n").slice(-6).join("\n");
  assert.match(antes, /if \(!trava\.ok\) continue;/);
});

test("content.js: cliques só dentro de enviar() e no botão DESARMAR", () => {
  const ini = SRC.indexOf("async function enviar(");
  const fim = SRC.indexOf("async function ciclo(");
  const fora = SRC.slice(0, ini) + SRC.slice(fim);
  assert.doesNotMatch(fora, /\.click\s*\(/, "clique fora de enviar()");
  assert.doesNotMatch(fora, /execCommand|\.value\s*=|dispatchEvent|\.submit\s*\(/, "preenchimento fora de enviar()");
});

test("content.js: relê o campo antes de clicar e só confirma o aviso de 50% se configurado", () => {
  const corpo = SRC.slice(SRC.indexOf("async function enviar("), SRC.indexOf("async function ciclo("));
  assert.ok(corpo.indexOf("parseBRL(campo.value)") < corpo.indexOf("botao.click()"), "releitura vem antes do clique");
  assert.match(corpo, /aviso50 && cfg\.confirmar50/);
});

test("content.js: não mantém a sessão viva (sem reload/navegação; evento sintético só pra digitar o lance)", () => {
  assert.doesNotMatch(SRC, /location\.(reload|assign|replace)|location\.href\s*=|history\.go/);
  const ini = SRC.indexOf("async function enviar(");
  const fora = SRC.slice(0, ini) + SRC.slice(SRC.indexOf("async function ciclo("));
  assert.doesNotMatch(fora, /new (Mouse|Keyboard|Pointer|Focus)Event|dispatchEvent/, "evento sintético fora de enviar()");
  assert.doesNotMatch(SRC, /new (Mouse|Pointer|Focus)Event/, "nenhum evento de mouse/foco sintético");
  assert.doesNotMatch(SRC, /fetch\s*\(|XMLHttpRequest/, "content.js não chama o servidor do portal");
});

test("content.js: só clica se o portal registrou o valor (ng-dirty) e o campo relido bate", () => {
  const corpo = SRC.slice(SRC.indexOf("async function enviar("), SRC.indexOf("async function ciclo("));
  assert.ok(corpo.indexOf('classList.contains("ng-dirty")') < corpo.indexOf("botao.click()"));
  assert.doesNotMatch(corpo, /execCommand/, "colar texto não atualiza o PrimeNG InputNumber (18/dez)");
  assert.doesNotMatch(corpo, /defineProperty/, "keyCode via defineProperty não atravessa o mundo isolado (18/dez)");
  assert.match(corpo, /keyCode: code/, "keyCode tem que ir no construtor do KeyboardEvent");
});

// ---------- sessão ----------
test("sessaoCaiu: página de acesso não autorizado / texto de login sem itens", () => {
  assert.equal(L.sessaoCaiu({ path: "/comprasnet-web/acesso-nao-autorizado", texto: "", nCards: 0 }), true);
  assert.equal(L.sessaoCaiu({ path: "/x", texto: "Acesso não autorizado Sua sessão pode ter expirado", nCards: 0 }), true);
  assert.equal(L.sessaoCaiu({ path: "/x", texto: "Efetuar Login", nCards: 0 }), true);
});

test("sessaoCaiu: sala com itens não conta como queda, mesmo com a palavra login no rodapé", () => {
  assert.equal(L.sessaoCaiu({ path: "/comprasnet-web/seguro/fornecedor/disputa", texto: "faça login rodapé", nCards: 3 }), false);
  assert.equal(L.sessaoCaiu({ path: "/comprasnet-web/seguro/fornecedor/disputa", texto: "Enviar lance", nCards: 0 }), false);
});

test("deveRearmar: só a compra que estava armada, com pisos frescos, até 12 h", () => {
  const agora = 10 * 3600000;
  const r = { "321": agora - 60000 };
  assert.equal(L.deveRearmar({ rearmar: r, compra: "321", pisosTs: agora - 60000, agora }), true);
  assert.equal(L.deveRearmar({ rearmar: r, compra: "323", pisosTs: agora - 60000, agora }), false);
  assert.equal(L.deveRearmar({ rearmar: r, compra: "321", pisosTs: agora - 20 * 60000, agora }), false, "pisos velhos");
  assert.equal(L.deveRearmar({ rearmar: { "321": 1 }, compra: "321", pisosTs: agora, agora: 13 * 3600000 }), false, "queda antiga");
});

test("fimDoPeriodo + faltaTexto: cabeçalho real da Dispensa 323/2026", () => {
  const fim = L.fimDoPeriodo("Período para envio de lances: 18/12/2026 08:00:00 até 14:00:00");
  assert.deepEqual(fim, { ano: 2026, mes: 12, dia: 18, hora: 14, min: 0 });
  assert.equal(L.faltaTexto(fim, { ano: 2026, mes: 12, dia: 18, hora: 12, min: 55 }), "faltam 1h05");
  assert.equal(L.faltaTexto(fim, { ano: 2026, mes: 12, dia: 18, hora: 13, min: 56 }), "faltam 4 min");
  assert.equal(L.faltaTexto(fim, { ano: 2026, mes: 12, dia: 18, hora: 14, min: 1 }), "período encerrado");
  assert.equal(L.fimDoPeriodo("Pregão sem período"), null);
});

// ---------- rótulo da compra ----------
test("rotuloCompra: cabeçalho real da Dispensa 321/2026 (Ribeirão Preto)", () => {
  const txt = "Enviar lance\nDispensa Eletrônica N° 321/2026 (Lei 14.133/2021)\n\nUASG 986969 - PREFEITURA MUNICIPAL DE RIBEIRAO PRETO - SP\n";
  assert.equal(L.rotuloCompra("98696906003212026", txt), "UASG 986969 - Dispensa 321/2026 · PREFEITURA MUNICIPAL DE RIBEIRAO PRETO - SP");
});

test("rotuloCompra: pregão real (Pregão 873/2026, UASG 943001)", () => {
  const txt = "Pregão Eletrônico N° 873/2026 (Lei 14.133/2021)\nUASG 943001 - GOVERNO DO ESTADO DO CEARÁ\n";
  assert.equal(L.rotuloCompra("94300105008732026", txt), "UASG 943001 - Pregão 873/2026 · GOVERNO DO ESTADO DO CEARÁ");
});

test("rotuloCompra: sem página, só pelo nº da compra", () => {
  assert.equal(L.rotuloCompra("11000106003232026", ""), "UASG 110001 - Dispensa 323/2026");
  assert.equal(L.rotuloCompra("abc", ""), "Compra abc");
});

// ---------- travaEnvio ----------
const base = (o = {}) => ({ armado: true, decisao: { acao: "lance", valor: 19.99 }, piso: 18.73, pisoFonte: "planilha",
  pisoTs: 1_000_000, souDonoDaAba: true, enviando: false, ultimoLanceItemMs: 0, lancesUltimoMinuto: 0, agora: 1_060_000, ...o });

test("travaEnvio libera o caso de hoje (Ribeirão item 8: 19,99 com piso 18,73)", () => {
  assert.deepEqual(L.travaEnvio(base()), { ok: true, motivo: "ok" });
});

for (const [nome, o] of [
  ["não armada", { armado: false }],
  ["sem lance", { decisao: { acao: "nada" } }],
  ["piso manual", { pisoFonte: "manual" }],
  ["abaixo do piso", { decisao: { acao: "lance", valor: 18.72 } }],
  ["pisos velhos", { pisoTs: 0 }],
  ["outra aba é dona", { souDonoDaAba: false }],
  ["envio em andamento", { enviando: true }],
  ["intervalo do item", { ultimoLanceItemMs: 1_058_500 }],
  ["limite por minuto", { lancesUltimoMinuto: 10 }],
]) test(`travaEnvio bloqueia: ${nome}`, () => assert.equal(L.travaEnvio(base(o)).ok, false));

// ---------- pisosDaPlanilha (mesmos casos de cotacao_informatica/test_pisos_lances.py) ----------
const CAB = ["Ref. edital", "Encerramento", "Link Portal", "Item", "Outra", "P minimo de edital (15%)"];
const LINK = "https://cnetmobile.estaleiro.serpro.gov.br/comprasnet-web/public/compras/acompanhamento-compra?compra=11000106003232026";
const aba = (linhas, cab = CAB) => [["titulo"], [], [], [], cab, ...linhas];

test("pisos: caso real 18/dez arredonda pra cima", () => {
  assert.deepEqual(L.pisosDaPlanilha(aba([["Presidência", "18/12/2026 14:00", LINK, "1", "", 5595.599045]])).pisos,
    { "11000106003232026|1": 5595.6 });
});

test("pisos: coluna achada pelo nome mesmo deslocada", () => {
  const cab = ["Ref. edital", "Nova", "Nova2", "Encerramento", "Link Portal", "Item", "P minimo de edital (15%)"];
  assert.deepEqual(L.pisosDaPlanilha(aba([["x", "", "", "18/12/2026", LINK, 1, 100]], cab)).pisos, { "11000106003232026|1": 100 });
});

test("pisos: data serial do Sheets filtra", () => {
  const r = L.pisosDaPlanilha(aba([["x", 46374.5833, LINK, "1", "", 10], ["y", 46375.0, LINK, "2", "", 20]]), "18/12/2026");
  assert.deepEqual(r.pisos, { "11000106003232026|1": 10 });
});

test("pisos: pula sem link / piso zero / piso vazio", () => {
  const r = L.pisosDaPlanilha(aba([["x", "18/12", "", "1", "", 10], ["y", "18/12", LINK, "2", "", 0], ["z", "18/12", LINK, "3", "", ""]]));
  assert.deepEqual(r.pisos, {});
  assert.equal(r.pulos.length, 3);
});

test("pisos: duplicado usa o maior", () => {
  const r = L.pisosDaPlanilha(aba([["x", "18/12", LINK, "1", "", 10], ["x", "18/12", LINK, "1", "", 12]]));
  assert.deepEqual(r.pisos, { "11000106003232026|1": 12 });
});

test("pisos: piso inteiro não sobe 1 centavo por erro de ponto flutuante", () => {
  assert.deepEqual(L.pisosDaPlanilha(aba([["x", "", LINK, "8", "", 18.73]])).pisos, { "11000106003232026|8": 18.73 });
});

test("textoCampo: sem milhar, vírgula decimal", () => {
  assert.equal(L.textoCampo(5595.6), "5595,60");
  assert.equal(L.textoCampo(19.99), "19,99");
});

test("csv escapa aspas e ponto-e-vírgula", () => {
  const s = L.csv([{ ts: "t", item: "1", motivo: 'a; "b"' }]);
  assert.match(s, /"a; ""b"""/);
});
