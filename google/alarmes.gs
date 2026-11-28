/**
 * IAOPS · Alarmes dos clientes + vigia do PC + aviso de fim de trial.  (Google Apps Script, ligado à planilha "IAOPS · Vigia")
 *
 * Roda nos servidores do Google: funciona com o PC desligado.
 *  - checarAlarmes(): todo dia às 6h (depois da coleta da MCC às 5h). Regras fixas, sem IA (D4).
 *    Grava na aba "Alarmes" e avisa no Discord (campainha) com o link do painel.
 *  - doGet(e): o PC-servidor manda um "estou vivo" a cada 10 min (URL do app da web + ?t=SEGREDO).
 *  - checarPC(): a cada 15 min; se o PC sumir por mais de 25 min, avisa no Discord e por e-mail (uma vez até voltar).
 *  - checarFerramentas(): todo dia; trial ou créditos acabando (Local Falcon, Semrush...) → pede a troca de conta.
 *
 * Abas que este script lê: Config (uma linha por cliente), Diario, Termos, Horas, Anuncios, Verbas, Sinais, Ferramentas.
 * Config: conta | cliente | custo_contato_max | verba_mensal | hora_inicio | hora_fim | idioma | autonomia | temporada | email_alerta
 * Ferramentas: ferramenta | conta_ou_email | vence_em (data) | creditos_restantes | aviso_quando_creditos_abaixo
 *
 * Propriedades do script (Projeto > Configurações > Propriedades): DISCORD_WEBHOOK, PAINEL_URL, SEGREDO_PC, EMAIL_DONO.
 * Gatilhos (Projeto > Acionadores): checarAlarmes diário 6h; checarPC a cada 15 min; checarFerramentas diário 8h.
 */
var P = PropertiesService.getScriptProperties();

function _aba(nome) {
  var sh = SpreadsheetApp.getActive().getSheetByName(nome);
  if (!sh) return [];
  var v = sh.getDataRange().getValues();
  var cab = v.shift();
  return v.filter(function (l) { return l.join('') !== ''; }).map(function (l) {
    var o = {}; cab.forEach(function (c, i) { o[c] = l[i]; }); return o;
  });
}

function _avisar(texto, caminho) {
  var url = P.getProperty('PAINEL_URL');
  if (url && caminho) texto += '\n' + url.replace(/\/$/, '') + '/' + caminho;
  var hook = P.getProperty('DISCORD_WEBHOOK');
  if (hook) {
    try { UrlFetchApp.fetch(hook, {method: 'post', contentType: 'application/json', payload: JSON.stringify({content: texto.slice(0, 1900)}), muteHttpExceptions: true}); } catch (e) {}
  }
}

function _dia(d) { return Utilities.formatDate(new Date(d), Session.getScriptTimeZone(), 'yyyy-MM-dd'); }
function _diasAtras(n) { var d = new Date(); d.setDate(d.getDate() - n); return _dia(d); }
function _soma(ls, campo) { return ls.reduce(function (s, l) { return s + Number(l[campo] || 0); }, 0); }
function _espanhol(t) { return /\b(seguro de auto|abogado|impuestos|contador|cerca de mi|precio|barato|declaracion|aseguranza|en espa[nñ]ol)\b/i.test(t) || /ñ/.test(t); }

