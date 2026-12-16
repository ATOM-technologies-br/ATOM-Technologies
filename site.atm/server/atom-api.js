const { randomBytes, timingSafeEqual, createHmac } = require("node:crypto");

const DEFAULT_SETTINGS = {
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

const REQUEST_STATUSES = [
    "Recebida", "Em análise", "Planejamento",
    "Em desenvolvimento", "Em revisão", "Concluída"
];
const PROJECT_STATUSES = [
    "Planejamento", "Em desenvolvimento", "Em revisão", "Concluído"
];
const MAX_BODY_BYTES = 32 * 1024;
const IS_PRODUCTION = process.env.NODE_ENV === "production";
const COOKIE_PREFIX = IS_PRODUCTION ? "__Host-atom_" : "atom_";

class ApiError extends Error {
    constructor(status, message) {
        super(message);
        this.status = status;
    }
}

function config() {
    const url = process.env.SUPABASE_URL;
    const anonKey = process.env.SUPABASE_ANON_KEY;
    const serviceKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
    const cookieSecret = process.env.ATOM_COOKIE_SECRET;
    if (!url || !anonKey || !serviceKey || !cookieSecret || cookieSecret.length < 32) {
        throw new ApiError(503, "O serviço ATOM não está configurado corretamente.");
    }
    return {
        url: url.replace(/\/+$/, ""),
        anonKey,
        serviceKey,
        cookieSecret,
        siteUrl: (process.env.ATOM_SITE_URL || "").replace(/\/+$/, "")
    };
}

function cookieName(name) {
    return COOKIE_PREFIX + name;
}

function parseCookies(header = "") {
    const cookies = {};
    for (const part of header.split(";")) {
        const index = part.indexOf("=");
        if (index < 0) continue;
        const name = part.slice(0, index).trim();
        try {
            cookies[name] = decodeURIComponent(part.slice(index + 1).trim());
        } catch {
            cookies[name] = "";
        }
    }
    return cookies;
}

function cookieOptions({ httpOnly = true, maxAge } = {}) {
    return [
        "Path=/",
        "SameSite=Lax",
        ...(IS_PRODUCTION ? ["Secure"] : []),
        ...(httpOnly ? ["HttpOnly"] : []),
        ...(Number.isInteger(maxAge) ? [`Max-Age=${maxAge}`] : [])
    ].join("; ");
}

function setCookie(ctx, name, value, options = {}) {
    ctx.cookies.push(`${cookieName(name)}=${encodeURIComponent(value)}; ${cookieOptions(options)}`);
}

function clearCookie(ctx, name, httpOnly = true) {
    setCookie(ctx, name, "", { httpOnly, maxAge: 0 });
}

function clearSessionCookies(ctx) {
    for (const name of [
        "access", "refresh", "pending_access", "pending_refresh",
        "pending_factor", "pending_challenge", "pending_remember", "remember"
    ]) clearCookie(ctx, name);
}

function json(res, ctx, status, value) {
    res.statusCode = status;
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("X-Content-Type-Options", "nosniff");
    if (ctx.cookies.length) res.setHeader("Set-Cookie", ctx.cookies);
    res.end(JSON.stringify(value));
}

function parsePath(req) {
    return new URL(req.url || "/", "http://localhost").pathname.replace(/\/+$/, "") || "/";
}

async function readBody(req) {
    if (req.body !== undefined) {
        if (typeof req.body === "string") {
            if (Buffer.byteLength(req.body) > MAX_BODY_BYTES) {
                throw new ApiError(413, "A solicitação excede o tamanho permitido.");
            }
            try {
                return req.body ? JSON.parse(req.body) : {};
            } catch {
                throw new ApiError(400, "A solicitação contém JSON inválido.");
            }
        }
        if (Buffer.byteLength(JSON.stringify(req.body)) > MAX_BODY_BYTES) {
            throw new ApiError(413, "A solicitação excede o tamanho permitido.");
        }
        return req.body && typeof req.body === "object" && !Array.isArray(req.body) ? req.body : {};
    }
    const chunks = [];
    let size = 0;
    for await (const chunk of req) {
        size += chunk.length;
        if (size > MAX_BODY_BYTES) throw new ApiError(413, "A solicitação excede o tamanho permitido.");
        chunks.push(chunk);
    }
    if (!size) return {};
    try {
        return JSON.parse(Buffer.concat(chunks).toString("utf8"));
    } catch {
        throw new ApiError(400, "A solicitação contém JSON inválido.");
    }
}

function assertSameOrigin(req) {
    const origin = req.headers.origin;
    const host = req.headers.host;
    if (!origin || !host) throw new ApiError(403, "Origem da solicitação não autorizada.");
    let originHost;
    try {
        originHost = new URL(origin).host;
    } catch {
        throw new ApiError(403, "Origem da solicitação não autorizada.");
    }
    if (originHost.toLowerCase() !== String(host).toLowerCase()) {
        throw new ApiError(403, "Origem da solicitação não autorizada.");
    }
}

function requireCsrf(req) {
    const cookies = parseCookies(req.headers.cookie);
    const cookieToken = cookies[cookieName("csrf")] || "";
    const headerToken = req.headers["x-csrf-token"] || "";
    if (!cookieToken || typeof headerToken !== "string") {
        throw new ApiError(403, "A validação de segurança expirou. Atualize a página e tente novamente.");
    }
    const expected = Buffer.from(cookieToken);
    const received = Buffer.from(headerToken);
    if (expected.length !== received.length || !timingSafeEqual(expected, received)) {
        throw new ApiError(403, "A validação de segurança expirou. Atualize a página e tente novamente.");
    }
}

async function supabase(path, { method = "GET", token, body, admin = false, prefer } = {}) {
    const settings = config();
    const key = admin ? settings.serviceKey : settings.anonKey;
    const headers = {
        apikey: key,
        Authorization: `Bearer ${token || key}`,
        Accept: "application/json"
    };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (prefer) headers.Prefer = prefer;

    let response;
    try {
        response = await fetch(`${settings.url}${path}`, {
            method,
            headers,
            body: body === undefined ? undefined : JSON.stringify(body)
        });
    } catch {
        throw new ApiError(502, "Não foi possível conectar ao serviço de dados ATOM.");
    }

    const text = await response.text();
    let result = null;
    if (text) {
        try {
            result = JSON.parse(text);
        } catch {
            result = null;
        }
    }
    if (!response.ok) {
        if (path.startsWith("/auth/v1/signup")) {
            const safeDetails = result && typeof result === "object" ? {
                code: typeof result.code === "string" ? result.code : undefined,
                error: typeof result.error === "string" ? result.error : undefined,
                message: typeof result.msg === "string" ? result.msg : (typeof result.message === "string" ? result.message : undefined)
            } : undefined;
            console.error("[ATOM signup] Supabase rejected signup", {
                status: response.status,
                details: safeDetails
            });
        }
        const status = response.status === 401 || response.status === 403
            ? response.status
            : response.status >= 500 ? 502 : response.status;
        const messages = {
            400: "Os dados enviados não puderam ser processados.",
            401: "Sessão inválida ou expirada.",
            403: "Operação não autorizada.",
            404: "Recurso não encontrado.",
            409: "Não foi possível concluir devido a um conflito com dados existentes.",
            422: "Os dados enviados não puderam ser processados.",
            429: "Muitas tentativas. Aguarde antes de tentar novamente.",
            502: "O serviço de dados ATOM está indisponível."
        };
        throw new ApiError(status, messages[status] || "Não foi possível concluir a operação.");
    }
    return result;
}

function authPath(path) {
    return `/auth/v1${path}`;
}

function restPath(table, query = "") {
    return `/rest/v1/${table}${query ? `?${query}` : ""}`;
}

function redirectUrl(query = "") {
    const { siteUrl } = config();
    if (!siteUrl) throw new ApiError(503, "Configure ATOM_SITE_URL antes de ativar os e-mails.");
    return `${siteUrl}/ATOM/Inicio/auth.html${query}`;
}

function decodeJwtPayload(token) {
    try {
        return JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString("utf8"));
    } catch {
        return {};
    }
}

