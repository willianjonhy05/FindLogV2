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


class UsuarioUrlsIntegrationTestCase(TestCase):

    def setUp(self):
        self.client = Client()

        # Instituição ativa (CNPJ matematicamente válido)
        self.instituicao = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="IFPI Campus Teresina Central",
            endereco="Centro",
            email="teresina@ifpi.edu.br",
            ativo=True,
        )

        # Usuário comum autenticado e vinculado à instituição
        self.usuario = Perfil.objects.create_user(
            username="aluno_urls",
            email="aluno.urls@ifpi.edu.br",
            password="senhaUsuario123",
            cpf="62648712015",
            nome="Aluno Teste URLs",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(
            perfil=self.usuario,
            instituicao=self.instituicao,
        )

        # Faz login e define a instituição ativa na sessão
        self.client.force_login(self.usuario)
        session = self.client.session
        session["instituicao_cnpj"] = self.instituicao.cnpj
        session["primeiro_nome"] = "Aluno"
        session.save()

        # Dados auxiliares (Categoria com slug, Sala, Item, Reivindicação)
        self.categoria = Categoria.objects.create(
            nome="Documentos",
            codigo="DOCS",
            slug="documentos",
            ativa=True,
        )

        self.sala = Sala.objects.create(
            instituicao=self.instituicao,
            predio="Bloco A",
            andar="1º",
            nome="Protocolo",
            ativa=True,
        )

        self.item = Item.objects.create(
            instituicao=self.instituicao,
            categoria=self.categoria,
            local=self.sala,
            nome="Carteira Estudantil",
            status=Item.StatusItem.ENCONTRADO,
        )

        self.reivindicacao = Reivindicacao.objects.create(
            autor=self.usuario,
            item=self.item,
            instituicao=self.instituicao,
            pedido="Carteira com meu nome e foto.",
        )

    # ==========================================
    # 1. FEED PRINCIPAL E POR CATEGORIA
    # ==========================================
    def test_url_usuario_feed(self):
        url = reverse("usuario_feed")
        self.assertEqual(url, "/findlog/")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_url_usuario_feed_por_categoria(self):
        url = reverse("usuario_feed_por_categoria", args=[self.categoria.slug])
        self.assertEqual(url, f"/findlog/categoria/{self.categoria.slug}/")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    # ==========================================
    # 2. DETALHES DO ITEM E ABERTURA DE REIVINDICAÇÃO
    # ==========================================
    def test_url_usuario_detalhar_item(self):
        url = reverse("usuario_detalhar_item", args=[self.item.uuid])
        self.assertEqual(url, f"/findlog/item/{self.item.uuid}/")
        response = self.client.get(url)
        self.assertRedirects(
            response,
            reverse(
                "usuario_detalhar_reivindicacao",
                args=[self.reivindicacao.protocolo],
            ),
        )

    def test_url_usuario_abrir_reivindicacao(self):
        item_disponivel = Item.objects.create(
            instituicao=self.instituicao,
            categoria=self.categoria,
            local=self.sala,
            nome="Chave de Moto",
            status=Item.StatusItem.ENCONTRADO,
        )
        url = reverse("usuario_abrir_reivindicacao", args=[item_disponivel.uuid])
        self.assertEqual(url, f"/findlog/abrir-reivindicacao/{item_disponivel.uuid}/")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    # ==========================================
    # 3. MINHAS REIVINDICAÇÕES (LISTA, DETALHES E CANCELAR)
    # ==========================================
    def test_urls_usuario_reivindicacoes(self):
        url_listar = reverse("minhas_reivindicacoes")
        url_detalhar = reverse(
            "usuario_detalhar_reivindicacao", args=[self.reivindicacao.protocolo]
        )
        url_cancelar = reverse(
            "usuario_cancelar_reivindicacao", args=[self.reivindicacao.protocolo]
        )

        self.assertEqual(url_listar, "/findlog/minhas-reivindicacoes/")
        self.assertEqual(
            url_detalhar,
            f"/findlog/minhas-reivindicacoes/{self.reivindicacao.protocolo}/",
        )
        self.assertEqual(
            url_cancelar,
            f"/findlog/minhas-reivindicacoes/{self.reivindicacao.protocolo}/cancelar/",
        )

        self.assertEqual(self.client.get(url_listar).status_code, 200)
        self.assertEqual(self.client.get(url_detalhar).status_code, 200)

    # ==========================================
    # 4. MEU PERFIL (USUÁRIO)
    # ==========================================
    def test_urls_usuario_meu_perfil(self):
        url_perfil = reverse("usuario_meu_perfil")
        url_editar = reverse("usuario_editar_meu_perfil")
        url_senha = reverse("usuario_trocar_senha")

        self.assertEqual(url_perfil, "/findlog/meu-perfil/")
        self.assertEqual(url_editar, "/findlog/meu-perfil/editar/")
        self.assertEqual(url_senha, "/findlog/meu-perfil/trocar-senha/")

        self.assertEqual(self.client.get(url_perfil).status_code, 200)
        self.assertEqual(self.client.get(url_editar).status_code, 200)
        self.assertEqual(self.client.get(url_senha).status_code, 200)