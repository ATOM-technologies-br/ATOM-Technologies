const adminNotice = document.getElementById("notice");
const requestStatuses = ["Recebida", "Em análise", "Planejamento", "Em desenvolvimento", "Em revisão", "Concluída"];
const securityEventLabels = {
    account_created: "Conta criada",
    admin_role_assigned: "Perfil administrativo atribuído",
    admin_role_revoked: "Perfil administrativo removido",
    login_failed: "Falha de login",
    login_success: "Login realizado",
    admin_mfa_sent: "Código administrativo enviado",
    admin_mfa_email_failed: "Falha no envio do código",
    admin_mfa_failed: "Código administrativo incorreto",
    admin_mfa_rejected: "Acesso administrativo recusado",
    admin_login_success: "Login administrativo realizado"
};

async function adminRequest(url, options = {}) {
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

async function adminCsrfToken() {
    const result = await adminRequest("/api/csrf");
    return result.csrf;
}

function showAdminNotice(message, type) {
    adminNotice.textContent = message;
    adminNotice.className = `notice ${type}`;
    adminNotice.style.display = "block";
}

function addCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value == null || value === "" ? "—" : String(value);
    row.appendChild(cell);
    return cell;
}

function formatEventDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("pt-BR");
}

async function updateRequestStatus(item, status, select) {
    select.disabled = true;
    try {
        const csrf = await adminCsrfToken();
        await adminRequest(`/api/admin/requests/${encodeURIComponent(item.id)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
            body: JSON.stringify({ status })
        });
        item.status = status;
        showAdminNotice(`Solicitação ${item.id} atualizada.`, "success");
    } catch (error) {
        select.value = item.status;
        showAdminNotice(error.message, "error");
    } finally {
        select.disabled = false;
    }
}

async function loadAdminOverview() {
    const data = await adminRequest("/api/admin/overview");
    document.getElementById("clients").textContent = data.total_clients;
    document.getElementById("requests-count").textContent = data.total_requests;
    document.getElementById("active").textContent = data.active_projects;
    document.getElementById("completed").textContent = data.completed_projects;

    const usersBody = document.getElementById("users-rows");
    usersBody.replaceChildren();
    data.users.forEach(user => {
        const row = usersBody.insertRow();
        [user.id, user.name, user.email, user.role, user.email_verified ? "Sim" : "Não"]
            .forEach(value => addCell(row, value));
    });

    const requestsBody = document.getElementById("request-rows");
    requestsBody.replaceChildren();
    data.requests.forEach(item => {
        const row = requestsBody.insertRow();
        addCell(row, item.id);
        addCell(row, item.project_name);
        addCell(row, item.user_id);

        const statusCell = addCell(row, "");
        const statusSelect = document.createElement("select");
        statusSelect.setAttribute("aria-label", `Status da solicitação ${item.id}`);
        requestStatuses.forEach(status => {
            const option = document.createElement("option");
            option.value = status;
            option.textContent = status;
            statusSelect.appendChild(option);
        });
        statusSelect.value = item.status;
        statusCell.appendChild(statusSelect);
        statusSelect.addEventListener("change", () => {
            updateRequestStatus(item, statusSelect.value, statusSelect);
        });
        addCell(row, formatEventDate(item.created_at));
    });

    const securityBody = document.getElementById("security-rows");
    securityBody.replaceChildren();
    data.security_events.forEach(item => {
        const row = securityBody.insertRow();
        addCell(row, formatEventDate(item.created_at));
        addCell(row, securityEventLabels[item.event_type] || "Atividade de autenticação");
        addCell(row, item.email);
    });
}

document.getElementById("project-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    try {
        const csrf = await adminCsrfToken();
        await adminRequest("/api/admin/projects", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
            body: JSON.stringify({
                ...values,
                user_id: Number(values.user_id),
                request_id: values.request_id || ""
            })
        });
        form.reset();
        showAdminNotice("Projeto criado.", "success");
        await loadAdminOverview();
    } catch (error) {
        showAdminNotice(error.message, "error");
    }
});

document.getElementById("logout").addEventListener("click", async () => {
    try {
        const csrf = await adminCsrfToken();
        await adminRequest("/api/auth/logout", {
            method: "POST",
            headers: { "X-CSRF-Token": csrf }
        });
        location.href = "auth.html";
    } catch (error) {
        showAdminNotice(error.message, "error");
    }
});

loadAdminOverview().catch(error => {
    showAdminNotice(error.message, "error");
});
