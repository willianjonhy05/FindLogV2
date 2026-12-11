import io
from pathlib import Path

from PIL import Image
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from findlog.forms.reivindicacao import UsuarioAbrirReivindicacaoForm
from findlog.models import (
    Categoria,
    Instituicao,
    Item,
    Perfil,
    Reivindicacao,
    Sala,
    VinculoInstituicao,
)


def _criar_png_valido():
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), color=(40, 120, 200)).save(buf, format="PNG")
    return buf.getvalue()


class FrontendRefactorTestCase(TestCase):
    def setUp(self):
        self.inst = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="Campus Central",
            endereco="Av. Principal, 100",
            telefone="8632221111",
            email="campus@inst.edu.br",
            ativo=True,
        )
        self.cat = Categoria.objects.create(nome="Eletrônicos", ativa=True)
        self.sala_a = Sala.objects.create(
            instituicao=self.inst,
            predio="A",
            andar="Térreo",
            nome="Portaria A",
            ativa=True,
        )
        self.sala_b = Sala.objects.create(
            instituicao=self.inst,
            predio="B",
            andar="1º",
            nome="Secretaria B",
            ativa=True,
        )
        self.servidor = Perfil.objects.create_user(
            username="serv_fast",
            email="servfast@inst.edu.br",
            password="SenhaForte123!",
            cpf="11122233344",
            nome="Servidor Rápido",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst)

        self.usuario = Perfil.objects.create_user(
            username="user_vitrine",
            email="uservitrine@inst.edu.br",
            password="SenhaForte123!",
            cpf="55566677788",
            nome="Usuário Vitrine",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.usuario, instituicao=self.inst)

        self.item = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            local=self.sala_a,
            local_guardado=self.sala_b,
            usuario_registro=self.servidor,
            servidor_guarda=self.servidor,
            nome="Chaveiro Metálico",
            status=Item.StatusItem.ENCONTRADO,
        )

    def test_tokens_css_e_consolidacao_de_ativos(self):
        base_dir = Path(settings.BASE_DIR)

        # Design system tokens.css existe e define tokens essenciais
        tokens = (base_dir / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
        for token in ("--azul-escuro", "--laranja-destaque", "--cor-sucesso", "--font-sans", "--space-4"):
            self.assertIn(token, tokens)

        # As bases de cada papel herdam de templates/base.html, que importa os tokens
        for rel_path in (
            "templates/adm/base.html",
            "templates/serv/base.html",
            "templates/usuario/base.html",
        ):
            conteudo = (base_dir / rel_path).read_text(encoding="utf-8")
            self.assertIn('{% extends "base.html" %}', conteudo, msg=f"{rel_path} deve herdar de base.html")

        # Importado uma única vez, na base global herdada por todas as páginas
        base_global = (base_dir / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn("css/tokens.css", base_global)
        for rel_path in (
            "templates/public/index.html",
            "templates/public/login.html",
            "templates/public/vitrine.html",
        ):
            conteudo = (base_dir / rel_path).read_text(encoding="utf-8")
            self.assertRegex(
                conteudo,
                r'\{% extends "(base\.html|public/base_auth\.html)" %\}',
                msg=f"{rel_path} deve herdar da base que importa tokens.css",
            )

        # Arquivos obsoletos removidos
        self.assertFalse((base_dir / "static" / "js" / "olho_login.js").exists())
        self.assertFalse((base_dir / "static" / "css" / "olho_login.css").exists())
        self.assertFalse((base_dir / "static" / "js" / "mascara.js").exists())
        self.assertFalse((base_dir / "static" / "img" / "graph.png").exists())
        self.assertFalse((base_dir / "static" / "img" / "banner_findlog.jpg").exists())

        # Versões .webp leves existem
        banner_webp = base_dir / "static" / "img" / "banner_findlog.webp"
        graph_webp = base_dir / "static" / "img" / "graph.webp"
        self.assertTrue(banner_webp.exists())
        self.assertTrue(graph_webp.exists())
        self.assertLess(banner_webp.stat().st_size, 100 * 1024)
        self.assertLess(graph_webp.stat().st_size, 500 * 1024)

        # Nenhum template referencia os arquivos removidos
        for html in (base_dir / "templates").rglob("*.html"):
            txt = html.read_text(encoding="utf-8")
            self.assertNotIn("olho_login", txt, msg=f"Referência obsoleta em {html}")
            self.assertNotIn("mascara.js", txt, msg=f"Referência obsoleta em {html}")

    def test_vitrine_mobile_first_chips_e_instrucoes_retirada(self):
        resp = self.client.get(reverse("vitrine_publica", args=[self.inst.slug]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        self.assertIn("vitrine-chips-scroll", html)
        self.assertIn("Prédio A", html)
        self.assertIn("Prédio B", html)
        self.assertIn("Recentes", html)
        self.assertIn("Este item é meu", html)
        self.assertIn("Onde e quando retirar", html)
        self.assertIn("08h às 17h", html)

    def test_reivindicacao_antifraude_e_instrucoes_retirada(self):
        self.client.force_login(self.usuario)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst.cnpj
        session.save()

        url = reverse("usuario_abrir_reivindicacao", args=[self.item.uuid])
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)
        html = resp_get.content.decode("utf-8")
        self.assertIn("Onde e quando retirar após aprovação", html)
        self.assertIn("caracteristica_oculta", html)

        # Submissão sem característica oculta falha na validação antifraude
        form_invalido = UsuarioAbrirReivindicacaoForm(
            data={"pedido": "Mochila ou chaveiro encontrado próximo ao pátio central."}
        )
        self.assertFalse(form_invalido.is_valid())
        self.assertIn("caracteristica_oculta", form_invalido.errors)

        # Submissão válida salva característica antifraude junto ao pedido
        resp_post = self.client.post(
            url,
            data={
                "pedido": "Perdi meu chaveiro perto da cantina no intervalo da manhã.",
                "caracteristica_oculta": "Possui chave menor dourada e etiqueta azul.",
            },
        )
        self.assertEqual(resp_post.status_code, 302)
        reiv = Reivindicacao.objects.filter(autor=self.usuario, item=self.item).latest("data")
        self.assertIn("[Característica oculta / antifraude]: Possui chave menor dourada e etiqueta azul.", reiv.pedido)

    def test_cadastro_ultrarrapido_servidor_camera_data_e_sala_memorizada(self):
        self.client.force_login(self.servidor)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst.cnpj
        session.save()

        url = reverse("servidor_cadastra_item")
        resp_get1 = self.client.get(url)
        self.assertEqual(resp_get1.status_code, 200)
        html1 = resp_get1.content.decode("utf-8")
        self.assertIn('accept="image/*"', html1)
        self.assertIn('capture="environment"', html1)
        self.assertIn("collapseCaracteristicasSecundarias", html1)

        form_initial = resp_get1.context["form"].initial
        self.assertTrue(bool(form_initial.get("data_hora_encontrado")))

        # Cadastra item selecionando sala B como local guardado e sala A como encontrado
        foto = SimpleUploadedFile("chaveiro.png", _criar_png_valido(), content_type="image/png")
        resp_post = self.client.post(
            url,
            data={
                "nome": "Óculos de Sol",
                "categoria": self.cat.nome,
                "status": Item.StatusItem.ENCONTRADO,
                "local": f"{self.sala_a.nome} - {self.sala_a.predio}",
                "local_guardado": f"{self.sala_b.nome} - {self.sala_b.predio}",
                "descricao": "Óculos preto encontrado próximo ao corredor.",
                "foto": foto,
            },
        )
        self.assertEqual(resp_post.status_code, 302)

        # Próximo GET deve vir com a última sala usada memorizada na sessão
        resp_get2 = self.client.get(url)
        form_initial2 = resp_get2.context["form"].initial
        self.assertEqual(
            form_initial2.get("local_guardado"),
            f"{self.sala_b.nome} - {self.sala_b.predio}",
        )
        self.assertEqual(
            form_initial2.get("local"),
            f"{self.sala_a.nome} - {self.sala_a.predio}",
        )
