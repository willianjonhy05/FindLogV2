# PRD — FindLog V2 (Sistema Multi-Institucional de Achados e Perdidos)

## 1. Visão Geral do Produto

O **FindLog V2** é uma plataforma web multi-institucional desenvolvida em **Django** para o gerenciamento completo do ciclo de vida de objetos achados e perdidos em escolas, universidades, órgãos públicos e empresas.

O sistema centraliza o cadastro de objetos encontrados pelos funcionários responsáveis, disponibiliza uma vitrine de busca para a comunidade vinculada à instituição, formaliza pedidos de devolução por meio de reivindicações protocoladas com análise administrativa e oferece controle completo de rastreabilidade até a entrega ao verdadeiro proprietário. Além da aplicação web server-side, o projeto conta com uma base de API REST autenticada via **JWT** (`/api/v1/`) para integração com aplicativos móveis.

---

## 2. Perfis de Acesso e Personas

A plataforma é estruturada com controle de acesso baseado em papéis (`Perfil.TipoUsuario`), isolando as operações por nível de permissão e por vínculo institucional (`VinculoInstituicao`):

| Perfil | Código (`tipo`) | Prefixo de Rota | Decorador / Permissão | Principais Responsabilidades |
| :--- | :---: | :---: | :--- | :--- |
| **Visitante Público** | — | `/`, `/login/`, `/convite/...`, `/esqueci-senha/` | Público (`AllowAny`) | Visualizar landing page, enviar mensagens de contato, realizar login, recuperar senha e realizar autocadastro por link/QR Code de convite. |
| **Administrador (Superusuário)** | `1` (`is_superuser=True`) | `/adm/` | `@superuser_required` | Gestão global multi-institucional: CRUD de Instituições, Categorias globais, Salas, Usuários/Perfis, Itens, Reivindicações, leitura/exclusão de Contatos e dashboard consolidado. |
| **Servidor da Unidade** | `3` | `/painel/` | `@servidor_required` | Operação da instituição ativa na sessão: dashboard local, geração de links/QR Codes de convite, gestão de Salas da unidade, cadastro/edição/baixa de Itens, gestão e aprovação de Usuários/Servidores locais e análise/conclusão de Reivindicações. |
| **Usuário Comum** | `2` | `/findlog/` | `@usuario_required` | Consulta ao feed de itens encontrados na instituição ativa (com filtros e scroll infinito), visualização de detalhes, abertura/acompanhamento/cancelamento de reivindicações e gestão do próprio perfil. |

> **Nota de acesso:** O decorador `@servidor_required` autoriza Servidores (`tipo=3`), Administradores (`tipo=1`) e Superusuários. Contudo, as views de perfil pessoal do servidor (`servidor_visualizar_meu_perfil`, `servidor_editar_meu_perfil` e `servidor_alterar_senha`) exigem estritamente `tipo == SERVIDOR` via `_obter_perfil_servidor`.

---

## 3. Arquitetura Técnica e Stack

- **Linguagem e Framework Web:** Python + Django `6.1.2`
- **API & Autenticação Móvel:** Django REST Framework `3.18.3` + `djangorestframework_simplejwt` `5.5.1` (com `token_blacklist`) + `django-cors-headers` `4.9.0`
- **Frontend Web:** Django Templates (SSR) + Bootstrap `5.3.3` + Bootstrap Icons `1.11.3` + Fonte Inter + CSS/JS modulares em `static/`
- **Processamento de Imagens e QR Codes:** `pillow` `13.0.0` e `qrcode` `8.2` (geração dinâmica de QR Codes em PNG Base64)
- **Arquivos Estáticos e Servidor WSGI:** `whitenoise` `6.12.0` e `gunicorn` `27.0.1`
- **Banco de Dados:** SQLite (`db.sqlite3`) configurado como padrão em `setup/settings.py`, com suporte preparado no código (comentado) para PostgreSQL (`psycopg2` `2.9.13`) via variáveis de ambiente
- **Configuração e Ambiente:** `python-dotenv` `1.2.4` (`.env`), idioma `pt-br` e fuso horário `America/Fortaleza`
- **Scripts de Carga e Qualidade:** Scripts de população inicial em `scripts/popular_tudo.py` e suíte de testes automatizados em `findlog/tests/`

