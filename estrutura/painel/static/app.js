// Painel IAOPS: telas em JavaScript puro, sem biblioteca externa. Cada tela lê a API do servidor.
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (v) => (v == null ? "–" : Math.round(v * 100) + "%");
let EU = null, APROVADOR = false;

async function api(caminho, corpo) {
  const r = await fetch(caminho, corpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) } : {});
  if (r.status === 401) { mostrarEntrar(); throw new Error("entrar"); }
  return r.json();
}

function mostrarEntrar() { $("#app").hidden = true; $("#entrar").hidden = false; $("#nome").focus(); }

$("#form-entrar").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch("/api/entrar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nome: $("#nome").value, senha: $("#senha").value }) });
  if (r.ok) { $("#entrar").hidden = true; iniciar(); } else { $("#erro-entrar").textContent = "Usuário ou senha errados."; }
});
$("#sair").addEventListener("click", async (e) => { e.preventDefault(); await api("/api/sair", {}); location.reload(); });

function pilulaEstado(e) {
  const c = { ok: "ok", "sem sinal": "atencao", parado: "critico", erro: "critico" }[e] || "neutro";
  return `<span class="pilula ${c}">${esc(e)}</span>`;
}

function grafico(pontos, { formato = (v) => v } = {}) {
  if (!pontos.length) return `<div class="vazio">Ainda sem dados.</div>`;
  const W = 600, H = 160, P = 28;
  const xs = pontos.map((_, i) => P + (i * (W - 2 * P)) / Math.max(1, pontos.length - 1));
  const vals = pontos.map((p) => p.v), max = Math.max(...vals, 0.0001), min = Math.min(...vals, 0);
  const y = (v) => H - P - ((v - min) / (max - min || 1)) * (H - 2 * P);
  const linha = pontos.map((p, i) => `${i ? "L" : "M"}${xs[i].toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const area = `${linha} L${xs[xs.length - 1].toFixed(1)},${H - P} L${xs[0].toFixed(1)},${H - P} Z`;
  const ult = pontos[pontos.length - 1];
  return `<svg class="grafico" viewBox="0 0 ${W} ${H}" role="img" aria-label="gráfico">
    <line x1="${P}" y1="${H - P}" x2="${W - P}" y2="${H - P}" stroke="var(--linha)"/>
    <path d="${area}" fill="var(--destaque-fundo)"/><path d="${linha}" fill="none" stroke="var(--destaque)" stroke-width="2"/>
    <circle cx="${xs[xs.length - 1]}" cy="${y(ult.v)}" r="4" fill="var(--destaque)"/>
    <text x="${P}" y="${H - 8}">${esc(pontos[0].d)}</text><text x="${W - P}" y="${H - 8}" text-anchor="end">${esc(ult.d)} · ${esc(formato(ult.v))}</text>
    <text x="${P}" y="14">${esc(formato(max))}</text></svg>`;
}

const TELAS = {
  async hoje() {
    const d = await api("/api/hoje");
    const sug = d.sugestoes.map((s) => `<div class="cartao"><div class="linha"><b>${esc(s.lead_id)}</b><span class="suave">${esc(s.ts)}</span>${s.principio ? `<span class="pilula neutro">${esc(s.principio)}</span>` : ""}</div>
      <p class="texto-longo">${esc(s.texto)}</p>
      <div class="linha">${s.link ? `<a href="${esc(s.link)}" target="_blank" rel="noopener"><button>Abrir no WhatsApp</button></a>` : ""}
      <button class="secundario" data-sug="${s.id}" data-lead="${esc(s.lead_id)}" data-st="enviada">Enviei assim</button>
      <button class="secundario" data-sug="${s.id}" data-lead="${esc(s.lead_id)}" data-st="editada">Enviei com edição</button>
      <button class="secundario" data-sug="${s.id}" data-lead="${esc(s.lead_id)}" data-st="descartada">Descartar</button>
      <a href="#lead=${encodeURIComponent(s.lead_id)}">ficha</a></div></div>`).join("");
    return `<h1>Hoje</h1>
      ${d.filas.length || d.estrutura.length ? `<div class="cartao critico"><b>Precisa de atenção</b><ul>${d.filas.map((f) => `<li>${esc(f)}</li>`).join("")}${d.estrutura.map((p) => `<li>${esc(p.peca)}: ${esc(p.estado)}</li>`).join("")}</ul></div><br>` : ""}
      <div class="grade"><div class="cartao"><div class="suave">Respostas e follow-ups prontos</div><div class="numero">${d.sugestoes.length}</div></div>
      <div class="cartao"><div class="suave">Propostas para aprovar</div><div class="numero">${d.propostas_pendentes}</div></div>
      <div class="cartao"><div class="suave">Alertas (2 dias)</div><div class="numero">${d.alertas.length}</div></div></div><br>
      ${d.alertas.length ? `<div class="cartao"><h3>Alertas</h3><ul>${d.alertas.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div><br>` : ""}
      <h2>O que enviar agora</h2><div class="lista">${sug || `<div class="vazio">Nada pendente. As sugestões aparecem aqui assim que um lead responder.</div>`}</div>`;
  },
  async leads() {
    const ls = await api("/api/leads");
    const linhas = ls.map((l) => `<tr data-lead="${esc(l.ID)}"><td class="mono">${esc(l.ID)}</td><td>${esc(l.Empresa)}</td><td>${esc(l.Cidade)} ${esc(l.UF)}</td><td>${esc(l.Nicho)}</td><td>${esc(l.Prio)}</td><td>${esc(l.Status)}</td><td>${esc(l.Afinidade)}</td><td>${esc(l.Temperatura)}</td><td>${esc(l.Responsável)}</td></tr>`).join("");
    return `<h1>Leads</h1><input id="filtro" placeholder="Filtrar por empresa, cidade, status..." aria-label="Filtrar"><br><br>
      <div class="tabela"><table><thead><tr><th>ID</th><th>Empresa</th><th>Cidade</th><th>Nicho</th><th>Prio</th><th>Status</th><th>Afinidade</th><th>Temperatura</th><th>Quem</th></tr></thead><tbody id="tb">${linhas}</tbody></table></div>`;
  },
  async lead(id) {
    const f = await api("/api/lead?id=" + encodeURIComponent(id));
    const p = f.planilha || {};
    const msgs = [...f.mensagens].reverse().map((m) => `<div class="msg ${m.direcao === "out" ? "out" : "in"}"><span class="suave mono">${esc(m.ts)} · ${esc(m.numero)} · ${esc(m.tipo)}${m.classe ? " · " + esc(m.classe) : ""}</span>\n${esc(m.reacao || m.transcricao || m.texto)}
      <button class="secundario" data-corrigir="${esc(id)}" data-ref="${esc(m.ts)}" data-concluiu="${esc(m.classe)}">corrigir</button></div>`).join("");
    return `<p><a href="#leads">← Leads</a></p><h1>${esc(p.Empresa || id)}</h1>
      <div class="linha"><span class="pilula neutro">${esc(p.Status)}</span><span class="pilula neutro">${esc(p.Afinidade)}</span><span class="suave">${esc(p.Cidade)} ${esc(p.UF)} · ${esc(p.Nicho)} · ${esc(p.Telefone)}</span></div><br>
      <div class="grade"><div class="cartao"><h3>Conversa</h3><div class="conversa">${msgs || `<div class="vazio">Sem mensagens lidas ainda.</div>`}</div></div>
      <div class="cartao"><h3>Nota para a IA</h3><p class="suave">Só o que você escrever aqui a IA lê (o chat de vocês fica fora).</p>
        <textarea id="nota"></textarea><br><br><button id="salvar-nota">Salvar nota</button>
        <ul>${f.notas_ia.map((n) => `<li><span class="suave">${esc(n.ts)} ${esc(n.quem)}:</span> ${esc(n.texto)}</li>`).join("")}</ul>
        <h3>Passou do robô?</h3><input id="pessoa" placeholder="Nome de quem atendeu (ex.: Ana)"><br><br><button class="secundario" id="passei">Passei do robô</button>
        <h3>Arquivos</h3><ul>${f.arquivos.map((a) => `<li class="mono">${esc(a)}</li>`).join("") || "<li class='suave'>nenhum</li>"}</ul>
        <p><a href="#perguntar=lead:${encodeURIComponent(id)}">Perguntar ao Claude sobre este lead</a></p></div></div>`;
  },
  async funil() {
    const m = await api("/api/metricas?dias=120");
    const serie = (elo, met) => m.filter((x) => x.elo === elo && x.metrica === met).map((x) => ({ d: x.dia.slice(5), v: x.valor }));
    const bloco = (t, elo, met, fmt) => `<div class="cartao"><h3>${t}</h3>${grafico(serie(elo, met), { formato: fmt })}</div>`;
    return `<h1>Funil</h1><p class="suave">Janela móvel de 7 dias, recalculada todo dia de manhã.</p><div class="grade">
      ${bloco("1ªs mensagens enviadas", "1a_msg", "enviadas", (v) => v)}${bloco("Taxa de resposta", "1a_msg", "taxa_resposta", pct)}
      ${bloco("Aceite do vídeo", "1a_msg", "taxa_sim", pct)}${bloco("Vídeo → reunião", "video", "taxa_reuniao", pct)}
      ${bloco("Comparecimento", "reuniao", "taxa_comparecimento", pct)}${bloco("Fechamento na reunião", "reuniao", "taxa_fechamento", pct)}
      ${bloco("Leads A por rodada", "prospeccao", "A_por_rodada", (v) => v.toFixed(1))}${bloco("Rodadas", "prospeccao", "rodadas", (v) => v)}</div>`;
  },
  async estrutura() {
    const d = await api("/api/estrutura");
    const ia = d.ia || {};
    return `<h1>Mapa da estrutura</h1><p class="suave">Cada peça manda um sinal de "estou vivo". Vermelho = parou ou deu erro; o detalhe diz o quê.</p>
      ${d.filas.length ? `<div class="cartao critico"><b>Filas paradas</b><ul>${d.filas.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div><br>` : ""}
      <div class="tabela"><table><thead><tr><th>Peça</th><th>Estado</th><th>Último ok</th><th>Último erro</th><th>Detalhe</th></tr></thead><tbody>
      ${d.pecas.map((p) => `<tr><td>${esc(p.peca)}</td><td>${pilulaEstado(p.estado)}</td><td class="mono">${esc(p.ultimo_ok)}</td><td class="mono">${esc(p.ultimo_erro)}</td><td>${esc(p.detalhe)}</td></tr>`).join("")}</tbody></table></div><br>
      <div class="cartao"><h3>Plano B</h3>${ia.plano_b ? (ia.plano_b.ativo ? `<span class="pilula critico">ligado</span> desde ${esc(ia.plano_b.desde)}` : `<span class="pilula ok">desligado</span>`) + ` · gasto do mês na API: US$ ${esc((ia.plano_b.gasto_usd || 0).toFixed ? ia.plano_b.gasto_usd.toFixed(2) : ia.plano_b.gasto_usd)}` : "sem informação"}</div>`;
  },
  async aprovacoes() {
    const ps = await api("/api/propostas");
    return `<h1>Aprovações</h1><p class="suave">${APROVADOR ? "Você aprova ou recusa. Estrutural aprovada: abra o Claude Code e diga “aplicar P-00xx”." : "Só o dono aprova ou recusa; você pode pedir ajuste."}</p><div class="lista">
      ${ps.map((p) => `<details class="cartao" ${p.status === "pendente" ? "open" : ""}><summary><b>${esc(p.id)}</b> · ${esc(p.titulo)} <span class="pilula ${p.status === "pendente" ? "atencao" : p.status === "recusada" ? "critico" : "ok"}">${esc(p.status)}</span> <span class="pilula neutro">${esc(p.tipo)}</span></summary>
        <div class="texto-longo">${esc(p.texto)}</div>
        ${p.status === "pendente" || p.status === "ajustar" ? `<label for="m-${esc(p.id)}">Motivo ou ajuste (opcional)</label><input id="m-${esc(p.id)}"><br><br><div class="linha">
        ${APROVADOR ? `<button data-dec="aprovar" data-id="${esc(p.id)}">Aprovar</button><button class="perigo" data-dec="recusar" data-id="${esc(p.id)}">Recusar</button>` : ""}
        <button class="secundario" data-dec="ajustar" data-id="${esc(p.id)}">Pedir ajuste</button><a href="#perguntar=estrutura:${esc(p.id)}">Perguntar</a></div>` : ""}</details>`).join("") || `<div class="vazio">Nenhuma proposta ainda.</div>`}</div>`;
  },
  async placar() {
    const d = await api("/api/placar");
    return `<h1>Placar da auto-melhoria</h1><div class="grade">
      <div class="cartao"><h3>Testes (campeã × desafiante)</h3><ul>${d.experimentos.map((e) => `<li><b>${esc(e.nome)}</b> · ${esc(e.setor)} · ${esc(e.status)}${e.veredito ? " · " + esc(e.veredito) : ""}</li>`).join("") || "<li class='suave'>nenhum</li>"}</ul></div>
      <div class="cartao"><h3>Instintos</h3><ul>${d.instintos.map((i) => { const n = i.sucessos + i.falhas; return `<li>${esc(i.texto)} <span class="pilula ${i.status === "forte" ? "ok" : i.status === "fraco" ? "critico" : "neutro"}">${Math.round(((i.sucessos + 1) / (n + 2)) * 100)}% · ${n}</span></li>`; }).join("") || "<li class='suave'>nenhum</li>"}</ul></div>
      <div class="cartao"><h3>Correções por setor</h3><ul>${d.correcoes.map((c) => `<li>${esc(c.setor)} · ${esc(c.tipo_erro)}: ${c.n}</li>`).join("") || "<li class='suave'>nenhuma</li>"}</ul></div></div>`;
  },
  async custos() {
    const d = (await api("/api/estrutura")).ia || {};
    return `<h1>Custos de IA</h1><div class="grade"><div class="cartao"><div class="suave">Tokens hoje</div><div class="numero">${(d.hoje_tokens || 0).toLocaleString("pt-BR")}</div></div>
      <div class="cartao"><div class="suave">Tokens em 7 dias</div><div class="numero">${(d.semana_tokens || 0).toLocaleString("pt-BR")}</div></div>
      <div class="cartao"><div class="suave">Plano B (API) em 7 dias</div><div class="numero">US$ ${d.semana_api_usd ?? 0}</div></div></div><br>
      <div class="cartao"><h3>Por setor (7 dias)</h3><ul>${Object.entries(d.por_setor || {}).sort((a, b) => b[1] - a[1]).map(([s, t]) => `<li>${esc(s)}: ${t.toLocaleString("pt-BR")}</li>`).join("") || "<li class='suave'>sem uso registrado</li>"}</ul></div>`;
  },
  async perguntar(arg) {
    const [assunto, ref] = (arg || "geral:").split(":");
    const ps = await api("/api/perguntas");
    const op = { geral: "Geral", lead: "Lead específico", objecao: "Objeção e estratégia", reuniao: "Reunião e proposta", prospeccao: "Prospecção", cliente: "Cliente e campanha", metricas: "Métricas", conteudo: "Conteúdo, vídeo e site", estrutura: "Estrutura e sistema" };
    return `<h1>Perguntar ao Claude</h1><div class="cartao"><label for="assunto">Assunto</label><select id="assunto">${Object.entries(op).map(([k, v]) => `<option value="${k}" ${k === assunto ? "selected" : ""}>${v}</option>`).join("")}</select>
      <label for="ref">Lead ou proposta (opcional)</label><input id="ref" value="${esc(ref || "")}" placeholder="ex.: L5070">
      <label for="pergunta">Pergunta</label><textarea id="pergunta"></textarea>
      <label><input type="checkbox" id="pensar" style="width:auto;min-height:0"> Pensar mais (modelo mais forte)</label><br><button id="enviar-pergunta">Perguntar</button></div><br>
      <div class="lista">${ps.map((p) => `<div class="cartao"><div class="linha"><b>${esc(p.quem)}</b><span class="pilula neutro">${esc(p.assunto)}</span><span class="suave">${esc(p.ts)} · ${esc(p.status)}${p.modelo ? " · " + esc(p.modelo) : ""}</span></div>
        <p><b>${esc(p.pergunta)}</b></p><p class="texto-longo">${esc(p.resposta || "respondendo...")}</p>
        ${p.sessao ? `<button class="secundario" data-continuar="${esc(p.sessao)}" data-assunto="${esc(p.assunto)}">Continuar esta conversa</button>` : ""}</div>`).join("")}</div>`;
  },
  async chat() {
    const ms = await api("/api/chat");
    return `<h1>Chat</h1><p class="suave">Conversa só entre vocês dois. A IA não lê este chat.</p>
      <div class="cartao conversa" id="conversa">${ms.map((m) => `<div class="msg ${m.de === EU ? "out" : "in"}"><span class="suave">${esc(m.de)} · ${esc(m.ts)}</span>\n${esc(m.texto)}</div>`).join("")}</div><br>
      <div class="linha"><textarea id="msg-chat" style="flex:1;min-height:56px" aria-label="Mensagem"></textarea><button id="enviar-chat">Enviar</button></div>`;
  },
  async alertas() {
    const ev = await api("/api/alertas");
    return `<h1>Central de alertas</h1><div class="tabela"><table><thead><tr><th>Quando</th><th>Tipo</th><th>Origem</th><th>Lead</th><th>Detalhe</th></tr></thead><tbody>
      ${ev.map((e) => `<tr><td class="mono">${esc(e.ts)}</td><td>${esc(e.tipo)}</td><td>${esc(e.origem)}</td><td>${esc(e.lead_id)}</td><td class="mono">${esc(e.dados)}</td></tr>`).join("")}</tbody></table></div>`;
  },
  async conhecimento() {
    const fs = await api("/api/conhecimento");
    return `<h1>Conhecimento</h1><p class="suave">manual de vendas por situação (pasta conhecimento\\manual-vendas). Peça ao Claude para explicar qualquer um.</p><ul>${fs.map((f) => `<li class="mono">${esc(f)}</li>`).join("")}</ul>`;
  },
};
for (const t of ["clientes", "prospeccao", "mensagens", "reunioes", "financeiro", "calendario", "metas"]) {
  TELAS[t] = async () => `<h1>${t[0].toUpperCase() + t.slice(1)}</h1><div class="vazio">Tela prevista na especificação (PAINEL-ESPECIFICACAO.md). Ela é construída quando a peça que a alimenta for instalada; a auto-melhoria também pode propor o desenho.</div>`;
}

async function abrir() {
  const h = decodeURIComponent(location.hash.slice(1)) || "hoje";
  const [nome, arg] = h.split("=");
  document.querySelectorAll(".menu a[data-tela]").forEach((a) => a.classList.toggle("ativa", a.dataset.tela === nome || (nome === "lead" && a.dataset.tela === "leads")));
  const t = TELAS[nome] || TELAS.hoje;
  try { $("#tela").innerHTML = await t(arg); } catch (e) { if (e.message !== "entrar") $("#tela").innerHTML = `<div class="vazio">Erro ao abrir: ${esc(e.message)}</div>`; return; }
  $("#tela").focus();
  api("/api/tela", { tela: nome }).catch(() => {});
  ligarEventos(nome, arg);
}

function ligarEventos(nome, arg) {
  const tela = $("#tela");
  tela.querySelectorAll("[data-sug]").forEach((b) => b.addEventListener("click", async () => {
    let texto = null;
    if (b.dataset.st === "editada") { const t = document.createElement("textarea"); t.placeholder = "Cole aqui o texto que você enviou (ensina a IA)"; b.after(t); b.textContent = "Salvar texto enviado"; b.dataset.st = "editada2"; return; }
    if (b.dataset.st === "editada2") texto = b.nextElementSibling.value;
    await api("/api/sugestao", { id: +b.dataset.sug, lead_id: b.dataset.lead, status: b.dataset.st === "editada2" ? "editada" : b.dataset.st, texto_enviado: texto });
    abrir();
  }));
  tela.querySelectorAll("tr[data-lead]").forEach((tr) => tr.addEventListener("click", () => (location.hash = "lead=" + encodeURIComponent(tr.dataset.lead))));
  const filtro = $("#filtro");
  if (filtro) filtro.addEventListener("input", () => { const q = filtro.value.toLowerCase(); $("#tb").querySelectorAll("tr").forEach((tr) => (tr.hidden = !tr.textContent.toLowerCase().includes(q))); });
  if (nome === "lead") {
    $("#salvar-nota").addEventListener("click", async () => { await api("/api/nota_ia", { lead_id: arg, texto: $("#nota").value }); abrir(); });
    $("#passei").addEventListener("click", async () => { await api("/api/robo_passou", { lead_id: arg, pessoa: $("#pessoa").value }); $("#passei").textContent = "Avisado"; });
    tela.querySelectorAll("[data-corrigir]").forEach((b) => b.addEventListener("click", async () => {
      const box = document.createElement("div");
      box.innerHTML = `<label>O certo era</label><input class="certo"><label>Motivo (opcional)</label><input class="motivo"><label><input type="checkbox" class="grave" style="width:auto;min-height:0"> Erro grave (chegou ao lead ou mudou o funil)</label>${APROVADOR ? `<label><input type="checkbox" class="regra" style="width:auto;min-height:0"> Isso é regra</label>` : ""}<button>Salvar correção</button>`;
      b.replaceWith(box);
      box.querySelector("button").addEventListener("click", async () => {
        const r = await api("/api/corrigir", { setor: "carteiro", tipo_erro: "classificacao", referencia: `${b.dataset.corrigir}@${b.dataset.ref}`, concluiu: b.dataset.concluiu, certo: box.querySelector(".certo").value, motivo: box.querySelector(".motivo").value, grave: box.querySelector(".grave").checked, regra: box.querySelector(".regra")?.checked });
        box.innerHTML = r.conflito ? `<span class="pilula atencao">${esc(r.conflito)}</span>` : `<span class="pilula ok">corrigido${r.proposta ? " · virou proposta " + esc(r.proposta) : ""}</span>`;
      });
    }));
  }
  tela.querySelectorAll("[data-dec]").forEach((b) => b.addEventListener("click", async () => {
    const r = await api("/api/decidir", { id: b.dataset.id, decisao: b.dataset.dec, motivo: ($("#m-" + b.dataset.id) || {}).value || "" });
    if (r.erro) alertar(r.erro); abrir();
  }));
  if (nome === "perguntar") {
    $("#enviar-pergunta").addEventListener("click", async () => {
      if (!$("#pergunta").value.trim()) return;
      await api("/api/perguntar", { assunto: $("#assunto").value, ref: $("#ref").value, pergunta: $("#pergunta").value, pensar_mais: $("#pensar").checked });
      abrir();
    });
    tela.querySelectorAll("[data-continuar]").forEach((b) => b.addEventListener("click", () => {
      $("#assunto").value = b.dataset.assunto; $("#pergunta").focus(); $("#pergunta").dataset.sessao = b.dataset.continuar;
      $("#enviar-pergunta").onclick = async (e) => { e.stopImmediatePropagation(); await api("/api/perguntar", { assunto: $("#assunto").value, ref: $("#ref").value, pergunta: $("#pergunta").value, sessao: b.dataset.continuar }); abrir(); };
    }));
  }
  if (nome === "chat") {
    const c = $("#conversa"); c.scrollTop = c.scrollHeight;
    $("#enviar-chat").addEventListener("click", async () => { const t = $("#msg-chat").value.trim(); if (!t) return; await api("/api/chat", { texto: t }); abrir(); });
  }
}

function alertar(t) { const d = document.createElement("div"); d.className = "cartao critico"; d.textContent = t; $("#tela").prepend(d); }

async function contadores() {
  try {
    const d = await api("/api/hoje");
    const a = $("#n-aprov"); a.hidden = !d.propostas_pendentes; a.textContent = d.propostas_pendentes;
    const e = $("#n-estr"); e.hidden = !d.estrutura.length; e.textContent = d.estrutura.length;
  } catch (_) {}
}

async function iniciar() {
  const eu = await (await fetch("/api/eu")).json();
  if (!eu.usuario) return mostrarEntrar();
  EU = eu.usuario; APROVADOR = eu.aprovador;
  $("#eu").textContent = EU; $("#app").hidden = false;
  window.addEventListener("hashchange", abrir);
  abrir(); contadores(); setInterval(contadores, 60000);
  setInterval(() => { if (["perguntar", "chat", "hoje"].includes((location.hash.slice(1) || "hoje").split("=")[0])) abrir(); }, 20000);
}
iniciar();
