[README.md](https://github.com/user-attachments/files/35756589/README.md)
# ATOM — Site institucional e plataforma

## Requisitos

- Python 3.10 ou superior
- Dependências listadas em `requirements.txt`

## Instalação

```powershell
cd C:\Users\user\Documents\site.atm
py -m pip install -r requirements.txt
Copy-Item .env.example .env
py app.py
```

Abra `http://localhost:5000`.

## Configuração

- `APP_URL`: URL pública da aplicação; atualize-a antes de publicar para que os links de verificação apontem ao domínio correto.
- `FLASK_ENV=production`: ativa o cookie Secure.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURE`, `SMTP_USER`, `SMTP_PASS` e `SMTP_FROM`: configure o Gmail com SMTP e uma senha de app. O valor secreto fica somente em `.env` local ou no gerenciador de segredos do provedor; nunca no código, Git ou neste chat.
- `ADMIN_EMAIL`: e-mail que receberá a função administrativa ao criar a conta. Defina-o no `.env` antes do cadastro e reinicie o servidor; contas existentes não mudam de função automaticamente.

O `.env.example` já indica `atomtechnologies2026@gmail.com` como remetente e e-mail administrador, mas deixa `SMTP_PASS` vazio. Ative a verificação em duas etapas na conta Google, gere uma senha de app e configure esse segredo localmente ou nas variáveis do serviço de hospedagem. A conta administrativa só pode entrar após confirmar o endereço pelo link enviado. Depois de confirmar e entrar, a aplicação abre `admin.html`.

Se sua conta já existir, confirme primeiro o endereço pelo link enviado. Para promover uma conta já confirmada, faça uma cópia de `data/atom.db` e execute, no PowerShell a partir da pasta do projeto:

```powershell
py -c "import sqlite3; c=sqlite3.connect('data/atom.db'); r=c.execute('UPDATE users SET role=? WHERE email=? AND email_verified=1', ('admin', 'SEU_EMAIL')); c.commit(); print('Contas atualizadas:', r.rowcount); c.close()"
```

## Segurança

Senhas são armazenadas com bcrypt. Sessões e tokens de recuperação são aleatórios e registrados no SQLite. O backend exige CSRF para operações autenticadas que alteram dados. Consultas SQLite usam parâmetros vinculados. Respostas incluem cabeçalhos básicos de segurança.

## Persistência

O banco real fica em `data/atom.db`. Faça cópias protegidas desse arquivo e mantenha o diretório fora do acesso público. Em produção, execute HTTPS e configure `FLASK_ENV=production`.

## Organização do projeto

- `app.py`: servidor Flask, APIs e inicialização do SQLite.
- `requirements.txt`: dependências do backend.
- `ATOM/Inicio/`: páginas institucionais e da plataforma.
- `ATOM/Inicio/styles/`: estilos específicos da plataforma e da interação 3D.
- `ATOM/Inicio/scripts/`: interações da interface, incluindo revelação ao rolar, navegação, autenticação, formulários e painéis.
- `ATOM/Inicio/assets/`: imagens e recursos visuais do site.
