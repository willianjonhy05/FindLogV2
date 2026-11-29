# 📋 Product Backlog & Planejamento de Sprints — FindLog

O **FindLog** é um sistema multi-institucional de gerenciamento de achados e perdidos, estruturado em três níveis de acesso (**Administrador da Plataforma**, **Servidor da Unidade** e **Usuário Comum**) e mecanismos públicos de autocadastro por convite assinado.

---

## 1. Product Backlog (Ordenado por Prioridade de Negócio)

A priorização abaixo segue o fluxo crítico de operação do sistema: **Infraestrutura e Segurança $\rightarrow$ Estrutura Institucional $\rightarrow$ Operação de Achados e Perdidos $\rightarrow$ Experiência do Usuário $\rightarrow$ Gestão Avançada e Métricas**.

| Prioridade | ID | Funcionalidade / História de Usuário | Perfil | Views / Funções Relacionadas |
| :---: | :---: | :--- | :---: | :--- |
| **1 (Crítica)** | **PB-01** | **Roteamento de Acesso e Validação de Vínculo Institucional**: Direcionar usuários autenticados ao painel correto e validar a instituição ativa na sessão. | Sistema | `redirecionar_por_perfil`, `obter_instituicao_ativa`, `_obter_instituicao_servidor`, `_obter_perfil_servidor`, `verificar_acesso_admin` |
| **2 (Crítica)** | **PB-02** | **Gestão de Instituições Parceiras (CRUD)**: Cadastrar, listar, buscar, visualizar, editar e excluir instituições atendidas pelo sistema. | Admin | `nova_instituicao`, `lista_instituicoes`, `detalhes_instituicao`, `editar_instituicao`, `excluir_instituicao` |
| **3 (Crítica)** | **PB-03** | **Gestão de Categorias Globais (CRUD)**: Criar, listar, atualizar (com geração de slug único), visualizar e excluir categorias de objetos. | Admin | `nova_categoria`, `lista_categorias`, `atualizar_categoria`, `view_categoria`, `excluir_categoria`, `gerar_slug_unico` |
| **4 (Crítica)** | **PB-04** | **Gestão de Salas e Ambientes (Admin e Unidade)**: Cadastrar, editar, listar, detalhar, ativar/desativar e excluir salas/prédios onde itens são encontrados ou guardados. | Admin / Servidor | `lista_salas`, `nova_sala`, `detalhes_sala`, `editar_sala`, `alternar_status_sala`, `excluir_sala`, `servidor_listar_salas`, `servidor_cadastrar_sala`, `servidor_detalhar_sala`, `servidor_editar_sala`, `servidor_alternar_status_sala`, `servidor_ativar_sala`, `servidor_desativar_sala`, `servidor_excluir_sala` |
| **5 (Alta)** | **PB-05** | **Gestão de Usuários e Equipe (Admin e Unidade)**: Cadastrar, listar, filtrar, visualizar detalhes, ativar, desativar e excluir usuários e servidores. | Admin / Servidor | `novo_usuario`, `lista_usuarios`, `visualizar_usuario`, `alternar_status_usuario`, `ativar_usuario`, `desativar_usuario`, `excluir_usuario`, `servidor_cadastrar_usuario`, `servidor_usuarios_instituicao`, `servidor_visualizar_usuario`, `servidor_ativar_usuario`, `servidor_desativar_usuario` |
| **6 (Alta)** | **PB-06** | **Autocadastro Público por Convite Assinado e QR Code**: Gerar links assinados e QR Codes para autocadastro de usuários (acesso imediato) e servidores (sujeito à aprovação). | Público / Servidor | `novo_usuario_instituicao`, `novo_servidor_instituicao`, `_obter_instituicao_por_token`, `gerar_qrcode_base64` |
| **7 (Alta)** | **PB-07** | **Cadastro e Manutenção de Itens Achados (Servidor e Admin)**: Registrar objetos encontrados com foto, código único, local e categoria; editar, listar, filtrar e remover itens. | Servidor / Admin | `servidor_cadastra_item`, `servidor_listar_itens`, `servidor_detalhes_item`, `servidor_atualizar_item`, `servidor_apagar_item`, `lista_itens`, `detalhes_item`, `atualizar_item`, `apagar_item` |
| **8 (Alta)** | **PB-08** | **Feed de Itens Encontrados com Scroll Infinito e Filtros**: Visualizar itens disponíveis da instituição ativa com busca textual, filtro por categoria, ordenação, itens salvos e paginação JSON. | Usuário | `usuario_feed`, `usuario_feed_por_categoria`, `detalhar_item`, `filtrar_itens_feed`, `_serializar_item_feed` |
| **9 (Alta)** | **PB-09** | **Abertura e Acompanhamento de Reivindicações**: Permitir ao usuário solicitar a posse de um item (por UUID ou código) com justificativa/anexos, acompanhar protocolos e cancelar pedidos abertos. | Usuário | `abrir_reivindicacao`, `reivindicar_item`, `minhas_reivindicacoes`, `usuario_detalhar_reivindicacao`, `usuario_cancelar_reivindicacao`, `filtrar_reivindicacoes_usuario` |
| **10 (Alta)** | **PB-10** | **Análise, Aprovação e Baixa de Reivindicações**: Analisar reivindicações, definir local de devolução, aprovar, rejeitar ou concluir entrega (vinculando o dono e baixando o item automaticamente). | Servidor / Admin | `servidor_listar_reivindicacoes`, `servidor_detalhar_reivindicacao`, `servidor_atualizar_item`, `lista_reivindicacoes`, `detalhes_reivindicacao`, `atualizar_reivindicacao`, `apagar_reivindicacao` |
| **11 (Média)** | **PB-11** | **Filtros Especializados de Itens por Sala e Categoria**: Consultar rapidamente itens armazenados ou encontrados em uma sala específica ou categoria na unidade. | Servidor | `servidor_itens_por_sala`, `servidor_itens_por_categoria` |
| **12 (Média)** | **PB-12** | **Gestão de Perfil e Segurança de Conta**: Visualizar métricas individuais, editar dados cadastrais/foto (com atualização de sessão) e alterar senha para todos os perfis. | Todos | `meu_perfil`, `editar_meu_perfil`, `trocar_senha` (Usuário); `servidor_visualizar_meu_perfil`, `servidor_editar_meu_perfil`, `servidor_alterar_senha` (Servidor); `meu_perfil`, `editar_meu_perfil`, `trocar_minha_senha` (Admin); `atualizar_sessao_perfil` |
| **13 (Baixa)** | **PB-13** | **Dashboards Gerenciais e Atendimento de Contatos**: Visualizar indicadores consolidados da plataforma e da unidade, além de gerenciar mensagens enviadas pelo formulário de contato. | Admin / Servidor | `dashboard_adm`, `servidor_painel`, `lista_contatos`, `view_contato`, `apagar_contato` |