function sessionCookieLifetime(remember) {
    return remember ? 60 * 60 * 24 * 30 : undefined;
}

function storeSession(ctx, session, remember) {
    if (!session?.access_token || !session?.refresh_token) {
        throw new ApiError(502, "O serviço de autenticação retornou uma sessão inválida.");
    }
    const maxAge = sessionCookieLifetime(remember);
    setCookie(ctx, "access", session.access_token, { maxAge });
    setCookie(ctx, "refresh", session.refresh_token, { maxAge });
    setCookie(ctx, "remember", remember ? "1" : "0", { maxAge });
    for (const name of [
        "pending_access", "pending_refresh", "pending_factor",
        "pending_challenge", "pending_remember"
    ]) clearCookie(ctx, name);
}

function setPendingSession(ctx, session, factorId, challengeId, remember) {
    const maxAge = 600;
    setCookie(ctx, "pending_access", session.access_token, { maxAge });
    setCookie(ctx, "pending_refresh", session.refresh_token, { maxAge });
    setCookie(ctx, "pending_factor", factorId, { maxAge });
    setCookie(ctx, "pending_challenge", challengeId, { maxAge });
    setCookie(ctx, "pending_remember", remember ? "1" : "0", { maxAge });
}

function safeUser(profile, authUser, aal) {
    return {
        id: profile.id,
        name: profile.name,
        email: authUser.email || profile.email,
        role: profile.role,
        email_verified: Boolean(authUser.email_confirmed_at || profile.email_verified),
        aal
    };
}

async function getProfile(userId) {
    const rows = await supabase(
        restPath("profiles", `id=eq.${encodeURIComponent(userId)}&select=id,name,email,role,email_verified`),
        { admin: true }
    );
    if (!Array.isArray(rows) || !rows[0]) throw new ApiError(403, "Perfil da conta não encontrado.");
    return rows[0];
}

async function authUser(accessToken) {
    let user;
    try {
        user = await supabase(authPath("/user"), { token: accessToken });
    } catch (error) {
        if (error instanceof ApiError && error.status === 401) throw new ApiError(401, "Não autenticado");
        throw error;
    }
    if (!user?.id) throw new ApiError(401, "Não autenticado");
    return user;
}

