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
  if (art && !reduceMotion && finePointer) {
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
  }

  // Varied scroll reveals across the inner ATOM pages.
  const pageNodes = [...document.querySelectorAll("main h1, main h2, main .divtxtws article, main .standard-grid article, main .divCards .card, main .ws-diferenciais, main .processo-3d, main .standard-form, main .sobreN2, main .divname p")];
  pageNodes.forEach((node,index)=>{
    if(!node.hasAttribute("data-page-reveal")) node.setAttribute("data-page-reveal",index%3===1?"left":index%3===2?"right":"up");
    node.style.setProperty("--reveal-delay",String((index%3)*85)+"ms");
  });
  if(pageNodes.length && "IntersectionObserver" in window){
    const pageObserver=new IntersectionObserver(entries=>{
      entries.forEach(entry=>{if(entry.isIntersecting){entry.target.classList.add("is-in");pageObserver.unobserve(entry.target)}});
    },{threshold:.12,rootMargin:"0px 0px -5% 0px"});
    pageNodes.forEach(node=>pageObserver.observe(node));
  }else pageNodes.forEach(node=>node.classList.add("is-in"));

})();