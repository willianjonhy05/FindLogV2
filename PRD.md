# PRD — FindLog V2 (Sistema Multi-Institucional de Achados e Perdidos)

## 1. Visão Geral do Produto

O **FindLog V2** é uma plataforma web multi-institucional desenvolvida em **Django** para o gerenciamento completo do ciclo de vida de objetos achados e perdidos em campi escolares, universidades, órgãos públicos e empresas.

O sistema centraliza o registro ultrarrápido de objetos encontrados pelos servidores da unidade, oferece uma **vitrine pública via QR Code** somente leitura com filtros por prédio e proteção LGPD para documentos/cartões, formaliza reivindicações com validação antifraude, mantém uma **cadeia de custódia imutável** até a devolução presencial ou arquivamento automático e possui infraestrutura portátil via **Docker + PostgreSQL + Nginx**.

---

## 2. Perfis de Acesso e Personas

O controle de acesso é baseado em papéis (`Perfil.TipoUsuario`), isolando operações por nível de permissão e por vínculo institucional (`VinculoInstituicao`):

| Perfil | Código (`tipo`) | Prefixo de Rota | Decorador / Permissão | Principais Responsabilidades |
| :--- | :---: | :---: | :--- | :--- |
| **Visitante Público** | — | `/`, `/vitrine/<slug>/`, `/login/`, `/convite/...`, `/esqueci-senha/` | Público (`AllowAny`) | Consultar a vitrine pública do campus via QR Code (com filtro pré-selecionado por prédio), visualizar landing page, enviar mensagens de contato, autenticar-se, recuperar senha e realizar autocadastro por convite assinado. |
| **Administrador (Superusuário)** | `1` (`is_superuser=True`) | `/adm/` | `@superuser_required` | Gestão global multi-institucional: CRUD de Instituições (incluindo prazo de arquivamento), Categorias, Salas, Usuários/Perfis, Itens, Reivindicações, Contatos e dashboard consolidado. |
| **Servidor da Unidade** | `3` | `/painel/` | `@servidor_required` | Operação da instituição ativa na sessão: painel local com QR Codes de vitrine/convites, gestão de Salas, cadastro ultrarrápido (<30s) e custódia de Itens, aprovação/gestão de membros locais e análise/entrega presencial de Reivindicações. |
| **Usuário Comum** | `2` | `/findlog/` | `@usuario_required` | Consulta ao feed institucional autenticado, abertura de reivindicação com validação antifraude (`caracteristica_oculta`), acompanhamento por protocolo, cancelamento e gestão do próprio perfil. |

---

## 3. Arquitetura Técnica e Stack

- **Linguagem e Framework Web:** Python `3.12` + Django `6.1.2`
- **Arquitetura em Camadas:**
  - `findlog/views/` e `setup/views.py`: controladores HTTP enxutos (requisição, autorização, chamadas à camada de serviço e resposta).
  - `findlog/services/`: regras de negócio, transações atômicas (`@transaction.atomic`) e invariantes de domínio organizadas em `item_service.py`, `reivindicacao_service.py` e `perfil_service.py`.
  - `findlog/forms/`: validação sintática de formulários e filtros de entrada.
  - `findlog/models/`: entidades persistentes e integridade referencial.
  - `findlog/utils.py`: utilitários transversais (formatação/validação de CPF e CNPJ, geração de slugs/códigos/QR Codes, paginação, redirecionamento seguro e rate limiting em cache).