---

## 4. Modelagem de Dados (Entidades do Domínio)

Todas as entidades de negócio residem em `findlog/models/`:

1. **`Instituicao`** (`findlog/models/instituicao.py`)
   - **Chave primária:** `cnpj` (`CharField(14)`, validado com dígitos verificadores via `validar_cnpj`).
   - **Atributos:** `nome`, `endereco`, `telefone`, `email`, `ativo` (`BooleanField`), `data_criacao`.
   - **Recursos:** Sanitização automática de CNPJ/telefone para dígitos; propriedades `cnpj_formatado` e `telefone_formatado`; geração e validação de token assinado (`token_convite` / `obter_por_token`) via `django.core.signing.TimestampSigner` (`salt="findlog-convite-instituicao"`).

2. **`Sala`** (`findlog/models/sala.py`)
   - **Atributos:** `codigo` (`CharField(10)`, único e não editável, gerado automaticamente no formato `XXX000` a partir das 3 primeiras letras do nome sem acento), `instituicao` (`ForeignKey` para `Instituicao`, `SET_NULL`), `predio`, `andar`, `nome`, `telefone`, `descricao`, `sala_de_aula`, `laboratorio`, `ativa`.

3. **`Categoria`** (`findlog/models/categoria.py`)
   - **Chave primária:** `codigo` (`CharField(6)`, gerado automaticamente com prefixo de 2 letras + 2 dígitos numéricos ou fallback alfanumérico de 4 caracteres).
   - **Atributos:** `nome`, `descricao`, `ativa`, `slug` (`SlugField` único gerado via `gerar_slug_unico`).

4. **`Perfil` e `VinculoInstituicao`** (`findlog/models/perfil.py`)
   - **`Perfil`** herda de `AbstractUser` com `USERNAME_FIELD = "email"` e `REQUIRED_FIELDS = ["username"]`.
   - **Atributos:** `username` (gerado automaticamente como `<prefixo_email><4_digitos>` caso omitido), `nome`, `email` (único), `cpf` (11 dígitos, único, validado via `validar_cpf`), `telefone`, `data_nascimento`, `foto` (`usuarios/fotos/`), `tipo` (`1=Administrador`, `2=Usuário`, `3=Servidor`), `codigo` (matrícula/SIAPE), `sala` (`ForeignKey` para `Sala`), `instituicao` (`ManyToManyField` via `VinculoInstituicao`), `criado_em`, `ativo`.
   - **Sincronização de privilégios:** No `save()`, perfis com `is_superuser=True` ou `tipo == ADMINISTRADOR` recebem `is_superuser=True` e `is_staff=True`; perfis de Usuário e Servidor têm esses flags removidos.
   - **`VinculoInstituicao`:** Tabela intermediária com `perfil`, `instituicao` e `data_vinculo`, garantindo unicidade por `(perfil, instituicao)`.

5. **`Item`** (`findlog/models/item.py`)
   - **Atributos:** `uuid` (`UUIDField` único), `codigo` (`CharField(10)` único, gerado automaticamente com 8 caracteres alfanuméricos), `nome`, `categoria` (`ForeignKey` `SET_NULL`), `instituicao` (`ForeignKey` `CASCADE`), `usuario_registro` (`ForeignKey` `SET_NULL`), `dono` (`ForeignKey` `SET_NULL`), `tamanho`, `cor`, `material`, `marca_ou_modelo`, `local` (`Sala` onde foi encontrado), `local_guardado` (`Sala` onde está armazenado), `data_registro`, `data_devolucao`, `foto` (`itens/fotos/`), `descricao`, `status`.
   - **Status (`Item.StatusItem`):** `1 = Perdido`, `2 = Encontrado`, `3 = Devolvido`, `4 = Outro`.
   - **Recursos:** Propriedade `qr_code` que gera QR Code Base64 contendo o `uuid` do item; índice composto `idx_item_feed_inst` em `(instituicao, status, -data_registro)` para otimização do feed.

