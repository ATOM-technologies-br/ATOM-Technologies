const revealElements = document.querySelectorAll(
    "main h1, main h2, main h3, main p, " +
    ".section1 h1, .section1 h2, .section1 h3, " +
    ".sobreNos h2, .sobreNos p, .sobreNos .card, " +
    ".section3 h1, .section3 h2, .section3 h3, .section3 p, " +
    ".section3 .standard-link, main .etapa-painel, main .etapas-controles"
);
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

if (!reduceMotion && "IntersectionObserver" in window) {
    const revealObserver = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add("active");
                revealObserver.unobserve(entry.target);
            }
        });
    }, { threshold: 0.12 });

    revealElements.forEach((element, index) => {
        element.classList.add("reveal");
        element.style.setProperty("--reveal-delay", `${(index % 4) * 80}ms`);
        revealObserver.observe(element);
    });
}