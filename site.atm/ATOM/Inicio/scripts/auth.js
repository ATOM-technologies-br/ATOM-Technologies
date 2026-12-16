const authTabs = Array.from(document.querySelectorAll(".auth-tabs [data-tab]"));
const authViews = Array.from(document.querySelectorAll(".auth-view"));
const authNotice = document.getElementById("notice");
let pendingChallengeId = "";
let csrfToken = "";

function showNotice(message, type) {
    authNotice.textContent = message;
    authNotice.className = `notice ${type}`;
    authNotice.style.display = "block";
}

function setActiveTab(tabId) {
    document.querySelectorAll("[data-oauth-provider]").forEach(button => {
    button.addEventListener("click", async () => {
        const provider = button.dataset.oauthProvider;
        const originalLabel = button.querySelector("span").textContent;
        button.disabled = true;
        button.querySelector("span").textContent = "Conectando…";
        try {
            const response = await fetch(`/api/auth/oauth?provider=${encodeURIComponent(provider)}`, {
                credentials: "same-origin",
                cache: "no-store"
            });
            const result = await response.json();
            if (!response.ok || !result.url) {
                throw new Error(result.error || "Não foi possível iniciar o acesso social.");
            }
            location.assign(result.url);
        } catch (error) {
            showNotice(error.message, "error");
            button.disabled = false;
            button.querySelector("span").textContent = originalLabel;
        }
    });
});

authTabs.forEach(tab => {
        const active = tab.dataset.tab === tabId;
        tab.classList.toggle("active", active);
        tab.setAttribute("aria-selected", String(active));
    });
    authViews.forEach(view => {
        const active = view.id === tabId;
        view.classList.toggle("active", active);
        view.hidden = !active;
    });
    authNotice.style.display = "none";
}

async function getCsrfToken() {
    if (csrfToken) return csrfToken;
    let response;
    try {
        response = await fetch("/api/csrf", { credentials: "same-origin", cache: "no-store" });
    } catch {
        throw new Error(window.atomApiErrorMessage("/api/csrf", 0));
    }
    if (!response.ok) throw new Error(window.atomApiErrorMessage("/api/csrf", response.status));
    const result = await response.json();
    csrfToken = result.csrf;
    return csrfToken;
}

async function postAuth(url, body) {
    let response;
    try {
        response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": await getCsrfToken()
            },
            body: JSON.stringify(body)
        });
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

function bindPasswordToggles(root = document) {
    root.querySelectorAll("[data-password-toggle]").forEach(toggle => {
        if (toggle.dataset.bound === "true") return;
        toggle.dataset.bound = "true";
        toggle.addEventListener("click", () => {
            const input = document.getElementById(toggle.getAttribute("aria-controls"));
            const visible = input.type === "password";
            input.type = visible ? "text" : "password";
            toggle.setAttribute("aria-pressed", String(visible));
            toggle.setAttribute("aria-label", visible ? "Ocultar senha" : "Mostrar senha");
            input.focus();
        });
    });
}

function showResetForm() {
    document.querySelector(".auth-tabs").hidden = true;
    authViews.forEach(view => {
        view.classList.remove("active");
        view.hidden = true;
    });
    const resetView = document.createElement("section");
    resetView.className = "auth-view active";
    resetView.innerHTML = `
        <form id="reset-form">
            <div class="field">
                <label for="reset-password">Nova senha (mínimo 12 caracteres)</label>
                <div class="password-input">
                    <input id="reset-password" name="password" type="password" minlength="12" maxlength="72" autocomplete="new-password" required>
                    <button class="password-toggle" type="button" data-password-toggle aria-label="Mostrar senha" aria-controls="reset-password" aria-pressed="false">
                        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                            <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"></path>
                            <circle cx="12" cy="12" r="3"></circle>
                            <path class="eye-slash" d="m3 3 18 18"></path>
                        </svg>
                    </button>
                </div>
            </div>
            <button class="btn btn-primary" type="submit">Redefinir senha</button>
        </form>`;
    document.querySelector(".auth-box").appendChild(resetView);
    bindPasswordToggles(resetView);

    document.getElementById("reset-form").addEventListener("submit", async event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        try {
            await postAuth("/api/auth/reset", { password: form.get("password") });
            showNotice("Senha redefinida. Entre novamente.", "success");
        } catch (error) {
            showNotice(error.message, "error");
        }
    });
}