6. **`Reivindicacao`** (`findlog/models/reivindicacao.py`)
   - **Chave primária:** `protocolo` (`BigAutoField`).
   - **Atributos:** `data`, `autor` (`Perfil`), `item` (`Item`), `instituicao` (`Instituicao`), `status`, `pedido` (descrição comprobatória), `anexos` (`reivindicacoes/anexos/`), `resposta_admin`, `responsavel_admin` (`Perfil`), `local_devolucao` (`Sala`), `data_devolucao`.
   - **Status (`Reivindicacao.StatusReivindicacao`):** `1 = Pendente`, `2 = Em análise`, `3 = Aprovada`, `4 = Rejeitada`, `5 = Concluída`, `6 = Cancelada`.

7. **`Contato`** (`findlog/models/contato.py`)
   - **Atributos:** `uuid` (único), `nome`, `email`, `assunto` (`DUVIDA`, `SUGESTAO`, `RECLAMACAO`, `ELOGIO`, `ORCAMENTO`, `PARCERIA`, `OUTRO`), `telefone`, `mensagem`, `data`, `ip_contato` (`GenericIPAddressField`).

---

## 5. Requisitos Funcionais

### RF-01: Landing Page e Contato Público (`/`)
- Exibir apresentação institucional do FindLog (benefícios, fluxo em 3 etapas e CTA para login/contato).
- Disponibilizar formulário público de contato (`ContatoForm`) com campos obrigatórios (`nome`, `email`, `telefone`, `assunto`, `mensagem`) e captura automática do IP de origem (`obter_ip_usuario`).

### RF-02: Autenticação, Sessão Multi-Institucional e Recuperação de Senha
- **Login (`/login/`):** Autenticação por e-mail e senha (`LoginForm`), bloqueando usuários com `ativo=False` ou `is_active=False` (HTTP `403`). Armazena `username`, `primeiro_nome` e `foto_url` na sessão.
- **Roteamento pós-login (`redirecionar_por_perfil`):**
  - Administradores/Superusuários seguem diretamente para `dashboard_admin` (sem vínculo fixo na sessão).
  - Servidores e Usuários vinculados a **mais de uma** instituição ativa são direcionados para `/selecionar-instituicao/` para escolher a unidade da sessão (`instituicao_cnpj` e `instituicao_nome`).
  - Com **exatamente uma** instituição ativa, ela é fixada automaticamente na sessão e o usuário é encaminhado ao respectivo painel (`/painel/` ou `/findlog/`).
- **Seleção de Instituição (`/selecionar-instituicao/`):** Permite alternar a instituição ativa da sessão entre os vínculos ativos do usuário.
- **Logout (`/logout/`):** Encerra a sessão e redireciona para o login.
- **Esqueci Minha Senha (`/esqueci-senha/`):** Aceita e-mail ou CPF (`EsqueciSenhaForm`). Caso o perfil exista e esteja ativo, gera senha provisória aleatória de 10 caracteres (`gerar_senha_provisoria`), atualiza a senha do usuário e envia e-mail HTML (`public/senha_provisoria.html`). Exibe sempre mensagem genérica de sucesso para evitar enumeração de contas.

### RF-03: Autocadastro Público via Link Assinado e QR Code
- **Convite para Usuário Comum (`/convite/<token>/novo-usuario/`):** Valida o token assinado da instituição (`_obter_instituicao_por_token`). Cria perfil com `tipo=USUARIO`, `ativo=True` (acesso imediato) e vínculo automático com a instituição.
- **Convite para Servidor (`/convite/<token>/novo-servidor/`):** Exige seleção de uma `Sala` ativa pertencente à instituição do convite. Cria perfil com `tipo=SERVIDOR` e `ativo=False`, deixando o acesso pendente de aprovação administrativa/local antes do primeiro login.
- Ambos os formulários exigem senha mínima de 6 caracteres com confirmação, validam unicidade de e-mail e CPF (com dígito verificador) e impedem acesso se o usuário já estiver autenticado.

