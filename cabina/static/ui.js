// Cabina: piezas de interfaz que no tocan la cámara (tema, pestañas y contador de grabación).
// Va aparte de app.js para no mezclarlo con la lógica de control.
(() => {
  const $ = (s) => document.querySelector(s);
  const raiz = document.documentElement;

  // ---------- tema claro / oscuro ----------
  // Sin elección guardada sigue al sistema; el botón fija una y la recuerda.
  const oscuroSistema = matchMedia("(prefers-color-scheme: dark)");
  const temaActual = () => raiz.dataset.tema || (oscuroSistema.matches ? "oscuro" : "claro");
  const botonTema = $("#tema");
  const pintarBoton = () => {
    if (botonTema) botonTema.setAttribute("aria-label", temaActual() === "oscuro" ? "Cambiar a modo claro" : "Cambiar a modo oscuro");
  };
  if (botonTema) {
    botonTema.addEventListener("click", () => {
      const nuevo = temaActual() === "oscuro" ? "claro" : "oscuro";
      raiz.dataset.tema = nuevo;
      try { localStorage.setItem("cabina-tema", nuevo); } catch (_) {}
      pintarBoton();
    });
    oscuroSistema.addEventListener("change", pintarBoton);
    pintarBoton();
  }

  // ---------- pestañas: presets / lista de tomas ----------
  const pestanas = [...document.querySelectorAll(".pestana")];
  const elegir = (p) => {
    pestanas.forEach((otra) => {
      const activa = otra === p;
      otra.setAttribute("aria-selected", String(activa));
      otra.tabIndex = activa ? 0 : -1;
      document.getElementById(otra.getAttribute("aria-controls")).hidden = !activa;
    });
  };
  pestanas.forEach((p, i) => {
    p.addEventListener("click", () => elegir(p));
    p.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault(); e.stopPropagation();
      const siguiente = pestanas[(i + (e.key === "ArrowRight" ? 1 : pestanas.length - 1)) % pestanas.length];
      elegir(siguiente); siguiente.focus();
    });
  });

  // ---------- valores en vivo: mismo tamaño para todos, se achica solo el que no cabe ----------
  const ajustar = (el) => {
    el.style.fontSize = "";
    let tam = parseFloat(getComputedStyle(el).fontSize);
    while (el.scrollWidth > el.clientWidth + 1 && tam > 16) { tam -= 2; el.style.fontSize = tam + "px"; }
  };
  const valores = [...document.querySelectorAll(".lv-v")];
  const ajustarTodos = () => valores.forEach(ajustar);
  valores.forEach((el) => new MutationObserver(() => ajustar(el)).observe(el, { childList: true, characterData: true, subtree: true }));
  addEventListener("resize", ajustarTodos);
  document.fonts?.ready.then(ajustarTodos);
  ajustarTodos();

  // ---------- contador de grabación ----------
  // Cuenta desde que la consola marca «grabando» (rec-badge con clase on). Es tiempo de la consola,
  // no de la cámara: la cámara no informa si está grabando.
  const badge = $("#rec-badge"), reloj = $("#rec-tiempo");
  if (badge && reloj) {
    let inicio = null, intervalo = null;
    const formato = (s) => {
      const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), seg = s % 60;
      const dos = (n) => String(n).padStart(2, "0");
      return (h ? h + ":" : "") + dos(m) + ":" + dos(seg);
    };
    const pintar = () => { reloj.textContent = formato(Math.floor((Date.now() - inicio) / 1000)); };
    const revisar = () => {
      const grabando = badge.classList.contains("on");
      if (grabando && inicio === null) {
        inicio = Date.now(); pintar(); intervalo = setInterval(pintar, 500); reloj.classList.add("on");
      } else if (!grabando && inicio !== null) {
        clearInterval(intervalo); inicio = null; reloj.classList.remove("on");
      }
    };
    new MutationObserver(revisar).observe(badge, { attributes: true, attributeFilter: ["class"] });
    revisar();
  }
})();