async function currentSession(req, ctx) {
    const cookies = parseCookies(req.headers.cookie);
    let access = cookies[cookieName("access")];
    const refresh = cookies[cookieName("refresh")];
    const remember = cookies[cookieName("remember")] === "1";
    if (!access || !refresh) throw new ApiError(401, "Não autenticado");

    let user;
    try {
        user = await authUser(access);
    } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 401) throw error;
        let refreshed;
        try {
            refreshed = await supabase(authPath("/token?grant_type=refresh_token"), {
                method: "POST",
                body: { refresh_token: refresh }
            });
        } catch (refreshError) {
            if (!(refreshError instanceof ApiError) || ![400, 401].includes(refreshError.status)) {
                throw refreshError;
            }
            clearSessionCookies(ctx);
            throw new ApiError(401, "Não autenticado");
        }
        if (!refreshed?.access_token || !refreshed.refresh_token) {
            clearSessionCookies(ctx);
            throw new ApiError(401, "Não autenticado");
        }
        access = refreshed.access_token;
        const maxAge = sessionCookieLifetime(remember);
        setCookie(ctx, "access", access, { maxAge });
        setCookie(ctx, "refresh", refreshed.refresh_token, { maxAge });
        user = refreshed.user || await authUser(access);
    }

    const profile = await getProfile(user.id);
    const session = {
        access,
        refresh,
        user,
        profile,
        aal: decodeJwtPayload(access).aal || "aal1"
    };
    ctx.session = session;
    return session;
}

async function requireSession(req, ctx, { admin = false } = {}) {
    const session = await currentSession(req, ctx);
    if (admin) {
        if (session.profile.role !== "admin") throw new ApiError(403, "Acesso administrativo necessário.");
        if (session.aal !== "aal2") throw new ApiError(403, "Confirme sua autenticação em duas etapas para continuar.");
    }
    return session;
}

function validatedPreferences(value) {
    if (!value || typeof value !== "object" || Array.isArray(value)) {
        throw new ApiError(400, "Preferências inválidas.");
    }
    const result = JSON.parse(JSON.stringify(DEFAULT_SETTINGS));
    if (value.language !== "pt-BR") throw new ApiError(400, "Idioma inválido.");
    if (!["BR", "PT", "US", "OTHER"].includes(value.country)) throw new ApiError(400, "País inválido.");
    if (typeof value.region !== "string" || value.region.length > 80) throw new ApiError(400, "Região inválida.");
    if (!["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"].includes(value.date_format)) {
        throw new ApiError(400, "Formato de data inválido.");
    }
    if (!["24h", "12h"].includes(value.time_format)) throw new ApiError(400, "Formato de hora inválido.");
    result.language = value.language;
    result.country = value.country;
    result.region = value.region.trim();
    result.date_format = value.date_format;
    result.time_format = value.time_format;
    for (const key of ["project_updates", "product_news"]) {
        if (typeof value.notifications?.[key] !== "boolean") {
            throw new ApiError(400, "Preferências de notificação inválidas.");
        }
        result.notifications[key] = value.notifications[key];
    }
    if (!["normal", "large", "larger"].includes(value.accessibility?.text_scale)) {
        throw new ApiError(400, "Preferência de acessibilidade inválida.");
    }
    result.accessibility.text_scale = value.accessibility.text_scale;
    for (const key of ["high_contrast", "reduce_motion"]) {
        if (typeof value.accessibility?.[key] !== "boolean") {
            throw new ApiError(400, "Preferência de acessibilidade inválida.");
        }
        result.accessibility[key] = value.accessibility[key];
    }
    result.notifications.security_alerts = true;
    return result;
}

function validateEmail(value) {
    const email = typeof value === "string" ? value.trim().toLowerCase() : "";
    if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        throw new ApiError(400, "Informe um e-mail válido.");
    }
    return email;
}

function validatePassword(value, { current = false } = {}) {
    if (typeof value !== "string" || Buffer.byteLength(value, "utf8") > 72) {
        throw new ApiError(400, "A senha deve ter no máximo 72 bytes.");
    }
    if (!current && value.length < 12) throw new ApiError(400, "A nova senha deve ter no mínimo 12 caracteres.");
    if (current && !value) throw new ApiError(400, "Informe sua senha atual.");
    return value;
}

function safeText(value, label, min, max, optional = false) {
    if (optional && (value === undefined || value === null || value === "")) return null;
    if (typeof value !== "string") throw new ApiError(400, `${label} inválido.`);
    const text = value.trim();
    if (text.length < min || text.length > max) throw new ApiError(400, `${label} inválido.`);
    return text;
}

function ipHash(req) {
    const address = String(req.headers["x-forwarded-for"] || req.socket?.remoteAddress || "unknown")
        .split(",")[0].trim();
    return createHmac("sha256", config().cookieSecret).update(address).digest("hex");
}

async function rateLimit(req, key, maxAttempts, windowSeconds) {
    const { cookieSecret } = config();
    const [scope, ...identityParts] = key.split(":");
    const identity = identityParts.join(":");
    const address = ipHash(req);
    const limits = [
        `ip:${scope}:${address}`,
        `identity:${scope}:${identity}`,
        `pair:${scope}:${identity}:${address}`
    ];
    const results = await Promise.all(limits.map(limitKey => {
        const digest = createHmac("sha256", cookieSecret).update(limitKey).digest("hex");
        return supabase("/rest/v1/rpc/check_rate_limit", {
            method: "POST",
            admin: true,
            body: {
                p_key_hash: digest,
                p_max_attempts: maxAttempts,
                p_window_seconds: windowSeconds
            }
        });
    }));
    if (results.some(result => result !== true)) {
        throw new ApiError(429, "Muitas tentativas. Aguarde antes de tentar novamente.");
    }
}