### RF-04: Painel Administrativo Global (`/adm/`)
- **Dashboard (`/adm/`):** Exibe contadores totais de instituições, categorias, usuários, salas, itens e contatos.
- **Instituições:** Listagem com busca por nome/endereço/CNPJ, cadastro (com sanitização e ativação padrão), detalhamento, edição e exclusão.
- **Categorias:** Listagem com busca por nome/código/descrição, criação, visualização, edição (com regeneração de slug e flag `ativa`) e exclusão protegida contra vínculos existentes (`ProtectedError`).
- **Contatos:** Listagem paginada com busca, visualização detalhada e exclusão; no Django Admin, mensagens de contato são somente leitura (`has_add_permission=False`, `has_change_permission=False`).
- **Usuários:** Cadastro completo de qualquer tipo de perfil (`Administrador`, `Servidor`, `Usuário`), listagem com busca (nome, e-mail, username, CPF), visualização, ativação, desativação, alternância de status e exclusão (impedindo desativar ou excluir o próprio usuário logado).
- **Salas:** Listagem global com busca, criação vinculada a instituição ativa, detalhamento (exibindo servidores vinculados), edição, alternância de status e exclusão com tratamento de `ProtectedError`.
- **Itens:** Listagem global com busca e filtro por status, detalhamento com histórico de reivindicações, edição completa (`ItemUpdateForm`) e exclusão com tratamento de `ProtectedError`.
- **Reivindicações:** Listagem global com busca (autor, item, pedido, protocolo) e filtro por status, detalhamento, edição (`ReivindicacaoUpdateForm`, atualizando item para `DEVOLVIDO` e atribuindo `dono` ao concluir) e exclusão.
- **Perfil do Administrador:** Visualização, edição de dados/foto (sincronizando sessão) e troca de senha preservando a sessão (`update_session_auth_hash`).

### RF-05: Painel Operacional do Servidor (`/painel/`)
Todas as operações são filtradas estritamente pela instituição ativa da sessão (`_obter_instituicao_ativa`):
- **Dashboard (`/painel/`):** Cards com totais de reivindicações, itens, salas, usuários e servidores da unidade; tabela dos últimos 5 itens registrados; modal com links diretos e QR Codes PNG em Base64 (para visualização e download) de autocadastro para Usuários e Servidores.
- **Gestão de Salas:** Listagem paginada com busca, cadastro vinculado à unidade (`ativa=True`), detalhamento, edição, ativação/desativação/alternância de status via `POST`, exclusão via `POST` e listagem de itens vinculados à sala (`/painel/salas/<codigo>/itens/`).
- **Gestão de Itens:**
  - Cadastro (`ServidorItemForm`) com campos obrigatórios (`nome`, `categoria`, `status`, `foto`, `descricao`), pré-seleção da sala do servidor em `local_guardado` quando aplicável e autocomplete via `<datalist>` restrito a categorias ativas e salas ativas da unidade.
  - Listagem com busca textual, filtro por categoria, filtro por status e filtro "Meus itens" (`meus_itens=1`), além de listagem filtrada por categoria (`/painel/categorias/<categoria_id>/itens/`).
  - Detalhamento do item com lista paginada e filtrável por status das reivindicações recebidas.
  - Edição (`ServidorAtualizarItemForm`) restringindo o campo `dono` a perfis ativos da instituição e exigindo foto caso o item ainda não possua.
  - Exclusão via `POST`, bloqueada caso o item já esteja com status `DEVOLVIDO`.
