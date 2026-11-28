/**
 * IAOPS · Coleta diária na conta-mãe (MCC) + aplicação das ações aprovadas.  (Google Ads Script, nível MCC)
 *
 * O que faz, todo dia às 5h (horário da conta-mãe):
 *  1. Para cada conta de cliente com o rótulo "IAOPS-Cliente": exporta números dos últimos 30 dias
 *     (por campanha e dia), termos de busca dos últimos 7 dias, gasto por hora, conversões por tipo,
 *     anúncios reprovados e força dos anúncios, verba diária e parcelas de impressão perdidas.
 *  2. Grava tudo na planilha "IAOPS · Vigia" (abas Diario, Termos, Horas, Conversoes, Anuncios, Verbas)
 *     e em CSVs numa pasta do Drive (IAOPS-Dados-Clientes), que o PC-servidor lê pelo Drive sincronizado.
 *  3. Antes da coleta, aplica as ações do arquivo iaops-acoes.csv (Drive) com status "aplicar" (aprovadas pelo dono ou dentro da autonomia):
 *     negativar termo (exata, na campanha), pausar anúncio, ajustar verba diária (no máximo ±10% por vez).
 *     Marca cada uma como "aplicada" ou "erro: ...".
 *  4. Grava o sinal de vida na aba "Sinais".
 *
 * Regras de 26/11/2026: contas no nome do cliente, ligadas à MCC (D2). Nenhum dado pessoal de cliente
 * do cliente: só números da conta. O script faz a conta; a IA só entra no alarme (D4).
 *
 * Instalação: Google Ads (MCC) > Ferramentas > Scripts > novo script > colar > autorizar > Visualizar
 * (modo de teste, não muda nada) > Programar "Diariamente 5h". Preencha PLANILHA_URL abaixo.
 */
var PLANILHA_URL = 'COLE_AQUI_O_LINK_DA_PLANILHA_IAOPS_VIGIA';
var ROTULO = 'IAOPS-Cliente';
var PASTA_DRIVE = 'IAOPS-Dados-Clientes';
var LIMITE_VERBA = 0.10; // ajuste máximo de verba por ação (10%)

function main() {
  aplicarAcoesCsv();
  var contas = AdsManagerApp.accounts().withCondition("LabelNames CONTAINS '" + ROTULO + "'");
  contas.executeInParallel('coletarConta', 'finalizar');
}

function _linhas(gaql, mapa) {
  var saida = [];
  var it = AdsApp.search(gaql);
  while (it.hasNext()) saida.push(mapa(it.next()));
  return saida;
}