---

## 2. Divisão das Funcionalidades em 4 Sprints

Abaixo está o mapeamento completo de **todas as 88 funções** (Views e Helpers/Utilitários) distribuídas em **4 Sprints** incrementais.

### 🏃 Sprint 1: Fundação, Segurança, Estrutura Institucional e Perfis Base
**Objetivo:** Construir os alicerces de segurança, validação de dados, roteamento por perfil e o cadastro estrutural da plataforma (Instituições, Categorias, Salas e Usuários Administrativos).

| Módulo / Arquivo | Função / View | Tipo | Descrição Funcional |
| :--- | :--- | :---: | :--- |
| `utils.py` | `apenas_digitos` | Helper | Remove caracteres não numéricos de strings (CPF, CNPJ, telefone). |
| `utils.py` | `higienizar_dados_post` | Helper | Limpa máscaras de campos específicos no `request.POST`. |
| `utils.py` | `validar_cpf` | Helper | Valida dígitos verificadores de CPF. |
| `utils.py` | `validar_cnpj` | Helper | Valida dígitos verificadores de CNPJ. |
| `utils.py` | `formatar_cpf` | Helper | Aplica máscara padrão `XXX.XXX.XXX-XX`. |
| `utils.py` | `formatar_cnpj` | Helper | Aplica máscara padrão `XX.XXX.XXX/XXXX-XX`. |
| `utils.py` | `formatar_telefone` | Helper | Aplica máscara para telefone fixo ou celular. |
| `utils.py` | `remover_acentos` | Helper | Normaliza strings removendo diacríticos. |
| `utils.py` | `gerar_slug_unico` | Helper | Gera slugs únicos incrementais para modelos. |
| `utils.py` | `gerar_codigo_aleatorio` | Helper | Gera códigos alfanuméricos aleatórios. |
| `utils.py` | `gerar_senha_provisoria` | Helper | Gera senhas seguras aleatórias. |
| `utils.py` | `obter_ip_usuario` | Helper | Extrai o endereço IP real da requisição. |
| `utils.py` | `verificar_acesso_admin` | Helper | Bloqueia acesso não autorizado às rotas administrativas. |
| `utils.py` | `redirecionar_por_perfil` | Helper | Redireciona o usuário após login conforme seu papel. |
| `utils.py` | `paginar_queryset` | Helper | Paginador padrão para listagens administrativas. |
| `utils.py` | `_paginar_queryset` | Helper | Paginador com retorno de contagem total para área do servidor. |
| `utils.py` | `exibir_erros_formulario` | Helper | Converte erros de validação de formulários em *flash messages*. |
| `utils.py` | `extrair_mensagem_validacao` | Helper | Extrai mensagens de `ValidationError` de forma segura. |
| `utils.py` | `redirecionar_origem` | Helper | Redireciona de volta à URL de origem validando o host. |
| `adm_views.py` | `nova_instituicao` | View | Cadastra nova instituição parceira no sistema. |
| `adm_views.py` | `lista_instituicoes` | View | Lista e pesquisa instituições cadastradas. |
| `adm_views.py` | `detalhes_instituicao` | View | Exibe os dados detalhados de uma instituição pelo CNPJ. |
| `adm_views.py` | `editar_instituicao` | View | Atualiza dados cadastrais de uma instituição. |
| `adm_views.py` | `excluir_instituicao` | View | Remove uma instituição do sistema. |
| `adm_views.py` | `lista_categorias` | View | Lista e busca categorias globais de itens. |
| `adm_views.py` | `nova_categoria` | View | Cria uma nova categoria global de objetos. |
| `adm_views.py` | `atualizar_categoria` | View | Edita categoria existente e regenera seu slug. |
| `adm_views.py` | `view_categoria` | View | Exibe detalhes de uma categoria específica. |
| `adm_views.py` | `excluir_categoria` | View | Exclui categoria protegendo contra vínculos existentes (`ProtectedError`). |
| `adm_views.py` | `novo_usuario` | View | Cadastra manualmente administradores, servidores ou usuários. |
| `adm_views.py` | `lista_usuarios` | View | Lista e busca todos os perfis cadastrados na plataforma. |
| `adm_views.py` | `visualizar_usuario` | View | Exibe detalhes de um perfil pelo ID. |
| `adm_views.py` | `alternar_status_usuario` | View | Alterna status ativo/inativo de um usuário. |
| `adm_views.py` | `ativar_usuario` | View | Ativa explicitamente a conta de um usuário. |
| `adm_views.py` | `desativar_usuario` | View | Desativa explicitamente a conta de um usuário. |
| `adm_views.py` | `excluir_usuario` | View | Exclui definitivamente a conta de um usuário. |

