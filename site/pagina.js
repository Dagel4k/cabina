// Copiar los comandos de instalación. Sin permiso del portapapeles, el botón no hace nada y el texto sigue a la vista.
const copiado = document.documentElement.lang === "es" ? ["Copiado", "Copiar"] : ["Copied", "Copy"];
document.querySelectorAll(".copiar").forEach((boton) => {
  boton.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(boton.dataset.copiar);
      boton.textContent = copiado[0];
      setTimeout(() => (boton.textContent = copiado[1]), 1800);
    } catch (_) {}
  });
});
// La cinta se mueve con SMIL; con «reducir movimiento» se detiene.
if (matchMedia("(prefers-reduced-motion: reduce)").matches) document.querySelector(".cinta svg")?.pauseAnimations();