function coletarConta() {
  var conta = AdsApp.currentAccount();
  var id = conta.getCustomerId();
  var r = {id: id, nome: conta.getName(), moeda: conta.getCurrencyCode(), acoes: []};
  try {
    r.diario = _linhas(
      "SELECT segments.date, campaign.name, metrics.cost_micros, metrics.clicks, metrics.impressions, metrics.conversions, " +
      "metrics.average_cpc, metrics.search_budget_lost_impression_share, metrics.search_rank_lost_impression_share " +
      "FROM campaign WHERE segments.date DURING LAST_30_DAYS AND campaign.status != 'REMOVED'",
      function (x) { return [id, x.segments.date, x.campaign.name, (x.metrics.costMicros || 0) / 1e6, x.metrics.clicks || 0,
        x.metrics.impressions || 0, x.metrics.conversions || 0, (x.metrics.averageCpc || 0) / 1e6,
        x.metrics.searchBudgetLostImpressionShare || 0, x.metrics.searchRankLostImpressionShare || 0]; });
    r.termos = _linhas(
      "SELECT search_term_view.search_term, campaign.name, ad_group.name, metrics.cost_micros, metrics.clicks, metrics.conversions " +
      "FROM search_term_view WHERE segments.date DURING LAST_7_DAYS AND metrics.impressions > 0",
      function (x) { return [id, x.searchTermView.searchTerm, x.campaign.name, x.adGroup.name, (x.metrics.costMicros || 0) / 1e6,
        x.metrics.clicks || 0, x.metrics.conversions || 0]; });
    r.horas = _linhas(
      "SELECT segments.hour, segments.day_of_week, metrics.cost_micros, metrics.conversions FROM campaign WHERE segments.date DURING LAST_7_DAYS",
      function (x) { return [id, x.segments.hour, x.segments.dayOfWeek, (x.metrics.costMicros || 0) / 1e6, x.metrics.conversions || 0]; });
    r.conversoes = _linhas(
      "SELECT segments.date, segments.conversion_action_name, metrics.conversions FROM campaign WHERE segments.date DURING LAST_30_DAYS AND metrics.conversions > 0",
      function (x) { return [id, x.segments.date, x.segments.conversionActionName, x.metrics.conversions || 0]; });
    r.anuncios = _linhas(
      "SELECT campaign.name, ad_group.name, ad_group.id, ad_group_ad.ad.id, ad_group_ad.policy_summary.approval_status, ad_group_ad.ad_strength " +
      "FROM ad_group_ad WHERE ad_group_ad.status = 'ENABLED' AND campaign.status = 'ENABLED'",
      function (x) { return [id, x.campaign.name, x.adGroup.name, x.adGroup.id, x.adGroupAd.ad.id,
        x.adGroupAd.policySummary.approvalStatus, x.adGroupAd.adStrength || '']; });
    r.verbas = _linhas(
      "SELECT campaign.name, campaign_budget.amount_micros FROM campaign WHERE campaign.status = 'ENABLED'",
      function (x) { return [id, x.campaign.name, (x.campaignBudget.amountMicros || 0) / 1e6]; });
  } catch (e) {
    r.erro = String(e);
  }
  return JSON.stringify(r);
}

/** Ações vêm do PC-servidor por CSV no Drive (iaops-acoes.csv): conta,tipo,campanha,alvo,valor,status,origem.
 *  Só as linhas com status "aplicar" são executadas; o resultado vai para iaops-acoes-resultado.csv. */