---

### 🏃 Sprint 2: Gestão de Ambientes (Salas), Equipe Local e Convites Públicos
**Objetivo:** Permitir que administradores e servidores gerenciem salas físicas, administrem a equipe/usuários da sua unidade e disponibilizem o autocadastro via links assinados e QR Codes.

| Módulo / Arquivo | Função / View | Tipo | Descrição Funcional |
| :--- | :--- | :---: | :--- |
| `utils.py` | `_obter_perfil_servidor` | Helper | Valida se o usuário autenticado é um servidor ativo. |
| `utils.py` | `_obter_instituicao_servidor` | Helper | Recupera a instituição ativa da sessão do servidor. |
| `utils.py` | `_obter_instituicao_do_servidor` | Helper | Helper alternativo para vínculo institucional do servidor. |
| `utils.py` | `_obter_instituicao_por_token` | Helper | Valida o token assinado de convite institucional. |
| `utils.py` | `gerar_qrcode_base64` | Helper | Gera imagem PNG de QR Code em Base64 para links de convite. |
| `adm_views.py` | `lista_salas` | View | Lista e pesquisa salas cadastradas globalmente. |
| `adm_views.py` | `nova_sala` | View | Cadastra nova sala na visão administrativa. |
| `adm_views.py` | `detalhes_sala` | View | Exibe detalhes da sala e servidores vinculados a ela. |
| `adm_views.py` | `editar_sala` | View | Edita dados de uma sala existente (Admin). |
| `adm_views.py` | `alternar_status_sala` | View | Ativa ou desativa uma sala (Admin). |
| `adm_views.py` | `excluir_sala` | View | Exclui sala verificando integridade referencial (`ProtectedError`). |
| `adm_views.py` | `novo_usuario_instituicao` | View | Endpoint público de autocadastro para Usuários Comuns via token. |
| `adm_views.py` | `novo_servidor_instituicao` | View | Endpoint público de autocadastro para Servidores (aguarda aprovação). |
| `servidor_views.py` | `_obter_instituicao_ativa` | Helper | Wrapper interno para obtenção da instituição ativa do servidor. |
| `servidor_views.py` | `_obter_perfil_da_instituicao` | Helper | Busca usuário/servidor da unidade bloqueando acesso a superusuários. |
| `servidor_views.py` | `servidor_listar_salas` | View | Lista e busca salas pertencentes à instituição do servidor. |
| `servidor_views.py` | `servidor_cadastrar_sala` | View | Cadastra nova sala vinculada automaticamente à unidade do servidor. |
| `servidor_views.py` | `servidor_detalhar_sala` | View | Exibe detalhes de uma sala específica da unidade. |
| `servidor_views.py` | `servidor_editar_sala` | View | Edita informações de uma sala da unidade. |
| `servidor_views.py` | `servidor_alternar_status_sala` | View | Alterna status ativo/inativo da sala via POST. |
| `servidor_views.py` | `servidor_ativar_sala` | View | Reativa uma sala inativa da unidade via POST. |
| `servidor_views.py` | `servidor_desativar_sala` | View | Desativa uma sala ativa da unidade via POST. |
| `servidor_views.py` | `servidor_excluir_sala` | View | Exclui permanentemente uma sala da unidade via POST. |
| `servidor_views.py` | `servidor_cadastrar_usuario` | View | Permite ao servidor cadastrar colegas ou usuários diretamente na unidade. |
| `servidor_views.py` | `servidor_usuarios_instituicao` | View | Lista, busca e filtra usuários e servidores da unidade. |
| `servidor_views.py` | `servidor_visualizar_usuario` | View | Exibe dados e histórico de itens/reivindicações de um perfil da unidade. |
| `servidor_views.py` | `servidor_ativar_usuario` | View | Ativa usuário ou aprova autocadastro pendente de servidor da unidade. |
| `servidor_views.py` | `servidor_desativar_usuario` | View | Bloqueia temporariamente o acesso de um perfil da unidade. |

