import io
from datetime import timedelta

from PIL import Image
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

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
from findlog.services import item_service, perfil_service, reivindicacao_service


def _gerar_imagem_png(largura=120, altura=80, com_exif=False):
    buf = io.BytesIO()
    img = Image.new("RGB", (largura, altura), color=(30, 90, 170))
    if com_exif:
        exif = Image.Exif()
        exif[0x010F] = "CameraTeste"
        img.save(buf, format="JPEG", exif=exif)
        return SimpleUploadedFile("item.jpg", buf.getvalue(), content_type="image/jpeg")
    img.save(buf, format="PNG")
    return SimpleUploadedFile("item.png", buf.getvalue(), content_type="image/png")


class ItemServiceTestCase(TestCase):
    def setUp(self):
        self.inst = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="Campus Serviços",
            endereco="Av. Central, 500",
            email="servicos@campus.edu.br",
            prazo_arquivamento_dias=60,
            ativo=True,
        )
        self.cat = Categoria.objects.create(nome="Documentos", ativa=True)
        self.sala_a = Sala.objects.create(
            instituicao=self.inst, predio="A", andar="Térreo", nome="Portaria A", ativa=True
        )
        self.sala_b = Sala.objects.create(
            instituicao=self.inst, predio="B", andar="1º", nome="Recepção B", ativa=True
        )
        self.servidor = Perfil.objects.create_user(
            username="serv_item",
            email="servitem@campus.edu.br",
            password="SenhaForte123!",
            cpf="11122233344",
            nome="Servidor Item",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst)

    def test_cadastrar_item_servidor_gera_webp_lgpd_e_log_custodia(self):
        item = Item(
            nome="Carteira Funcional João",
            categoria=self.cat,
            local=self.sala_a,
            local_guardado=self.sala_b,
            contem_dados_sensiveis=True,
            status=Item.StatusItem.ENCONTRADO,
            foto=_gerar_imagem_png(com_exif=True),
            descricao="Encontrada na portaria.",
        )

        salvo = item_service.cadastrar_item_servidor(
            item=item,
            instituicao=self.inst,
            usuario=self.servidor,
        )

        self.assertEqual(salvo.servidor_guarda, self.servidor)
        self.assertTrue(salvo.foto.name.endswith(".webp"))
        self.assertTrue(salvo.thumbnail.name.endswith("_thumb.webp"))

        with Image.open(salvo.foto.path) as img_webp:
            self.assertEqual(img_webp.format, "WEBP")
            self.assertEqual(len(img_webp.getexif()), 0)

        log = HistoricoMovimentacaoItem.objects.filter(
            item=salvo, tipo_evento=HistoricoMovimentacaoItem.TipoEvento.CADASTRO
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.local_destino, self.sala_b)

        payload_vitrine = item_service.serializar_item_vitrine_publica(salvo)
        self.assertTrue(payload_vitrine["contem_dados_sensiveis"])
        self.assertEqual(payload_vitrine["thumbnail_url"], "")
        self.assertNotIn("João", payload_vitrine["nome"])

    def test_atualizar_item_com_custodia_registra_transferencia_e_mudanca_status(self):
        item = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            local=self.sala_a,
            local_guardado=self.sala_a,
            servidor_guarda=self.servidor,
            nome="Crachá Visitante",
            status=Item.StatusItem.ENCONTRADO,
        )

        local_ant = item.local_guardado
        serv_ant = item.servidor_guarda
        status_ant = item.status
        item.local_guardado = self.sala_b

        item_service.atualizar_item_com_custodia(
            item=item,
            autor=self.servidor,
            local_guardado_anterior=local_ant,
            servidor_guarda_anterior=serv_ant,
            status_anterior=status_ant,
        )
        self.assertTrue(
            HistoricoMovimentacaoItem.objects.filter(
                item=item,
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.TRANSFERENCIA_GUARDA,
            ).exists()
        )

        status_ant2 = item.status
        item.status = Item.StatusItem.OUTRO
        item_service.atualizar_item_com_custodia(
            item=item,
            autor=self.servidor,
            local_guardado_anterior=item.local_guardado,
            servidor_guarda_anterior=item.servidor_guarda,
            status_anterior=status_ant2,
        )
        self.assertTrue(
            HistoricoMovimentacaoItem.objects.filter(
                item=item,
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.MUDANCA_STATUS,
            ).exists()
        )

    def test_excluir_item_servidor_bloqueia_devolvido(self):
        item_dev = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            nome="Item Devolvido",
            status=Item.StatusItem.DEVOLVIDO,
        )
        with self.assertRaises(ValidationError):
            item_service.excluir_item_servidor(item=item_dev)

        item_ok = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            nome="Item Removível",
            status=Item.StatusItem.ENCONTRADO,
        )
        nome = item_service.excluir_item_servidor(item=item_ok)
        self.assertEqual(nome, "Item Removível")
        self.assertFalse(Item.objects.filter(pk=item_ok.pk).exists())

    def test_arquivar_itens_expirados_dry_run_e_execucao(self):
        antigo = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            nome="Guarda-chuva Antigo",
            status=Item.StatusItem.ENCONTRADO,
            data_hora_encontrado=timezone.now() - timedelta(days=75),
        )

        simulado = item_service.arquivar_itens_expirados(dry_run=True)
        self.assertEqual(len(simulado), 1)
        antigo.refresh_from_db()
        self.assertEqual(antigo.status, Item.StatusItem.ENCONTRADO)

        aplicado = item_service.arquivar_itens_expirados(dry_run=False)
        self.assertEqual(len(aplicado), 1)
        antigo.refresh_from_db()
        self.assertEqual(antigo.status, Item.StatusItem.ARQUIVADO)
        self.assertTrue(
            HistoricoMovimentacaoItem.objects.filter(
                item=antigo,
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.ARQUIVAMENTO,
            ).exists()
        )


