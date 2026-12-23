(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const home = document.body.classList.contains("atom-home");

    if (home) {
        if (reduceMotion || !("IntersectionObserver" in window)) return;

        const sections = document.querySelectorAll(
            ".atom-manifesto, .atom-fields, .atom-web-feature, .atom-projects, .atom-contact"
        );

        const observer = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (!entry.isIntersecting) return;
                entry.target.classList.add("is-visible");
                observer.unobserve(entry.target);
            });
        }, { threshold: 0.14, rootMargin: "0px 0px -5% 0px" });

        sections.forEach(section => {
            section.classList.add("section-reveal");
            observer.observe(section);
        });
        return;
    }

    const revealElements = document.querySelectorAll(
        "main h1, main h2, main h3, main p, " +
        ".section1 h1, .section1 h2, .section1 h3, " +
        ".sobreNos h2, .sobreNos p, .sobreNos .card, " +
        ".section3 h1, .section3 h2, .section3 h3, .section3 p, " +
        ".section3 .standard-link, main .etapa-painel, main .etapas-controles"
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
            element.style.removeProperty("--reveal-delay");
            observer.observe(element);
        });
    }
})();