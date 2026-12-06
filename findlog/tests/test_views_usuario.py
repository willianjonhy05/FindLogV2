from django.test import TestCase, Client
from django.urls import reverse
from findlog.models import (
    Perfil,
    Instituicao,
    VinculoInstituicao,
    Categoria,
    Sala,
    Item,
    Reivindicacao,
)


class UsuarioViewsIntegrationTestCase(TestCase):

    def setUp(self):
        self.client = Client()

        # 1. Instituições (CNPJs matematicamente válidos)
        self.inst_principal = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="IFPI Campus Teresina Central",
            endereco="Centro",
            email="teresina@ifpi.edu.br",
            ativo=True,
        )
        self.inst_outra = Instituicao.objects.create(
            cnpj="11222333000181",
            nome="IFPI Campus Parnaíba",
            endereco="Beira Mar",
            email="parnaiba@ifpi.edu.br",
            ativo=True,
        )

        # 2. Usuários
        self.usuario = Perfil.objects.create_user(
            username="aluno_principal",
            email="aluno.principal@ifpi.edu.br",
            password="senhaUsuario123",
            cpf="62648712015",
            nome="Aluno Principal",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(
            perfil=self.usuario,
            instituicao=self.inst_principal,
        )

        self.outro_usuario = Perfil.objects.create_user(
            username="outro_aluno",
            email="outro.aluno@ifpi.edu.br",
            password="senha123",
            cpf="11144477735",
            nome="Outro Aluno",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(
            perfil=self.outro_usuario,
            instituicao=self.inst_principal,
        )

        self.servidor = Perfil.objects.create_user(
            username="servidor_teste",
            email="servidor@ifpi.edu.br",
            password="senha123",
            cpf="52998224725",
            nome="Servidor Teste",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )
        VinculoInstituicao.objects.create(
            perfil=self.servidor,
            instituicao=self.inst_principal,
        )

        # Login e configuração da instituição ativa na sessão
        self.client.force_login(self.usuario)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst_principal.cnpj
        session["instituicao_nome"] = self.inst_principal.nome
        session["primeiro_nome"] = "Aluno"       
        session.save()

        # 3. Categorias, Salas e Itens
        self.cat_eletronicos = Categoria.objects.create(
            nome="Eletrônicos",
            codigo="ELET",
            slug="eletronicos",
            ativa=True,
        )
        self.cat_documentos = Categoria.objects.create(
            nome="Documentos",
            codigo="DOCS",
            slug="documentos",
            ativa=True,
        )

        self.sala = Sala.objects.create(
            instituicao=self.inst_principal,
            predio="Bloco A",
            andar="1º",
            nome="Protocolo Central",
            ativa=True,
        )

        self.item_disponivel = Item.objects.create(
            instituicao=self.inst_principal,
            categoria=self.cat_eletronicos,
            local=self.sala,
            nome="Carregador Notebook Dell",
            cor="Preto",
            status=Item.StatusItem.ENCONTRADO,
        )

        self.item_reivindicado = Item.objects.create(
            instituicao=self.inst_principal,
            categoria=self.cat_documentos,
            local=self.sala,
            nome="RG Aluno Principal",
            status=Item.StatusItem.ENCONTRADO,
        )

        self.item_devolvido = Item.objects.create(
            instituicao=self.inst_principal,
            categoria=self.cat_eletronicos,
            local=self.sala,
            nome="Mouse Sem Fio",
            status=Item.StatusItem.DEVOLVIDO,
        )

        self.item_outra_inst = Item.objects.create(
            instituicao=self.inst_outra,
            categoria=self.cat_eletronicos,
            nome="Tablet Outra Unidade",
            status=Item.StatusItem.ENCONTRADO,
        )

        # 4. Reivindicações existentes
        self.reiv_pendente = Reivindicacao.objects.create(
            autor=self.usuario,
            item=self.item_reivindicado,
            instituicao=self.inst_principal,
            pedido="Documento com minha foto e CPF.",
            status=Reivindicacao.StatusReivindicacao.PENDENTE,
        )

        self.reiv_outro_usuario = Reivindicacao.objects.create(
            autor=self.outro_usuario,
            item=self.item_disponivel,
            instituicao=self.inst_principal,
            pedido="Carregador perdido na sala 101.",
            status=Reivindicacao.StatusReivindicacao.PENDENTE,
        )

    # ==========================================
    # 1. FEED PRINCIPAL (SSR, FILTROS E JSON)
    # ==========================================
    def test_usuario_feed_ssr_e_filtros(self):
        url = reverse("usuario_feed")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "usuario/feed.html")

        itens_feed = list(resp.context["itens"])
        # Deve listar apenas itens ENCONTRADOS da instituição ativa
        self.assertIn(self.item_disponivel, itens_feed)
        self.assertIn(self.item_reivindicado, itens_feed)
        self.assertNotIn(self.item_devolvido, itens_feed)
        self.assertNotIn(self.item_outra_inst, itens_feed)

        # Filtro por termo de busca
        resp_busca = self.client.get(url, {"q": "Dell"})
        self.assertEqual(list(resp_busca.context["itens"]), [self.item_disponivel])

        # Filtro por categoria
        resp_cat = self.client.get(url, {"categoria": "Documentos"})
        self.assertEqual(list(resp_cat.context["itens"]), [self.item_reivindicado])

        # Filtro por códigos salvos
        resp_salvos = self.client.get(url, {"salvos": self.item_disponivel.codigo})
        self.assertEqual(list(resp_salvos.context["itens"]), [self.item_disponivel])

    def test_usuario_feed_scroll_infinito_json(self):
        resp = self.client.get(reverse("usuario_feed"), {"format": "json"})
        self.assertEqual(resp.status_code, 200)
        dados = resp.json()
        self.assertEqual(dados["total_itens"], 2)
        self.assertFalse(dados["has_next"])
        self.assertEqual(len(dados["itens"]), 2)

    def test_usuario_feed_por_categoria_slug(self):
        url = reverse("usuario_feed_por_categoria", args=[self.cat_eletronicos.slug])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["categoria_ativa"], self.cat_eletronicos)
        self.assertEqual(list(resp.context["itens"]), [self.item_disponivel])

    def test_controle_acesso_usuario_required(self):
        # Anônimo redireciona para login (302)
        self.client.logout()
        resp_anon = self.client.get(reverse("usuario_feed"))
        self.assertEqual(resp_anon.status_code, 302)

        # Servidor tentando acessar área exclusiva de usuário recebe 403
        self.client.force_login(self.servidor)
        resp_serv = self.client.get(reverse("usuario_feed"))
        self.assertEqual(resp_serv.status_code, 403)

    # ==========================================
    # 2. DETALHAR ITEM E ISOLAMENTO MULTI-TENANT
    # ==========================================
    def test_detalhar_item_e_flags_reivindicacao(self):
        # Item sem reivindicação do usuário -> redireciona para abertura de reivindicação
        resp_livre = self.client.get(
            reverse("usuario_detalhar_item", args=[self.item_disponivel.uuid])
        )
        self.assertRedirects(
            resp_livre,
            reverse("usuario_abrir_reivindicacao", args=[self.item_disponivel.uuid]),
        )

        # Item já reivindicado pelo usuário -> redireciona para os detalhes da reivindicação
        resp_reiv = self.client.get(
            reverse("usuario_detalhar_item", args=[self.item_reivindicado.uuid])
        )
        self.assertRedirects(
            resp_reiv,
            reverse(
                "usuario_detalhar_reivindicacao",
                args=[self.reiv_pendente.protocolo],
            ),
        )

        # Item devolvido sem reivindicação do usuário -> redireciona para o feed
        resp_devolvido = self.client.get(
            reverse("usuario_detalhar_item", args=[self.item_devolvido.uuid])
        )
        self.assertRedirects(resp_devolvido, reverse("usuario_feed"))

    def test_detalhar_item_outra_instituicao_retorna_404(self):
        resp = self.client.get(
            reverse("usuario_detalhar_item", args=[self.item_outra_inst.uuid])
        )
        self.assertEqual(resp.status_code, 404)

    # ==========================================
    # 3. ABRIR, LISTAR, DETALHAR E CANCELAR REIVINDICAÇÃO
    # ==========================================
    def test_abrir_reivindicacao_fluxo_completo_e_bloqueio_duplicata(self):
        url = reverse(
            "usuario_abrir_reivindicacao", args=[self.item_disponivel.uuid]
        )

        # GET exibe formulário
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)
        self.assertTemplateUsed(resp_get, "usuario/abrir_reivindicacao.html")

        # POST cria reivindicação e redireciona para detalhes
        resp_post = self.client.post(
            url,
            data={
                "pedido": "Carregador Dell 65W com cabo enrolado em velcro azul.",
                "caracteristica_oculta": "Possui etiqueta com minhas iniciais abaixo do conector.",
            },
        )
        nova_reiv = Reivindicacao.objects.get(
            autor=self.usuario, item=self.item_disponivel
        )
        self.assertRedirects(
            resp_post,
            reverse(
                "usuario_detalhar_reivindicacao", args=[nova_reiv.protocolo]
            ),
        )
        self.assertEqual(
            nova_reiv.status, Reivindicacao.StatusReivindicacao.PENDENTE
        )

        # Segunda tentativa no mesmo item redireciona para a reivindicação já aberta
        resp_dup = self.client.get(url)
        self.assertRedirects(
            resp_dup,
            reverse(
                "usuario_detalhar_reivindicacao", args=[nova_reiv.protocolo]
            ),
        )

    def test_abrir_reivindicacao_item_devolvido_redireciona_feed(self):
        url = reverse(
            "usuario_abrir_reivindicacao", args=[self.item_devolvido.uuid]
        )
        resp = self.client.get(url)
        self.assertRedirects(resp, reverse("usuario_feed"))

    def test_minhas_reivindicacoes_e_detalhar_protocolo(self):
        resp_lista = self.client.get(reverse("minhas_reivindicacoes"))
        self.assertEqual(resp_lista.status_code, 200)
        # Deve listar apenas as reivindicações do usuário logado
        self.assertEqual(list(resp_lista.context["page_obj"]), [self.reiv_pendente])

        # Detalhar próprio protocolo funciona
        resp_det = self.client.get(
            reverse(
                "usuario_detalhar_reivindicacao",
                args=[self.reiv_pendente.protocolo],
            )
        )
        self.assertEqual(resp_det.status_code, 200)
        self.assertTrue(resp_det.context["pode_cancelar"])

        # Tentar acessar protocolo de outro usuário retorna 404
        resp_alheio = self.client.get(
            reverse(
                "usuario_detalhar_reivindicacao",
                args=[self.reiv_outro_usuario.protocolo],
            )
        )
        self.assertEqual(resp_alheio.status_code, 404)

    def test_usuario_cancelar_reivindicacao_pendente_e_bloqueio_aprovada(self):
        # Cancelar reivindicação PENDENTE funciona
        url_cancelar = reverse(
            "usuario_cancelar_reivindicacao",
            args=[self.reiv_pendente.protocolo],
        )
        resp = self.client.post(url_cancelar)
        self.assertRedirects(resp, reverse("minhas_reivindicacoes"))

        self.reiv_pendente.refresh_from_db()
        self.assertEqual(
            self.reiv_pendente.status,
            Reivindicacao.StatusReivindicacao.CANCELADA,
        )

        # Reivindicação já APROVADA não pode ser cancelada pelo usuário
        reiv_aprovada = Reivindicacao.objects.create(
            autor=self.usuario,
            item=self.item_disponivel,
            instituicao=self.inst_principal,
            pedido="Pedido já aprovado pelo servidor.",
            status=Reivindicacao.StatusReivindicacao.APROVADA,
        )
        resp_block = self.client.post(
            reverse(
                "usuario_cancelar_reivindicacao",
                args=[reiv_aprovada.protocolo],
            )
        )
        self.assertRedirects(resp_block, reverse("minhas_reivindicacoes"))
        reiv_aprovada.refresh_from_db()
        self.assertEqual(
            reiv_aprovada.status,
            Reivindicacao.StatusReivindicacao.APROVADA,
        )

    # ==========================================
    # 4. MEU PERFIL, EDITAR PERFIL E TROCAR SENHA
    # ==========================================
    def test_usuario_perfil_editar_e_trocar_senha(self):
        # Visualizar meu perfil
        resp_perfil = self.client.get(reverse("usuario_meu_perfil"))
        self.assertEqual(resp_perfil.status_code, 200)
        self.assertEqual(resp_perfil.context["quantidade_reivindicacoes"], 1)

        # Editar perfil
        resp_edit = self.client.post(
            reverse("usuario_editar_meu_perfil"),
            data={
                "nome": "Aluno Principal Atualizado",
                "telefone": "(86) 99911-2233",
            },
        )
        self.assertRedirects(resp_edit, reverse("usuario_meu_perfil"))
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.nome, "Aluno Principal Atualizado")
        self.assertEqual(self.client.session["primeiro_nome"], "Aluno")

        # Trocar senha
        resp_senha = self.client.post(
            reverse("usuario_trocar_senha"),
            data={
                "old_password": "senhaUsuario123",
                "new_password1": "novaSenhaAluno456",
                "new_password2": "novaSenhaAluno456",
            },
        )
        self.assertRedirects(resp_senha, reverse("usuario_meu_perfil"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("novaSenhaAluno456"))