function checarAlarmes() {
  var cfg = _aba('Config'), diario = _aba('Diario'), termos = _aba('Termos'), horas = _aba('Horas'), anuncios = _aba('Anuncios'), verbas = _aba('Verbas');
  var sinais = _aba('Sinais');
  var saida = [], hoje = _dia(new Date());
  var coletas = sinais.filter(function (s) { return s.peca === 'coleta-mcc'; });
  var ultimaColeta = coletas.length ? coletas[coletas.length - 1] : null;
  if (!ultimaColeta || _dia(ultimaColeta.quando) !== hoje) {
    saida.push(['geral', 'sistema', 'alta', 'A coleta da MCC não rodou hoje', 'Abrir Google Ads > Scripts e ver o erro']);
  }
  cfg.forEach(function (c) {
    var conta = String(c.conta), max = Number(c.custo_contato_max || 0);
    var d = diario.filter(function (l) { return String(l.conta) === conta; });
    var dias = function (n) { var de = _diasAtras(n); return d.filter(function (l) { return _dia(l.dia) >= de; }); };
    var g3 = dias(3), g7 = dias(7), g14 = dias(14).filter(function (l) { return _dia(l.dia) < _diasAtras(7); });
    // 1. medição quebrada
    if (_soma(g3, 'gasto') > 0 && _soma(g3, 'conversoes') === 0) saida.push([conta, 'medicao', 'alta', 'Zero contato em 3 dias com gasto de ' + _soma(g3, 'gasto').toFixed(2), 'Testar a conversão (ligação, WhatsApp, formulário) e se o site está no ar']);
    // 2. custo por contato acima do máximo por 7 dias
    var conv7 = _soma(g7, 'conversoes');
    if (max && conv7 > 0 && _soma(g7, 'gasto') / conv7 > max) saida.push([conta, 'verba', 'media', 'Custo por contato em 7 dias ' + (_soma(g7, 'gasto') / conv7).toFixed(2) + ' (máximo ' + max + ')', 'Ver termos que gastam sem contato e a página de destino']);
    // 3. ritmo da verba do mês
    var mes = hoje.slice(0, 7), gastoMes = _soma(d.filter(function (l) { return _dia(l.dia).slice(0, 7) === mes; }), 'gasto');
    var diaMes = new Date().getDate(), diasNoMes = new Date(new Date().getFullYear(), new Date().getMonth() + 1, 0).getDate();
    var proj = gastoMes / diaMes * diasNoMes, verba = Number(c.verba_mensal || 0);
    if (verba && diaMes >= 5 && (proj > verba * 1.1 || proj < verba * 0.8)) saida.push([conta, 'verba', 'media', 'Projeção do mês ' + proj.toFixed(0) + ' para verba de ' + verba, proj > verba ? 'Reduzir verba diária' : 'Verba sobrando: ver parcela perdida por classificação']);
    // 4. custo por clique subindo mais de 30% na semana
    var cpc = function (ls) { var cl = _soma(ls, 'cliques'); return cl ? _soma(ls, 'gasto') / cl : 0; };
    if (cpc(g14) > 0 && cpc(g7) > cpc(g14) * 1.3) saida.push([conta, 'verba', 'media', 'Custo por clique subiu ' + Math.round((cpc(g7) / cpc(g14) - 1) * 100) + '% na semana', 'Ver concorrência e lances']);
    // 5. impressões perdidas
    var pv = g7.length ? _soma(g7, 'perdida_verba') / g7.length : 0, pc = g7.length ? _soma(g7, 'perdida_classificacao') / g7.length : 0;
    if (pv > 0.3) saida.push([conta, 'verba', 'baixa', 'Perdendo ' + Math.round(pv * 100) + '% das impressões por verba', 'Avaliar aumento (decisão do dono)']);
    if (pc > 0.5) saida.push([conta, 'anuncios', 'media', 'Perdendo ' + Math.round(pc * 100) + '% das impressões por classificação', 'Melhorar anúncio, página e lances']);
    // 6. gasto fora do horário de atendimento
    var h = horas.filter(function (l) { return String(l.conta) === conta; }), hi = Number(c.hora_inicio || 8), hf = Number(c.hora_fim || 19);
    var fora = h.filter(function (l) { return Number(l.hora) < hi || Number(l.hora) >= hf; });
    if (_soma(h, 'gasto') > 0 && _soma(fora, 'gasto') / _soma(h, 'gasto') > 0.15) saida.push([conta, 'verba', 'baixa', Math.round(_soma(fora, 'gasto') / _soma(h, 'gasto') * 100) + '% do gasto fora do horário de atendimento', 'Programação de anúncios ou agente de IA para atender']);
    // 7 a 9. termos de busca
    termos.filter(function (l) { return String(l.conta) === conta; }).forEach(function (t) {
      if (max && Number(t.gasto) > 1.5 * max && Number(t.conversoes) === 0) saida.push([conta, 'buscas', 'media', 'Termo "' + t.termo + '" gastou ' + Number(t.gasto).toFixed(2) + ' sem contato', 'Negativar? (pequena decisão: a IA confere a relevância) · campanha: ' + t.campanha]);
      if (Number(t.conversoes) > 0 && Number(t.gasto) > 0) saida.push([conta, 'oportunidade', 'baixa', 'Termo "' + t.termo + '" trouxe ' + t.conversoes + ' contato(s)', 'Virar palavra-chave própria?']);
      if (_espanhol(String(t.termo)) && Number(t.gasto) > 0 && String(c.idioma).toLowerCase().indexOf('es') < 0) saida.push([conta, 'buscas', 'baixa', 'Busca em espanhol gastando: "' + t.termo + '"', 'Negativar se o cliente não atende em espanhol']);
    });
    // 10 e 11. anúncios
    anuncios.filter(function (l) { return String(l.conta) === conta; }).forEach(function (a) {
      if (String(a.aprovacao).indexOf('DISAPPROVED') >= 0) saida.push([conta, 'anuncios', 'alta', 'Anúncio reprovado em ' + a.grupo, 'Pausar e reescrever (pequena decisão)']);
      if (String(a.forca) === 'POOR') saida.push([conta, 'anuncios', 'baixa', 'Força do anúncio "ruim" em ' + a.grupo, 'Pedir ao redator uma versão nova']);
    });
    // 12. temporada chegando
    var mmdd = hoje.slice(5);
    if (/tax|imposto/i.test(String(c.temporada)) && mmdd >= '12-01' && mmdd <= '12-07') saida.push([conta, 'negocio', 'media', 'Temporada de imposto em ~1 mês', 'Planejar verba e anúncios da temporada com o cliente']);
    if (/seguro|enrollment/i.test(String(c.temporada)) && mmdd >= '10-15' && mmdd <= '10-22') saida.push([conta, 'negocio', 'media', 'Open enrollment começa em 1/11', 'Planejar campanha com o cliente']);
  });
  var sh = SpreadsheetApp.getActive().getSheetByName('Alarmes') || SpreadsheetApp.getActive().insertSheet('Alarmes');
  if (sh.getLastRow() === 0) sh.appendRow(['data', 'conta', 'tipo', 'gravidade', 'detalhe', 'sugestao']);
  saida.forEach(function (a) { sh.appendRow([new Date()].concat(a)); });
  _exportarAlarmes(sh);
  var altas = saida.filter(function (a) { return a[2] === 'alta'; }).length;
  if (saida.length) _avisar('⚠️ Vigia dos clientes: ' + saida.length + ' alarme(s), ' + altas + ' de gravidade alta.', 'hoje');
}

