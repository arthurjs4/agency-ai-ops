const campos = ["numero", "receptor", "token", "abrir_ini", "abrir_fim", "modo"];
chrome.storage.local.get({ numero: "P1", receptor: "http://127.0.0.1:8766", token: "", abrir_ini: 10, abrir_fim: 23, modo: "normal" }, (cfg) => {
  for (const c of campos) document.getElementById(c).value = cfg[c];
});
document.getElementById("salvar").addEventListener("click", () => {
  const cfg = {};
  for (const c of campos) cfg[c] = document.getElementById(c).value;
  cfg.abrir_ini = Number(cfg.abrir_ini); cfg.abrir_fim = Number(cfg.abrir_fim);
  chrome.storage.local.set(cfg, () => { document.getElementById("ok").textContent = "salvo; recarregue o WhatsApp Web"; });
});