- **Frontend Mobile-First:** Django Templates (SSR) + Bootstrap `5.3.3` + Bootstrap Icons `1.11.3` + Design System em `static/css/tokens.css` (`:root` tokens para cores, tipografia, espaçamentos, bordas e feedback), componentes JS unificados (`static/js/auth-password-toggle.js`, `static/js/formatar_dados.js`, `static/js/public_vitrine.js`, `static/js/usuario_feed.js`) e ativos visuais leves em `.webp` (`banner_findlog.webp`, `graph.webp`).
- **Processamento de Imagens e QR Codes:** `pillow` `13.0.0` (validação real de imagem, remoção total de metadados EXIF/GPS, conversão para `.webp` e thumbnail `.webp` com blur LGPD quando aplicável) e `qrcode` `8.2`.
- **Banco de Dados e Persistência:** PostgreSQL `16` via variáveis de ambiente (`DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`), com fallback automático para SQLite (`db.sqlite3`) em desenvolvimento local e testes.
- **Infraestrutura e Deploy:** `Dockerfile` multi-stage não-root com `collectstatic` no build e **Gunicorn** `27.0.1`, `docker-compose.yml` (`db`, `web`, `nginx`), proxy reverso **Nginx** (`deploy/nginx/findlog.conf`) com bloqueio de execução de scripts em `/media/` e script automatizado de backup (`deploy/backup.sh`).

---

## 4. Modelagem de Dados (Entidades do Domínio)

As entidades residem em `findlog/models/`:

1. **`Instituicao`** (`findlog/models/instituicao.py`)
   - **Chave primária:** `cnpj` (`CharField(14)`, validado via `validar_cnpj`).
   - **Atributos:** `nome`, `slug` (`SlugField` único gerado automaticamente), `endereco`, `telefone`, `email`, `prazo_arquivamento_dias` (`PositiveIntegerField`, padrão `90` dias), `ativo`, `data_criacao`.
   - **Recursos:** token assinado de convite (`token_convite` / `obter_por_token`).

2. **`Sala`** (`findlog/models/sala.py`)
   - **Atributos:** `codigo` (`XXX000` automático e único), `instituicao` (`ForeignKey`), `predio`, `andar`, `nome`, `telefone`, `descricao`, `sala_de_aula`, `laboratorio`, `ativa`.

3. **`Categoria`** (`findlog/models/categoria.py`)
   - **Chave primária:** `codigo` (`CharField(6)` automático).
   - **Atributos:** `nome`, `descricao`, `ativa`, `slug`.

4. **`Perfil` e `VinculoInstituicao`** (`findlog/models/perfil.py`)
   - **`Perfil`** (`AUTH_USER_MODEL`, `USERNAME_FIELD = "email"`): `username`, `nome`, `email`, `cpf` (único, validado), `telefone`, `data_nascimento`, `foto`, `tipo` (`1=Administrador`, `2=Usuário`, `3=Servidor`), `codigo`, `sala`, `instituicao` (`ManyToManyField` via `VinculoInstituicao`), `senha_provisoria_expira_em` (expiração curta configurável), `criado_em`, `ativo`.

5. **`Item`** (`findlog/models/item.py`)
   - **Atributos:** `uuid`, `codigo` (8 caracteres únicos), `nome`, `categoria`, `instituicao`, `usuario_registro`, `servidor_guarda` (responsável pela guarda atual), `dono`, `tamanho`, `cor`, `material`, `marca_ou_modelo`, `local` (onde foi encontrado), `local_guardado`, `data_hora_encontrado` (quando foi achado), `criado_em` (registro no sistema), `data_registro`, `data_devolucao`, `foto` (`.webp` sem EXIF), `thumbnail` (`.webp` leve para feed/vitrine), `contem_dados_sensiveis` (flag LGPD), `descricao`, `status`.
   - **Status (`Item.StatusItem`):** `1 = Perdido`, `2 = Encontrado`, `3 = Devolvido`, `4 = Outro`, `5 = Arquivado`.
   - **Propriedades públicas:** `titulo_publico` e `descricao_publica` (ocultam detalhes pessoais quando `contem_dados_sensiveis=True`).

6. **`HistoricoMovimentacaoItem`** (`findlog/models/historico.py`)
   - **Natureza imutável:** bloqueia alterações após criação (`save()` com PK existente) e bloqueia exclusão direta (`delete()`), lançando `ValidationError`.
   - **Atributos:** `item`, `tipo_evento` (`CADASTRO`, `TRANSFERENCIA_GUARDA`, `MUDANCA_STATUS`, `REIVINDICACAO`, `DEVOLUCAO`, `ARQUIVAMENTO`, `EDICAO`), `autor`, `local_origem`, `local_destino`, `servidor_responsavel`, `status_anterior`, `status_novo`, `observacao`, `registrado_em`.