/** Os últimos 500 alarmes também vão em CSV para a pasta do Drive que o PC-servidor lê (vigia_eventos.py). */
function _exportarAlarmes(sh) {
  var v = sh.getDataRange().getValues();
  var linhas = [v[0]].concat(v.slice(Math.max(1, v.length - 500)));
  var txt = linhas.map(function (l) {
    return l.map(function (x) { var s = x instanceof Date ? x.toISOString() : String(x); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',');
  }).join('\n');
  var it = DriveApp.getFoldersByName('IAOPS-Dados-Clientes');
  var pasta = it.hasNext() ? it.next() : DriveApp.createFolder('IAOPS-Dados-Clientes');
  var f = pasta.getFilesByName('iaops-alarmes.csv');
  if (f.hasNext()) f.next().setContent(txt); else pasta.createFile('iaops-alarmes.csv', txt, MimeType.CSV);
}

/** Agenda das reuniões para o PC (a conta da empresa não mostra o endereço secreto iCal):
 *  a cada 15 min, os eventos de 2 dias atrás até 7 dias à frente vão para iaops-agenda.csv
 *  (titulo, inicio, fim, descricao), na pasta IAOPS-Dados-Clientes. A gravação de reunião lê esse arquivo.
 *  Acionador: exportarAgenda, a cada 15 min. A agenda fica privada; nada é publicado. */
function exportarAgenda() {
  var ini = new Date(Date.now() - 2 * 86400000), fim = new Date(Date.now() + 7 * 86400000);
  var evs = CalendarApp.getDefaultCalendar().getEvents(ini, fim);
  var linhas = [['titulo', 'inicio', 'fim', 'descricao']].concat(evs.map(function (e) {
    return [e.getTitle(), e.getStartTime().toISOString(), e.getEndTime().toISOString(), (e.getDescription() || '').slice(0, 3000)];
  }));
  var txt = linhas.map(function (l) { return l.map(function (s) { s = String(s); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(','); }).join('\n');
  var it = DriveApp.getFoldersByName('IAOPS-Dados-Clientes');
  var pasta = it.hasNext() ? it.next() : DriveApp.createFolder('IAOPS-Dados-Clientes');
  var f = pasta.getFilesByName('iaops-agenda.csv');
  if (f.hasNext()) f.next().setContent(txt); else pasta.createFile('iaops-agenda.csv', txt, MimeType.CSV);
}

function doGet(e) {
  if (!e || !e.parameter || e.parameter.t !== P.getProperty('SEGREDO_PC')) return ContentService.createTextOutput('negado');
  P.setProperty('ULTIMO_PING', String(Date.now()));
  if (P.getProperty('PC_CAIU') === '1') { P.deleteProperty('PC_CAIU'); _avisar('✅ O PC-servidor da agência voltou.'); }
  return ContentService.createTextOutput('ok');
}

function checarPC() {
  var ult = Number(P.getProperty('ULTIMO_PING') || 0);
  if (ult && Date.now() - ult > 25 * 60 * 1000 && P.getProperty('PC_CAIU') !== '1') {
    P.setProperty('PC_CAIU', '1');
    var txt = '🔴 O PC-servidor da agência está sem sinal há ' + Math.round((Date.now() - ult) / 60000) + ' min. Carteiro, painel e sugestões param até ele voltar (nada se perde).';
    _avisar(txt);
    var em = P.getProperty('EMAIL_DONO');
    if (em) MailApp.sendEmail(em, 'IAOPS: PC-servidor sem sinal', txt);
  }
}

function checarFerramentas() {
  _aba('Ferramentas').forEach(function (f) {
    var dias = f.vence_em ? Math.ceil((new Date(f.vence_em) - new Date()) / 86400000) : 999;
    var baixo = f.creditos_restantes !== '' && f.aviso_quando_creditos_abaixo !== '' && Number(f.creditos_restantes) <= Number(f.aviso_quando_creditos_abaixo);
    if (dias <= 3 || baixo) {
      _avisar('🔁 ' + f.ferramenta + ' (' + f.conta_ou_email + '): ' + (dias <= 3 ? 'trial acaba em ' + Math.max(dias, 0) + ' dia(s)' : 'créditos baixos (' + f.creditos_restantes + ')') +
        '. Troque de conta e me avise no painel ("troquei ' + f.ferramenta + '"), atualizando a aba Ferramentas.', 'hoje');
    }
  });
}
