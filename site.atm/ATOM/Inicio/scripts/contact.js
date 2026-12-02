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
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Não foi possível enviar a mensagem.");

        contactForm.reset();
        contactNotice.classList.add("success");
        contactNotice.textContent = "Mensagem enviada. A equipe ATOM entrará em contato.";
        contactNotice.style.display = "block";
    } catch (error) {
        contactNotice.classList.add("error");
        contactNotice.textContent = error.message || "Não foi possível conectar ao servidor.";
        contactNotice.style.display = "block";
    } finally {
        submitButton.disabled = false;
    }
});