7. **`Reivindicacao`** (`findlog/models/reivindicacao.py`)
   - **Chave primária:** `protocolo` (`BigAutoField`).
   - **Atributos:** `data`, `autor`, `item`, `instituicao`, `status` (`1=Pendente`, `2=Em análise`, `3=Aprovada`, `4=Rejeitada`, `5=Concluída`, `6=Cancelada`), `pedido`, `anexos`, `resposta_admin`, `responsavel_admin`, `local_devolucao`, `data_devolucao`.

8. **`Contato`** (`findlog/models/contato.py`)
   - Mensagens públicas da landing page com registro de IP de origem (`ip_contato`).

---

## 5. Requisitos Funcionais Implementados

### RF-01: Landing Page, Contato e Autenticação Segura
- Landing page institucional (`/`), login (`/login/`), logout (`/logout/`), seleção de instituição (`/selecionar-instituicao/`) e recuperação de senha (`/esqueci-senha/`).
- Rate limiting em cache contra força bruta no login e na recuperação de senha (HTTP `429`).
- Senha provisória com validade curta (`PROVISIONAL_PASSWORD_EXPIRATION_MINUTES`, padrão `15` minutos), invalidada após expiração ou limpa automaticamente ao trocar a senha.
- Autocadastro público por link/QR Code assinado (`/convite/<token>/novo-usuario/` e `/convite/<token>/novo-servidor/`, sendo que servidores aguardam ativação pela unidade).

### RF-02: Vitrine Pública via QR Code e Pré-Seleção de Contexto (`/vitrine/<slug_instituicao>/`)
- Acessível anonimamente via QR Codes nos murais dos prédios do campus, aceitando pré-seleção direta (ex.: `?predio=A`), sem exigir passagem prévia por `selecionar_instituicao.html` ou login para consulta.
- Layout Mobile-First exibindo logo na primeira dobra barra de busca textual, chips de filtro rápido (`Todos`, `Recentes`, `Prédio ...`, categorias), cards com thumbnail `.webp`, local aproximado, data em que foi encontrado, instruções claras de local e horário de retirada e botão **"Este item é meu"**.
- Exige autenticação/cadastro apenas ao clicar em **"Este item é meu"** (`?next=...&inst=...`), retornando direto ao formulário de reivindicação na instituição correta.
- Oculta dados pessoais de quem encontrou, registrou ou guarda o item.

### RF-03: Conformidade LGPD e Ciclo de Vida (Arquivamento)
- Quando `contem_dados_sensiveis=True` (RG, CPF, cartões, crachás): a vitrine e o feed substituem a foto por placeholder LGPD, exibem apenas descrição genérica (`titulo_publico` / `descricao_publica`) e o backend aplica desfoque pesado (`GaussianBlur`) na thumbnail gerada.
- Comando administrativo `python manage.py arquivar_itens_expirados` (com suporte a `--dias` e `--dry-run`) marca como `ARQUIVADO` itens `ENCONTRADO` sem reivindicação ativa após `instituicao.prazo_arquivamento_dias`, gravando evento `ARQUIVAMENTO` na cadeia de custódia.

### RF-04: Cadastro Ultrarrápido do Servidor (<30s) e Cadeia de Custódia (`/painel/`)
- Formulário otimizado em `templates/serv/cadastrar_item.html`:
  - Campo de foto com `accept="image/*"` e `capture="environment"` para captura direta com a câmera traseira no celular.
  - `data_hora_encontrado` pré-preenchido com a data/hora local atual.
  - Memorização em sessão do último `local_guardado` e `local` utilizados na instituição para pré-seleção automática no próximo registro.
  - Características físicas secundárias recolhidas em seção expansível (`collapse`).
- Painel com QR Code dedicado para a vitrine pública além dos QR Codes de convite.
- Toda criação, alteração de guarda/servidor responsável, mudança de status, aprovação, rejeição e entrega gera entrada imutável em `HistoricoMovimentacaoItem`.

