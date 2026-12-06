from unittest.mock import MagicMock, patch

from django import forms
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import get_messages
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.paginator import Page
from django.http import Http404
from django.test import RequestFactory, TestCase
from django.urls import reverse

from findlog.models import Categoria, Instituicao, Perfil, VinculoInstituicao
from findlog.utils import (
    _obter_instituicao_do_servidor,
    _obter_instituicao_por_token,
    _obter_instituicao_servidor,
    _obter_perfil_servidor,
    exibir_erros_formulario,
    obter_ip_usuario,
    paginar_queryset,
    redirecionar_origem,
    redirecionar_por_perfil,
    verificar_acesso_admin,
)


class RequisicoesEAcessoUtilsTestCase(TestCase):
    """Testes para helpers de requisição HTTP, sessão, acesso, instituição e paginação."""

    def setUp(self):
        self.factory = RequestFactory()

        self.inst_principal = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="IFPI Campus Teresina Central",
            endereco="Centro",
            email="teresina@ifpi.edu.br",
            ativo=True,
        )
        self.inst_secundaria = Instituicao.objects.create(
            cnpj="29154694000101",
            nome="IFPI Campus Teresina Zona Sul",
            endereco="Zona Sul",
            email="zonasul@ifpi.edu.br",
            ativo=True,
        )
        self.inst_inativa = Instituicao.objects.create(
            cnpj="11222333000181",
            nome="IFPI Unidade Desativada",
            endereco="Rural",
            email="inativa@ifpi.edu.br",
            ativo=False,
        )

        self.admin_user = Perfil.objects.create_user(
            username="admin_test",
            email="admin@exemplo.com",
            password="senha123",
            cpf="52998224725",
            nome="Administrador",
            tipo=Perfil.TipoUsuario.ADMINISTRADOR,
        )
        self.comum_user = Perfil.objects.create_user(
            username="comum_test",
            email="comum@exemplo.com",
            password="senha123",
            cpf="62648712015",
            nome="Usuário Comum",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        self.servidor = Perfil.objects.create_user(
            username="servidor_teste",
            email="servidor@ifpi.edu.br",
            password="senha123",
            cpf="11144477735",
            nome="Servidor Teste",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )

        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst_principal)
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst_secundaria)
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst_inativa)

    def _adicionar_sessao(self, request):
        """Injeta suporte a request.session nas requisições simuladas pelo RequestFactory."""
        session_middleware = SessionMiddleware(lambda req: None)
        session_middleware.process_request(request)
        request.session.save()
        return request

    def _adicionar_middlewares_request(self, request):
        """Injeta session e messages na request simulada pelo RequestFactory."""
        self._adicionar_sessao(request)
        message_middleware = MessageMiddleware(lambda req: None)
        message_middleware.process_request(request)
        return request

    # ==========================================
    # Acesso, IP e Redirecionamento
    # ==========================================
    def test_verificar_acesso_admin_autoriza_admin(self):
        """Testa se administradores passam direto pela verificação (retorna None)."""
        request = self.factory.get("/")
        request.user = self.admin_user

        resultado = verificar_acesso_admin(request)
        self.assertIsNone(resultado)

    def test_verificar_acesso_admin_bloqueia_usuario_comum(self):
        """Testa se usuários comuns são redirecionados e recebem mensagem de erro."""
        request = self.factory.get("/")
        request.user = self.comum_user
        self._adicionar_middlewares_request(request)

        response = verificar_acesso_admin(request, mensagem="Acesso restrito.", destino="home")

        self.assertEqual(response.status_code, 302)

        messages = list(get_messages(request))
        self.assertEqual(len(messages), 1)
        self.assertEqual(str(messages[0]), "Acesso restrito.")

    def test_obter_ip_usuario(self):
        request1 = self.factory.get("/", HTTP_X_FORWARDED_FOR="203.0.113.195, 70.41.3.18")
        self.assertEqual(obter_ip_usuario(request1), "203.0.113.195")

        request2 = self.factory.get("/")
        request2.META["REMOTE_ADDR"] = "127.0.0.1"
        self.assertEqual(obter_ip_usuario(request2), "127.0.0.1")

    @patch("findlog.utils.redirect")
    def test_redirecionar_por_perfil_com_next(self, mock_redirect):
        request = self.factory.get("/?next=/dashboard/personalizado/")
        usuario = MagicMock()

        redirecionar_por_perfil(request, usuario)
        mock_redirect.assert_called_once_with("/dashboard/personalizado/")

    def test_redirecionar_origem_usa_post_next_mesmo_host(self):
        """Redireciona para o parâmetro POST['next'] quando pertence ao mesmo host."""
        request = self.factory.post("/acao/", data={"next": "/servidor/itens/"})
        response = redirecionar_origem(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/servidor/itens/")

    def test_redirecionar_origem_usa_http_referer_mesmo_host(self):
        """Redireciona para HTTP_REFERER quando POST['next'] não existe e o host é permitido."""
        request = self.factory.post("/acao/", HTTP_REFERER="http://testserver/servidor/perfil/")
        response = redirecionar_origem(request)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "http://testserver/servidor/perfil/")

    def test_redirecionar_origem_bloqueia_host_externo_e_usa_fallback(self):
        """Bloqueia tentativas de Open Redirect para domínios externos e redireciona para o fallback."""
        request = self.factory.post("/acao/", data={"next": "https://site-malicioso.com/phishing"})
        response = redirecionar_origem(request, fallback="servidor_listar_salas")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("servidor_listar_salas"))

    def test_redirecionar_origem_sem_origem_vai_para_fallback(self):
        """Sem POST['next'] e sem HTTP_REFERER, redireciona diretamente para o fallback."""
        request = self.factory.post("/acao/")
        response = redirecionar_origem(request, fallback="servidor_listar_salas")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("servidor_listar_salas"))

    # ==========================================
    # Paginação e Mensagens de Formulário
    # ==========================================
    def test_paginar_queryset_retorna_pagina_correta(self):
        """Testa se a paginação divide o queryset e retorna o objeto Page esperado."""
        for i in range(15):
            Categoria.objects.create(nome=f"Categoria {i}")

        queryset = Categoria.objects.all().order_by("nome")

        request = self.factory.get("/?page=1")
        page_obj = paginar_queryset(request, queryset, por_pagina=10)

        self.assertIsInstance(page_obj, Page)
        self.assertEqual(len(page_obj.object_list), 10)
        self.assertTrue(page_obj.has_next())

        request_invalida = self.factory.get("/?page=abc")
        page_invalida = paginar_queryset(request_invalida, queryset, por_pagina=10)
        self.assertEqual(page_invalida.number, 1)

    def test_exibir_erros_formulario_envia_mensagens(self):
        """Testa se os erros de um formulário inválido são convertidos em mensagens flash."""
        request = self.factory.post("/")
        self._adicionar_middlewares_request(request)

        class DummyForm(forms.Form):
            nome = forms.CharField(required=True)

        form = DummyForm(data={})
        self.assertFalse(form.is_valid())

        exibir_erros_formulario(request, form)

        messages = list(get_messages(request))
        self.assertTrue(len(messages) > 0)
        self.assertIn("Nome: Este campo é obrigatório.", str(messages[0]))

    # ==========================================
    # Helpers de Servidor, Token e Instituição
    # ==========================================
    def test_obter_instituicao_do_servidor(self):
        request = MagicMock()

        request.user.servidor.instituicao = "Instituicao A"
        self.assertEqual(_obter_instituicao_do_servidor(request), "Instituicao A")

        del request.user.servidor
        request.user.instituicao = "Instituicao B"
        self.assertEqual(_obter_instituicao_do_servidor(request), "Instituicao B")

        del request.user.instituicao
        self.assertIsNone(_obter_instituicao_do_servidor(request))

    @patch("findlog.models.Instituicao")
    def test_obter_instituicao_por_token_valido(self, mock_instituicao_class):
        mock_inst = MagicMock()
        mock_instituicao_class.obter_por_token.return_value = mock_inst

        resultado = _obter_instituicao_por_token("token_valido")
        self.assertEqual(resultado, mock_inst)

    @patch("findlog.models.Instituicao")
    def test_obter_instituicao_por_token_invalido(self, mock_instituicao_class):
        mock_instituicao_class.obter_por_token.return_value = None

        with self.assertRaises(Http404):
            _obter_instituicao_por_token("token_invalido")

    def test_obter_perfil_servidor_retorna_perfil_quando_servidor(self):
        """Retorna o objeto Perfil quando o usuário autenticado é do tipo SERVIDOR."""
        request = self.factory.get("/")
        request.user = self.servidor

        resultado = _obter_perfil_servidor(request)
        self.assertEqual(resultado, self.servidor)

    def test_obter_perfil_servidor_retorna_none_para_usuario_comum(self):
        """Retorna None quando o usuário autenticado não possui papel de SERVIDOR."""
        request = self.factory.get("/")
        request.user = self.comum_user

        resultado = _obter_perfil_servidor(request)
        self.assertIsNone(resultado)

    def test_obter_perfil_servidor_retorna_none_para_anonimo(self):
        """Retorna None quando a requisição vem de um usuário não autenticado."""
        request = self.factory.get("/")
        request.user = AnonymousUser()

        resultado = _obter_perfil_servidor(request)
        self.assertIsNone(resultado)

    def test_obter_instituicao_servidor_usa_cnpj_da_sessao(self):
        """Prioriza a instituição ativa correspondente ao CNPJ salvo na sessão."""
        request = self.factory.get("/")
        request.user = self.servidor
        self._adicionar_sessao(request)
        request.session["instituicao_cnpj"] = self.inst_secundaria.cnpj

        inst = _obter_instituicao_servidor(request)
        self.assertEqual(inst, self.inst_secundaria)

    def test_obter_instituicao_servidor_ignora_cnpj_inativo_ou_invalido_e_usa_fallback(self):
        """Se o CNPJ da sessão for de instituição inativa ou não vinculada, retorna a primeira ativa."""
        request = self.factory.get("/")
        request.user = self.servidor
        self._adicionar_sessao(request)
        request.session["instituicao_cnpj"] = self.inst_inativa.cnpj

        inst = _obter_instituicao_servidor(request)
        self.assertIsNotNone(inst)
        self.assertTrue(inst.ativo)
        self.assertNotEqual(inst, self.inst_inativa)

    def test_obter_instituicao_servidor_sem_sessao_retorna_primeira_ativa(self):
        """Sem chave na sessão, retorna a primeira instituição ativa vinculada ao servidor."""
        request = self.factory.get("/")
        request.user = self.servidor
        self._adicionar_sessao(request)

        inst = _obter_instituicao_servidor(request)
        self.assertIn(inst, [self.inst_principal, self.inst_secundaria])
        self.assertTrue(inst.ativo)
