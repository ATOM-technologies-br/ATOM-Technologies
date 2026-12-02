const menuToggle = document.querySelector("[data-menu-toggle]");
const mainNavigation = document.getElementById("main-nav");

if (menuToggle && mainNavigation) {
    const closeMenu = () => {
        mainNavigation.classList.remove("open");
        menuToggle.setAttribute("aria-expanded", "false");
    };

    menuToggle.addEventListener("click", () => {
        const isOpen = mainNavigation.classList.toggle("open");
        menuToggle.setAttribute("aria-expanded", String(isOpen));
    });

    mainNavigation.addEventListener("click", event => {
        if (event.target.closest("a")) closeMenu();
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape") closeMenu();
    });
}