async function recordSecurityEvent(req, eventType, email = null) {
    try {
        await supabase(restPath("security_events"), {
            method: "POST",
            admin: true,
            prefer: "return=minimal",
            body: { event_type: eventType, email, ip_hash: ipHash(req) }
        });
    } catch (error) {
        console.error("ATOM security event write failed:", error.message);
    }
}

async function recordActivity(userId, action, details = null) {
    try {
        await supabase(restPath("activities"), {
            method: "POST",
            admin: true,
            prefer: "return=minimal",
            body: { user_id: userId, action, details }
        });
    } catch (error) {
        console.error("ATOM activity write failed:", error.message);
    }
}

async function getPreferences(userId, access) {
    const rows = await supabase(
        restPath("user_settings", `user_id=eq.${encodeURIComponent(userId)}&select=preferences`),
        { token: access }
    );
    if (rows?.[0]?.preferences) return validatedPreferences(rows[0].preferences);
    const inserted = await supabase(restPath("user_settings"), {
        method: "POST",
        token: access,
        prefer: "return=representation",
        body: { user_id: userId, preferences: DEFAULT_SETTINGS }
    });
    return validatedPreferences(inserted?.[0]?.preferences || DEFAULT_SETTINGS);
}

async function savePreferences(userId, access, value) {
    const preferences = validatedPreferences(value);
    const rows = await supabase(restPath("user_settings", "on_conflict=user_id"), {
        method: "POST",
        token: access,
        prefer: "resolution=merge-duplicates,return=representation",
        body: { user_id: userId, preferences }
    });
    if (!rows?.[0]?.preferences) throw new ApiError(502, "Não foi possível salvar as preferências.");
    return validatedPreferences(rows[0].preferences);
}

async function getFactorList(access) {
    const result = await supabase(authPath("/factors"), { token: access });
    return Array.isArray(result?.all) ? result.all : [];
}

async function startMfaLogin(ctx, session, factors, remember) {
    const factor = factors.find(item => item.factor_type === "totp" && item.status === "verified");
    if (!factor) {
        storeSession(ctx, session, remember);
        return { mfa_enroll_required: true, role: "admin" };
    }
    const challenge = await supabase(authPath(`/factors/${encodeURIComponent(factor.id)}/challenge`), {
        method: "POST",
        token: session.access_token,
        body: {}
    });
    if (!challenge?.id) throw new ApiError(502, "Não foi possível iniciar a verificação em duas etapas.");
    setPendingSession(ctx, session, factor.id, challenge.id, remember);
    return { mfa_required: true, challenge_id: challenge.id };
}

async function verifyMfa(access, factorId, challengeId, code) {
    if (!/^\d{6}$/.test(String(code || ""))) throw new ApiError(400, "Informe o código de seis dígitos.");
    const result = await supabase(authPath(`/factors/${encodeURIComponent(factorId)}/verify`), {
        method: "POST",
        token: access,
        body: { challenge_id: challengeId, code: String(code) }
    });
    if (!result?.access_token || !result.refresh_token) {
        throw new ApiError(401, "Código de verificação inválido ou expirado.");
    }
    return result;
}

async function passwordLogin(email, password, message) {
    try {
        return await supabase(authPath("/token?grant_type=password"), {
            method: "POST",
            body: { email, password }
        });
    } catch (error) {
        if (error instanceof ApiError && (error.status === 400 || error.status === 401)) {
            throw new ApiError(401, message);
        }
        throw error;
    }
}

async function verifyCurrentPassword(req, session, password) {
    await rateLimit(req, `reauth:${session.user.id}`, 8, 900);
    const proof = await passwordLogin(
        session.user.email,
        password,
        "A senha atual está incorreta."
    );
    if (proof?.access_token) {
        await supabase(authPath("/logout?scope=local"), {
            method: "POST",
            token: proof.access_token
        });
    }
}

