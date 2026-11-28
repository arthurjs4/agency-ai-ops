// IA Ops Carteiro · leitura do WhatsApp Web (técnica 1: ler a tela). SÓ LEITURA: nunca digita nem envia.
//
// O WhatsApp muda o HTML de vez em quando. Por isso todo seletor fica em SELETORES, com alternativas,
// e o modo "diagnostico" mostra no console o que cada um achou. Se algo parar, a extensão manda um
// sinal de erro para o carteiro e o painel mostra no Mapa da estrutura; o Claude ajusta os seletores.
// Técnica 2 (ler os dados internos da página) fica como próximo passo, só se esta não bastar.

const SELETORES = {
  listaChats: ["#pane-side"],
  linhaChat: ['#pane-side [role="listitem"]', '#pane-side [role="row"]'],
  tituloLinha: ['span[title]', 'span[dir="auto"]'],
  naoLida: ['[aria-label*="não lida"]', '[aria-label*="unread"]', '[aria-label*="no leído"]'],
  conversaAberta: ["#main"],
  tituloConversa: ['#main header span[title]', '#main header span[dir="auto"]'],
  mensagem: ["#main [data-pre-plain-text]"],
  rolagem: ['#main [data-testid="conversation-panel-messages"]', "#main .copyable-area > div[tabindex]", "#main .copyable-area"],
  reacao: ['[aria-label*="eação"]', '[aria-label*="eaction"]', '[aria-label*="eaccion"]'],
  audio: ['[data-icon="audio-play"]', '[data-icon="ptt-play"]', 'button[aria-label*="voz"]', 'button[aria-label*="voice"]'],
  apagada: ['[data-icon="recalled"]'],
};
const umDe = (lista, el = document) => { for (const s of lista) { const x = el.querySelector(s); if (x) return x; } return null; };
const todosDe = (lista, el = document) => { for (const s of lista) { const x = el.querySelectorAll(s); if (x.length) return [...x]; } return []; };
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const enviados = new Set(JSON.parse(sessionStorage.getItem("iaops_enviados") || "[]"));
let CFG = { numero: "P1", abrir_ini: 10, abrir_fim: 23, modo: "normal" };

function enviar(caminho, dados) {
  return new Promise((ok) => chrome.runtime.sendMessage({ tipo: "enviar", caminho, dados }, (r) => ok(r || { ok: false })));
}

function horaBrasilia() {
  return Number(new Intl.DateTimeFormat("pt-BR", { hour: "numeric", hourCycle: "h23", timeZone: "America/Sao_Paulo" }).format(new Date()));
}
const podeAbrir = () => { const h = horaBrasilia(); return h >= CFG.abrir_ini && h < CFG.abrir_fim; };

function tituloAberto() {
  const t = umDe(SELETORES.tituloConversa);
  return t ? (t.getAttribute("title") || t.textContent || "").trim() : "";
}

function lerMensagem(el) {
  // data-pre-plain-text = "[14:03, 27/11/2026] Nome: "
  const pre = el.getAttribute("data-pre-plain-text") || "";
  const m = pre.match(/^\[(\d{1,2}:\d{2})(?:\s?[AP]M)?,\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\]\s*(.*?):\s*$/);
  const caixa = el.closest("[data-id]");
  const id = caixa ? caixa.getAttribute("data-id") : pre + el.innerText.slice(0, 40);
  const saida = id.startsWith("true_") || !!el.closest(".message-out");
  const texto = (el.querySelector("span.selectable-text") || el).innerText.trim();
  const reacaoEl = caixa ? umDe(SELETORES.reacao, caixa) : null;
  const citada = el.querySelector('[aria-label*="itada"], [aria-label*="uoted"]');
  let ts = null;
  if (m) {
    const [, hm, d, mo, a] = m; // formato dd/mm (WhatsApp em português)
    ts = `${a}-${mo.padStart(2, "0")}-${d.padStart(2, "0")}T${hm.padStart(5, "0")}:00`;
  }
  return {
    id, ts, direcao: saida ? "out" : "in", autor: m ? m[5] : "", texto,
    tipo: caixa && umDe(SELETORES.apagada, caixa) ? "apagada" : "texto",
    reacao: reacaoEl ? (reacaoEl.getAttribute("aria-label") || "").replace(/[^\p{Extended_Pictographic}]/gu, "") : "",
    citada: citada ? citada.innerText.slice(0, 200) : "",
  };
}

async function lerAudios(caixas) {
  // Toca o áudio só para o navegador carregar o arquivo (deixe a aba do WhatsApp SILENCIADA), copia e pausa.
  const saida = [];
  for (const c of caixas) {
    const botao = umDe(SELETORES.audio, c);
    if (!botao) continue;
    const id = c.getAttribute("data-id");
    if (enviados.has("a:" + id)) continue;
    try {
      botao.click();
      let audio = null;
      for (let i = 0; i < 20 && !audio; i++) { await espera(250); audio = c.querySelector("audio") || document.querySelector("audio[src^='blob:']"); }
      if (!audio || !audio.src) throw new Error("sem áudio carregado");
      audio.pause();
      const blob = await (await fetch(audio.src)).blob();
      const b64 = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.readAsDataURL(blob); });
      saida.push({ id, tipo: "audio", direcao: id.startsWith("true_") ? "out" : "in", mime: blob.type, base64: b64 });
      enviados.add("a:" + id);
    } catch (e) {
      saida.push({ id, tipo: "audio", direcao: id.startsWith("true_") ? "out" : "in", erro: String(e) });
    }
  }
  return saida;
}

