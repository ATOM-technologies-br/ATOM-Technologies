window.atomApiErrorMessage = function (url, status, invalidResponse = false) {
    const path = String(url).split(/[?#]/, 1)[0];

    if (window.location.protocol === "file:") {
        return "Abra o site pelo servidor da ATOM; arquivos locais não se conectam à plataforma.";
    }

    if (status === 0) {
        return "Sem conexão com o serviço. Verifique sua internet e tente novamente.";
    }

    if (invalidResponse) {
        if (status === 404) return "O servidor da plataforma não está configurado neste endereço.";
        if (path.endsWith("/signup")) return "Não foi possível criar a conta agora. Tente novamente mais tarde.";
        if (path.endsWith("/login")) return "Não foi possível entrar agora. Tente novamente mais tarde.";
        return "O serviço não está disponível no momento. Tente novamente mais tarde.";
    }

    if (status === 400) {
        if (path.endsWith("/signup")) return "Confira o nome e o e-mail. A senha precisa ter pelo menos 12 caracteres.";
        if (path.endsWith("/login")) return "Informe um e-mail válido e sua senha.";
        if (path.endsWith("/admin-verify")) return "O código informado é inválido ou expirou. Entre novamente para receber outro.";
        if (path.endsWith("/reset")) return "A nova senha não atende aos requisitos.";
        return "Confira os dados preenchidos e tente novamente.";
    }

    if (status === 401) {
        if (path.endsWith("/admin-verify")) return "Código incorreto. Confira o e-mail e tente novamente.";
        return path.endsWith("/login")
            ? "E-mail ou senha incorretos."
            : "Sua sessão expirou. Entre novamente.";
    }

    if (status === 403) {
        return path.endsWith("/login")
            ? "Confirme seu e-mail pelo link enviado antes de entrar."
            : "Você não tem permissão para realizar esta ação.";
    }

    if (status === 404) {
        return path.endsWith("/resend-verification")
            ? "Não encontramos um cadastro pendente para esse e-mail."
            : "Este recurso não está disponível nesta versão do site.";
    }

    if (status === 409) {
        if (path.endsWith("/signup")) return "Este e-mail já está cadastrado. Tente entrar.";
        if (path.endsWith("/resend-verification")) return "Este e-mail já foi confirmado.";
    }

    if (status === 429) {
        if (path.endsWith("/admin-verify")) return "Limite de tentativas atingido. Entre novamente para receber outro código.";
        return "Muitas tentativas. Aguarde alguns minutos e tente novamente.";
    }

    if (status === 503) {
        if (path.endsWith("/signup")) return "Não foi possível enviar o e-mail de confirmação. Tente novamente mais tarde.";
        if (path.endsWith("/login")) return "Não foi possível enviar o código de acesso. Tente novamente mais tarde.";
        return "Não foi possível enviar o e-mail agora. Tente novamente mais tarde.";
    }

    if (status >= 500) {
        return "O serviço está indisponível no momento. Tente novamente mais tarde.";
    }

    return "Não foi possível concluir. Tente novamente.";
};