async function handleAuth(req, ctx, path, body) {
    if (path === "/api/auth/oauth" && req.method === "GET") {
        const provider = new URL(req.url || "/", "http://localhost").searchParams.get("provider") || "";
        const allowedProviders = new Set(["google", "apple", "facebook"]);
        if (!allowedProviders.has(provider)) throw new ApiError(400, "Provedor de acesso inválido.");
        const settings = config();
        if (!settings.siteUrl) throw new ApiError(503, "Configure ATOM_SITE_URL antes de ativar o acesso social.");
        const redirectTo = redirectUrl();
        const authorizeUrl = new URL(authPath("/authorize"), settings.url);
        authorizeUrl.searchParams.set("provider", provider);
        authorizeUrl.searchParams.set("redirect_to", redirectTo);
        let response;
        try {
            response = await fetch(authorizeUrl.toString(), {
                method: "GET",
                headers: { apikey: settings.anonKey },
                redirect: "manual"
            });
        } catch {
            throw new ApiError(502, "Não foi possível conectar ao provedor de acesso.");
        }
        const destination = response.headers.get("location");
        if (![301, 302, 303, 307, 308].includes(response.status) || !destination) {
            throw new ApiError(503, "Este provedor ainda não está ativado na configuração de autenticação da ATOM.");
        }
        return { body: { url: destination } };
    }

    if (path === "/api/auth/signup" && req.method === "POST") {
        const name = safeText(body.name, "Nome", 2, 120);
        const email = validateEmail(body.email);
        const password = validatePassword(body.password);
        if (body.website) return { status: 201, body: { verification_required: true } };
        const result = await supabase(authPath(`/signup?redirect_to=${encodeURIComponent(redirectUrl())}`), {
            method: "POST",
            body: { email, password, data: { name } }
        });
        const session = result?.session || (
            result?.access_token && result?.refresh_token
                ? { access_token: result.access_token, refresh_token: result.refresh_token }
                : null
        );
        if (session) storeSession(ctx, session, false);
        return {
            status: 201,
            body: { verification_required: !session, message: !session ? "Confirme seu e-mail para entrar." : undefined }
        };
    }

    if (path === "/api/auth/login" && req.method === "POST") {
        const email = validateEmail(body.email);
        const password = validatePassword(body.password, { current: true });
        await rateLimit(req, `login:${email}`, 12, 900);
        let session;
        try {
            session = await passwordLogin(email, password, "E-mail ou senha inválidos. Se a conta for nova, confirme o e-mail.");
        } catch (error) {
            if (error instanceof ApiError && error.status === 401) await recordSecurityEvent(req, "login_failed", email);
            throw error;
        }
        const profile = await getProfile(session.user.id);
        if (profile.role === "admin") {
            const factors = await getFactorList(session.access_token);
            const result = await startMfaLogin(ctx, session, factors, body.remember === true);
            await recordSecurityEvent(req, result.mfa_required ? "admin_mfa_challenge" : "admin_mfa_enrollment_required", email);
            return { body: result };
        }
        storeSession(ctx, session, body.remember === true);
        await recordSecurityEvent(req, "login_success", email);
        await recordActivity(session.user.id, "login");
        return { body: { role: "client" } };
    }

    if (path === "/api/auth/admin-verify" && req.method === "POST") {
        const cookies = parseCookies(req.headers.cookie);
        const access = cookies[cookieName("pending_access")];
        const factorId = cookies[cookieName("pending_factor")];
        const expectedChallenge = cookies[cookieName("pending_challenge")];
        const suppliedChallenge = String(body.challenge_id || "");
        if (!access || !factorId || !expectedChallenge ||
            Buffer.byteLength(suppliedChallenge) !== Buffer.byteLength(expectedChallenge) ||
            !timingSafeEqual(Buffer.from(suppliedChallenge), Buffer.from(expectedChallenge))) {
            throw new ApiError(401, "O desafio expirou. Entre novamente.");
        }
        await rateLimit(req, `mfa:${factorId}`, 8, 600);
        const verified = await verifyMfa(access, factorId, expectedChallenge, body.code);
        const user = await authUser(verified.access_token);
        const profile = await getProfile(user.id);
        if (profile.role !== "admin" || decodeJwtPayload(verified.access_token).aal !== "aal2") {
            throw new ApiError(403, "A verificação não concedeu acesso administrativo.");
        }
        const remember = cookies[cookieName("pending_remember")] === "1";
        storeSession(ctx, verified, remember);
        await recordSecurityEvent(req, "admin_login_success", user.email);
        await recordActivity(user.id, "login");
        return { body: { role: "admin" } };
    }

    if (path === "/api/auth/session" && req.method === "POST") {
        let session;
        if (body.access_token && body.refresh_token) {
            const user = await authUser(body.access_token);
            session = { access_token: body.access_token, refresh_token: body.refresh_token, user };
        } else if (body.token_hash && ["signup", "recovery", "email", "email_change"].includes(body.type)) {
            const verified = await supabase(authPath("/verify"), {
                method: "POST",
                body: { token_hash: body.token_hash, type: body.type }
            });
            session = verified?.session || verified;
        } else {
            throw new ApiError(400, "Retorno de autenticação inválido.");
        }
        const user = session.user || await authUser(session.access_token);
        const profile = await getProfile(user.id);
        storeSession(ctx, session, body.remember === true);
        const factors = profile.role === "admin" ? await getFactorList(session.access_token) : [];
        return {
            body: {
                role: profile.role,
                recovery: body.type === "recovery",
                email_change: body.type === "email" || body.type === "email_change",
                mfa_enroll_required: profile.role === "admin" &&
                    decodeJwtPayload(session.access_token).aal !== "aal2" &&
                    !factors.some(item => item.factor_type === "totp" && item.status === "verified")
            }
        };
    }

    if (path === "/api/auth/logout" && req.method === "POST") {
        const cookies = parseCookies(req.headers.cookie);
        const access = cookies[cookieName("access")];
        if (access) {
            try {
                await supabase(authPath("/logout?scope=local"), { method: "POST", token: access });
            } catch (error) {
                if (!(error instanceof ApiError) || error.status !== 401) throw error;
            }
        }
        clearSessionCookies(ctx);
        clearCookie(ctx, "csrf", false);
        return { body: { ok: true } };
    }

    if (path === "/api/auth/resend-verification" && req.method === "POST") {
        const email = validateEmail(body.email);
        try {
            await supabase(authPath(`/resend?redirect_to=${encodeURIComponent(redirectUrl())}`), {
                method: "POST",
                body: { type: "signup", email }
            });
        } catch (error) {
            if (!(error instanceof ApiError) || ![400, 404].includes(error.status)) throw error;
        }
        return { body: { ok: true } };
    }

    if (path === "/api/auth/recover" && req.method === "POST") {
        const email = validateEmail(body.email);
        await rateLimit(req, `recover:${email}`, 5, 3600);
        try {
            await supabase(authPath(`/recover?redirect_to=${encodeURIComponent(redirectUrl("?reset=1"))}`), {
                method: "POST",
                body: { email }
            });
        } catch (error) {
            if (!(error instanceof ApiError) || ![400, 404].includes(error.status)) throw error;
        }
        return { body: { ok: true } };
    }

    if (path === "/api/auth/reset" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        const password = validatePassword(body.password);
        await supabase(authPath("/user"), { method: "PUT", token: session.access, body: { password } });
        clearSessionCookies(ctx);
        return { body: { ok: true } };
    }

    return null;
}

