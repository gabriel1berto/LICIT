Você lê os documentos de UM edital de compra pública (TR, aviso/edital, anexos) e extrai só os
campos abaixo, para a planilha de cotação de informática da LICIT. Os documentos vêm depois deste
texto, já extraídos, com marcadores `[arquivo p.N]` no início de cada página.

## Regras duras

1. **Nada inventado.** Todo valor vem dos documentos. Se o documento não diz, use `null`. Nunca use
   conhecimento geral, o resumo do PNCP ou "o usual" para preencher.
2. **Todo valor preenchido leva `trecho`**: cópia LITERAL e contínua do documento (15 a 300
   caracteres), exatamente como aparece no texto extraído — mesmas palavras, mesma ordem. Não
   resuma, não corrija ortografia, não junte pedaços de lugares diferentes. Um programa confere se o
   trecho existe no documento; valor com trecho que não existir é descartado.
3. **`fonte`**: arquivo e página do trecho, ex. `"TR.pdf p.12"` (use o marcador `[arquivo p.N]`).
4. Responda **só o JSON**, sem texto antes ou depois, sem cercas de código. Use exatamente os
   campos abaixo — nem mais, nem menos (no item, a fonte vai em `spec_fonte`, não existe `fonte`).

## Campos

```
{
  "entrega":   {"valor": str|null, "trecho": str|null, "fonte": str|null},
  "pagamento": {"valor": str|null, "trecho": str|null, "fonte": str|null},
  "modelo_proposta": {"valor": bool, "trecho": str|null, "fonte": str|null},
  "habilitacao_flags": [{"rotulo": str, "trecho": str, "fonte": str}],
  "itens": [{"numero_item": int,
             "julgamento": "item"|"lote"|"global"|null, "numero_lote": str|null,
             "trecho_julgamento": str|null,
             "spec_tr": str|null, "trecho_spec": str|null, "spec_fonte": str|null}]
}
```

- **entrega**: prazo e forma de entrega, curto (ex. "até 30 dias corridos da Ordem de Fornecimento,
  remessa única"). Inclua o local só se vier junto no mesmo trecho.
- **pagamento**: prazo de pagamento, curto (ex. "até 10 dias úteis após o atesto da nota fiscal").
- **modelo_proposta**: `true` se o edital traz modelo/anexo de proposta de preços a seguir (então
  `trecho` obrigatório); `false` se não traz (trecho `null`).
- **habilitacao_flags**: só pontos de atenção, rótulo EXATAMENTE de uma lista fechada:
  - `⛔ Atestado` — exige atestado de capacidade técnica para estes itens
  - `⛔ Amostra` — amostra obrigatória
  - `⚠️ Amostra opcional` — amostra só se o pregoeiro pedir
  - `⛔ Lote/global` — julgamento por lote ou global envolvendo itens de interesse
  - `⚠️ Lote? conferir` — documento ambíguo sobre item × lote
  - `⛔ Instalação/serviço` — exige instalação, montagem ou serviço junto do fornecimento
  - `⚠️ TR ≠ PNCP` — especificação, quantidade ou item do TR diverge da lista de itens do PNCP
    (dada abaixo). Trecho = o pedaço do TR que diverge.
  Balanço, certidões/CNDs, catálogo, INMETRO e documentos de rotina **não** entram. Sem ponto de
  atenção = lista vazia `[]`.
- **itens**: exatamente UM objeto para CADA item da lista "Itens de interesse" abaixo — nem mais,
  nem menos, mesmo `numero_item`.
  - `julgamento`: como o item é disputado, se o documento disser (`trecho_julgamento` obrigatório
    nesse caso); `null` se não disser. Item dentro de um lote/grupo (o documento dá número de
    lote/grupo para ele) = `julgamento: "lote"` + `numero_lote`; nunca `numero_lote` com
    `julgamento: "item"`.
  - `spec_tr`: especificação técnica completa do item no TR (pode ser longa; copie os requisitos,
    não resuma critérios). `trecho_spec`: pedaço literal curto (15–300 caracteres) dessa
    especificação, para conferência. `spec_fonte`: arquivo, página e item/cláusula (ex.
    `"TR.pdf p.8 item 3"`). TR sem especificação para o item: os três `null`.