### RF-05: Reivindicação Antifraude e Baixa Transacional (`/findlog/` e `/painel/`)
- Na abertura da reivindicação (`/findlog/abrir-reivindicacao/<uuid_item>/`), exibe instruções de local e horário de retirada e exige o preenchimento obrigatório de `caracteristica_oculta` (detalhe que não aparece na foto, mínimo de 8 caracteres) incorporado ao pedido para conferência antifraude.
- Impede auto-reivindicação pelo registrante/dono e duplicidade ativa no mesmo item.
- Na conclusão (`CONCLUIDA`) via `reivindicacao_service`, atualiza o item para `DEVOLVIDO`, vincula o proprietário (`dono`), registra `DEVOLUCAO` no histórico imutável e rejeita automaticamente reivindicações concorrentes (com suporte a reversão segura).

### RF-06: Painel Administrativo Global (`/adm/`)
- Gestão completa multi-institucional de Instituições, Categorias, Contatos, Usuários, Salas, Itens (com histórico de custódia), Reivindicações e Perfil do administrador.

---

## 6. Requisitos Não Funcionais e Hardening de Produção

- **Segurança Web & Sessão:** `DEBUG=False` por padrão; `SECRET_KEY` obrigatória fora de `DEBUG`/testes; `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SECURE_PROXY_SSL_HEADER`, `SESSION_COOKIE_HTTPONLY`, HSTS (`31536000s`), `X_FRAME_OPTIONS = 'DENY'`, cookies `Secure` e redirecionamento HTTPS configuráveis; remoção automática de `django_extensions` fora de `DEBUG=True`; proteção dos scripts em `scripts/popular_*.py` contra execução com `DEBUG=False`.
- **Prevenção de IDOR e XSS:** Todas as consultas em views e formulários filtram por `instituicao` ativa na sessão ou autor; prevenção de *open redirect* com `url_has_allowed_host_and_scheme`; templates e JS livres de `|safe`, `innerHTML` e interpolação direta insegura (uso de `json_script` e API DOM segura).
- **Segurança de Mídia e Proxy:** Validação de extensão/tamanho (5 MB)/assinatura Pillow, remoção de EXIF/GPS e conversão `.webp` na aplicação + bloqueio explícito no Nginx de execução de scripts dentro de `/media/`.
- **Observação de legado:** `findlog/api/` e dependências DRF/JWT/CORS anteriormente inutilizadas foram removidas do roteamento e `INSTALLED_APPS` para redução da superfície de ataque (caso venham a ser reintroduzidas no futuro, exigirão nova fase de modelagem de API).
- **Qualidade e Testes:** Suíte automatizada em `findlog/tests/` cobrindo models, forms, services (`test_services.py`), security audit (`test_security_auditoria.py`), campus/vitrine/custódia/LGPD (`test_campus_vitrine_custodia_lgpd.py`), frontend refactor (`test_frontend_refactor.py`), utils, admin, URLs e views.

---

## 7. Mapa Resumido de Rotas

- **Públicas & Sessão (`setup/urls.py`):** `/`, `/vitrine/<slug_instituicao>/`, `/login/`, `/logout/`, `/selecionar-instituicao/`, `/esqueci-senha/`, `/convite/<token>/novo-usuario/`, `/convite/<token>/novo-servidor/`, `/admin/`.
- **Admin (`/adm/`, `findlog/urls/adm_urls.py`):** dashboard, `instituicoes`, `categorias/`, `contatos/`, `usuarios/`, `salas/`, `itens/`, `reivindicacoes/`, `meu-perfil/`.
- **Servidor (`/painel/`, `findlog/urls/servidor_urls.py`):** painel inicial, `salas/`, `usuarios/`, `itens/`, `reividicacoes/` (listagem), `reivindicacoes/<protocolo>/` (detalhamento/análise), `categorias/<categoria_id>/itens/`, `meu-perfil/`.
- **Usuário (`/findlog/`, `findlog/urls/usuario_urls.py`):** feed (`/`), `item/<uuid>/`, `categoria/<slug>/`, `abrir-reivindicacao/<uuid_item>/`, `minhas-reivindicacoes/`, `meu-perfil/`.
