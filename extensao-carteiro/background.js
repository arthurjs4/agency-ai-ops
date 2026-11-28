// Ponte entre a página do WhatsApp Web e o carteiro local (http://127.0.0.1:8766).
// A página não pode chamar o endereço local direto (regras do navegador); o service worker pode.
chrome.runtime.onMessage.addListener((msg, _sender, responder) => {
  if (msg.tipo !== "enviar") return;
  chrome.storage.local.get({ receptor: "http://127.0.0.1:8766", token: "" }, async (cfg) => {
    try {
      const r = await fetch(cfg.receptor + msg.caminho, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-IAOPS-Token": cfg.token },
        body: JSON.stringify(msg.dados),
      });
      responder({ ok: r.ok, status: r.status, corpo: await r.json().catch(() => ({})) });
    } catch (e) {
      responder({ ok: false, erro: String(e) });
    }
  });
  return true; // resposta assíncrona
});
