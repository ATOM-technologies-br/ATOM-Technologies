const dashboardNotice = document.getElementById("notice");

async function dashboardRequest(url, options = {}) {
    let response;
    try {
        response = await fetch(url, options);
    } catch {
        throw new Error(window.atomApiErrorMessage(url, 0));
    }
    let result;
    try {
        result = await response.json();
    } catch {
        throw new Error(window.atomApiErrorMessage(url, response.status, true));
    }
    if (!response.ok) throw new Error(window.atomApiErrorMessage(url, response.status));
    return result;
}

async function dashboardCsrfToken() {
    const result = await dashboardRequest("/api/csrf");
    return result.csrf;
}

function showDashboardNotice(message, type) {
    dashboardNotice.textContent = message;
    dashboardNotice.className = `notice ${type}`;
    dashboardNotice.style.display = "block";
}

function appendCells(row, values) {
    values.forEach(value => {
        const cell = document.createElement("td");
        cell.textContent = value == null || value === "" ? "—" : String(value);
        row.appendChild(cell);
    });
}

function formatDate(value) {
    if (!value) return "—";
    if (window.atomFormatDate) return window.atomFormatDate(value);
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString("pt-BR");
}

async function loadDashboard() {
    const data = await dashboardRequest("/api/me");
    document.getElementById("welcome").textContent = `Olá, ${data.user.name}`;
    document.getElementById("request-count").textContent = data.requests.length;
    document.getElementById("project-count").textContent = data.projects.length;
    document.getElementById("verified").textContent = data.user.email_verified ? "Verificada" : "Pendente";

    const profileForm = document.getElementById("profile-form");
    profileForm.elements.name.value = data.user.name;
    profileForm.elements.email.value = data.user.email;

    const requestsBody = document.getElementById("request-rows");
    requestsBody.replaceChildren();
    if (!data.requests.length) {
        const row = requestsBody.insertRow();
        const cell = row.insertCell();
        cell.colSpan = 4;
        cell.textContent = "Nenhuma solicitação enviada.";
    } else {
        data.requests.forEach(item => {
            const row = requestsBody.insertRow();
            appendCells(row, [item.id, item.project_name, item.site_type, item.status]);
        });
    }

    const projectsBody = document.getElementById("project-rows");
    projectsBody.replaceChildren();
    if (!data.projects.length) {
        const row = projectsBody.insertRow();
        const cell = row.insertCell();
        cell.colSpan = 3;
        cell.textContent = "Nenhum projeto criado.";
    } else {
        data.projects.forEach(project => {
            const row = projectsBody.insertRow();
            appendCells(row, [project.name, project.status, formatDate(project.updated_at)]);
        });
    }
}

document.getElementById("profile-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const csrf = await dashboardCsrfToken();
        await dashboardRequest("/api/profile", {
            method: "PUT",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
            body: JSON.stringify({ name: new FormData(event.currentTarget).get("name") })
        });
        showDashboardNotice("Nome atualizado.", "success");
        await loadDashboard();
    } catch (error) {
        showDashboardNotice(error.message, "error");
    }
});

document.getElementById("request-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.currentTarget;
    try {
        const csrf = await dashboardCsrfToken();
        await dashboardRequest("/api/requests", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
            body: JSON.stringify(Object.fromEntries(new FormData(form)))
        });
        form.reset();
        showDashboardNotice("Solicitação enviada.", "success");
        await loadDashboard();
    } catch (error) {
        showDashboardNotice(error.message, "error");
    }
});

document.getElementById("logout").addEventListener("click", async () => {
    try {
        const csrf = await dashboardCsrfToken();
        await dashboardRequest("/api/auth/logout", {
            method: "POST",
            headers: { "X-CSRF-Token": csrf }
        });
        location.href = "auth.html";
    } catch (error) {
        showDashboardNotice(error.message, "error");
    }
});

loadDashboard().catch(error => {
    if (error.message === "Sua sessão expirou. Entre novamente.") {
        location.href = "auth.html";
        return;
    }
    showDashboardNotice(error.message, "error");
});
