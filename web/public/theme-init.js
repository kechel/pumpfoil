// Theme früh anwenden (kein Flash). Default = auto (folgt System).
// Ausgelagert aus index.html, damit die CSP ohne Inline-Skript auskommt (script-src 'self').
(function () {
  try {
    var t = localStorage.getItem("theme");
    var mode = t === "light" || t === "dark" ? t : "auto";
    var systemLight = window.matchMedia &&
      !window.matchMedia("(prefers-color-scheme: dark)").matches;
    var light = mode === "light" || (mode === "auto" && systemLight);
    if (light) {
      document.documentElement.classList.add("theme-light");
    }
  } catch (e) {}
  // Instanz-Auftritt (Federation-Knoten, 03.12.2026): das zuletzt gesehene Design sofort anwenden — der Service
  // Worker liefert die index.html aus dem Cache, ohne den vom Server eingesetzten Auftritt; ohne das blitzte pumpfoil.org
  // auf, bis /api/inst/auftritt geantwortet hat. Auf pumpfoil.org steht nichts im Speicher (auftritt.ts raeumt auf).
  try {
    var css = localStorage.getItem("inst_css");
    if (css) {
      document.documentElement.classList.add("inst-eigen");
      if (!document.getElementById("inst-auftritt")) {
        var st = document.createElement("style"); st.id = "inst-auftritt"; st.textContent = css;
        document.head.appendChild(st);
      }
      var tc = localStorage.getItem("inst_theme");
      if (tc) { var m = document.querySelector("meta[name='theme-color']"); if (m) m.setAttribute("content", tc); }
    }
  } catch (e) {}
  // Schriftgröße (Barrierefreiheit) früh anwenden — kein Flash von kleiner -> großer Schrift.
  try {
    var fs = localStorage.getItem("foil_fontscale");
    if (fs === "120") { document.documentElement.style.fontSize = "19.2px"; }
    else if (fs === "150") { document.documentElement.style.fontSize = "24px"; }
  } catch (e) {}
})();
