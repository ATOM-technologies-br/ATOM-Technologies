# ATOM Technologies

Site institucional estático da ATOM, com área de clientes e painel administrativo. A publicação usa arquivos estáticos e uma função serverless Node.js na Vercel; autenticação, dados e políticas de acesso usam Supabase. O site não inicia Flask nem depende de SQLite na Vercel.

## Estrutura

- `ATOM/Inicio/`: páginas, estilos, imagens e scripts do site.
- `ATOM/Inicio/scripts/`: autenticação, área do cliente, configurações e painel administrativo.
- `api/[...path].js`: rota catch-all `/api/*` da Vercel.
- `server/atom-api.js`: endpoints, sessão protegida por cookies e acesso servidor-servidor ao Supabase.
- `supabase/migrations/`: esquema, RLS e limitação de tentativas do backend.
- `index.html`: entrada do domínio, redireciona para a página inicial do site.

Os arquivos Python que ainda possam existir são código local antigo e não são incluídos no deploy (`.vercelignore`). A base SQLite local, se existir, **não é importada** para o Supabase.

## Publicar na Vercel

1. Importe o repositório no painel da Vercel e defina **Root Directory** como `site.atm` (a pasta que contém este README, `package.json` e `vercel.json`).
2. Selecione **Other** como framework. Não configure um entrypoint Flask, comando de build ou diretório `dist`; os arquivos do site são servidos diretamente.
3. Configure estas variáveis em **Settings → Environment Variables** para Production e Preview:

   | Variável | Valor |
   | --- | --- |
   | `SUPABASE_URL` | URL HTTPS do projeto Supabase |
   | `SUPABASE_ANON_KEY` | Chave publishable/anon do projeto |
   | `SUPABASE_SERVICE_ROLE_KEY` | Chave secreta de servidor do projeto |
   | `ATOM_COOKIE_SECRET` | Segredo aleatório com pelo menos 32 caracteres |
   | `ATOM_SITE_URL` | URL pública do site, sem barra final |

   Gere um segredo localmente com `py -c "import secrets; print(secrets.token_urlsafe(48))"`. Cadastre o valor diretamente na Vercel; nunca o coloque no JavaScript, Git ou chat. A chave `SUPABASE_SERVICE_ROLE_KEY` também deve existir **somente** nas variáveis privadas da Vercel.

4. No Supabase, em **Authentication → URL Configuration**, defina o Site URL para o domínio público e permita também a URL de retorno `https://SEU-DOMINIO/ATOM/Inicio/auth.html`. Acrescente os domínios de Preview que pretende testar. Confirmação de e-mail e recuperação de senha dependem desses endereços.
5. Publique o projeto. A raiz `/` redireciona para `ATOM/Inicio/front-end.html`; confirme que o domínio e as páginas `auth.html` e `settings.html` abrem por HTTPS.

O deploy não deve enviar `.env`, `data/`, bancos SQLite, chaves locais, migrações SQL nem código Python. As regras estão em `.vercelignore` e `.gitignore`.

## Supabase e contas

As migrações em `supabase/migrations/` criam perfis, preferências, solicitações, projetos, atividades, contatos e eventos de segurança com RLS. A função de limite de tentativas só é executável pela chave de serviço. Ela é usada pela API para cadastro, login, recuperação e contato.

Para criar o primeiro administrador:

1. Cadastre uma conta pela página de acesso e confirme o e-mail.
2. No Supabase, localize o UUID dessa conta em **Authentication → Users**.
3. No SQL Editor do Supabase, altere somente o papel desse UUID:

   ```sql
   update public.profiles
   set role = 'admin'
   where id = 'UUID_DA_CONTA' and role = 'client';
   ```

   Nunca aceite papel administrativo enviado pelo navegador ou por metadados de cadastro.
4. Entre no site com essa conta. No primeiro acesso, será direcionada a **Configurações → Segurança** para cadastrar um autenticador TOTP (por exemplo, um aplicativo autenticador compatível). Depois, cada login administrativo exige o código temporário do autenticador.

Configure também um provedor SMTP nas configurações de autenticação do Supabase para que confirmações de cadastro, recuperação de senha e alteração de e-mail sejam entregues de forma confiável.
Ainda não há códigos de recuperação nem remoção de MFA pela interface; se o administrador perder o autenticador, a recuperação exige um operador autorizado no projeto Supabase.

Os cookies de sessão são `HttpOnly`, `SameSite=Lax` e `Secure` em produção. A API valida a origem e o token CSRF nas operações autenticadas. Consultas de clientes usam o JWT do próprio usuário e as políticas RLS; ações privilegiadas usam a chave de serviço somente no servidor e verificam novamente o perfil e o nível MFA antes de executar.

## Desenvolvimento e validação

Use Node.js 20 ou superior para executar a função localmente; instale a CLI Vercel e execute `vercel dev` a partir da raiz `site.atm` após configurar as variáveis de ambiente em `.env.local` (não adicione esse arquivo ao Git). O deploy usa a mesma função `/api/*` da produção.

Verifique pelo navegador:

- páginas públicas e links entre páginas;
- cadastro, confirmação por e-mail, login, recuperação e alteração de senha;
- configurações de conta e preferências;
- solicitação de projeto na conta do cliente;
- primeiro cadastro TOTP e login administrativo com segundo fator;
- autorização do painel, alteração de status e criação de projetos;
- exclusão de conta e encerramento de sessões.

Os dados existentes no SQLite não são migrados automaticamente. Faça uma exportação e planeje uma importação validada separadamente antes de encerrar qualquer serviço antigo. Não publique o painel como mecanismo de segurança: as páginas HTML são estáticas; a autorização de cada dado e operação é aplicada pela API.
