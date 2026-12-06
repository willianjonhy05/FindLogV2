# FindLog V2

Sistema web multi-institucional de gerenciamento de **achados e perdidos** desenvolvido em Django, projetado para operação real em campi escolares, universidades e instituições públicas ou privadas.

---

## Principais Recursos

- **Vitrine Pública via QR Code (`/vitrine/<slug>/`):** consulta somente leitura sem login, com pré-seleção por prédio (`?predio=A`), chips de filtro rápido mobile-first, instruções de retirada e proteção LGPD para documentos/cartões (`contem_dados_sensiveis`).
- **Cadeia de Custódia Imutável (`HistoricoMovimentacaoItem`):** registro automático de cadastro, transferências de guarda, mudanças de status, reivindicações, devoluções presenciais e arquivamento.
- **Segurança & LGPD:** upload validado via Pillow com remoção de EXIF e conversão para `.webp` + thumbnail otimizada (com desfoque automático quando contém dados sensíveis), rate limiting em autenticação, senha provisória com expiração curta e validação antifraude (`caracteristica_oculta`) nas reivindicações.
- **Arquitetura em Camada de Serviços (`findlog/services/`):** regras de negócio, transações atômicas e transições de estado isoladas em `item_service`, `reivindicacao_service` e `perfil_service`.
- **Deploy Portátil com Docker:** pronto para servidor provisório ou servidor oficial do campus com `Dockerfile`, `docker-compose.yml`, PostgreSQL 16, Nginx e rotina de backup automatizado.

---

## Como Executar em Produção com Docker (Recomendado)

Pré-requisitos no servidor: **Docker** e **Docker Compose** (`docker compose`).

### 1. Clonar o repositório e configurar o `.env`

```bash
git clone https://github.com/willianjonhy05/FindLogV2.git
cd FindLogV2
cp .env.example .env
```

Edite o arquivo `.env` definindo obrigatoriamente:
- `SECRET_KEY`: chave aleatória longa e exclusiva de produção.
- `DEBUG=False`
- `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`: domínios/IPs reais do servidor.
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (e os respectivos `DB_NAME`, `DB_USER`, `DB_PASSWORD`).
- *(Opcional em servidor provisório sem HTTPS)*: defina `SECURE_SSL_REDIRECT=False`, `SESSION_COOKIE_SECURE=False` e `CSRF_COOKIE_SECURE=False` até configurar os certificados TLS.

### 2. Construir a imagem e subir os serviços (`db`, `web`, `nginx`)

```bash
docker compose up -d --build
```

Esse comando:
- Inicializa o **PostgreSQL 16** com volume persistente `postgres_data`.
- Constrói a imagem multi-stage do Django com usuário não-root (`findlog`), dependências compiladas, arquivos estáticos coletados (`collectstatic`) e servidor WSGI **Gunicorn**.
- Executa automaticamente as migrações (`migrate --noinput`).
- Sobe o proxy reverso **Nginx** servindo `/static/` e `/media/` (bloqueando execução de scripts em `/media/`) nas portas `80` e `443`.

### 3. Criar o superusuário inicial

```bash
docker compose exec web python manage.py createsuperuser
```

Acesse a aplicação em `http://<ip-ou-dominio>/` (ou `https://<dominio>/` após configurar o TLS).

### 4. Ativar HTTPS (Porta 443 no servidor do campus)

1. Copie `fullchain.pem` e `privkey.pem` para `deploy/nginx/certs/`.
2. Descomente o volume `./deploy/nginx/certs:/etc/nginx/certs:ro` em `docker-compose.yml` e o bloco `server { listen 443 ssl ... }` em `deploy/nginx/findlog.conf`.
3. Garanta `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True` e `CSRF_COOKIE_SECURE=True` no `.env`.
4. Recarregue a stack:

```bash
docker compose up -d --force-recreate nginx web
```

### 5. Rotina de Backup e Arquivamento Automático

- **Backup do PostgreSQL e da pasta `media/`:**

```bash
chmod +x deploy/backup.sh
./deploy/backup.sh
```

Defina `BACKUP_ENCRYPTION_KEY` no `.env` para habilitar criptografia AES-256-CBC automática nos arquivos gerados em `backups/`.

- **Arquivamento periódico de itens expirados** (prazo configurável por instituição, padrão 90 dias):

```bash
docker compose exec web python manage.py arquivar_itens_expirados
```

Exemplo de agendamento no `cron` do servidor host:

```cron
0 2 * * * cd /caminho/para/findlogv2 && ./deploy/backup.sh >> /var/log/findlog_backup.log 2>&1
0 3 * * * cd /caminho/para/findlogv2 && docker compose exec -T web python manage.py arquivar_itens_expirados >> /var/log/findlog_archive.log 2>&1
```

---

## Como Executar Localmente para Desenvolvimento

```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Linux/macOS:
# source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# No .env local para desenvolvimento, ajuste DEBUG=True e deixe DB_ENGINE vazio para usar SQLite
python manage.py migrate
python scripts/popular_tudo.py
python manage.py createsuperuser
python manage.py runserver
```

Para executar a suíte de testes automatizados:

```bash
python manage.py test -v 2
```

Projeto desenvolvido pela **Equipe Primeira Classe de Desenvolvimento**.
