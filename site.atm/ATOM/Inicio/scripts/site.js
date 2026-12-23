(() => {
  const currentYear = String(new Date().getFullYear());
  document.querySelectorAll("[data-current-year]").forEach(node => node.textContent = currentYear);
  const legacyYear = document.getElementById("current-year");
  if (legacyYear) legacyYear.textContent = currentYear;

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const introTemplate = document.getElementById("atom-brand-intro");
  const body = document.body;
  const brand = document.querySelector(".atom-brand");
  const brandImage = brand?.querySelector("img");
  const brandText = brand?.querySelector(":scope > span");
  let activeIntro = null;
  let hiddenAt = 0;
  let introRunning = false;

  const typeBrand = () => {
    if (!brandText) return;
    const textNode = [...brandText.childNodes].find(n => n.nodeType === Node.TEXT_NODE);
    if (!textNode) return;
    textNode.nodeValue = "";
    brandText.style.opacity = "1";
    let i = 0;
    const type = () => {
      if (i < 4) { textNode.nodeValue += "ATOM"[i++]; setTimeout(type, 105); }
    };
    type();
  };

  const runIntro = () => {
    if (!introTemplate || !brandImage || reduceMotion || introRunning) return;
    introRunning = true;
    const intro = introTemplate.cloneNode(true);
    intro.removeAttribute("id");
    intro.classList.remove("is-leaving");
    const mark = intro.querySelector(".intro-wordmark");
    const image = intro.querySelector("img");
    if (!mark || !image) { introRunning = false; return; }
    image.style.animation = "none";
    image.style.transform = "rotate(0deg)";
    document.body.appendChild(intro);
    activeIntro = intro;
    body.classList.add("is-intro-pending");
    body.classList.remove("is-intro-complete");
    brandImage.style.opacity = "0";
    if (brandText) brandText.style.opacity = "0";
    void image.offsetWidth;
    image.style.animation = "";
    // A full, fluid three-second rotation, then the mark travels into the header.
    window.setTimeout(() => {
      if (!intro.isConnected) return;
      const from = mark.getBoundingClientRect();
      const to = brandImage.getBoundingClientRect();
      const dx = to.left + to.width / 2 - (from.left + from.width / 2);
      const dy = to.top + to.height / 2 - (from.top + from.height / 2);
      mark.style.transition = "transform 1.25s cubic-bezier(.22,1,.36,1)";
      mark.style.transform = `translate3d(${dx}px,${dy}px,0) scale(.27)`;
      window.setTimeout(() => {
        intro.classList.add("is-leaving");
        body.classList.remove("is-intro-pending");
        body.classList.add("is-intro-complete");
        brandImage.style.opacity = "1";
        typeBrand();
        window.setTimeout(() => {
          intro.remove();
          if (activeIntro === intro) activeIntro = null;
          introRunning = false;
        }, 850);
      }, 1250);
    }, 3000);
  };

  // Play on every fresh page entry/reload. A short tab switch is ignored;
  // returning from a genuinely backgrounded window/app replays the intro.
  if (introTemplate && !reduceMotion) runIntro();
  else {
    introTemplate?.remove();
    body.classList.remove("is-intro-pending");
    if (brandImage) brandImage.style.opacity = "1";
    if (brandText) brandText.style.opacity = "1";
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      hiddenAt = Date.now();
      return;
    }
    if (document.visibilityState === "visible" && hiddenAt && Date.now() - hiddenAt >= 1500) {
      hiddenAt = 0;
      if (activeIntro) {
        activeIntro.remove();
        activeIntro = null;
        introRunning = false;
        body.classList.remove("is-intro-pending");
        body.classList.add("is-intro-complete");
        if (brandImage) brandImage.style.opacity = "1";
        if (brandText) brandText.style.opacity = "1";
      }
      runIntro();
    }
  });

  const art = document.querySelector(".hero-art");
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (art && !reduceMotion && finePointer) {
    art.addEventListener("pointermove", event => {
      const bounds = art.getBoundingClientRect();
      const x = (event.clientX - bounds.left) / bounds.width - .5;
      const y = (event.clientY - bounds.top) / bounds.height - .5;
      art.style.setProperty("--pointer-x", `${x * 5}deg`);
      art.style.setProperty("--pointer-y", `${y * 5}deg`);
    });
    art.addEventListener("pointerleave", () => { art.style.setProperty("--pointer-x", "0deg"); art.style.setProperty("--pointer-y", "0deg"); });
  }

  const pageNodes = [...document.querySelectorAll("main h1, main h2, main .divtxtws article, main .standard-grid article, main .divCards .card, main .ws-diferenciais, main .processo-3d, main .standard-form, main .sobreN2, main .divname p")];
  pageNodes.forEach((node,index) => {
    if (!node.hasAttribute("data-page-reveal")) node.setAttribute("data-page-reveal", index%3===1 ? "left" : index%3===2 ? "right" : "up");
    node.style.setProperty("--reveal-delay", String((index%3)*85)+"ms");
  });
  if (pageNodes.length && "IntersectionObserver" in window) {
    const pageObserver = new IntersectionObserver(entries => entries.forEach(entry => {
      if (entry.isIntersecting) { entry.target.classList.add("is-in"); pageObserver.unobserve(entry.target); }
    }), {threshold:.12,rootMargin:"0px 0px -5% 0px"});
    pageNodes.forEach(node => pageObserver.observe(node));
  } else pageNodes.forEach(node => node.classList.add("is-in"));

  const stage = document.querySelector(".paper-stage");
  if (stage) {
    const notes = [
      {theme:"blue",kicker:"WEB EXPERIENCE / CONCEPT 01",title:"Não criamos<br>apenas páginas.<br><em>Criamos presença.</em>",description:"Uma boa experiência digital começa antes da primeira linha de código: começa em entender o que precisa ser sentido.",foot:"DESIGN WITH INTENTION"},
      {theme:"sand",kicker:"CREATIVE DIRECTION / CONCEPT 02",title:"Estratégia<br>que encontra<br><em>uma forma.</em>",description:"Cada escolha visual tem uma função. Tipografia, ritmo, imagem e interação trabalham juntos para contar uma história.",foot:"FORM FOLLOWS PURPOSE"},
      {theme:"lavender",kicker:"DEVELOPMENT / CONCEPT 03",title:"Do primeiro<br>esboço ao<br><em>mundo real.</em>",description:"Código transforma intenção em experiência: rápida, acessível, responsiva e construída para funcionar de verdade.",foot:"BUILT TO WORK / BUILT TO LAST"}
    ];
    const title=stage.querySelector("[data-paper-title]"), kicker=stage.querySelector("[data-paper-kicker]"), desc=stage.querySelector("[data-paper-description]"), foot=stage.querySelector("[data-paper-foot]"), count=stage.querySelector("[data-paper-count]");
    const dots=[...document.querySelectorAll("[data-paper-go]")];
    let active=0, timer=0, startX=0, deltaX=0;
    const render = index => {
      active=(index+notes.length)%notes.length;
      const n=notes[active];
      stage.classList.add("is-changing");
      setTimeout(() => {
        stage.closest(".atom-paper-studio").dataset.paperTheme=n.theme;
        title.innerHTML=n.title; kicker.textContent=n.kicker; desc.textContent=n.description; foot.textContent=n.foot;
        count.textContent=String(active+1).padStart(2,"0")+" / 03";
        dots.forEach((d,i)=>d.classList.toggle("is-active",i===active));
        stage.classList.remove("is-changing");
      }, reduceMotion?0:220);
    };
    const stop=()=>clearInterval(timer);
    const start=()=>{stop();if(!reduceMotion&&!stage.matches(":hover,:focus-within"))timer=setInterval(()=>render(active+1),5000)};
    stage.addEventListener("pointerdown",e=>{startX=e.clientX;deltaX=0;stage.classList.add("is-dragging");stop()});
    stage.addEventListener("pointermove",e=>{if(stage.classList.contains("is-dragging"))deltaX=e.clientX-startX});
    const endDrag=()=>{if(!stage.classList.contains("is-dragging"))return;stage.classList.remove("is-dragging");if(Math.abs(deltaX)>45)render(active+(deltaX<0?1:-1));start()};
    stage.addEventListener("pointerup",endDrag);stage.addEventListener("pointercancel",endDrag);
    stage.addEventListener("mouseenter",stop);stage.addEventListener("mouseleave",start);
    stage.addEventListener("focusin",stop);stage.addEventListener("focusout",start);
    dots.forEach(d=>d.addEventListener("click",()=>{render(Number(d.dataset.paperGo));start()}));
    document.querySelector("[data-paper-prev]")?.addEventListener("click",()=>{render(active-1);start()});
    document.querySelector("[data-paper-next]")?.addEventListener("click",()=>{render(active+1);start()});
    stage.addEventListener("keydown",e=>{if(e.key==="ArrowRight"){render(active+1);start()}if(e.key==="ArrowLeft"){render(active-1);start()}});
    start();
  }
})();