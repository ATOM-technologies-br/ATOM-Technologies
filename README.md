[README.md](https://github.com/user-attachments/files/35758785/README.md)
# ATOM — Site e plataforma web

O projeto reúne o site institucional, a área de clientes e o painel administrativo em uma aplicação Flask. GitHub Pages hospeda somente arquivos estáticos e não executa as APIs, sessões, cadastro ou envio de e-mails; para usar essas funções, publique o site e o backend na mesma origem PythonAnywhere.

## Executar localmente

Requisitos: Python 3.10+ e as dependências em `requirements.txt`.

```powershell
cd C:\Users\user\Documents\site.atm
py -m pip install -r requirements.txt
Copy-Item .env.example .env
py app.py
```

Abra `http://localhost:5000`. Para desenvolvimento, mantenha `FLASK_ENV=development`. O SQLite é criado em `data/atom.db`; para testes isolados, `ATOM_DB_PATH` pode apontar para outro arquivo.

## Publicar no PythonAnywhere

1. Envie ou clone a pasta do projeto no diretório persistente da sua conta PythonAnywhere. O arquivo `app.py`, o `.env` e a pasta `data` devem permanecer acessíveis ao usuário da aplicação.
2. Crie um virtualenv compatível com a versão Python selecionada na aba **Web**, instale `requirements.txt` nele e configure esse virtualenv para o web app.
3. Na aba **Web**, crie/configure uma aplicação Flask e edite o arquivo WSGI gerado. Ajuste o caminho para o diretório real do projeto:

   ```python
   import sys

   project_path = "/home/SEU_USUARIO/site.atm"
   if project_path not in sys.path:
       sys.path.insert(0, project_path)

   from app import app as application
   ```

4. Crie o `.env` no servidor, fora de qualquer pasta pública. Defina `APP_URL` como o endereço HTTPS público do web app, `FLASK_ENV=production`, `ADMIN_EMAIL` e as configurações SMTP. Gere um `SESSION_SECRET` forte no próprio servidor (`python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`) e guarde-o apenas no `.env`/segredo do serviço.
5. Configure `SMTP_USER`, `SMTP_PASS` e `SMTP_FROM` para o Gmail ATOM. `SMTP_PASS` deve ser uma senha de app do Google, nunca a senha normal da conta. Verifique também se o plano/ambiente PythonAnywhere permite a conexão SMTP configurada.
6. Salve o WSGI, recarregue o web app e teste cadastro, confirmação, login de cliente e MFA administrativo pelo domínio PythonAnywhere. Use sempre HTTPS em produção.

As páginas e as APIs usam caminhos relativos da mesma origem. A URL do GitHub Pages não executa o Flask e não deve ser usada como endereço da aplicação com cadastro ativo.

## Cadastro, e-mail e acesso administrativo

- O link de confirmação é enviado ao e-mail usado no cadastro. O Gmail ATOM é apenas o remetente/configuração SMTP.
- O endereço definido em `ADMIN_EMAIL` é o único que recebe o perfil administrativo; uma conta já confirmada é sincronizada com essa configuração após autenticar a senha.
- Todo login administrativo exige senha e um código temporário de seis dígitos enviado ao e-mail admin. O código expira em 10 minutos e permite no máximo cinco tentativas.
- Senhas novas exigem no mínimo 12 caracteres, são armazenadas com bcrypt e são limitadas a 72 bytes pelo algoritmo.
- A senha de app SMTP, `SESSION_SECRET` e outros segredos não devem ser incluídos no Git, em páginas públicas ou enviados por chat.

## Proteções implementadas e limites

O backend aplica controle de função nas páginas/APIs administrativas, tokens de sessão aleatórios em cookies `HttpOnly`/`SameSite`, `Secure` em produção, validação CSRF em operações autenticadas, limites temporários de login por conta e origem, cadastro/recuperação e MFA, e registro de eventos de autenticação com retenção de 90 dias. IPs são registrados como identificadores HMAC, não em texto simples. Tokens de sessão e de confirmação/recuperação são armazenados como hashes; códigos MFA e identificadores de IP usam HMAC; senhas são armazenadas com bcrypt. Dependabot está configurado para propor atualizações semanais das dependências; revise e teste cada atualização antes de publicar.

A aplicação não cifra todo o conteúdo do SQLite em repouso. Restrinja o acesso ao servidor e ao arquivo do banco, use armazenamento/backups protegidos do provedor e não publique a pasta `data`. O tráfego de produção deve permanecer em HTTPS.

## Organização

- `app.py`: aplicação Flask, APIs, autenticação, SMTP e inicialização SQLite.
- `requirements.txt`: dependências Python.
- `ATOM/Inicio/`: páginas, estilos, scripts e recursos do site.
- `ATOM/Inicio/scripts/`: autenticação, chamadas das APIs e painéis.
- `.env.example`: nomes das configurações; não contém credenciais.