function aplicarAcoesCsv() {
  var pasta = _pasta(), it = pasta.getFilesByName('iaops-acoes.csv');
  if (!it.hasNext()) return;
  var linhas = Utilities.parseCsv(it.next().getBlob().getDataAsString('UTF-8'));
  var feitos = {}, resultado = [['quando', 'conta', 'tipo', 'campanha', 'alvo', 'valor', 'resultado']];
  var rit = pasta.getFilesByName('iaops-acoes-resultado.csv');
  if (rit.hasNext()) Utilities.parseCsv(rit.next().getBlob().getDataAsString('UTF-8')).slice(1).forEach(function (r) {
    feitos[[r[1], r[2], r[3], r[4], r[5]].join('|')] = true; resultado.push(r);
  });
  var preview = AdsApp.getExecutionInfo().isPreview();
  for (var i = 1; i < linhas.length; i++) {
    var l = linhas[i];
    if (l[5] !== 'aplicar' || feitos[[l[0], l[1], l[2], l[3], l[4]].join('|')]) continue;
    var res = 'aplicada';
    try {
      var contas = AdsManagerApp.accounts().withIds([l[0]]).get();
      if (!contas.hasNext()) throw 'conta não achada';
      AdsManagerApp.select(contas.next());
      var camp = AdsApp.campaigns().withCondition("campaign.name = '" + String(l[2]).replace(/'/g, "\\'") + "'").get();
      if (!camp.hasNext()) throw 'campanha não achada';
      var c = camp.next();
      if (l[1] === 'negativar') {
        if (!preview) c.createNegativeKeyword('[' + l[3] + ']');
      } else if (l[1] === 'pausar_anuncio') {
        var partes = String(l[3]).split(':');
        var ads = AdsApp.ads().withIds([[Number(partes[0]), Number(partes[1])]]).get();
        if (!ads.hasNext()) throw 'anúncio não achado';
        if (!preview) ads.next().pause();
      } else if (l[1] === 'ajustar_verba') {
        var b = c.getBudget(), atual = b.getAmount(), novo = Number(l[4]);
        if (!(novo > 0) || Math.abs(novo - atual) / atual > LIMITE_VERBA + 1e-9) throw 'fora do limite de ±10% (atual ' + atual + ')';
        if (!preview) b.setAmount(novo);
      } else {
        throw 'tipo desconhecido';
      }
    } catch (e) {
      res = 'erro: ' + e;
    }
    resultado.push([new Date().toISOString(), l[0], l[1], l[2], l[3], l[4], (preview ? 'teste: ' : '') + res]);
  }
  if (!preview) _csv(pasta, 'iaops-acoes-resultado.csv', resultado);
}
function finalizar(resultados) {
  var ss = SpreadsheetApp.openByUrl(PLANILHA_URL);
  var blocos = {
    Diario: ['conta', 'dia', 'campanha', 'gasto', 'cliques', 'impressoes', 'conversoes', 'cpc_medio', 'perdida_verba', 'perdida_classificacao'],
    Termos: ['conta', 'termo', 'campanha', 'grupo', 'gasto', 'cliques', 'conversoes'],
    Horas: ['conta', 'hora', 'dia_semana', 'gasto', 'conversoes'],
    Conversoes: ['conta', 'dia', 'acao', 'conversoes'],
    Anuncios: ['conta', 'campanha', 'grupo', 'grupo_id', 'anuncio_id', 'aprovacao', 'forca'],
    Verbas: ['conta', 'campanha', 'verba_diaria']
  };
  var chave = {Diario: 'diario', Termos: 'termos', Horas: 'horas', Conversoes: 'conversoes', Anuncios: 'anuncios', Verbas: 'verbas'};
  var tudo = {}, erros = [];
  for (var nome in blocos) tudo[nome] = [blocos[nome]];
  for (var i = 0; i < resultados.length; i++) {
    var rv = resultados[i].getReturnValue();
    if (!rv) { erros.push(resultados[i].getCustomerId() + ': ' + resultados[i].getError()); continue; }
    var r = JSON.parse(rv);
    if (r.erro) erros.push(r.id + ': ' + r.erro);
    for (var n in chave) (r[chave[n]] || []).forEach(function (l) { tudo[n].push(l); });
  }
  var pasta = _pasta();
  for (var aba in tudo) {
    var sh = ss.getSheetByName(aba) || ss.insertSheet(aba);
    sh.clearContents();
    if (tudo[aba].length) sh.getRange(1, 1, tudo[aba].length, tudo[aba][0].length).setValues(tudo[aba]);
    _csv(pasta, 'iaops-' + aba.toLowerCase() + '.csv', tudo[aba]);
  }
  var sinais = ss.getSheetByName('Sinais') || ss.insertSheet('Sinais');
  if (sinais.getLastRow() === 0) sinais.appendRow(['quando', 'peca', 'estado', 'detalhe', 'extra']);
  sinais.appendRow([new Date(), 'coleta-mcc', erros.length ? 'erro' : 'ok', erros.join(' | ').slice(0, 900), resultados.length + ' contas']);
}

function _pasta() {
  var it = DriveApp.getFoldersByName(PASTA_DRIVE);
  return it.hasNext() ? it.next() : DriveApp.createFolder(PASTA_DRIVE);
}

function _csv(pasta, nome, linhas) {
  var txt = linhas.map(function (l) {
    return l.map(function (v) { var s = String(v === null || v === undefined ? '' : v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',');
  }).join('\n');
  var it = pasta.getFilesByName(nome);
  if (it.hasNext()) it.next().setContent(txt); else pasta.createFile(nome, txt, MimeType.CSV);
}
