from datetime import timedelta
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from findlog.models import (
    Categoria,
    HistoricoMovimentacaoItem,
    Instituicao,
    Item,
    Perfil,
    Reivindicacao,
    Sala,
    VinculoInstituicao,
)


def _criar_png_valido():
    img = Image.new("RGB", (600, 400), color=(20, 100, 200))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class CampusVitrineCustodiaLGPDTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.inst = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="IFPI Campus Central",
            endereco="Praça da Liberdade",
            email="central@ifpi.edu.br",
            prazo_arquivamento_dias=60,
            ativo=True,
        )
        self.inst_outra = Instituicao.objects.create(
            cnpj="11222333000181",
            nome="IFPI Campus Sul",
            endereco="Zona Sul",
            email="sul@ifpi.edu.br",
            prazo_arquivamento_dias=90,
            ativo=True,
        )
        self.cat_eletronicos = Categoria.objects.create(nome="Eletrônicos", ativa=True)
        self.cat_docs = Categoria.objects.create(nome="Documentos Pessoais", ativa=True)

        self.sala_predio_a = Sala.objects.create(
            instituicao=self.inst, predio="A", andar="1º", nome="Sala A-101", ativa=True
        )
        self.sala_predio_b = Sala.objects.create(
            instituicao=self.inst, predio="Bloco B", andar="Térreo", nome="Lab B-01", ativa=True
        )
        self.sala_recepcao = Sala.objects.create(
            instituicao=self.inst, predio="A", andar="Térreo", nome="Recepção Central", ativa=True
        )

        self.servidor = Perfil.objects.create_user(
            username="servidor_custodia",
            email="servidor.custodia@ifpi.edu.br",
            password="SenhaForte123!",
            cpf="52998224725",
            nome="Servidor Custódia Secreto",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            sala=self.sala_recepcao,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst)

        self.usuario_multi = Perfil.objects.create_user(
            username="aluno_multi",
            email="aluno.multi@ifpi.edu.br",
            password="SenhaForte123!",
            cpf="62648712015",
            nome="Aluno Multi",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.usuario_multi, instituicao=self.inst)
        VinculoInstituicao.objects.create(perfil=self.usuario_multi, instituicao=self.inst_outra)

        self.item_predio_a = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat_eletronicos,
            local=self.sala_predio_a,
            local_guardado=self.sala_recepcao,
            usuario_registro=self.servidor,
            servidor_guarda=self.servidor,
            nome="Carregador USB-C",
            descricao="Carregador branco encontrado na carteira.",
            status=Item.StatusItem.ENCONTRADO,
        )
        self.item_predio_b = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat_eletronicos,
            local=self.sala_predio_b,
            local_guardado=self.sala_recepcao,
            usuario_registro=self.servidor,
            servidor_guarda=self.servidor,
            nome="Fone Bluetooth Preto",
            status=Item.StatusItem.ENCONTRADO,
        )

    # ==========================================
    # 1. Vitrine Pública via QR Code e Pré-seleção
    # ==========================================
    def test_vitrine_publica_acesso_sem_login_filtro_predio_e_ocultacao_pessoal(self):
        url = reverse("vitrine_publica", args=[self.inst.slug])

        # Acesso anônimo sem filtro lista ambos os itens e oculta dados de quem cadastrou
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "public/vitrine.html")
        conteudo = resp.content.decode("utf-8")
        self.assertIn("Carregador USB-C", conteudo)
        self.assertIn("Fone Bluetooth Preto", conteudo)
        self.assertNotIn("Servidor Custódia Secreto", conteudo)
        self.assertNotIn(self.servidor.email, conteudo)

        # Filtro pré-selecionado por prédio (?predio=B) via QR Code no mural do Prédio B
        resp_b = self.client.get(url, {"predio": "B"})
        self.assertEqual(resp_b.status_code, 200)
        itens_b = list(resp_b.context["itens"])
        self.assertEqual(itens_b, [self.item_predio_b])

        # Endpoint JSON da vitrine pública não vaza dados do servidor
        resp_json = self.client.get(url, {"predio": "A", "format": "json"})
        self.assertEqual(resp_json.status_code, 200)
        dados = resp_json.json()
        self.assertEqual(dados["total_itens"], 1)
        self.assertEqual(dados["itens"][0]["nome"], "Carregador USB-C")
        self.assertNotIn("usuario_registro", dados["itens"][0])
        self.assertNotIn("servidor_guarda", dados["itens"][0])

    def test_clique_este_item_eh_meu_exige_login_e_pula_selecionar_instituicao(self):
        abrir_url = reverse("usuario_abrir_reivindicacao", args=[self.item_predio_a.uuid])

        # Sem login é redirecionado
        resp_anon = self.client.get(abrir_url)
        self.assertEqual(resp_anon.status_code, 302)

        # Login vindo da vitrine com ?inst=<cnpj>&next=<abrir_url> pula seleção de instituição
        resp_login = self.client.post(
            f"{reverse('login')}?next={abrir_url}&inst={self.inst.cnpj}",
            data={
                "email": self.usuario_multi.email,
                "senha": "SenhaForte123!",
                "next": abrir_url,
                "inst": self.inst.cnpj,
            },
        )
        self.assertRedirects(resp_login, abrir_url)
        self.assertEqual(self.client.session.get("instituicao_cnpj"), self.inst.cnpj)

    # ==========================================
    # 2. Cadeia de Custódia e Histórico Imutável
    # ==========================================
    def test_cadeia_custodia_completa_e_imutabilidade(self):
        self.client.force_login(self.servidor)
        session = self.client.session
        session["instituicao_cnpj"] = self.inst.cnpj
        session.save()

        foto = SimpleUploadedFile("garrafa.png", _criar_png_valido(), content_type="image/png")
        dt_encontrado = (timezone.now() - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")

        # 1. Cadastro pelo servidor
        resp_cad = self.client.post(
            reverse("servidor_cadastra_item"),
            data={
                "nome": "Garrafa Inox",
                "categoria": self.cat_eletronicos.nome,
                "status": Item.StatusItem.ENCONTRADO,
                "local": self.sala_predio_b.nome,
                "local_guardado": self.sala_predio_b.nome,
                "servidor_guarda": self.servidor.pk,
                "data_hora_encontrado": dt_encontrado,
                "descricao": "Garrafa térmica azul.",
                "foto": foto,
            },
        )
        self.assertRedirects(resp_cad, reverse("servidor_listar_itens"))
        item = Item.objects.get(nome="Garrafa Inox")
        self.assertEqual(item.servidor_guarda, self.servidor)
        self.assertIsNotNone(item.data_hora_encontrado)
        self.assertIsNotNone(item.criado_em)
        self.assertTrue(
            item.historicos_movimentacao.filter(
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.CADASTRO
            ).exists()
        )

        # 2. Transferência para Recepção Central
        resp_upd = self.client.post(
            reverse("servidor_atualizar_item", args=[item.uuid]),
            data={
                "categoria": self.cat_eletronicos.nome,
                "nome": "Garrafa Inox",
                "local": self.sala_predio_b.nome,
                "local_guardado": self.sala_recepcao.nome,
                "servidor_guarda": self.servidor.pk,
                "descricao": "Garrafa térmica azul.",
            },
        )
        self.assertRedirects(resp_upd, reverse("servidor_detalhes_item", args=[item.uuid]))
        self.assertTrue(
            item.historicos_movimentacao.filter(
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.TRANSFERENCIA_GUARDA,
                local_origem=self.sala_predio_b,
                local_destino=self.sala_recepcao,
            ).exists()
        )

        # 3. Reivindicação e Devolução
        reiv = Reivindicacao.objects.create(
            autor=self.usuario_multi,
            item=item,
            instituicao=self.inst,
            pedido="Garrafa térmica azul com adesivo no fundo.",
        )
        self.assertTrue(
            item.historicos_movimentacao.filter(
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.REIVINDICACAO
            ).exists()
        )

        self.client.post(
            reverse("servidor_detalhar_reivindicacao", args=[reiv.protocolo]),
            data={
                "status": Reivindicacao.StatusReivindicacao.CONCLUIDA,
                "local_devolucao": self.sala_recepcao.nome,
                "resposta_admin": "Entregue mediante conferência de documento.",
            },
        )
        self.assertTrue(
            item.historicos_movimentacao.filter(
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.DEVOLUCAO
            ).exists()
        )

        # 4. Imutabilidade do histórico
        log = item.historicos_movimentacao.first()
        log.observacao = "Tentativa de adulteração"
        with self.assertRaises(ValidationError):
            log.save()
        with self.assertRaises(ValidationError):
            log.delete()

    # ==========================================
    # 3. LGPD (Dados Sensíveis) e Arquivamento por Expiração
    # ==========================================
    def test_lgpd_oculta_foto_e_detalhes_na_vitrine_publica(self):
        foto = SimpleUploadedFile("rg_frente.png", _criar_png_valido(), content_type="image/png")
        item_sensivel = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat_docs,
            local=self.sala_predio_b,
            local_guardado=self.sala_recepcao,
            nome="RG 12345678 João Silva",
            descricao="Documento com CPF 123.456.789-00",
            contem_dados_sensiveis=True,
            foto=foto,
            status=Item.StatusItem.ENCONTRADO,
        )

        url = reverse("vitrine_publica", args=[self.inst.slug])
        resp_html = self.client.get(url)
        html = resp_html.content.decode("utf-8")
        self.assertNotIn("RG 12345678 João Silva", html)
        self.assertNotIn("123.456.789-00", html)
        self.assertNotIn(item_sensivel.foto.url, html)
        self.assertNotIn(item_sensivel.thumbnail.url, html)
        self.assertIn("Documento / Cartão Protegido (LGPD)", html)

        resp_json = self.client.get(url, {"format": "json"})
        itens_json = resp_json.json()["itens"]
        doc_json = next(i for i in itens_json if i["codigo"] == item_sensivel.codigo)
        self.assertTrue(doc_json["contem_dados_sensiveis"])
        self.assertEqual(doc_json["thumbnail_url"], "")
        self.assertNotIn("12345678", doc_json["nome"])

    def test_comando_arquivar_itens_expirados_respeita_prazo_e_reivindicacoes(self):
        # Item expirado (> 60 dias configurado na self.inst) sem reivindicação
        item_antigo = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat_eletronicos,
            nome="Guarda-chuva Antigo",
            status=Item.StatusItem.ENCONTRADO,
            data_hora_encontrado=timezone.now() - timedelta(days=75),
        )
        # Item antigo mas com reivindicação em aberto NÃO deve ser arquivado
        item_antigo_reivindicado = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat_eletronicos,
            nome="Óculos Reivindicado",
            status=Item.StatusItem.ENCONTRADO,
            data_hora_encontrado=timezone.now() - timedelta(days=75),
        )
        Reivindicacao.objects.create(
            autor=self.usuario_multi,
            item=item_antigo_reivindicado,
            instituicao=self.inst,
            pedido="Óculos de armação preta.",
            status=Reivindicacao.StatusReivindicacao.PENDENTE,
        )
        # Item antigo de outra instituição (prazo 90 dias) com 75 dias NÃO deve ser arquivado
        item_outra_inst_75d = Item.objects.create(
            instituicao=self.inst_outra,
            categoria=self.cat_eletronicos,
            nome="Livro 75 dias",
            status=Item.StatusItem.ENCONTRADO,
            data_hora_encontrado=timezone.now() - timedelta(days=75),
        )

        call_command("arquivar_itens_expirados")

        item_antigo.refresh_from_db()
        item_antigo_reivindicado.refresh_from_db()
        item_outra_inst_75d.refresh_from_db()
        self.item_predio_a.refresh_from_db()

        self.assertEqual(item_antigo.status, Item.StatusItem.ARQUIVADO)
        self.assertTrue(
            item_antigo.historicos_movimentacao.filter(
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.ARQUIVAMENTO
            ).exists()
        )
        self.assertEqual(item_antigo_reivindicado.status, Item.StatusItem.ENCONTRADO)
        self.assertEqual(item_outra_inst_75d.status, Item.StatusItem.ENCONTRADO)
        self.assertEqual(self.item_predio_a.status, Item.StatusItem.ENCONTRADO)