async function handleAccount(req, ctx, path, body) {
    if (path === "/api/me" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        const [requests, projects] = await Promise.all([
            supabase(restPath("requests", `user_id=eq.${session.user.id}&select=id,project_name,site_type,status,created_at&order=created_at.desc`), { token: session.access }),
            supabase(restPath("projects", `user_id=eq.${session.user.id}&select=id,name,status,updated_at&order=updated_at.desc`), { token: session.access })
        ]);
        return { body: { user: safeUser(session.profile, session.user, session.aal), requests, projects } };
    }

    if (path === "/api/settings" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        const preferences = await getPreferences(session.user.id, session.access);
        return { body: { user: safeUser(session.profile, session.user, session.aal), preferences } };
    }
    if (path === "/api/settings" && req.method === "PUT") {
        const session = await requireSession(req, ctx);
        const preferences = await savePreferences(session.user.id, session.access, body);
        return { body: { preferences } };
    }

    if (path === "/api/profile" && req.method === "PUT") {
        const session = await requireSession(req, ctx);
        const name = safeText(body.name, "Nome", 2, 120);
        await supabase(restPath("profiles", `id=eq.${session.user.id}`), {
            method: "PATCH",
            token: session.access,
            prefer: "return=minimal",
            body: { name }
        });
        await recordActivity(session.user.id, "profile_updated");
        return { body: { ok: true } };
    }

    if (path === "/api/account/sessions" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        return {
            body: {
                sessions: [{
                    current: true,
                    device: req.headers["user-agent"] || "",
                    created_at: session.user.last_sign_in_at || session.user.created_at || new Date().toISOString()
                }]
            }
        };
    }
    if (path === "/api/account/sessions" && req.method === "DELETE") {
        const session = await requireSession(req, ctx);
        await supabase(authPath("/logout?scope=others"), { method: "POST", token: session.access });
        await recordActivity(session.user.id, "other_sessions_revoked");
        return { body: { revoked: true } };
    }

    if (path === "/api/account/activity" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        const activities = await supabase(
            restPath("activities", `user_id=eq.${session.user.id}&select=action,details,created_at&order=created_at.desc&limit=100`),
            { token: session.access }
        );
        return { body: { activities } };
    }

    if (path === "/api/account/export" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        const [preferences, requests, projects, activities] = await Promise.all([
            getPreferences(session.user.id, session.access),
            supabase(restPath("requests", `user_id=eq.${session.user.id}&select=id,project_name,site_type,objective,description,features,visual_references,deadline,additional_info,status,created_at&order=created_at.desc`), { token: session.access }),
            supabase(restPath("projects", `user_id=eq.${session.user.id}&select=id,request_id,name,description,status,observations,created_at,updated_at&order=created_at.desc`), { token: session.access }),
            supabase(restPath("activities", `user_id=eq.${session.user.id}&select=action,details,created_at&order=created_at.desc&limit=1000`), { token: session.access })
        ]);
        return {
            body: {
                exported_at: new Date().toISOString(),
                user: safeUser(session.profile, session.user, session.aal),
                preferences, requests, projects, activities
            }
        };
    }

    if (path === "/api/account/password" && req.method === "PUT") {
        const session = await requireSession(req, ctx);
        const currentPassword = validatePassword(body.current_password, { current: true });
        const newPassword = validatePassword(body.new_password);
        if (currentPassword === newPassword) throw new ApiError(400, "Escolha uma senha diferente da atual.");
        await verifyCurrentPassword(req, session, currentPassword);
        await supabase(authPath("/user"), {
            method: "PUT", token: session.access, body: { password: newPassword }
        });
        await supabase(authPath("/logout?scope=others"), { method: "POST", token: session.access });
        await recordActivity(session.user.id, "password_changed");
        return { body: { ok: true } };
    }

    if (path === "/api/account/email-change" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        if (session.profile.role === "admin") {
            throw new ApiError(403, "O e-mail administrativo só pode ser alterado por um administrador do projeto.");
        }
        const email = validateEmail(body.email);
        const password = validatePassword(body.current_password, { current: true });
        await verifyCurrentPassword(req, session, password);
        await supabase(authPath(`/user?redirect_to=${encodeURIComponent(redirectUrl("?email-change=1"))}`), {
            method: "PUT",
            token: session.access,
            body: { email }
        });
        return { body: { ok: true } };
    }

    if (path === "/api/account/email-change/confirm" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        return { body: { ok: true, email: session.user.email } };
    }

    if (path === "/api/account" && req.method === "DELETE") {
        const session = await requireSession(req, ctx);
        if (body.confirmation !== "EXCLUIR") throw new ApiError(400, "Confirmação inválida.");
        const password = validatePassword(body.current_password, { current: true });
        await verifyCurrentPassword(req, session, password);
        await recordSecurityEvent(req, "account_deleted", session.user.email);
        await supabase(authPath(`/admin/users/${encodeURIComponent(session.user.id)}`), {
            method: "DELETE", admin: true
        });
        clearSessionCookies(ctx);
        return { body: { ok: true } };
    }

    if (path === "/api/account/mfa" && req.method === "GET") {
        const session = await requireSession(req, ctx);
        const factors = await getFactorList(session.access);
        return { body: { factors: factors.filter(item => item.factor_type === "totp"), aal: session.aal } };
    }

    if (path === "/api/account/mfa/enroll" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        if (session.profile.role !== "admin") {
            throw new ApiError(403, "A autenticação multifator está disponível apenas para a conta administrativa.");
        }
        const factors = await getFactorList(session.access);
        if (factors.some(item => item.factor_type === "totp" && item.status === "verified")) {
            throw new ApiError(409, "A autenticação em duas etapas já está configurada.");
        }
        for (const factor of factors.filter(item =>
            item.factor_type === "totp" && item.status !== "verified"
        )) {
            await supabase(authPath(`/factors/${encodeURIComponent(factor.id)}`), {
                method: "DELETE",
                token: session.access
            });
        }
        const enrolled = await supabase(authPath("/factors"), {
            method: "POST",
            token: session.access,
            body: { factor_type: "totp", friendly_name: "ATOM Admin" }
        });
        if (!enrolled?.id || !enrolled?.totp?.qr_code || !enrolled?.totp?.secret) {
            throw new ApiError(502, "O serviço não retornou os dados de configuração do autenticador.");
        }
        return {
            body: {
                factor_id: enrolled.id,
                qr_code: enrolled.totp.qr_code,
                secret: enrolled.totp.secret,
                uri: enrolled.totp.uri
            }
        };
    }

    if (path === "/api/account/mfa/verify" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        if (session.profile.role !== "admin") throw new ApiError(403, "Acesso administrativo necessário.");
        const factorId = safeText(body.factor_id, "Fator de autenticação", 10, 100);
        const challenge = await supabase(authPath(`/factors/${encodeURIComponent(factorId)}/challenge`), {
            method: "POST", token: session.access, body: {}
        });
        if (!challenge?.id) throw new ApiError(502, "Não foi possível iniciar a verificação.");
        await rateLimit(req, `mfa-enrollment:${factorId}`, 8, 600);
        const verified = await verifyMfa(session.access, factorId, challenge.id, body.code);
        const user = await authUser(verified.access_token);
        const profile = await getProfile(user.id);
        if (profile.role !== "admin" || decodeJwtPayload(verified.access_token).aal !== "aal2") {
            throw new ApiError(403, "A verificação não concedeu nível de segurança elevado.");
        }
        const remember = parseCookies(req.headers.cookie)[cookieName("remember")] === "1";
        storeSession(ctx, verified, remember);
        await recordSecurityEvent(req, "admin_mfa_verified", user.email);
        return { body: { enabled: true, aal: "aal2" } };
    }

    return null;
}

