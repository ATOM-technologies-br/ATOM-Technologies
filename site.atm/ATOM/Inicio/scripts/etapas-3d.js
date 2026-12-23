(() => {
    const stages = [
        {
            title: "Entendimento da ideia",
            label: "DESCOBRIR",
            label: "DESCOBRIR",
            description: "Alinhamos necessidades, objetivos e expectativas para compreender o que o site precisa alcançar."
        },
        {
            title: "Planejamento",
            label: "PLANEJAR",
            label: "PLANEJAR",
            description: "Organizamos conteúdo, estrutura e funcionalidades antes de iniciar o desenvolvimento."
        },
        {
            title: "Design e desenvolvimento",
            label: "CONSTRUIR",
            label: "CONSTRUIR",
            description: "Desenhamos a interface e desenvolvemos uma experiência responsiva para diferentes telas."
        },
        {
            title: "Testes e aperfeiçoamento",
            label: "VALIDAR",
            label: "VALIDAR",
            description: "Verificamos o funcionamento, corrigimos problemas e refinamos os detalhes do projeto."
        },
        {
            title: "Entrega",
            label: "ENTREGAR",
            label: "ENTREGAR",
            description: "Preparamos a versão final do site e orientamos os próximos passos para sua publicação."
        }
    ];

    const scene = document.getElementById("processo-3d");
    const panel = document.getElementById("etapa-painel");
    const tabs = document.getElementById("etapas-lista");
    const title = document.getElementById("etapa-titulo");
    const description = document.getElementById("etapa-descricao");
    const badge = document.getElementById("etapa-selo");
    const counter = document.getElementById("etapa-contador");
    const previous = document.getElementById("etapa-anterior");
    const next = document.getElementById("etapa-proxima");
    let activeIndex = 0;
    let pointerStart = null;
    let animationTimer;

    stages.forEach((stage, index) => {
        const tab = document.createElement("button");
        tab.className = "etapa-tab";
        tab.type = "button";
        tab.id = `etapa-tab-${index + 1}`;
        tab.setAttribute("role", "tab");
        tab.setAttribute("aria-controls", "etapa-painel");
        tab.textContent = `0${index + 1}`;
        tab.setAttribute("data-label", stage.label);
        tab.setAttribute("aria-label", `Etapa ${index + 1}: ${stage.label.toLowerCase()}`);
        tab.setAttribute("data-label", stage.label);
        tab.setAttribute("aria-label", `Etapa ${index + 1}: ${stage.label.toLowerCase()}`);
        tab.addEventListener("click", () => selectStage(index));
        tabs.appendChild(tab);
    });

    const stageTabs = Array.from(tabs.querySelectorAll('[role="tab"]'));

    function selectStage(index) {
        activeIndex = (index + stages.length) % stages.length;
        const stage = stages[activeIndex];
        title.textContent = stage.title;
        description.textContent = stage.description;
        badge.textContent = `ETAPA 0${activeIndex + 1}`;
        counter.textContent = `Etapa ${activeIndex + 1} de ${stages.length}`;
        panel.setAttribute("aria-labelledby", stageTabs[activeIndex].id);
        panel.setAttribute("data-number", `0${activeIndex + 1}`);
        panel.setAttribute("data-number", `0${activeIndex + 1}`);

        stageTabs.forEach((tab, tabIndex) => {
            const isSelected = tabIndex === activeIndex;
            tab.setAttribute("aria-selected", String(isSelected));
            tab.tabIndex = isSelected ? 0 : -1;
        });

        panel.classList.remove("is-changing");
        window.requestAnimationFrame(() => {
            panel.classList.add("is-changing");
            window.clearTimeout(animationTimer);
            animationTimer = window.setTimeout(() => panel.classList.remove("is-changing"), 380);
        });
    }

    previous.addEventListener("click", () => selectStage(activeIndex - 1));
    next.addEventListener("click", () => selectStage(activeIndex + 1));

    tabs.addEventListener("keydown", event => {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        event.preventDefault();
        const direction = event.key === "ArrowRight" ? 1 : -1;
        const nextIndex = (activeIndex + direction + stages.length) % stages.length;
        selectStage(nextIndex);
        stageTabs[nextIndex].focus();
    });

    panel.addEventListener("pointermove", event => {
        if (event.pointerType !== "mouse" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        const bounds = panel.getBoundingClientRect();
        const x = (event.clientX - bounds.left) / bounds.width - .5;
        const y = (event.clientY - bounds.top) / bounds.height - .5;
        panel.style.setProperty("--tilt-x", `${-y * 5}deg`);
        panel.style.setProperty("--tilt-y", `${x * 6}deg`);
    });

    panel.addEventListener("pointerleave", () => {
        panel.style.setProperty("--tilt-x", "0deg");
        panel.style.setProperty("--tilt-y", "0deg");
    });

    panel.addEventListener("pointerdown", event => {
        if (event.pointerType === "touch") pointerStart = event.clientX;
    });

    panel.addEventListener("pointerup", event => {
        if (pointerStart === null) return;
        const delta = event.clientX - pointerStart;
        pointerStart = null;
        if (Math.abs(delta) > 45) selectStage(activeIndex + (delta < 0 ? 1 : -1));
    });

    panel.addEventListener("pointercancel", () => {
        pointerStart = null;
    });

    selectStage(0);
})();