async function lerConversaAberta(comAudio) {
  const chat = tituloAberto();
  if (!chat) return 0;
  const msgs = todosDe(SELETORES.mensagem).map(lerMensagem).filter((m) => !enviados.has(m.id));
  let audios = [];
  if (comAudio) {
    const caixas = [...document.querySelectorAll("#main [data-id]")].filter((c) => umDe(SELETORES.audio, c));
    audios = await lerAudios(caixas);
  }
  if (!msgs.length && !audios.length) return 0;
  const r = await enviar("/mensagens", { numero: CFG.numero, chat, mensagens: msgs, audios });
  if (r.ok) { msgs.forEach((m) => enviados.add(m.id)); sessionStorage.setItem("iaops_enviados", JSON.stringify([...enviados].slice(-5000))); }
  return msgs.length + audios.length;
}

async function abrirLinha(linha) {
  const alvo = linha.querySelector('[tabindex="-1"]') || linha;
  for (const tipo of ["mousedown", "mouseup", "click"]) alvo.dispatchEvent(new MouseEvent(tipo, { bubbles: true, cancelable: true, view: window }));
  for (let i = 0; i < 20; i++) { await espera(250); if (tituloAberto()) break; }
  await espera(800);
}

function linhasNaoLidas() {
  return todosDe(SELETORES.linhaChat).filter((l) => umDe(SELETORES.naoLida, l));
}

async function cicloNormal() {
  await lerConversaAberta(podeAbrir());
  const pendentes = linhasNaoLidas();
  if (!pendentes.length) return;
  if (!podeAbrir()) { // fora do horário: só avisa que chegou (prévia), sem abrir e sem tique azul
    const previas = pendentes.map((l) => ({ chat: (umDe(SELETORES.tituloLinha, l)?.getAttribute("title") || "").trim(), previa: l.innerText.slice(0, 300) }));
    await enviar("/previas", { numero: CFG.numero, previas });
    return;
  }
  for (const l of pendentes.slice(0, 5)) { await abrirLinha(l); await lerConversaAberta(true); await espera(1500); }
}

async function varredura() {
  const lista = umDe(SELETORES.listaChats);
  if (!lista) return;
  const naoLidas = linhasNaoLidas().map((l) => (umDe(SELETORES.tituloLinha, l)?.getAttribute("title") || "").trim());
  await enviar("/naolidas", { numero: CFG.numero, chats: naoLidas }); // a lista vai para o painel ANTES de abrir
  const vistos = new Set();
  const limite = Date.now() - 60 * 24 * 3600 * 1000;
  for (let rodada = 0; rodada < 400; rodada++) {
    const linhas = todosDe(SELETORES.linhaChat).filter((l) => !vistos.has(l.innerText.slice(0, 60)));
    if (!linhas.length) { lista.scrollTop += lista.clientHeight; await espera(1200); if (!todosDe(SELETORES.linhaChat).some((l) => !vistos.has(l.innerText.slice(0, 60)))) break; continue; }
    const l = linhas[0];
    vistos.add(l.innerText.slice(0, 60));
    await abrirLinha(l);
    const rol = umDe(SELETORES.rolagem);
    for (let i = 0; i < 40 && rol; i++) { // sobe até 60 dias atrás
      const primeira = umDe(SELETORES.mensagem);
      const m = primeira && lerMensagem(primeira);
      if (m && m.ts && new Date(m.ts).getTime() < limite) break;
      rol.scrollTop = 0; await espera(900);
    }
    await lerConversaAberta(true);
    await enviar("/progresso", { numero: CFG.numero, feitos: vistos.size });
    await espera(1500);
  }
  await enviar("/progresso", { numero: CFG.numero, feitos: vistos.size, fim: true });
}

function diagnostico() {
  const r = {};
  for (const [k, v] of Object.entries(SELETORES)) r[k] = todosDe(v).length;
  console.log("[IA Ops Carteiro] seletores encontrados:", r, "conversa aberta:", tituloAberto());
  return r;
}

async function iniciar() {
  CFG = await new Promise((ok) => chrome.storage.local.get({ numero: "P1", abrir_ini: 10, abrir_fim: 23, modo: "normal" }, ok));
  for (let i = 0; i < 60 && !umDe(SELETORES.listaChats); i++) await espera(1000);
  if (CFG.modo === "diagnostico") { setInterval(diagnostico, 10000); diagnostico(); return; }
  if (CFG.modo === "varredura") { await varredura(); return; }
  setInterval(() => { const d = diagnostico(); enviar("/vivo", { numero: CFG.numero, seletores: d, ok: d.listaChats > 0 }); }, 5 * 60 * 1000);
  enviar("/vivo", { numero: CFG.numero, seletores: diagnostico(), ok: true });
  let ocupado = false;
  setInterval(async () => { if (ocupado) return; ocupado = true; try { await cicloNormal(); } catch (e) { enviar("/vivo", { numero: CFG.numero, ok: false, erro: String(e) }); } ocupado = false; }, 20000);
  new MutationObserver(() => { /* a leitura acontece no ciclo de 20 s; o observador só garante a página viva */ })
    .observe(document.body, { childList: true, subtree: false });
}
iniciar();
