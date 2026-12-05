const contactForm = document.getElementById("contact-form");
const contactNotice = document.getElementById("notice");

contactForm.addEventListener("submit", async event => {
    event.preventDefault();
    const submitButton = contactForm.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    contactNotice.className = "standard-notice";
    contactNotice.textContent = "";

    try {
        const response = await fetch("/api/contact", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.fromEntries(new FormData(contactForm)))
        });
        try {
            await response.json();
        } catch {
            throw new Error(window.atomApiErrorMessage("/api/contact", response.status, true));
        }
        if (!response.ok) throw new Error(window.atomApiErrorMessage("/api/contact", response.status));

        contactForm.reset();
        contactNotice.classList.add("success");
        contactNotice.textContent = "Mensagem enviada. A equipe ATOM entrará em contato.";
        contactNotice.style.display = "block";
    } catch (error) {
        contactNotice.classList.add("error");
        contactNotice.textContent = error instanceof TypeError
            ? window.atomApiErrorMessage("/api/contact", 0)
            : error.message;
        contactNotice.style.display = "block";
    } finally {
        submitButton.disabled = false;
    }
});