---

### 🏃 Sprint 3: Core de Achados e Perdidos (Cadastro de Itens e Feed do Usuário)
**Objetivo:** Implementar o ciclo de registro dos objetos encontrados pelos servidores e a vitrine interativa (Feed) para que os usuários encontrem seus pertences.

| Módulo / Arquivo | Função / View | Tipo | Descrição Funcional |
| :--- | :--- | :---: | :--- |
| `utils.py` | `obter_instituicao_ativa` | Helper | Recupera a instituição ativa vinculada ao usuário comum. |
| `utils.py` | `filtrar_itens_feed` | Helper | Aplica filtros de busca, categoria, salvos e ordenação no feed. |
| `utils.py` | `_serializar_item_feed` | Helper | Serializa objetos `Item` em JSON para carregamento incremental. |
| `servidor_views.py` | `servidor_cadastra_item` | View | Registra novo item encontrado com foto, código e local guardado. |
| `servidor_views.py` | `servidor_listar_itens` | View | Lista itens da unidade com filtros por texto, categoria, status e autor. |
| `servidor_views.py` | `servidor_itens_por_sala` | View | Filtra itens encontrados ou guardados em uma sala específica. |
| `servidor_views.py` | `servidor_itens_por_categoria` | View | Filtra itens da unidade pertencentes a uma categoria específica. |
| `servidor_views.py` | `servidor_detalhes_item` | View | Exibe ficha completa do item e histórico de reivindicações vinculadas. |
| `servidor_views.py` | `servidor_atualizar_item` | View | Atualiza informações, foto, status ou localização de um item. |
| `servidor_views.py` | `servidor_apagar_item` | View | Remove um item (bloqueando exclusão caso já tenha sido devolvido). |
| `adm_views.py` | `lista_itens` | View | Visão global administrativa de todos os itens do sistema. |
| `adm_views.py` | `detalhes_item` | View | Visualização administrativa completa de um item. |
| `adm_views.py` | `atualizar_item` | View | Edição administrativa de qualquer item cadastrado. |
| `adm_views.py` | `apagar_item` | View | Exclusão administrativa de item com tratamento de `ProtectedError`. |
| `usuario_views.py` | `usuario_feed` | View | Feed principal do usuário com paginação HTML e API JSON (scroll infinito). |
| `usuario_views.py` | `usuario_feed_por_categoria` | View | Exibe o feed filtrado por uma categoria específica via slug. |
| `usuario_views.py` | `detalhar_item` | View | Exibe detalhes de um item e verifica elegibilidade para reivindicação. |