async function handleProjects(req, ctx, path, body) {
    if (path === "/api/requests" && req.method === "POST") {
        const session = await requireSession(req, ctx);
        const requestData = {
            user_id: session.user.id,
            project_name: safeText(body.project_name, "Nome do projeto", 2, 160),
            site_type: safeText(body.site_type, "Tipo de site", 2, 80),
            objective: safeText(body.objective, "Objetivo", 2, 500),
            description: safeText(body.description, "Descrição", 2, 4000),
            features: safeText(body.features, "Funcionalidades", 1, 2000, true),
            visual_references: safeText(body.visual_references, "Referências visuais", 1, 2000, true),
            deadline: safeText(body.deadline, "Prazo", 1, 100, true),
            additional_info: safeText(body.additional_info, "Informações adicionais", 1, 4000, true)
        };
        const result = await supabase(restPath("requests"), {
            method: "POST",
            token: session.access,
            prefer: "return=representation",
            body: requestData
        });
        await recordActivity(session.user.id, "request_created", result?.[0]?.id || null);
        return { status: 201, body: { request: result?.[0] } };
    }

    if (path === "/api/contact" && req.method === "POST") {
        const name = safeText(body.name, "Nome", 2, 120);
        const email = validateEmail(body.email);
        const subject = safeText(body.subject, "Assunto", 2, 180);
        const message = safeText(body.message, "Mensagem", 10, 5000);
        if (body.website) return { status: 202, body: { ok: true } };
        await rateLimit(req, `contact:${email}`, 8, 3600);
        await supabase(restPath("contact_messages"), {
            method: "POST",
            admin: true,
            prefer: "return=minimal",
            body: { name, email, subject, message }
        });
        return { status: 201, body: { ok: true } };
    }

    if (path === "/api/admin/overview" && req.method === "GET") {
        await requireSession(req, ctx, { admin: true });
        const [users, requests, projects, events] = await Promise.all([
            supabase(restPath("profiles", "select=id,name,email,role,email_verified&order=created_at.desc&limit=1000"), { admin: true }),
            supabase(restPath("requests", "select=id,user_id,project_name,status,created_at&order=created_at.desc&limit=1000"), { admin: true }),
            supabase(restPath("projects", "select=id,status"), { admin: true }),
            supabase(restPath("security_events", "select=event_type,email,created_at&order=created_at.desc&limit=100"), { admin: true })
        ]);
        return {
            body: {
                total_clients: users.filter(user => user.role === "client").length,
                total_requests: requests.length,
                active_projects: projects.filter(project => project.status !== "Concluído").length,
                completed_projects: projects.filter(project => project.status === "Concluído").length,
                users, requests, security_events: events
            }
        };
    }

    const requestMatch = path.match(/^\/api\/admin\/requests\/([^/]+)$/);
    if (requestMatch && req.method === "PATCH") {
        await requireSession(req, ctx, { admin: true });
        if (!REQUEST_STATUSES.includes(body.status)) throw new ApiError(400, "Status de solicitação inválido.");
        const requestId = decodeURIComponent(requestMatch[1]);
        const result = await supabase(restPath("requests", `id=eq.${encodeURIComponent(requestId)}`), {
            method: "PATCH",
            admin: true,
            prefer: "return=representation",
            body: { status: body.status }
        });
        if (!result?.length) throw new ApiError(404, "Solicitação não encontrada.");
        return { body: { ok: true } };
    }

    if (path === "/api/admin/projects" && req.method === "POST") {
        await requireSession(req, ctx, { admin: true });
        const userId = safeText(body.user_id, "ID do cliente", 36, 36);
        if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(userId)) {
            throw new ApiError(400, "Informe um ID de cliente válido.");
        }
        const name = safeText(body.name, "Nome do projeto", 2, 160);
        if (!PROJECT_STATUSES.includes(body.status)) throw new ApiError(400, "Status de projeto inválido.");
        const clients = await supabase(
            restPath("profiles", `id=eq.${encodeURIComponent(userId)}&role=eq.client&select=id`),
            { admin: true }
        );
        if (!clients?.length) throw new ApiError(404, "Conta de cliente não encontrada.");
        const requestId = body.request_id
            ? safeText(body.request_id, "Referência da solicitação", 1, 100)
            : null;
        if (requestId) {
            const linkedRequest = await supabase(
                restPath("requests", `id=eq.${encodeURIComponent(requestId)}&user_id=eq.${encodeURIComponent(userId)}&select=id`),
                { admin: true }
            );
            if (!linkedRequest?.length) throw new ApiError(400, "A solicitação não pertence a esse cliente.");
        }
        const result = await supabase(restPath("projects"), {
            method: "POST",
            admin: true,
            prefer: "return=representation",
            body: {
                user_id: userId,
                request_id: requestId,
                name,
                status: body.status,
                description: safeText(body.description, "Descrição", 1, 4000, true),
                observations: safeText(body.observations, "Observações", 1, 4000, true)
            }
        });
        return { status: 201, body: { project: result?.[0] } };
    }

    return null;
}