- **Gestão de Usuários e Equipe:** Cadastro direto de Usuários ou Servidores na unidade (`ServidorCadastroColegaForm`, exigindo sala quando `tipo=SERVIDOR`), listagem com filtros por tipo/status/busca, visualização de perfil com histórico de reivindicações e itens registrados, e ativação/desativação via `POST` (inclusive aprovação de servidores autocadastrados, bloqueando alteração do próprio perfil ou acesso a administradores).
- **Análise de Reivindicações:**
  - Listagem paginada (por padrão filtrada para itens registrados pelo próprio servidor logado, com opção `meus_itens=0` para visualizar todas da unidade) com busca por item, autor, pedido ou protocolo e filtro por status.
  - Tela de análise (`ServidorAnaliseReivindicacaoForm`): permite alterar status, selecionar `local_devolucao` (pré-sugerido a partir de `item.local_guardado`) e redigir parecer (`resposta_admin`), exibindo também outras reivindicações concorrentes para o mesmo item.
  - Ao aprovar (`APROVADA`), exige `local_devolucao`. Ao rejeitar (`REJEITADA`), exige `resposta_admin`. Ao concluir (`CONCLUIDA`), preenche `responsavel_admin`, `data_devolucao` e atualiza o item (`DEVOLVIDO`, `dono = autor`, `data_devolucao`).
- **Perfil do Servidor:** Visualização com métricas de itens registrados e reivindicações atendidas, edição de dados pessoais/foto/sala (sincronizando sessão) e troca de senha.

### RF-06: Portal e Feed do Usuário Comum (`/findlog/`)
Todas as operações são restritas à instituição ativa da sessão (`obter_instituicao_ativa`):
- **Feed Principal (`/findlog/`):** Exibe itens da unidade com status `ENCONTRADO`, paginados em lotes de 12 itens. Suporta:
  - Busca textual (`nome`, `codigo`, `categoria`, `local`, `marca_ou_modelo`, `cor`, `material`, `descricao`).
  - Filtro por categoria (inclusive `"Sem categoria"`) e ordenação (`recent` ou `old`).
  - Endpoint incremental JSON (`?format=json&page=N`) consumido via `IntersectionObserver` para **scroll infinito**, com atualização dinâmica de contagem e compartilhamento via Web Share API / cópia de link.
  - Rota dedicada por slug de categoria (`/findlog/categoria/<slug>/`).
- **Detalhes do Item (`/findlog/item/<uuid>/`):** Exibe informações do item e indica se o usuário pode reivindicá-lo (status `ENCONTRADO` e sem reivindicação prévia do autor).
- **Abertura de Reivindicação (`/findlog/abrir-reivindicacao/<uuid_item>/`):** Permite enviar justificativa (`pedido`, mínimo de 15 caracteres) e anexo opcional (`anexos`, imagens JPG/PNG/WEBP ou PDF de até 5 MB). Impede duplicidade caso já exista reivindicação ativa (`PENDENTE`, `EM_ANALISE`, `APROVADA`) para o mesmo item.
- **Minhas Reivindicações (`/findlog/minhas-reivindicacoes/`):** Listagem paginada com cards de resumo (total, abertas, aprovadas, concluídas), busca por item/código/protocolo, filtro por status e detalhamento por protocolo (`/findlog/minhas-reivindicacoes/<protocolo>/`).
- **Cancelamento (`/findlog/minhas-reivindicacoes/<protocolo>/cancelar/`):** Via `POST`, permite cancelar reivindicações apenas nos status `PENDENTE` ou `EM_ANALISE`.
- **Perfil do Usuário:** Visualização com contadores de reivindicações e vínculos institucionais, edição de foto/nome/data de nascimento (não futura)/telefone (CPF e e-mail somente leitura) e troca de senha.

