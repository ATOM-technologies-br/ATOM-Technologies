(() => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const home = document.body.classList.contains("atom-home");

  if (home) {
    const intro = document.getElementById("atom-brand-intro");
    const mark = intro?.querySelector(".intro-wordmark");
    const target = document.querySelector(".atom-site-header .atom-brand img");
    const caption = intro?.querySelector(".intro-caption");
    const reduceIntro = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (intro && mark && target && !reduceIntro) {
      const start = mark.getBoundingClientRect();
      const end = target.getBoundingClientRect();
      const dx = end.left + end.width / 2 - (start.left + start.width / 2);
      const dy = end.top + end.height / 2 - (start.top + start.height / 2);
      const scale = Math.min(end.width / start.width, end.height / start.height);
      caption?.animate([{opacity:0,transform:"translateY(8px)"},{opacity:1,transform:"translateY(0)",offset:.35},{opacity:0,transform:"translateY(-5px)"}],{duration:1050,easing:"cubic-bezier(.22,1,.36,1)"});
      mark.animate([{transform:"translate(0,0) scale(1)",opacity:1},{transform:`translate(${dx}px,${dy}px) scale(${scale})`,opacity:.96}],{duration:1250,delay:350,easing:"cubic-bezier(.22,1,.36,1)",fill:"forwards"}).finished.then(()=>{
        document.body.classList.remove("is-intro-pending");
        document.body.classList.add("is-intro-complete");
        intro.remove();
      }).catch(()=>{intro.remove();document.body.classList.remove("is-intro-pending");document.body.classList.add("is-intro-complete");});
    } else {
      intro?.remove();
      document.body.classList.remove("is-intro-pending");
      document.body.classList.add("is-intro-complete");
    }
  }

  if (home) {
    const reveal = document.querySelectorAll("[data-reveal]");
    if (reduceMotion || !("IntersectionObserver" in window)) {
      reveal.forEach(el => el.classList.add("is-revealed"));
    } else {
      const io = new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-revealed");
          io.unobserve(entry.target);
        });
      }, { threshold: 0.18, rootMargin: "0px 0px -7% 0px" });
      reveal.forEach((el, i) => {
        el.style.transitionDelay = (Math.min(i % 3, 2) * 90) + "ms";
        io.observe(el);
      });
    }

    const rail = document.querySelector("[data-drag-rail]");
    if (rail) {
      const wrap = rail.closest(".universe-rail-wrap");
      const prev = wrap.querySelector("[data-rail-prev]");
      const next = wrap.querySelector("[data-rail-next]");
      const progress = wrap.querySelector(".rail-progress span");
      let down = false, startX = 0, startScroll = 0, dragged = false;
      const update = () => {
        const max = rail.scrollWidth - rail.clientWidth;
        progress.style.width = (max > 0 ? Math.max(12, rail.scrollLeft / max * 70 + 30) : 100) + "%";
        prev.disabled = rail.scrollLeft <= 2;
        next.disabled = rail.scrollLeft >= max - 2;
      };
      prev.addEventListener("click", () => rail.scrollBy({ left: -rail.clientWidth * .78, behavior: "smooth" }));
      next.addEventListener("click", () => rail.scrollBy({ left: rail.clientWidth * .78, behavior: "smooth" }));
      rail.addEventListener("scroll", update, { passive: true });
      rail.addEventListener("pointerdown", e => {
        if (e.pointerType === "mouse" && e.button !== 0) return;
        down = true;
        dragged = false;
        startX = e.clientX;
        startScroll = rail.scrollLeft;
        rail.classList.add("is-dragging");
        rail.setPointerCapture?.(e.pointerId);
      });
      rail.addEventListener("pointermove", e => {
        if (!down) return;
        const dx = e.clientX - startX;
        if (Math.abs(dx) > 5) dragged = true;
        if (dragged) rail.scrollLeft = startScroll - dx;
      });
      const endDrag = () => { down = false; rail.classList.remove("is-dragging"); };
      rail.addEventListener("pointerup", endDrag);
      rail.addEventListener("pointercancel", endDrag);
      rail.addEventListener("click", e => {
        if (dragged) { e.preventDefault(); e.stopPropagation(); }
      }, true);
      update();
    }

    if (!reduceMotion && window.matchMedia("(hover:hover) and (pointer:fine)").matches) {
      document.querySelectorAll(".universe-card").forEach(card => {
        card.addEventListener("pointermove", e => {
          if (card.closest(".universe-rail")?.classList.contains("is-dragging")) return;
          const r = card.getBoundingClientRect();
          const x = (e.clientX - r.left) / r.width - .5;
          const y = (e.clientY - r.top) / r.height - .5;
          card.style.transform = "perspective(1100px) rotateY(" + (x * 3.2) + "deg) rotateX(" + (-y * 2.4) + "deg) translateY(-3px)";
        });
        card.addEventListener("pointerleave", () => { card.style.transform = ""; });
      });
    }

    let ticking = false;
    const parallax = () => {
      if (ticking || reduceMotion) return;
      ticking = true;
      requestAnimationFrame(() => {
        document.querySelectorAll(".statement-image img,.web-visual img,.lab-image img").forEach(img => {
          const r = img.parentElement.getBoundingClientRect();
          if (r.bottom < 0 || r.top > innerHeight) return;
          const p = (innerHeight - r.top) / (innerHeight + r.height);
          img.style.transform = "translateY(" + ((p - .5) * -22) + "px) scale(1.045)";
        });
        ticking = false;
      });
    };
    addEventListener("scroll", parallax, { passive: true });
    parallax();
    return;
  }

  const revealElements = document.querySelectorAll(
    "main h1, main h2, main h3, main p, .section1 h1, .section1 h2, .section1 h3, .sobreNos h2, .sobreNos p, .sobreNos .card, .section3 h1, .section3 h2, .section3 h3, .section3 p, .section3 .standard-link, main .etapa-painel, main .etapas-controles"
  );
  if (!reduceMotion && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("active");
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.12 });
    revealElements.forEach(element => {
      element.classList.add("reveal");
      observer.observe(element);
    });
  }
})();