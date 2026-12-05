(() => {
    const DEFAULTS = {
        language: "pt-BR",
        country: "BR",
        region: "",
        date_format: "DD/MM/YYYY",
        time_format: "24h",
        notifications: {
            project_updates: true,
            product_news: false,
            security_alerts: true
        },
        accessibility: {
            text_scale: "normal",
            high_contrast: false,
            reduce_motion: false
        }
    };
    const STORAGE_KEY = "atom.settings.v1";
    const scriptUrl = document.currentScript ? document.currentScript.src : window.location.href;
    const settingsUrl = new URL("../settings.html", scriptUrl).href;

    class AtomSettingsLink extends HTMLElement {
        connectedCallback() {
            if (this.shadowRoot) return;
            const shadow = this.attachShadow({ mode: "open" });
            shadow.innerHTML = `
                <a href="${settingsUrl}" title="Configurações" aria-label="Configurações">
                    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                        <path d="M12 8.25a3.75 3.75 0 1 0 0 7.5 3.75 3.75 0 0 0 0-7.5Z"></path>
                        <path d="m19.4 15 .1.1a1.8 1.8 0 1 1-2.55 2.55l-.1-.1a1.8 1.8 0 0 0-3.06 1.27v.28a1.8 1.8 0 1 1-3.6 0v-.15a1.8 1.8 0 0 0-3.07-1.27l-.1.1a1.8 1.8 0 1 1-2.55-2.55l.1-.1a1.8 1.8 0 0 0-1.27-3.06h-.28a1.8 1.8 0 1 1 0-3.6h.15a1.8 1.8 0 0 0 1.27-3.07l-.1-.1a1.8 1.8 0 1 1 2.55-2.55l.1.1a1.8 1.8 0 0 0 3.06-1.27v-.28a1.8 1.8 0 1 1 3.6 0v.15a1.8 1.8 0 0 0 3.07 1.27l.1-.1a1.8 1.8 0 1 1 2.55 2.55l-.1.1a1.8 1.8 0 0 0 1.27 3.06h.28a1.8 1.8 0 1 1 0 3.6h-.15A1.8 1.8 0 0 0 19.4 15Z"></path>
                    </svg>
                </a>`;
            const style = document.createElement("style");
            style.textContent = `
                :host { display: inline-flex; flex: 0 0 42px; width: 42px; height: 42px; z-index: 101; }
                a { display: grid; width: 42px; height: 42px; place-items: center; border-radius: 50%; color: inherit; opacity: .78; transition: background .2s ease, opacity .2s ease; }
                a:hover { background: rgba(255,255,255,.12); opacity: 1; }
                a:focus-visible { outline: 2px solid currentColor; outline-offset: 3px; opacity: 1; }
                svg { width: 21px; height: 21px; fill: none; stroke: currentColor; stroke-width: 1.55; stroke-linecap: round; stroke-linejoin: round; }
                @media (prefers-reduced-motion: reduce) { a { transition: none; } }
            `;
            shadow.appendChild(style);
        }
    }

    if (!customElements.get("atom-settings-link")) {
        customElements.define("atom-settings-link", AtomSettingsLink);
    }

    const globalStyle = document.createElement("style");
    globalStyle.textContent = `
        header.atom-settings-header { padding-right: 76px !important; }
        header.atom-settings-header > atom-settings-link { position: absolute; right: 18px; top: 50%; transform: translateY(-50%); }
        html.atom-text-large { font-size: 110%; }
        html.atom-text-larger { font-size: 120%; }
        html.atom-high-contrast :focus-visible { outline: 3px solid #fff !important; outline-offset: 3px; }
        html.atom-high-contrast :is(input, select, textarea, button, a) { border-color: rgba(255,255,255,.72); }
        html.atom-reduce-motion .reveal, html.atom-reduce-motion .reveal.active {
            opacity: 1 !important; transform: none !important; transition: none !important;
        }
        html.atom-reduce-motion *, html.atom-reduce-motion *::before, html.atom-reduce-motion *::after {
            scroll-behavior: auto !important; animation-duration: .01ms !important;
            animation-iteration-count: 1 !important; transition-duration: .01ms !important;
        }
        @media (max-width: 768px) {
            header.atom-settings-header:not(.atom-header) > atom-settings-link { top: 8px; transform: none; }
            header.atom-settings-header.atom-header > atom-settings-link { right: 10px; }
        }
    `;
    document.head.appendChild(globalStyle);
    document.querySelectorAll("header").forEach(header => {
        header.classList.add("atom-settings-header");
        if (!header.querySelector("atom-settings-link")) {
            header.appendChild(document.createElement("atom-settings-link"));
        }
    });

    function cloneDefaults() {
        return JSON.parse(JSON.stringify(DEFAULTS));
    }

    function normalizePreferences(value) {
        const normalized = cloneDefaults();
        if (!value || typeof value !== "object" || Array.isArray(value)) return normalized;
        if (value.language === "pt-BR") normalized.language = value.language;
        if (["BR", "PT", "US", "OTHER"].includes(value.country)) normalized.country = value.country;
        if (typeof value.region === "string") normalized.region = value.region.slice(0, 80);
        if (["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"].includes(value.date_format)) {
            normalized.date_format = value.date_format;
        }
        if (["24h", "12h"].includes(value.time_format)) normalized.time_format = value.time_format;
        if (value.notifications && typeof value.notifications === "object") {
            ["project_updates", "product_news"].forEach(key => {
                if (typeof value.notifications[key] === "boolean") {
                    normalized.notifications[key] = value.notifications[key];
                }
            });
        }
        if (value.accessibility && typeof value.accessibility === "object") {
            if (["normal", "large", "larger"].includes(value.accessibility.text_scale)) {
                normalized.accessibility.text_scale = value.accessibility.text_scale;
            }
            ["high_contrast", "reduce_motion"].forEach(key => {
                if (typeof value.accessibility[key] === "boolean") {
                    normalized.accessibility[key] = value.accessibility[key];
                }
            });
        }
        normalized.notifications.security_alerts = true;
        return normalized;
    }

    function readLocalPreferences() {
        try {
            const stored = localStorage.getItem(STORAGE_KEY);
            return stored ? normalizePreferences(JSON.parse(stored)) : cloneDefaults();
        } catch (error) {
            return cloneDefaults();
        }
    }

    let activePreferences = readLocalPreferences();

    function applyPreferences(value) {
        activePreferences = normalizePreferences(value);
        const root = document.documentElement;
        root.lang = activePreferences.language;
        root.classList.toggle("atom-text-large", activePreferences.accessibility.text_scale === "large");
        root.classList.toggle("atom-text-larger", activePreferences.accessibility.text_scale === "larger");
        root.classList.toggle("atom-high-contrast", activePreferences.accessibility.high_contrast);
        root.classList.toggle("atom-reduce-motion", activePreferences.accessibility.reduce_motion);
    }

    function formatDate(value) {
        if (!value) return "—";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "—";
        const parts = {
            day: String(date.getDate()).padStart(2, "0"),
            month: String(date.getMonth() + 1).padStart(2, "0"),
            year: String(date.getFullYear())
        };
        if (activePreferences.date_format === "MM/DD/YYYY") {
            return `${parts.month}/${parts.day}/${parts.year}`;
        }
        if (activePreferences.date_format === "YYYY-MM-DD") {
            return `${parts.year}-${parts.month}-${parts.day}`;
        }
        return `${parts.day}/${parts.month}/${parts.year}`;
    }

    window.atomFormatDate = formatDate;
    applyPreferences(activePreferences);

    async function loadSessionState() {
        if (window.location.protocol === "file:") {
            return { authenticated: false, unavailable: true };
        }
        try {
            const response = await fetch("/api/settings", {
                credentials: "same-origin",
                cache: "no-store"
            });
            if (response.status === 401) return { authenticated: false };
            if (!response.ok) return { authenticated: false, unavailable: true };
            const result = await response.json();
            if (!result.user || !result.preferences) {
                return { authenticated: false, unavailable: true };
            }
            applyPreferences(result.preferences);
            return {
                authenticated: true,
                user: result.user,
                preferences: normalizePreferences(result.preferences)
            };
        } catch (error) {
            return { authenticated: false, unavailable: true };
        }
    }

    let resolvedSessionState = null;
    const sessionState = loadSessionState().then(state => {
        resolvedSessionState = state;
        return state;
    });

    function settingsNotice(message, type = "success") {
        const notice = document.getElementById("settings-notice");
        if (!notice) return;
        notice.textContent = message;
        notice.className = `notice ${type}`;
        notice.style.display = "block";
    }

    function formatActivityDate(value) {
        if (!value) return "Data não registrada";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "Data não registrada";
        return `${formatDate(value)} ${date.toLocaleTimeString("pt-BR", {
            hour: "2-digit",
            minute: "2-digit",
            hour12: activePreferences.time_format === "12h"
        })}`;
    }

    function deviceLabel(userAgent) {
        const value = String(userAgent || "");
        if (/android/i.test(value)) return "Android";
        if (/iphone|ipad/i.test(value)) return "iPhone ou iPad";
        if (/windows/i.test(value)) return "Windows";
        if (/macintosh|mac os/i.test(value)) return "macOS";
        if (/linux/i.test(value)) return "Linux";
        return value ? "Navegador registrado" : "Dispositivo não identificado";
    }

    function setVisitorView() {
        const visitorMenu = document.getElementById("visitor-menu");
        if (!visitorMenu) return;
        document.getElementById("visitor-menu").hidden = false;
        document.getElementById("account-menu").hidden = true;
        document.getElementById("visitor-actions").hidden = false;
        document.getElementById("account-actions").hidden = true;
        document.getElementById("account-data-actions").hidden = true;
        document.getElementById("activity-section").hidden = true;
        document.getElementById("delete-account-section").hidden = true;
        document.getElementById("local-data-status").textContent =
            "Preferências deste navegador podem ser removidas sem afetar uma conta.";
        document.getElementById("clear-local-data").hidden = false;
        document.getElementById("email-confirmation").hidden = true;
        document.querySelectorAll(".settings-panel").forEach(panel => {
            panel.hidden = !["language", "notifications", "privacy", "data",
                "accessibility", "help", "about"].includes(panel.dataset.panel);
        });
        document.querySelectorAll("#visitor-menu .settings-tab").forEach(button => {
            button.hidden = false;
        });
        activateTab("language");
    }

    function activateTab(tabName) {
        const menu = document.getElementById("account-menu").hidden
            ? document.getElementById("visitor-menu")
            : document.getElementById("account-menu");
        const valid = Array.from(menu.querySelectorAll(".settings-tab"))
            .some(button => button.dataset.tab === tabName);
        if (!valid) tabName = menu.id === "account-menu" ? "account" : "language";
        document.querySelectorAll(".settings-tab").forEach(button => {
            const active = button.closest("div").id === menu.id && button.dataset.tab === tabName;
            button.classList.toggle("active", active);
            if (active) button.setAttribute("aria-current", "page");
            else button.removeAttribute("aria-current");
        });
        document.querySelectorAll(".settings-panel").forEach(panel => {
            panel.hidden = panel.dataset.panel !== tabName;
        });
    }

    function fillPreferencesForm(preferences) {
        const languageForm = document.getElementById("language-settings-form");
        if (!languageForm) return;
        languageForm.elements.language.value = preferences.language;
        languageForm.elements.country.value = preferences.country;
        languageForm.elements.region.value = preferences.region;
        languageForm.elements.date_format.value = preferences.date_format;
        languageForm.elements.time_format.value = preferences.time_format;
        document.getElementById("notification-settings-form").elements.project_updates.checked =
            preferences.notifications.project_updates;
        document.getElementById("notification-settings-form").elements.product_news.checked =
            preferences.notifications.product_news;
        document.getElementById("accessibility-settings-form").elements.text_scale.value =
            preferences.accessibility.text_scale;
        document.getElementById("accessibility-settings-form").elements.high_contrast.checked =
            preferences.accessibility.high_contrast;
        document.getElementById("accessibility-settings-form").elements.reduce_motion.checked =
            preferences.accessibility.reduce_motion;
        const format = preferences.date_format;
        const preview = format === "MM/DD/YYYY" ? "01/05/2026"
            : format === "YYYY-MM-DD" ? "2026-01-05" : "05/01/2026";
        const timePreview = preferences.time_format === "12h" ? "02:30 PM" : "14:30";
        document.getElementById("date-format-preview").textContent =
            `Exemplo: ${preview}, ${timePreview}`;
    }

    function renderVisitor(state) {
        resolvedSessionState = state;
        setVisitorView();
        fillPreferencesForm(readLocalPreferences());
        if (state.unavailable) {
            settingsNotice(
                "Não foi possível validar uma sessão com o serviço ATOM. As opções para visitantes continuam disponíveis; recursos de conta exigem a plataforma com backend.",
                "error"
            );
        }
        const emailToken = new URLSearchParams(window.location.search).get("email-change");
        if (emailToken) {
            settingsNotice(
                "Entre na conta que solicitou a alteração de e-mail para confirmar o endereço.",
                "error"
            );
        }
    }

    async function apiRequest(url, options = {}) {
        let response;
        try {
            response = await fetch(url, {
                credentials: "same-origin",
                cache: "no-store",
                ...options
            });
        } catch (error) {
            throw new Error("Não foi possível conectar ao serviço ATOM.");
        }
        let result = {};
        try {
            result = await response.json();
        } catch (error) {
            if (!response.ok) throw new Error("O serviço ATOM não retornou uma resposta válida.");
        }
        if (response.status === 401 && result.error === "Não autenticado") {
            renderVisitor({ authenticated: false });
            throw new Error("Sua sessão expirou. Entre novamente para continuar.");
        }
        if (!response.ok) {
            throw new Error(result.error || "Não foi possível concluir a operação.");
        }
        return result;
    }

    async function csrfToken() {
        const result = await apiRequest("/api/csrf");
        return result.csrf;
    }

    async function savePreferences(nextPreferences) {
        const normalized = normalizePreferences(nextPreferences);
        const currentState = resolvedSessionState || await sessionState;
        if (currentState.authenticated) {
            const csrf = await csrfToken();
            const result = await apiRequest("/api/settings", {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf
                },
                body: JSON.stringify(normalized)
            });
            applyPreferences(result.preferences);
            resolvedSessionState = {
                ...currentState,
                preferences: normalizePreferences(result.preferences)
            };
        } else {
            try {
                localStorage.setItem(STORAGE_KEY, JSON.stringify(normalized));
            } catch (error) {
                throw new Error("O navegador não permitiu salvar as preferências localmente.");
            }
            applyPreferences(normalized);
        }
        fillPreferencesForm(activePreferences);
        settingsNotice("Preferências salvas.", "success");
    }

    async function fetchAccountSessions() {
        const result = await apiRequest("/api/account/sessions");
        const list = document.getElementById("session-list");
        list.replaceChildren();
        result.sessions.forEach(item => {
            const row = document.createElement("li");
            const kind = item.current ? "Sessão atual" : "Outra sessão";
            row.textContent = `${kind} — ${deviceLabel(item.device)} — ${formatActivityDate(item.created_at)}`;
            list.appendChild(row);
        });
        const note = document.createElement("li");
        note.textContent = "Outras sessões não são listadas individualmente pelo provedor.";
        list.appendChild(note);
        if (!result.sessions.length) {
            const row = document.createElement("li");
            row.textContent = "Nenhuma sessão ativa encontrada.";
            list.appendChild(row);
        }
        document.getElementById("revoke-sessions").disabled = false;
    }

    async function fetchActivity() {
        const result = await apiRequest("/api/account/activity");
        const labels = {
            login: "Sessão iniciada",
            request_created: "Solicitação criada",
            password_changed: "Senha alterada",
            email_changed: "E-mail alterado",
            other_sessions_revoked: "Outras sessões encerradas"
        };
        const list = document.getElementById("activity-list");
        list.replaceChildren();
        result.activities.forEach(item => {
            const row = document.createElement("li");
            const action = labels[item.action] || "Atividade da conta";
            const details = item.details && !["login", "password_changed", "email_changed"].includes(item.action)
                ? ` — ${item.details}`
                : "";
            row.textContent = `${formatActivityDate(item.created_at)} — ${action}${details}`;
            list.appendChild(row);
        });
        if (!result.activities.length) {
            const row = document.createElement("li");
            row.textContent = "Ainda não há atividades registradas.";
            list.appendChild(row);
        }
    }

    function renderAuthenticated(state) {
        document.getElementById("visitor-menu").hidden = true;
        document.getElementById("account-menu").hidden = false;
        document.getElementById("visitor-actions").hidden = true;
        document.getElementById("account-actions").hidden = false;
        document.getElementById("account-data-actions").hidden = false;
        document.getElementById("activity-section").hidden = false;
        document.getElementById("delete-account-section").hidden = false;
        document.getElementById("local-data-status").textContent =
            "As preferências da conta são guardadas no serviço. Limpar dados locais não as altera.";
        document.getElementById("clear-local-data").hidden = true;
        document.querySelectorAll(".settings-panel").forEach(panel => {
            panel.hidden = panel.dataset.panel !== "account";
        });
        document.getElementById("account-name").value = state.user.name || "";
        document.getElementById("account-email").value = state.user.email || "";
        const adminAccount = state.user.role === "admin";
        document.getElementById("email-change-section").hidden = adminAccount;
        document.getElementById("admin-email-change-note").hidden = !adminAccount;
        document.getElementById("mfa-status").textContent = state.user.role === "admin"
            ? "A conta administrativa exige um aplicativo autenticador para acessar o painel."
            : "A autenticação multifator para contas de cliente ainda não está disponível. Nenhuma opção de segurança é simulada.";
        document.getElementById("mfa-enrollment").hidden = state.user.role !== "admin";
        fillPreferencesForm(state.preferences);
        const emailToken = new URLSearchParams(window.location.search).get("email-change");
        const emailNotice = document.getElementById("email-confirmation");
        if (emailToken) {
            emailNotice.hidden = false;
            emailNotice.dataset.token = emailToken;
        }
        const requestedTab = new URLSearchParams(window.location.search).get("tab");
        activateTab(requestedTab || "account");
        if (adminAccount) loadAdminMfaStatus();
        fetchAccountSessions().catch(error => settingsNotice(error.message, "error"));
        fetchActivity().catch(error => settingsNotice(error.message, "error"));
    }

    async function loadAdminMfaStatus() {
        const enrollment = document.getElementById("mfa-enrollment");
        const details = document.getElementById("mfa-enrollment-details");
        const startButton = document.getElementById("mfa-enroll-start");
        try {
            const result = await apiRequest("/api/account/mfa");
            const isEnabled = result.factors.some(factor =>
                factor.factor_type === "totp" && factor.status === "verified"
            );
            document.getElementById("mfa-status").textContent = isEnabled
                ? "Autenticação em duas etapas ativa com aplicativo autenticador."
                : "Configure um aplicativo autenticador antes de acessar o painel administrativo.";
            startButton.hidden = isEnabled;
            details.hidden = true;
        } catch (error) {
            document.getElementById("mfa-status").textContent = error.message;
            startButton.hidden = true;
        }
        enrollment.hidden = false;
    }

    async function initializeSettingsPage() {
        if (!document.getElementById("settings-menu")) return;
        const state = await sessionState;
        if (state.authenticated) {
            renderAuthenticated(state);
        } else {
            renderVisitor(state);
        }

        document.querySelectorAll(".settings-tab").forEach(button => {
            button.addEventListener("click", () => {
                activateTab(button.dataset.tab);
                document.getElementById("settings-menu").classList.remove("open");
                document.getElementById("settings-menu-toggle").setAttribute("aria-expanded", "false");
            });
        });
        document.getElementById("settings-menu-toggle").addEventListener("click", event => {
            const expanded = event.currentTarget.getAttribute("aria-expanded") === "true";
            event.currentTarget.setAttribute("aria-expanded", String(!expanded));
            document.getElementById("settings-menu").classList.toggle("open", !expanded);
        });

        document.getElementById("mfa-enroll-start").addEventListener("click", async event => {
            const button = event.currentTarget;
            button.disabled = true;
            try {
                const csrf = await csrfToken();
                const result = await apiRequest("/api/account/mfa/enroll", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: "{}"
                });
                const form = document.getElementById("mfa-enrollment-form");
                form.dataset.factorId = result.factor_id;
                document.getElementById("mfa-qr-code").src = result.qr_code;
                document.getElementById("mfa-secret").value = result.secret;
                document.getElementById("mfa-enrollment-details").hidden = false;
                settingsNotice("Escaneie o QR e confirme com o código do aplicativo.", "success");
            } catch (error) {
                settingsNotice(error.message, "error");
                button.disabled = false;
            }
        });

        document.getElementById("mfa-enrollment-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/account/mfa/verify", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify({
                        factor_id: form.dataset.factorId,
                        code: form.elements.code.value
                    })
                });
                settingsNotice("Autenticação em duas etapas ativada.", "success");
                window.location.assign("admin.html");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("language-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const next = normalizePreferences(activePreferences);
            next.language = form.elements.language.value;
            next.country = form.elements.country.value;
            next.region = form.elements.region.value.trim();
            next.date_format = form.elements.date_format.value;
            next.time_format = form.elements.time_format.value;
            try {
                await savePreferences(next);
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("notification-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const next = normalizePreferences(activePreferences);
            next.notifications.project_updates = form.elements.project_updates.checked;
            next.notifications.product_news = form.elements.product_news.checked;
            next.notifications.security_alerts = true;
            try {
                await savePreferences(next);
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("accessibility-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const next = normalizePreferences(activePreferences);
            next.accessibility.text_scale = form.elements.text_scale.value;
            next.accessibility.high_contrast = form.elements.high_contrast.checked;
            next.accessibility.reduce_motion = form.elements.reduce_motion.checked;
            try {
                await savePreferences(next);
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("profile-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const name = form.elements.name.value;
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/profile", {
                    method: "PUT",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify({ name })
                });
                settingsNotice("Nome atualizado.", "success");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("email-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            const body = Object.fromEntries(new FormData(form));
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/account/email-change", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify(body)
                });
                form.reset();
                settingsNotice("Enviamos um link ao novo e-mail. A alteração só será concluída após a confirmação.", "success");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("password-settings-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            if (form.elements.new_password.value !== form.elements.confirm_password.value) {
                settingsNotice("A confirmação da nova senha não corresponde.", "error");
                return;
            }
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/account/password", {
                    method: "PUT",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify({
                        current_password: form.elements.current_password.value,
                        new_password: form.elements.new_password.value
                    })
                });
                form.reset();
                settingsNotice("Senha alterada. As outras sessões foram encerradas.", "success");
                await fetchAccountSessions();
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("revoke-sessions").addEventListener("click", async () => {
            if (!window.confirm("Encerrar todas as outras sessões da sua conta?")) return;
            try {
                const csrf = await csrfToken();
                const result = await apiRequest("/api/account/sessions", {
                    method: "DELETE",
                    headers: { "X-CSRF-Token": csrf }
                });
                settingsNotice(result.revoked
                    ? "As outras sessões foram encerradas."
                    : "Não havia outras sessões para encerrar.", "success");
                await fetchAccountSessions();
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("export-account-data").addEventListener("click", async () => {
            try {
                const result = await apiRequest("/api/account/export");
                const file = new Blob([JSON.stringify(result, null, 2)], {
                    type: "application/json"
                });
                const link = document.createElement("a");
                const fileUrl = URL.createObjectURL(file);
                link.href = fileUrl;
                link.download = "atom-dados.json";
                document.body.appendChild(link);
                link.click();
                link.remove();
                window.setTimeout(() => URL.revokeObjectURL(fileUrl), 1000);
                settingsNotice("A exportação dos dados foi preparada.", "success");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("delete-account-form").addEventListener("submit", async event => {
            event.preventDefault();
            const form = event.currentTarget;
            if (form.elements.confirmation.value.trim() !== "EXCLUIR") {
                settingsNotice('Digite exatamente "EXCLUIR" para confirmar.', "error");
                return;
            }
            if (!window.confirm("A exclusão da conta não pode ser desfeita. Deseja continuar?")) return;
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/account", {
                    method: "DELETE",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify(Object.fromEntries(new FormData(form)))
                });
                window.location.assign("front-end.html");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("settings-logout").addEventListener("click", async () => {
            try {
                const csrf = await csrfToken();
                await apiRequest("/api/auth/logout", {
                    method: "POST",
                    headers: { "X-CSRF-Token": csrf }
                });
                window.location.assign("auth.html?tab=login");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });

        document.getElementById("go-to-delete-account").addEventListener("click", () => {
            activateTab("data");
            document.getElementById("delete-confirmation").focus();
        });

        document.getElementById("clear-local-data").addEventListener("click", () => {
            if (!window.confirm("Remover as preferências ATOM salvas neste navegador?")) return;
            try {
                localStorage.removeItem(STORAGE_KEY);
                applyPreferences(DEFAULTS);
                fillPreferencesForm(activePreferences);
                settingsNotice("As preferências locais foram removidas.", "success");
            } catch (error) {
                settingsNotice("O navegador não permitiu remover os dados locais.", "error");
            }
        });

        const permissionStatus = document.getElementById("notification-permission-status");
        const permissionButton = document.getElementById("notification-permission-button");
        function updatePermissionStatus() {
            if (!("Notification" in window)) {
                permissionStatus.textContent = "Este navegador não oferece a API de notificações.";
                permissionButton.disabled = true;
            } else if (!window.isSecureContext) {
                permissionStatus.textContent = "A permissão exige HTTPS ou um endereço local seguro.";
                permissionButton.disabled = true;
            } else if (Notification.permission === "granted") {
                permissionStatus.textContent = "Permissão concedida no navegador.";
                permissionButton.disabled = true;
            } else if (Notification.permission === "denied") {
                permissionStatus.textContent = "Permissão bloqueada. Altere-a nas configurações do navegador.";
                permissionButton.disabled = true;
            } else {
                permissionStatus.textContent = "Permissão ainda não solicitada.";
                permissionButton.disabled = false;
            }
        }
        updatePermissionStatus();
        permissionButton.addEventListener("click", async () => {
            if (!("Notification" in window) || !window.isSecureContext) return;
            try {
                await Notification.requestPermission();
                updatePermissionStatus();
            } catch (error) {
                settingsNotice("Não foi possível solicitar a permissão ao navegador.", "error");
            }
        });

        document.getElementById("confirm-email-change").addEventListener("click", async () => {
            const token = document.getElementById("email-confirmation").dataset.token;
            if (!token) {
                settingsNotice("O link de confirmação não foi encontrado.", "error");
                return;
            }
            try {
                const csrf = await csrfToken();
                const result = await apiRequest("/api/account/email-change/confirm", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
                    body: JSON.stringify({ token })
                });
                document.getElementById("email-confirmation").hidden = true;
                document.getElementById("account-email").value = result.email;
                const profileEmail = document.querySelector("#profile-settings-form [name=email]");
                profileEmail.value = result.email;
                window.history.replaceState({}, "", window.location.pathname);
                settingsNotice("O novo e-mail foi confirmado e atualizado.", "success");
            } catch (error) {
                settingsNotice(error.message, "error");
            }
        });
    }

    initializeSettingsPage();
})();