### RF-07: Máquina de Estados e Consistência Transacional de Reivindicações
Implementada diretamente na camada de modelo (`Reivindicacao.clean()` e `Reivindicacao.save()` dentro de `transaction.atomic()`):
1. **Bloqueios de criação:** Não permite criar reivindicação para item já `DEVOLVIDO` nem para item cujo status seja diferente de `ENCONTRADO`.
2. **Coerência institucional:** Garante que a reivindicação e o item pertençam à mesma instituição.
3. **Unicidade de conclusão:** Impede marcar uma reivindicação como `CONCLUIDA` se já existir outra `CONCLUIDA` para o mesmo item.
4. **Baixa automática em cascata:** Quando uma reivindicação é salva como `CONCLUIDA`:
   - Preenche `data_devolucao` (se ausente).
   - Atualiza `item.status` para `DEVOLVIDO`.
   - Rejeita automaticamente todas as outras reivindicações abertas (`PENDENTE`, `EM_ANALISE`, `APROVADA`) do mesmo item com a mensagem padrão `MENSAGEM_REJEICAO_AUTOMATICA`.
5. **Reversão segura:** Se uma reivindicação `CONCLUIDA` for alterada para outro status (ex.: correção de erro operacional) e não houver outra concluída:
   - Limpa `data_devolucao` da reivindicação.
   - Retorna `item.status` para `ENCONTRADO`.
   - Reabre para `EM_ANALISE` apenas as reivindicações que haviam sido rejeitadas automaticamente (preservando rejeições manuais anteriores).

### RF-08: API REST de Autenticação JWT (`/api/v1/`)
Documentada em `endpoints.md` e implementada em `findlog/api/`:
- `POST /api/v1/auth/login/` (`AllowAny`): Autentica por `email` e `password`, verifica se `is_active` e `ativo` são verdadeiros, injeta `username`, `email` e `tipo` nos claims do JWT e retorna `access`, `refresh`, `nome`, `email`, `tipo` e `username`.
- `POST /api/v1/auth/refresh/` (`AllowAny`): Renova o token de acesso usando o `refresh` token (com `ROTATE_REFRESH_TOKENS = True`, `ACCESS_TOKEN_LIFETIME = 1 dia`, `REFRESH_TOKEN_LIFETIME = 7 dias`).
- `GET /api/v1/auth/me/` (`IsAuthenticated`): Retorna `id`, `username`, `nome`, `email`, `cpf`, `tipo` e `ativo` do usuário autenticado via `Bearer` token.
- `POST /api/v1/auth/logout/` (`IsAuthenticated`): Envia o `refresh` token informado para a blacklist do SimpleJWT.

---

## 6. Regras de Negócio Transversais

- **Higienização e Validação Documental:** CPF, CNPJ e telefone têm caracteres não numéricos removidos antes da persistência; CPF e CNPJ passam por validação oficial de dígitos verificadores e bloqueio de sequências repetidas.
- **Isolamento Multi-Tenant:** Servidores e Usuários comuns só visualizam, cadastram e interagem com salas, itens, perfis e reivindicações da instituição ativa na sessão, validada contra seus registros em `VinculoInstituicao`.
- **Proteção contra Exclusão Indevida:** Servidores não podem apagar itens já `DEVOLVIDOS`; exclusões administrativas de categorias, salas e itens tratam `ProtectedError` informando o usuário; administradores e servidores não podem desativar ou excluir suas próprias contas.
- **Segurança de Redirecionamentos:** A função `redirecionar_origem` valida `next` e `HTTP_REFERER` via `url_has_allowed_host_and_scheme` para evitar *open redirects*.

---

## 7. Requisitos Não Funcionais

- **Segurança:** Autenticação com `AUTH_USER_MODEL = 'findlog.Perfil'`, proteção CSRF nativa do Django (`CSRF_TRUSTED_ORIGINS` configurável), proteção contra enumeração de contas na recuperação de senha, tokens assinados para convites e blacklist de refresh tokens na API.
- **Desempenho:** Uso sistemático de `select_related`, agregações no banco (`Count` com `filter`), paginação em todas as listagens (9 a 12 registros por página) e índice composto `idx_item_feed_inst` no feed.
- **Usabilidade e Responsividade:** Interface responsiva baseada em Bootstrap 5.3, máscaras de entrada (`mascara.js`), autocomplete com `<datalist>`, toasts de feedback e scroll infinito no feed do usuário.
- **Testabilidade:** Cobertura por suíte de testes Django em `findlog/tests/` cobrindo models, forms, decorators, utils, admin, URLs e views (Admin, Servidor, Usuário e Setup).

