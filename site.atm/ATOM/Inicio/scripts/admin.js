const adminNotice = document.getElementById("notice");
const requestStatuses = ["Recebida", "Em análise", "Planejamento", "Em desenvolvimento", "Em revisão", "Concluída"];

async function adminRequest(url, options = {}) {
    const response = await fetch(url, options);
    let result;
    try {
        result = await response.json();
    } catch {
        throw new Error("O servidor retornou uma resposta inválida.");
    }
    if (!response.ok) throw new Error(result.error || "Não foi possível concluir a operação.");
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
        addCell(row, "");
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
