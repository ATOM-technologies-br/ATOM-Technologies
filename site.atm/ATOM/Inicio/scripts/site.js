(() => {
  const currentYear = String(new Date().getFullYear());
  document.querySelectorAll("[data-current-year]").forEach(node => {
    node.textContent = currentYear;
  });
  const legacyYear = document.getElementById("current-year");
  if (legacyYear) legacyYear.textContent = currentYear;

  const art = document.querySelector(".hero-art");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (!art || reduceMotion || !finePointer) return;

  art.addEventListener("pointermove", event => {
    const bounds = art.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / bounds.width - 0.5;
    const y = (event.clientY - bounds.top) / bounds.height - 0.5;
    art.style.setProperty("--pointer-x", `${x * 5}deg`);
    art.style.setProperty("--pointer-y", `${y * 5}deg`);
  });
  art.addEventListener("pointerleave", () => {
    art.style.setProperty("--pointer-x", "0deg");
    art.style.setProperty("--pointer-y", "0deg");
  });
})();