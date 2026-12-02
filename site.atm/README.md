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

4. Crie o `.env` no servidor, fora de qualquer pasta pública. Defina `APP_URL` como o endereço HTTPS público do web app, `TRUSTED_HOSTS` com os nomes de host permitidos, `FLASK_ENV=production`, `ADMIN_EMAIL` e as configurações SMTP. Gere no servidor um `SESSION_SECRET` e uma `DATA_ENCRYPTION_KEY` (`python3 -c 'import secrets; from cryptography.fernet import Fernet; print("SESSION_SECRET=" + secrets.token_urlsafe(48)); print("DATA_ENCRYPTION_KEY=" + Fernet.generate_key().decode())'`) e guarde ambos apenas no `.env`/gerenciador de segredos. Não reutilize nem publique essas chaves.
5. Configure `SMTP_USER`, `SMTP_PASS` e `SMTP_FROM` para o Gmail ATOM. `SMTP_PASS` deve ser uma senha de app do Google, nunca a senha normal da conta. Verifique também se o plano/ambiente PythonAnywhere permite a conexão SMTP configurada.
6. Salve o WSGI, recarregue o web app e teste cadastro, confirmação, login de cliente e MFA administrativo pelo domínio PythonAnywhere. Use sempre HTTPS em produção.

As páginas e as APIs usam caminhos relativos da mesma origem. A URL do GitHub Pages não executa o Flask e não deve ser usada como endereço da aplicação com cadastro ativo. A configuração Jekyll na raiz do repositório exclui os arquivos `admin.html` e `dashboard.html` da publicação estática; no PythonAnywhere, as rotas Flask servem essas páginas somente após autenticação.

## Cadastro, e-mail e acesso administrativo

- O link de confirmação é enviado ao e-mail usado no cadastro. O Gmail ATOM é apenas o remetente/configuração SMTP.
- O endereço definido em `ADMIN_EMAIL` é o único que recebe o perfil administrativo; uma conta já confirmada é sincronizada com essa configuração após autenticar a senha.
- Todo login administrativo exige senha e um código temporário de seis dígitos enviado ao e-mail admin. O código expira em 10 minutos e permite no máximo cinco tentativas.
- Senhas novas exigem no mínimo 12 caracteres, são armazenadas com bcrypt e são limitadas a 72 bytes pelo algoritmo.
- A senha de app SMTP, `SESSION_SECRET` e outros segredos não devem ser incluídos no Git, em páginas públicas ou enviados por chat.

## Proteções e operação segura

O backend aplica controle de acesso por função, autenticação do lado do servidor, filtros por proprietário em dados de clientes, CSRF nas operações autenticadas, cookies `HttpOnly`/`SameSite` e cookies `__Host-` seguros em produção. Senhas usam bcrypt; tokens de sessão/verificação e códigos MFA não são armazenados em texto simples. Há MFA administrativo, limitação de tentativas, limites de tamanho das requisições, honeypots contra bots simples e monitoramento de eventos de autenticação. Os eventos só podem ser lidos pelo painel administrativo; gatilhos SQLite impedem alteração ou remoção antecipada dos registros recentes. Isso não protege contra alguém com controle direto do servidor ou do arquivo do banco.

Campos de perfil e conteúdo de solicitações, projetos, contatos e e-mails de conta/auditoria são cifrados com Fernet usando `DATA_ENCRYPTION_KEY`; senhas continuam protegidas por hash bcrypt. O e-mail é pesquisável por um índice HMAC separado, sem guardá-lo em texto claro; o índice também depende da chave. A chave de cifragem é indispensável para ler os campos cifrados: mantenha cópias seguras e separadas do banco e dos backups. A migração inicial cifra dados existentes; faça um backup antes de atualizar uma base de produção.

Não substitua `DATA_ENCRYPTION_KEY` por uma chave nova numa base já cifrada: a aplicação recusará abrir o banco para evitar perda de acesso aos dados. Rotação exige re-cifrar a base e os backups com um procedimento coordenado.

SQLite não oferece Row-Level Security (RLS) nem usa uma chave pública de cliente. O navegador não recebe credencial de banco; a aplicação Flask autentica cada solicitação e limita as consultas ao proprietário da sessão. Não coloque uma chave administrativa/de serviço no HTML. Uma chave pública/anon de outro serviço, como Supabase, não substitui autenticação e só é segura com políticas RLS corretas — esse projeto não está conectado ao Supabase.