async function handleAuthCallback() {
    const hash = new URLSearchParams(location.hash.replace(/^#/, ""));
    const query = new URLSearchParams(location.search);
    const type = hash.get("type") || query.get("type") || "";
    const accessToken = hash.get("access_token");
    const refreshToken = hash.get("refresh_token");
    const tokenHash = query.get("token_hash");
    const hasCallback = Boolean(accessToken || tokenHash);
    const resetRequested = query.has("reset") || type === "recovery";

    if (!hasCallback) {
        if (resetRequested) showResetForm();
        return;
    }

    for (const key of ["token_hash", "type", "code", "error", "error_description"]) {
        query.delete(key);
    }
    const remainingQuery = query.toString();
    history.replaceState(null, "", `${location.pathname}${remainingQuery ? `?${remainingQuery}` : ""}`);
    try {
        const result = await postAuth("/api/auth/session", accessToken && refreshToken
            ? { access_token: accessToken, refresh_token: refreshToken, type }
            : { token_hash: tokenHash, type });
        if (result.recovery || resetRequested) {
            history.replaceState(null, "", `${location.pathname}?reset=1`);
            showResetForm();
            showNotice("Defina uma nova senha para sua conta.", "success");
            return;
        }
        if (result.email_change || query.has("email-change") || type === "email_change") {
            location.href = "settings.html?email-change=1";
            return;
        }
        if (result.mfa_enroll_required) {
            location.href = "settings.html?tab=security&mfa-setup=1";
            return;
        }
        if (result.role === "admin") {
            location.href = "auth.html";
            return;
        }
        if (result.role === "client") {
            location.href = "dashboard.html";
            return;
        }
        setActiveTab("login-view");
        showNotice("E-mail confirmado. Entre para acessar sua conta.", "success");
    } catch (error) {
        showNotice(error.message, "error");
    }
}

authTabs.forEach(tab => {
    tab.addEventListener("click", () => setActiveTab(tab.dataset.tab));
});
bindPasswordToggles();

if (new URLSearchParams(location.search).get("tab") === "signup") {
    setActiveTab("signup-view");
}

document.getElementById("login-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
        const result = await postAuth("/api/auth/login", {
            email: form.get("email"),
            password: form.get("password"),
            remember: form.get("remember") === "on"
        });
        if (result.mfa_required) {
            pendingChallengeId = result.challenge_id;
            document.querySelector(".auth-tabs").hidden = true;
            authViews.forEach(view => {
                view.classList.remove("active");
                view.hidden = true;
            });
            document.getElementById("mfa-view").hidden = false;
            document.getElementById("mfa-code").focus();
            showNotice("Informe o código do aplicativo autenticador.", "success");
            return;
        }
        if (result.mfa_enroll_required) {
            location.href = "settings.html?tab=security&mfa-setup=1";
            return;
        }
        location.href = result.role === "admin" ? "admin.html" : "dashboard.html";
    } catch (error) {
        showNotice(error.message, "error");
    }
});

document.getElementById("resend-verification").addEventListener("click", async () => {
    const email = document.getElementById("login-email").value.trim();
    if (!email) {
        showNotice("Informe o e-mail da conta primeiro.", "error");
        return;
    }
    try {
        await postAuth("/api/auth/resend-verification", { email });
        showNotice("Se a conta estiver pendente, enviaremos outro link de confirmação.", "success");
    } catch (error) {
        showNotice(error.message, "error");
    }
});

document.getElementById("signup-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
        const result = await postAuth("/api/auth/signup", {
            name: form.get("name"),
            email: form.get("email"),
            password: form.get("password"),
            website: form.get("website")
        });
        setActiveTab("login-view");
        showNotice(result.message || "Conta criada. Verifique seu e-mail para confirmar o endereço.", "success");
        document.getElementById("login-email").value = form.get("email");
    } catch (error) {
        showNotice(error.message, "error");
    }
});

document.getElementById("recover-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
        await postAuth("/api/auth/recover", { email: form.get("email") });
        showNotice("Se o e-mail estiver cadastrado, enviaremos as instruções.", "success");
    } catch (error) {
        showNotice(error.message, "error");
    }
});

document.getElementById("mfa-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
        const result = await postAuth("/api/auth/admin-verify", {
            challenge_id: pendingChallengeId,
            code: form.get("code")
        });
        location.href = result.role === "admin" ? "admin.html" : "dashboard.html";
    } catch (error) {
        showNotice(error.message, "error");
    }
});

document.getElementById("mfa-back").addEventListener("click", () => {
    pendingChallengeId = "";
    document.getElementById("mfa-view").hidden = true;
    document.getElementById("mfa-form").reset();
    document.querySelector(".auth-tabs").hidden = false;
    setActiveTab("login-view");
});

handleAuthCallback();
