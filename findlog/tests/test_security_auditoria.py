from datetime import timedelta
import importlib
from io import BytesIO
import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from findlog.decorators import superuser_required
from findlog.forms.item import ServidorAtualizarItemForm, ServidorItemForm
from findlog.forms.reivindicacao import ReivindicacaoUpdateForm
from findlog.models import (
    Categoria,
    Instituicao,
    Item,
    Perfil,
    Reivindicacao,
    Sala,
    VinculoInstituicao,
)
from findlog.utils import _serializar_item_feed, redirecionar_por_perfil, validar_imagem_upload
from scripts import garantir_ambiente_desenvolvimento


def _criar_jpeg_com_exif(tamanho=(1600, 1200)):
    """Cria uma imagem JPEG válida em memória com tags EXIF de câmera/GPS."""
    img = Image.new("RGB", tamanho, color=(30, 90, 160))
    exif = Image.Exif()
    exif[0x010F] = "CanonTest"  # Make
    exif[0x0110] = "EOS-Test"   # Model
    buffer = BytesIO()
    img.save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


class SecurityAuditoriaTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.factory = RequestFactory()

        self.inst_a = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="Instituição A",
            endereco="Rua A",
            email="a@inst.edu.br",
            ativo=True,
        )
        self.inst_b = Instituicao.objects.create(
            cnpj="11222333000181",
            nome="Instituição B",
            endereco="Rua B",
            email="b@inst.edu.br",
            ativo=True,
        )

        self.categoria = Categoria.objects.create(nome="Eletrônicos", ativa=True)
        self.sala_a = Sala.objects.create(
            instituicao=self.inst_a, predio="A", andar="1", nome="Sala A1", ativa=True
        )
        self.sala_b = Sala.objects.create(
            instituicao=self.inst_b, predio="B", andar="1", nome="Sala B1", ativa=True
        )

        self.usuario_a = Perfil.objects.create_user(
            username="usuario_a",
            email="usuario.a@inst.edu.br",
            password="SenhaForte123!",
            cpf="62648712015",
            nome="Usuário A",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.usuario_a, instituicao=self.inst_a)

        self.usuario_b = Perfil.objects.create_user(
            username="usuario_b",
            email="usuario.b@inst.edu.br",
            password="SenhaForte123!",
            cpf="11144477735",
            nome="Usuário B",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.usuario_b, instituicao=self.inst_b)

        self.servidor_a = Perfil.objects.create_user(
            username="servidor_a",
            email="servidor.a@inst.edu.br",
            password="SenhaForte123!",
            cpf="52998224725",
            nome="Servidor A",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            sala=self.sala_a,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.servidor_a, instituicao=self.inst_a)

    def tearDown(self):
        cache.clear()

    # ==========================================
    # 1. Settings & Ambiente de Produção
    # ==========================================
    def test_settings_producao_hardening(self):
        import sys
        import setup.settings as project_settings

        env_producao = {
            "DEBUG": "False",
            "SECRET_KEY": "chave-secreta-de-teste-para-auditoria-producao",
            "ALLOWED_HOSTS": "findlog.com.br,www.findlog.com.br",
        }

        with patch.object(sys, "argv", ["manage.py", "runserver"]):
            with patch.dict(os.environ, env_producao, clear=False):
                importlib.reload(project_settings)
                try:
                    self.assertFalse(project_settings.DEBUG)
                    self.assertNotIn("django_extensions", project_settings.INSTALLED_APPS)
                    self.assertTrue(project_settings.SESSION_COOKIE_HTTPONLY)
                    self.assertEqual(project_settings.SECURE_HSTS_SECONDS, 31536000)
                    self.assertTrue(project_settings.SECURE_HSTS_INCLUDE_SUBDOMAINS)
                    self.assertTrue(project_settings.SECURE_HSTS_PRELOAD)
                    self.assertEqual(project_settings.X_FRAME_OPTIONS, "DENY")
                    self.assertTrue(project_settings.SESSION_COOKIE_SECURE)
                    self.assertTrue(project_settings.CSRF_COOKIE_SECURE)
                    self.assertTrue(project_settings.SECURE_SSL_REDIRECT)
                finally:
                    importlib.reload(project_settings)
    # ==========================================
    # 2. Controle de Acesso e Prevenção de IDOR
    # ==========================================
    def test_redirecionar_por_perfil_bloqueia_open_redirect(self):
        request = self.factory.get("/login/?next=https://evil.example.com/phishing")
        resp = redirecionar_por_perfil(request, self.usuario_a)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("usuario_feed"))

    def test_superuser_required_bloqueia_superusuario_inativo(self):
        admin_inativo = Perfil.objects.create_superuser(
            username="admin_inativo",
            email="admin.inativo@inst.edu.br",
            password="SenhaForte123!",
            cpf="03854892004",
            nome="Admin Inativo",
        )
        admin_inativo.ativo = False
        admin_inativo.save(update_fields=["ativo"])

        view_protegida = superuser_required(lambda req: None)
        request = self.factory.get("/adm/")
        request.user = admin_inativo
        resp = view_protegida(request)
        self.assertEqual(resp.status_code, 302)

    def test_forms_restringem_querysets_por_instituicao(self):
        form_sem_inst = ServidorAtualizarItemForm(instituicao=None)
        self.assertEqual(form_sem_inst.fields["dono"].queryset.count(), 0)

        form_inst_a = ServidorAtualizarItemForm(instituicao=self.inst_a)
        donos_a = list(form_inst_a.fields["dono"].queryset)
        self.assertIn(self.usuario_a, donos_a)
        self.assertNotIn(self.usuario_b, donos_a)

        item_a = Item.objects.create(
            instituicao=self.inst_a,
            categoria=self.categoria,
            nome="Chave A",
            status=Item.StatusItem.ENCONTRADO,
        )
        reiv_a = Reivindicacao.objects.create(
            autor=self.usuario_a,
            item=item_a,
            instituicao=self.inst_a,
            pedido="Chave do meu armário da unidade A.",
        )
        form_reiv = ReivindicacaoUpdateForm(instance=reiv_a)
        salas_reiv = list(form_reiv.fields["local_devolucao"].queryset)
        self.assertIn(self.sala_a, salas_reiv)
        self.assertNotIn(self.sala_b, salas_reiv)

    def test_idor_cruzado_servidor_e_usuario_retorna_404(self):
        item_b = Item.objects.create(
            instituicao=self.inst_b,
            categoria=self.categoria,
            nome="Mochila B",
            status=Item.StatusItem.ENCONTRADO,
        )
        reiv_b = Reivindicacao.objects.create(
            autor=self.usuario_b,
            item=item_b,
            instituicao=self.inst_b,
            pedido="Mochila preta deixada no bloco B.",
        )

        self.client.force_login(self.servidor_a)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst_a.cnpj
        session.save()

        self.assertEqual(
            self.client.get(reverse("servidor_detalhes_item", args=[item_b.uuid])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("servidor_detalhar_reivindicacao", args=[reiv_b.protocolo])
            ).status_code,
            404,
        )

        # Usuário A não pode ver ou cancelar reivindicação da Instituição A de outro autor
        item_a = Item.objects.create(
            instituicao=self.inst_a,
            categoria=self.categoria,
            nome="Carteira A",
            status=Item.StatusItem.ENCONTRADO,
        )
        reiv_outro = Reivindicacao.objects.create(
            autor=self.usuario_b,
            item=item_a,
            instituicao=self.inst_a,
            pedido="Carteira azul com documento.",
        )
        self.client.force_login(self.usuario_a)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst_a.cnpj
        session.save()

        self.assertEqual(
            self.client.get(
                reverse("usuario_detalhar_reivindicacao", args=[reiv_outro.protocolo])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("usuario_cancelar_reivindicacao", args=[reiv_outro.protocolo])
            ).status_code,
            404,
        )

    # ==========================================
    # 3. Upload de Imagens (Pillow + EXIF + WebP + Thumbnail)
    # ==========================================
    def test_validar_imagem_rejeita_extensao_conteudo_falso_e_tamanho(self):
        arquivo_txt = SimpleUploadedFile("script.txt", b"alert(1)", content_type="text/plain")
        with self.assertRaises(ValidationError):
            validar_imagem_upload(arquivo_txt)

        arquivo_falso = SimpleUploadedFile("falso.png", b"nao-eh-imagem-real", content_type="image/png")
        with self.assertRaises(ValidationError):
            validar_imagem_upload(arquivo_falso)

        arquivo_grande = SimpleUploadedFile(
            "grande.png", b"0" * (5 * 1024 * 1024 + 10), content_type="image/png"
        )
        with self.assertRaises(ValidationError):
            validar_imagem_upload(arquivo_grande)

    def test_item_processa_webp_remove_exif_e_gera_thumbnail(self):
        jpeg_bytes = _criar_jpeg_com_exif(tamanho=(1800, 1200))
        foto = SimpleUploadedFile("celular.jpg", jpeg_bytes, content_type="image/jpeg")

        form = ServidorItemForm(
            data={
                "nome": "Celular Encontrado",
                "categoria": self.categoria.nome,
                "status": Item.StatusItem.ENCONTRADO,
                "local": self.sala_a.nome,
                "local_guardado": self.sala_a.nome,
                "descricao": "Aparelho encontrado na recepção.",
            },
            files={"foto": foto},
            instituicao=self.inst_a,
        )
        self.assertTrue(form.is_valid(), msg=form.errors)
        item = form.save(commit=False)
        item.instituicao = self.inst_a
        item.save()

        self.assertTrue(item.foto.name.endswith(".webp"))
        self.assertTrue(item.thumbnail.name.endswith("_thumb.webp"))

        with item.foto.open("rb") as f_principal:
            with Image.open(f_principal) as img_p:
                self.assertEqual(img_p.format, "WEBP")
                self.assertLessEqual(max(img_p.size), 1280)
                self.assertEqual(len(img_p.getexif()), 0)

        with item.thumbnail.open("rb") as f_thumb:
            with Image.open(f_thumb) as img_t:
                self.assertEqual(img_t.format, "WEBP")
                self.assertLessEqual(max(img_t.size), 400)

        serializado = _serializar_item_feed(item)
        self.assertIn("thumbnail_url", serializado)
        self.assertTrue(serializado["thumbnail_url"].endswith("_thumb.webp"))

    # ==========================================
    # 4. Autenticação: Rate Limit, Senha Provisória e Scripts
    # ==========================================
    def test_rate_limit_login_bloqueia_apos_exceder_tentativas(self):
        url = reverse("login")
        for _ in range(5):
            resp = self.client.post(
                url,
                data={"email": self.usuario_a.email, "senha": "errada"},
                REMOTE_ADDR="10.0.0.99",
            )
            self.assertEqual(resp.status_code, 200)

        resp_bloqueado = self.client.post(
            url,
            data={"email": self.usuario_a.email, "senha": "SenhaForte123!"},
            REMOTE_ADDR="10.0.0.99",
        )
        self.assertEqual(resp_bloqueado.status_code, 429)

    @patch("setup.views.send_mail", return_value=1)
    def test_rate_limit_esqueci_senha_e_expiracao_senha_provisoria(self, mock_send_mail):
        url_reset = reverse("recuperar_senha")
        resp_reset = self.client.post(
            url_reset,
            data={"identificador": self.usuario_a.email},
            REMOTE_ADDR="10.0.0.77",
        )
        self.assertRedirects(resp_reset, reverse("login"))
        mock_send_mail.assert_called_once()

        self.usuario_a.refresh_from_db()
        self.assertIsNotNone(self.usuario_a.senha_provisoria_expira_em)

        # Simula expiração da senha provisória
        self.usuario_a.set_password("Temp@12345")
        self.usuario_a.senha_provisoria_expira_em = timezone.now() - timedelta(minutes=1)
        self.usuario_a.save()

        resp_expirado = self.client.post(
            reverse("login"),
            data={"email": self.usuario_a.email, "senha": "Temp@12345"},
            REMOTE_ADDR="10.0.0.78",
        )
        self.assertEqual(resp_expirado.status_code, 200)
        self.assertFalse(resp_expirado.wsgi_request.user.is_authenticated)

        # Exceder rate limit de recuperação retorna 429
        for _ in range(4):
            self.client.post(
                url_reset,
                data={"identificador": self.usuario_a.email},
                REMOTE_ADDR="10.0.0.77",
            )
        resp_429 = self.client.post(
            url_reset,
            data={"identificador": self.usuario_a.email},
            REMOTE_ADDR="10.0.0.77",
        )
        self.assertEqual(resp_429.status_code, 429)

    @override_settings(DEBUG=False)
    def test_scripts_populacao_bloqueados_em_producao(self):
        with self.assertRaises(RuntimeError):
            garantir_ambiente_desenvolvimento()

    # ==========================================
    # 5. Auditoria Frontend XSS
    # ==========================================
    def test_templates_e_js_sem_sinks_xss(self):
        base_dir = Path(settings.BASE_DIR)

        trocar_senha_adm = (base_dir / "templates" / "adm" / "trocar_senha.html").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("|safe", trocar_senha_adm)

        atualizar_item_html = (base_dir / "templates" / "serv" / "atualizar_item.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("json_script", atualizar_item_html)

        editar_perfil_html = (
            base_dir / "templates" / "serv" / "editar_meu_perfil.html"
        ).read_text(encoding="utf-8")
        self.assertIn("json_script", editar_perfil_html)

        feed_js = (base_dir / "static" / "js" / "usuario_feed.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", feed_js)