Configure `ATOM_BACKUP_DIR` para um diretório privado fora da pasta do projeto e execute `py backup_db.py` diariamente por uma tarefa agendada (Task Scheduler/cron ou agendador do provedor). O script usa o backup consistente do SQLite, valida sua integridade, cifra os arquivos com AES-GCM e retém 30 dias. Para restaurar, pare temporariamente a aplicação e execute `py restore_db.py --backup "CAMINHO_DO_BACKUP.sqlite3.enc"`; o banco atual é salvo antes de ser substituído. Faça testes de restauração periodicamente, proteja o diretório e mantenha a chave de cifragem fora dele. Não exponha a pasta `data`, arquivos `.env`, chaves ou backups no servidor estático.

Em produção, use somente HTTPS e o servidor WSGI do provedor; o servidor de desenvolvimento Flask recusa iniciar com `FLASK_ENV=production`. No firewall/grupo de segurança do provedor, permita entrada pública apenas por HTTPS (e HTTP somente para redirecionar a HTTPS); restrinja SSH à VPN ou a endereços de administração confiáveis e não exponha a porta do WSGI nem o SQLite à rede. No PythonAnywhere, aplique as opções de segurança disponíveis no plano/conta, pois o firewall da plataforma não é configurado por este repositório. Dependabot verifica atualizações semanais; revise, teste e publique atualizações regularmente.

Os bancos SQLite apareceram em commits antigos do histórico deste repositório. Eles foram removidos da versão atual e estão ignorados, mas isso não apaga os blobs dos commits já publicados. Não presuma que esses dados foram apagados: verifique a exposição e, se continham dados pessoais, troque credenciais associadas e coordene com o proprietário do GitHub uma limpeza do histórico e a invalidação dos clones existentes. Uma reescrita do histórico não foi feita automaticamente porque altera commits compartilhados e exige force-push coordenado.

## Configurações da conta

A engrenagem reutilizável é carregada por `ATOM/Inicio/scripts/settings.js` em todas as páginas com cabeçalho. A página `settings.html` consulta `GET /api/settings` para determinar a sessão no servidor; dados privados só aparecem após resposta autenticada. Preferências de visitante (região, formato de data e acessibilidade) ficam apenas no `localStorage` do navegador. Preferências de uma conta autenticada são validadas e salvas no SQLite, nunca no armazenamento local do navegador. Mudanças privadas usam CSRF e autorização no backend.

Na área autenticada, o serviço permite atualizar nome, alterar e-mail após confirmação enviada ao novo endereço, trocar senha com validação da senha atual, consultar/encerrar sessões, ver atividades, exportar dados JSON e excluir a conta com confirmação reforçada. A exclusão remove os dados da conta do banco ativo; um evento de segurança cifrado pode permanecer por até 90 dias e backups existentes expiram conforme a retenção de até 30 dias. A alteração de e-mail da conta administrativa deve ser feita por configuração do servidor.

Limitações apresentadas na própria interface: somente Português (Brasil) está traduzido; não há armazenamento de foto de perfil, notificações push/gerais ou MFA de clientes. A verificação adicional por e-mail já existente permanece ativa para a conta administrativa. As preferências de comunicação podem ser salvas, mas não ativam entregas ainda inexistentes. A permissão de notificações do navegador só é solicitada por ação explícita e não cria uma integração de push.

O GitHub Pages serve a página e as opções locais para visitantes, mas não executa Flask, sessões nem APIs de conta. Para recursos autenticados, use a implantação Flask na mesma origem descrita acima. Consulte também `ATOM/Inicio/privacidade.html` e `ATOM/Inicio/termos.html`.

## Organização

- `app.py`: aplicação Flask, APIs, autenticação, SMTP e inicialização SQLite.
- `requirements.txt`: dependências Python.
- `backup_db.py`: backup SQLite validado e cifrado.
- `restore_db.py`: valida e restaura um backup cifrado.
- `ATOM/Inicio/`: páginas, estilos, scripts e recursos do site.
- `ATOM/Inicio/scripts/`: autenticação, chamadas das APIs, painéis e componente compartilhado de configurações.
- `.env.example`: nomes das configurações; não contém credenciais.
