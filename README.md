# SAGS — Backend

O SAGS é o sistema de gerenciamento de salas que desenvolvi como parte do meu TCC. Ele controla blocos, salas, a grade oficial de aulas e as reservas (fixas e avulsas), com aprovação de solicitações e registro de auditoria.

Este repositório é o backend, feito em Django. Ele atende duas interfaces diferentes sobre as mesmas regras de negócio, porque o objetivo do trabalho é comparar abordagens de front-end:

- **API REST (Django REST Framework)**, consumida pelo front-end em React (`sags-pfc`), em `/api/`.
- **Versão server-rendered com HTMX**, feita com templates do Django, sem DRF, em `/htmx/`.

As duas versões reaproveitam os mesmos models, então a única diferença está na camada de apresentação.

## Demonstração

As duas versões estão no ar, sobre o mesmo backend:

- React (SPA): https://sags.pedrojorge.cloud/
- HTMX (server-rendered): https://sags.pedrojorge.cloud/htmx/

## Funcionalidades

- Login por e-mail, sem autocadastro. Usuários são criados por um administrador e trocam a senha no primeiro acesso.
- Permissões por usuário, com um papel exibido na tela (docente, secretaria de curso etc.).
- Cadastro de blocos e salas, com status de disponibilidade.
- Reservas **fixas** (grade do semestre) e **avulsas** (solicitações pontuais), com os status pendente, confirmada, cancelada e concluída.
- Fluxo de aprovação e recusa de solicitações.
- Grade oficial de horários e exceções de calendário.
- Importação e publicação da grade fixa.
- Exportação da grade de uma sala em PDF (ReportLab).
- Registro de auditoria das ações (criação, aprovação, recusa, cancelamento e gestão de usuários).

## Tecnologias

- Python e Django 5.2
- Django REST Framework (autenticação por token)
- PostgreSQL (`psycopg`)
- HTMX e templates do Django (versão `/htmx/`)
- django-cors-headers, python-decouple, WhiteNoise e Gunicorn
- ReportLab (geração de PDF)

## Estrutura

```
core/        configurações do projeto e urls raiz
usuarios/    usuário customizado, permissões e autenticação
salas/       blocos e salas
reservas/    reservas, auditoria e comando de carga de dados
calendario/  horários da grade oficial e exceções
web/         versão HTMX (views, templates, templatetags, PDF)
```

## Como rodar localmente

1. Crie e ative um ambiente virtual e instale as dependências:

   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows
   pip install -r requirements.txt
   ```

2. Crie o banco no PostgreSQL (eu uso `sags_db` com o usuário `sags_user`).

3. Copie o `.env.example` para `.env` e preencha os valores:

   ```bash
   copy .env.example .env
   ```

   | Variável | Para que serve |
   | --- | --- |
   | `DJANGO_SECRET_KEY` | chave secreta do Django |
   | `DJANGO_DEBUG` | `True` em desenvolvimento |
   | `DJANGO_ALLOWED_HOSTS` | hosts permitidos, separados por vírgula |
   | `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | conexão com o Postgres |
   | `DB_SSLREQUIRE` | `True` quando o banco exige SSL (banco hospedado) |
   | `CORS_ALLOWED_ORIGINS` | origens do front React em desenvolvimento |

4. Aplique as migrations e carregue os dados de exemplo:

   ```bash
   python manage.py migrate
   python manage.py seed_mock_data            # não apaga o que já existe
   python manage.py seed_mock_data --limpar   # apaga as tabelas antes de carregar
   ```

   O comando cria os mesmos dados do mock do front React. Os usuários de exemplo usam e-mails fictícios do domínio `exemplo.edu.br` (por exemplo, `responsavel.prograd@exemplo.edu.br`) e todos têm a senha `sags2026`. Essa senha serve só para testes locais: em um servidor acessível pela internet, troque-a ou crie usuários próprios com senha forte.

5. Crie um superusuário, se quiser acessar o `/admin/`, e suba o servidor:

   ```bash
   python manage.py createsuperuser
   python manage.py runserver
   ```

## Rotas principais

| Rota | O que é |
| --- | --- |
| `/api/auth/` | login, logout, troca de senha e `me` |
| `/api/` | salas, calendário e reservas (API REST) |
| `/htmx/` | versão server-rendered do sistema |
| `/admin/` | administração do Django |

## Deploy

O projeto roda em contêineres com Docker Compose (`deploy/docker-compose.yml`):

- **Caddy**: recebe as requisições (HTTPS automático), serve o build do React e encaminha `/api/`, `/htmx/` e `/admin/` ao Django.
- **Django + Gunicorn**: atende a API e a versão HTMX; o WhiteNoise serve os estáticos.
- **PostgreSQL**: banco próprio, acessível apenas pela rede interna do Docker.

O Compose espera os dois repositórios lado a lado, nas pastas `backend/` (este repositório) e `frontend/` (`sags-pfc`).

1. Copiar `deploy/.env.example` para `deploy/.env` e preencher. Em produção, `DJANGO_DEBUG` fica em `False`, a `DJANGO_SECRET_KEY` é obrigatória (sem ela o Django não inicia) e própria do ambiente e os hosts e origens (`DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`) correspondem ao domínio usado.
2. Subir os serviços, dentro de `deploy/`:

   ```bash
   docker compose up -d --build
   ```

3. Para atualizar depois de novas alterações: `git pull` nos dois repositórios e o mesmo comando acima. As migrations são aplicadas na inicialização do container do Django.

Os dados de exemplo e as contas são criados com `docker compose exec django python manage.py seed_mock_data`.

## Sobre o TCC

O front-end em React fica em outro repositório (`sags-pfc`). A ideia de manter a versão HTMX ao lado da API é poder comparar as duas abordagens usando exatamente o mesmo backend e as mesmas regras de negócio.