---

## 8. Mapa Resumido de Rotas

- **Públicas & Sessão (`setup/urls.py`):** `/`, `/login/`, `/logout/`, `/selecionar-instituicao/`, `/esqueci-senha/`, `/convite/<token>/novo-usuario/`, `/convite/<token>/novo-servidor/`, `/admin/`.
- **API JWT (`findlog/api/routes/auth_urls.py`):** `/api/v1/auth/login/`, `/api/v1/auth/refresh/`, `/api/v1/auth/me/`, `/api/v1/auth/logout/`.
- **Admin (`/adm/`, `findlog/urls/adm_urls.py`):** dashboard, `instituicoes`, `categorias/`, `contatos/`, `usuarios/`, `salas/`, `itens/`, `reivindicacoes/`, `meu-perfil/`.
- **Servidor (`/painel/`, `findlog/urls/servidor_urls.py`):** painel inicial, `salas/`, `usuarios/`, `itens/`, `reividicacoes/` (listagem), `reivindicacoes/<protocolo>/` (detalhamento/análise), `categorias/<categoria_id>/itens/`, `meu-perfil/`.
- **Usuário (`/findlog/`, `findlog/urls/usuario_urls.py`):** feed (`/`), `item/<uuid>/`, `categoria/<slug>/`, `abrir-reivindicacao/<uuid_item>/`, `minhas-reivindicacoes/`, `meu-perfil/`.

---

## 9. Observações Técnicas e Pontos de Atenção no Código Atual

Durante a leitura do código-fonte atual, foram identificados os seguintes detalhes de implementação que devem ser considerados em evoluções e implantações:

1. **Configuração de `DEBUG` (`setup/settings.py`):** A expressão `DEBUG = os.getenv('DEBUG') == 'False'` faz com que `DEBUG` fique `False` quando `.env` define `DEBUG=True` (como no `.env.example`), o que pode impactar o comportamento esperado entre desenvolvimento e produção.
2. **Configuração de E-mail (`setup/settings.py`):** Há uma redefinição de `MAILERS` (dicionário customizado/Django 6 vs. configurações comentadas `EMAIL_BACKEND`/`EMAIL_HOST`/`EMAIL_PORT`), enquanto `esqueci_senha_view` utiliza `django.core.mail.send_mail` e `settings.DEFAULT_FROM_EMAIL`. Recomenda-se validar o disparo SMTP real no ambiente de execução.
3. **Escopo Atual da API REST:** A API `/api/v1/` implementa atualmente apenas os endpoints de autenticação JWT (`login`, `refresh`, `me`, `logout`); endpoints REST para consulta de itens, feed e reivindicações ainda não foram expostos na camada DRF.
4. **Rota de Reivindicação e Grafia de URL:**
   - A função `reivindicar_item` (por `codigo_item`) existe em `findlog/views/usuario_views.py`, mas não está mapeada em `findlog/urls/usuario_urls.py` (o fluxo ativo na interface usa `abrir_reivindicacao` por `uuid_item`).
   - Em `findlog/urls/servidor_urls.py`, a rota de listagem está grafada como `"reividicacoes/"` (sem o primeiro "n"), enquanto o detalhamento usa `"reivindicacoes/<int:protocolo>/"`.
5. **Expiração de Convites e CORS:** `_obter_instituicao_por_token` utiliza `max_age=None` (links de convite não expiram por tempo) e `CORS_ALLOW_ALL_ORIGINS = True` está habilitado globalmente em `setup/settings.py`.
6. **Banco de Dados em Produção:** O `DATABASES` ativo aponta para SQLite (`db.sqlite3`), mantendo a configuração de banco via variáveis de ambiente (`DB_ENGINE`, `DB_NAME`, etc.) comentada para uso futuro.