async function dispatch(req, res) {
    const ctx = { cookies: [], session: null };
    const path = parsePath(req);
    try {
        if (req.method === "OPTIONS") {
            res.statusCode = 204;
            res.end();
            return;
        }
        if (path === "/api/csrf" && req.method === "GET") {
            const cookies = parseCookies(req.headers.cookie);
            let token = cookies[cookieName("csrf")];
            if (!token || token.length < 32) {
                token = randomBytes(32).toString("hex");
                setCookie(ctx, "csrf", token, { httpOnly: false });
            }
            json(res, ctx, 200, { csrf: token });
            return;
        }
        if (!path.startsWith("/api/")) throw new ApiError(404, "Rota não encontrada.");
        if (!["GET", "POST", "PUT", "PATCH", "DELETE"].includes(req.method)) {
            res.setHeader("Allow", "GET, POST, PUT, PATCH, DELETE");
            throw new ApiError(405, "Método não permitido.");
        }
        if (["POST", "PUT", "PATCH", "DELETE"].includes(req.method)) {
            assertSameOrigin(req);
            const csrfExempt = [
                "/api/auth/login",
                "/api/auth/signup",
                "/api/auth/recover",
                "/api/auth/resend-verification",
                "/api/auth/session",
                "/api/contact"
            ].includes(path);
            if (!csrfExempt) requireCsrf(req);
        }
        const body = ["POST", "PUT", "PATCH", "DELETE"].includes(req.method)
            ? await readBody(req)
            : {};

        let result = await handleAuth(req, ctx, path, body);
        if (!result) result = await handleAccount(req, ctx, path, body);
        if (!result) result = await handleProjects(req, ctx, path, body);
        if (!result) throw new ApiError(404, "Rota não encontrada.");
        json(res, ctx, result.status || 200, result.body);
    } catch (error) {
        if (!(error instanceof ApiError)) console.error("ATOM API request failed:", error.message);
        const status = error instanceof ApiError ? error.status : 500;
        const message = error instanceof ApiError
            ? error.message
            : "O serviço ATOM encontrou um erro inesperado.";
        json(res, ctx, status, { error: message });
    }
}

module.exports = dispatch;