---

### 🏃 Sprint 4: Fluxo de Reivindicações, Devoluções, Perfis e Dashboards
**Objetivo:** Fechar o ciclo de negócio permitindo solicitações de posse, análise/baixa pelos servidores, gestão de perfis pessoais e painéis analíticos.

| Módulo / Arquivo | Função / View | Tipo | Descrição Funcional |
| :--- | :--- | :---: | :--- |
| `utils.py` | `atualizar_sessao_perfil` | Helper | Atualiza nome e foto na sessão após edição do perfil do usuário. |
| `usuario_views.py` | `filtrar_reivindicacoes_usuario` | Helper | Filtra solicitações do usuário por item, código, protocolo ou status. |
| `usuario_views.py` | `abrir_reivindicacao` | View | Formulário completo para reivindicar item (via UUID) com comprovantes. |
| `usuario_views.py` | `reivindicar_item` | View | Fluxo alternativo/direto de reivindicação via código do item com lock transacional. |
| `usuario_views.py` | `minhas_reivindicacoes` | View | Lista reivindicações do usuário com contadores de status e paginação. |
| `usuario_views.py` | `usuario_detalhar_reivindicacao` | View | Exibe andamento, parecer e local de retirada de uma reivindicação. |
| `usuario_views.py` | `usuario_cancelar_reivindicacao` | View | Cancela reivindicação pendente ou em análise via POST. |
| `servidor_views.py` | `servidor_listar_reivindicacoes` | View | Lista reivindicações dos itens do servidor ou de toda a unidade. |
| `servidor_views.py` | `servidor_detalhar_reivindicacao` | View | Analisa pedido, aprova/rejeita e conclui devolução (atualizando status e dono do item). |
| `adm_views.py` | `lista_reivindicacoes` | View | Listagem global administrativa de reivindicações por protocolo/status. |
| `adm_views.py` | `detalhes_reivindicacao` | View | Visualização administrativa detalhada de uma reivindicação. |
| `adm_views.py` | `atualizar_reivindicacao` | View | Edição e conclusão administrativa de reivindicações. |
| `adm_views.py` | `apagar_reivindicacao` | View | Exclusão administrativa de registros de reivindicação. |
| `usuario_views.py` | `meu_perfil` | View | Exibe perfil do usuário comum com métricas de reivindicações. |
| `usuario_views.py` | `editar_meu_perfil` | View | Permite ao usuário comum editar foto, nome, telefone e nascimento. |
| `usuario_views.py` | `trocar_senha` | View | Altera senha do usuário comum mantendo a sessão autenticada. |
| `servidor_views.py` | `servidor_visualizar_meu_perfil` | View | Exibe perfil do servidor e métricas de itens registrados e atendimentos. |
| `servidor_views.py` | `servidor_editar_meu_perfil` | View | Permite ao servidor atualizar seus dados cadastrais e sala. |
| `servidor_views.py` | `servidor_alterar_senha` | View | Altera senha do servidor mantendo a sessão autenticada. |
| `adm_views.py` | `meu_perfil` | View | Exibe perfil do administrador logado. |
| `adm_views.py` | `editar_meu_perfil` | View | Atualiza dados e foto de sessão do administrador. |
| `adm_views.py` | `trocar_minha_senha` | View | Altera senha do administrador mantendo a sessão autenticada. |
| `servidor_views.py` | `servidor_painel` | View | Dashboard do servidor com métricas da unidade, últimos itens e QR Codes de convite. |
| `adm_views.py` | `dashboard_adm` | View | Dashboard global do administrador com totais consolidados da plataforma. |
| `adm_views.py` | `lista_contatos` | View | Lista e busca mensagens enviadas pelo formulário público de contato. |
| `adm_views.py` | `view_contato` | View | Exibe o conteúdo completo de uma mensagem de contato. |
| `adm_views.py` | `apagar_contato` | View | Exclui mensagens de contato já atendidas. |