class ReivindicacaoServiceTestCase(TestCase):
    def setUp(self):
        self.inst = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="Campus Reivindicações",
            endereco="Centro",
            email="reiv@campus.edu.br",
            ativo=True,
        )
        self.cat = Categoria.objects.create(nome="Acessórios", ativa=True)
        self.sala = Sala.objects.create(
            instituicao=self.inst, predio="A", andar="Térreo", nome="CAE", ativa=True
        )
        self.servidor = Perfil.objects.create_user(
            username="serv_reiv",
            email="servreiv@campus.edu.br",
            password="SenhaForte123!",
            cpf="11122233344",
            nome="Servidor Reiv",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )
        self.autor1 = Perfil.objects.create_user(
            username="autor1",
            email="autor1@campus.edu.br",
            password="SenhaForte123!",
            cpf="55566677788",
            nome="Autor Um",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        self.autor2 = Perfil.objects.create_user(
            username="autor2",
            email="autor2@campus.edu.br",
            password="SenhaForte123!",
            cpf="99988877766",
            nome="Autor Dois",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=True,
        )
        self.item = Item.objects.create(
            instituicao=self.inst,
            categoria=self.cat,
            local=self.sala,
            local_guardado=self.sala,
            usuario_registro=self.servidor,
            servidor_guarda=self.servidor,
            nome="Relógio Analógico",
            status=Item.StatusItem.ENCONTRADO,
        )

    def test_abrir_reivindicacao_antifraude_bloqueia_duplicata_e_auto_reivindicacao(self):
        # Bloqueia auto-reivindicação pelo registrante
        with self.assertRaises(ValidationError):
            reivindicacao_service.abrir_reivindicacao(
                autor=self.servidor,
                item=self.item,
                instituicao=self.inst,
                pedido="Tentei reivindicar um item que eu mesmo cadastrei.",
                caracteristica_oculta="Pulseira riscada no fecho.",
            )

        reiv = reivindicacao_service.abrir_reivindicacao(
            autor=self.autor1,
            item=self.item,
            instituicao=self.inst,
            pedido="Perdi o relógio próximo ao bloco A ontem.",
            caracteristica_oculta="Tem gravação com minhas iniciais atrás.",
        )
        self.assertIn(reivindicacao_service.TAG_ANTIFRAUDE, reiv.pedido)
        self.assertEqual(reiv.status, Reivindicacao.StatusReivindicacao.PENDENTE)

        # Segunda reivindicação ativa pelo mesmo usuário é bloqueada
        with self.assertRaises(ValidationError) as ctx:
            reivindicacao_service.abrir_reivindicacao(
                autor=self.autor1,
                item=self.item,
                instituicao=self.inst,
                pedido="Tentativa duplicada para o mesmo relógio.",
                caracteristica_oculta="Gravação atrás.",
            )
        self.assertEqual(ctx.exception.code, "duplicada")

    def test_analisar_reivindicacao_servidor_validacoes_e_entrega_presencial(self):
        reiv1 = reivindicacao_service.abrir_reivindicacao(
            autor=self.autor1,
            item=self.item,
            instituicao=self.inst,
            pedido="Relógio encontrado perto da biblioteca central.",
            caracteristica_oculta="Marca leve na trava lateral.",
        )
        reiv2 = reivindicacao_service.abrir_reivindicacao(
            autor=self.autor2,
            item=self.item,
            instituicao=self.inst,
            pedido="Outro pedido concorrente para o relógio.",
            caracteristica_oculta="Sem detalhes adicionais.",
        )

        # Aprovação sem local de retirada falha
        with self.assertRaises(ValidationError):
            reivindicacao_service.analisar_reivindicacao_servidor(
                reivindicacao=reiv1,
                responsavel=self.servidor,
                status=Reivindicacao.StatusReivindicacao.APROVADA,
                local_devolucao=None,
            )

        # Recusa sem justificativa falha
        with self.assertRaises(ValidationError):
            reivindicacao_service.analisar_reivindicacao_servidor(
                reivindicacao=reiv2,
                responsavel=self.servidor,
                status=Reivindicacao.StatusReivindicacao.REJEITADA,
                resposta_admin="",
            )

        # Conclusão / entrega presencial conclui item e rejeita concorrente
        concluida = reivindicacao_service.analisar_reivindicacao_servidor(
            reivindicacao=reiv1,
            responsavel=self.servidor,
            status=Reivindicacao.StatusReivindicacao.CONCLUIDA,
            local_devolucao=self.sala,
            resposta_admin="Documento conferido presencialmente.",
        )
        self.item.refresh_from_db()
        reiv2.refresh_from_db()
        self.assertEqual(self.item.status, Item.StatusItem.DEVOLVIDO)
        self.assertEqual(self.item.dono, self.autor1)
        self.assertIsNotNone(concluida.data_devolucao)
        self.assertEqual(reiv2.status, Reivindicacao.StatusReivindicacao.REJEITADA)
        self.assertTrue(
            HistoricoMovimentacaoItem.objects.filter(
                item=self.item,
                tipo_evento=HistoricoMovimentacaoItem.TipoEvento.DEVOLUCAO,
            ).exists()
        )

    def test_cancelar_reivindicacao_usuario_respeita_status(self):
        reiv = reivindicacao_service.abrir_reivindicacao(
            autor=self.autor1,
            item=self.item,
            instituicao=self.inst,
            pedido="Encontrei outro item meu depois.",
            caracteristica_oculta="Chave pequena dourada.",
        )
        cancelada = reivindicacao_service.cancelar_reivindicacao_usuario(reivindicacao=reiv)
        self.assertEqual(cancelada.status, Reivindicacao.StatusReivindicacao.CANCELADA)

        with self.assertRaises(ValidationError):
            reivindicacao_service.cancelar_reivindicacao_usuario(reivindicacao=cancelada)


class PerfilServiceTestCase(TestCase):
    def setUp(self):
        self.inst = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="Campus Perfis",
            endereco="Centro",
            email="perfis@campus.edu.br",
            ativo=True,
        )
        self.sala = Sala.objects.create(
            instituicao=self.inst, predio="A", andar="1º", nome="Coordenação", ativa=True
        )
        self.admin = Perfil.objects.create_user(
            username="admin_svc",
            email="adminsvc@campus.edu.br",
            password="SenhaForte123!",
            cpf="11144477735",
            nome="Admin Svc",
            tipo=Perfil.TipoUsuario.ADMINISTRADOR,
            is_superuser=True,
            is_staff=True,
            ativo=True,
        )
        self.servidor = Perfil.objects.create_user(
            username="serv_svc",
            email="servsvc@campus.edu.br",
            password="SenhaForte123!",
            cpf="52998224725",
            nome="Serv Svc",
            tipo=Perfil.TipoUsuario.SERVIDOR,
            ativo=True,
        )
        VinculoInstituicao.objects.create(perfil=self.servidor, instituicao=self.inst)

    def test_autocadastro_usuario_e_servidor_criam_vinculo_e_permissoes(self):
        u = perfil_service.autocadastrar_usuario(
            perfil=Perfil(
                username="u_svc",
                email="usvc@campus.edu.br",
                cpf="20715520083",
                nome="Aluno Svc",
            ),
            senha="SenhaForte123!",
            instituicao=self.inst,
        )
        self.assertEqual(u.tipo, Perfil.TipoUsuario.USUARIO)
        self.assertTrue(u.ativo)
        self.assertIsNone(u.sala)
        self.assertTrue(VinculoInstituicao.objects.filter(perfil=u, instituicao=self.inst).exists())

        s = perfil_service.autocadastrar_servidor(
            perfil=Perfil(
                username="s_svc",
                email="ssvc@campus.edu.br",
                cpf="03854892004",
                nome="Candidato Serv",
                sala=self.sala,
            ),
            senha="SenhaForte123!",
            instituicao=self.inst,
        )
        self.assertEqual(s.tipo, Perfil.TipoUsuario.SERVIDOR)
        self.assertFalse(s.ativo)
        self.assertEqual(s.sala, self.sala)
        self.assertTrue(VinculoInstituicao.objects.filter(perfil=s, instituicao=self.inst).exists())

    def test_alteracao_status_bloqueia_propria_conta_e_limpa_senha_provisoria(self):
        alvo = Perfil.objects.create_user(
            username="alvo_svc",
            email="alvosvc@campus.edu.br",
            password="SenhaForte123!",
            cpf="46718442062",
            nome="Alvo Svc",
            tipo=Perfil.TipoUsuario.USUARIO,
            ativo=False,
        )
        VinculoInstituicao.objects.create(perfil=alvo, instituicao=self.inst)

        # Servidor não pode alterar próprio status
        with self.assertRaises(ValidationError):
            perfil_service.alterar_status_perfil_unidade(
                servidor_executor=self.servidor, perfil_alvo=self.servidor, ativar=False
            )

        # Ativação e idempotência
        _, alterado1 = perfil_service.alterar_status_perfil_unidade(
            servidor_executor=self.servidor, perfil_alvo=alvo, ativar=True
        )
        self.assertTrue(alterado1)
        _, alterado2 = perfil_service.alterar_status_perfil_unidade(
            servidor_executor=self.servidor, perfil_alvo=alvo, ativar=True
        )
        self.assertFalse(alterado2)

        # Admin não pode desativar própria conta
        with self.assertRaises(ValidationError):
            perfil_service.alterar_status_usuario_admin(
                admin_executor=self.admin, usuario_alvo=self.admin, ativar=False
            )

        # Limpeza de senha provisória
        alvo.senha_provisoria_expira_em = timezone.now() + timedelta(minutes=15)
        alvo.save(update_fields=["senha_provisoria_expira_em"])
        perfil_service.concluir_alteracao_senha(usuario=alvo)
        alvo.refresh_from_db()
        self.assertIsNone(alvo.senha_provisoria_expira_em)
