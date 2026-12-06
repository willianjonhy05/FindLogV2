from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from findlog.models import Reivindicacao, Item, Categoria, Sala, Instituicao, Perfil, VinculoInstituicao
from findlog.forms.reivindicacao import UsuarioAbrirReivindicacaoForm,ReivindicacaoUpdateForm, ServidorAnaliseReivindicacaoForm  # Ajuste o import conforme a estrutura do seu projeto


class ReivindicacaoFormsTestCase(TestCase):

    def setUp(self):
        # Configuração de dados necessários para testar as reivindicações e formulários
        self.instituicao = Instituicao.objects.create(
            cnpj="12345678000195",
            nome="IFPI Campus Teresina Central",
            endereco="Centro",
            email="teresina@ifpi.edu.br",
            ativo=True
        )
        self.outra_instituicao = Instituicao.objects.create(
            cnpj="49688059000103",
            nome="IFPI Campus Parnaíba",
            endereco="Beira Mar",
            email="parnaiba@ifpi.edu.br",
            ativo=True
        )

        self.categoria = Categoria.objects.create(nome="Eletrônicos", ativa=True)
        
        self.sala_valida = Sala.objects.create(
            instituicao=self.instituicao,
            predio="Bloco A",
            andar="1º",
            nome="Sala de Apoio",
            ativa=True
        )
        self.sala_outra = Sala.objects.create(
            instituicao=self.outra_instituicao,
            predio="Bloco B",
            andar="2º",
            nome="Sala Parnaíba",
            ativa=True
        )

        self.autor = Perfil.objects.create(
            username="aluno_solicitante",
            email="aluno@exemplo.com",
            cpf="11122233344",
            nome="Aluno Solicitante"
        )
        self.responsavel = Perfil.objects.create(
            username="servidor_analista",
            email="servidor@ifpi.edu.br",
            cpf="55566677788",
            nome="Servidor Analista",
            tipo=Perfil.TipoUsuario.SERVIDOR
        )
        VinculoInstituicao.objects.create(perfil=self.responsavel, instituicao=self.instituicao)

        self.item = Item.objects.create(
            instituicao=self.instituicao,
            categoria=self.categoria,
            nome="Mochila Preta",
            status=Item.StatusItem.ENCONTRADO
        )

        self.reivindicacao = Reivindicacao.objects.create(
            autor=self.autor,
            item=self.item,
            instituicao=self.instituicao,
            pedido="Esta mochila é minha, contém cadernos."
        )

    # ==========================================
    # Testes para o ReivindicacaoUpdateForm
    # ==========================================
    def test_reivindicacao_update_form_valido(self):
        """Testa a atualização geral de uma reivindicação."""
        form_data = {
            "status": Reivindicacao.StatusReivindicacao.EM_ANALISE,
            "resposta_admin": "Estamos analisando os dados informados.",
            "responsavel_admin": self.responsavel.pk,
            "local_devolucao": self.sala_valida.pk,
        }
        form = ReivindicacaoUpdateForm(data=form_data, instance=self.reivindicacao)
        
        self.assertTrue(form.is_valid())
        reiv_atualizada = form.save()
        self.assertEqual(reiv_atualizada.status, Reivindicacao.StatusReivindicacao.EM_ANALISE)
        self.assertEqual(reiv_atualizada.responsavel_admin, self.responsavel)

    # ==========================================
    # Testes para o ServidorAnaliseReivindicacaoForm
    # ==========================================
    def test_servidor_analise_aprovada_com_local_valido(self):
        """Testa se a aprovação da reivindicação passa na validação quando o local de devolução é informado."""
        form_data = {
            "status": Reivindicacao.StatusReivindicacao.APROVADA,
            "local_devolucao": f"{self.sala_valida.nome} - {self.sala_valida.predio}",  # Datalist espera "Sala de Apoio - Bloco A"
            "resposta_admin": "Reivindicação aprovada. Pode retirar.",
        }
        form = ServidorAnaliseReivindicacaoForm(data=form_data, instance=self.reivindicacao, instituicao=self.instituicao)
        
        self.assertTrue(form.is_valid(), msg=form.errors)
        reiv = form.save(commit=False)
        self.assertEqual(reiv.local_devolucao, self.sala_valida)

    def test_servidor_analise_aprovada_sem_local_falha(self):
        """Testa se a aprovação é rejeitada caso o local de devolução não seja preenchido."""
        form_data = {
            "status": Reivindicacao.StatusReivindicacao.APROVADA,
            "local_devolucao": "",  # Vazio
            "resposta_admin": "Aprovado mas sem sala.",
        }
        form = ServidorAnaliseReivindicacaoForm(data=form_data, instance=self.reivindicacao, instituicao=self.instituicao)
        
        self.assertFalse(form.is_valid())
        self.assertIn("local_devolucao", form.errors)
        self.assertEqual(
            form.errors["local_devolucao"][0],
            "Informe a sala onde o usuário deverá comparecer para retirar o item."
        )

    def test_servidor_analise_rejeitada_com_justificativa(self):
        """Testa se a rejeição passa quando a justificativa (resposta_admin) é informada."""
        form_data = {
            "status": Reivindicacao.StatusReivindicacao.REJEITADA,
            "resposta_admin": "As evidências apresentadas são insuficientes.",
        }
        form = ServidorAnaliseReivindicacaoForm(data=form_data, instance=self.reivindicacao, instituicao=self.instituicao)
        
        self.assertTrue(form.is_valid())

    def test_servidor_analise_rejeitada_sem_justificativa_falha(self):
        """Testa se a rejeição é bloqueada caso o motivo (resposta_admin) esteja em branco."""
        form_data = {
            "status": Reivindicacao.StatusReivindicacao.REJEITADA,
            "resposta_admin": "",  # Vazio
        }
        form = ServidorAnaliseReivindicacaoForm(data=form_data, instance=self.reivindicacao, instituicao=self.instituicao)
        
        self.assertFalse(form.is_valid())
        self.assertIn("resposta_admin", form.errors)
        self.assertEqual(
            form.errors["resposta_admin"][0],
            "É obrigatório informar o motivo da rejeição para o solicitante."
        )

    def test_servidor_analise_filtra_salas_por_instituicao(self):
        """Testa se o queryset de local_devolucao restringe as salas apenas à instituição ativa."""
        form = ServidorAnaliseReivindicacaoForm(instituicao=self.instituicao)
        
        salas_disponiveis = form.fields["local_devolucao"].queryset
        self.assertIn(self.sala_valida, salas_disponiveis)
        self.assertNotIn(self.sala_outra, salas_disponiveis)

    def test_servidor_analise_sem_instituicao_zera_salas(self):
        """Testa se o formulário zera as opções de salas caso nenhuma instituição seja passada."""
        form = ServidorAnaliseReivindicacaoForm(instituicao=None)
        self.assertEqual(form.fields["local_devolucao"].queryset.count(), 0)

# ==========================================
    # Testes para o UsuarioAbrirReivindicacaoForm
    # ==========================================
    def test_usuario_abrir_reivindicacao_valido_sem_anexo(self):
        """Testa o envio válido com descrição detalhada e característica oculta antifraude."""
        form_data = {
            "pedido": "   Mochila preta da marca Dell com um chaveiro azul no zíper frontal.   ",
            "caracteristica_oculta": "   Tem um caderno de cálculo azul no bolso interno.   ",
        }
        form = UsuarioAbrirReivindicacaoForm(data=form_data)

        self.assertTrue(form.is_valid(), msg=form.errors)
        self.assertEqual(
            form.cleaned_data["pedido"],
            "Mochila preta da marca Dell com um chaveiro azul no zíper frontal.",
        )
        self.assertEqual(
            form.cleaned_data["caracteristica_oculta"],
            "Tem um caderno de cálculo azul no bolso interno.",
        )

    def test_usuario_abrir_reivindicacao_valido_com_anexo_dentro_do_limite(self):
        """Testa o envio válido acompanhado de um arquivo anexo abaixo de 5 MB."""
        arquivo_valido = SimpleUploadedFile(
            name="nota_fiscal.pdf",
            content=b"%PDF-1.4 conteudo de teste",
            content_type="application/pdf",
        )
        form = UsuarioAbrirReivindicacaoForm(
            data={
                "pedido": "Apresento a nota fiscal de compra contendo o número de série do aparelho.",
                "caracteristica_oculta": "Possui adesivo prateado com minhas iniciais na base.",
            },
            files={"anexos": arquivo_valido},
        )

        self.assertTrue(form.is_valid(), msg=form.errors)
        self.assertEqual(form.cleaned_data["anexos"].name, "nota_fiscal.pdf")

    def test_usuario_abrir_reivindicacao_pedido_curto_falha(self):
        """Testa se o formulário rejeita descrições com menos de 15 caracteres úteis."""
        form = UsuarioAbrirReivindicacaoForm(
            data={
                "pedido": "   É minha   ",
                "caracteristica_oculta": "Tem marca vermelha na parte de baixo.",
            },  # Menos de 15 caracteres após .strip()
        )

        self.assertFalse(form.is_valid())
        self.assertIn("pedido", form.errors)
        self.assertEqual(
            form.errors["pedido"][0],
            "Forneça uma descrição mais detalhada (mínimo de 15 caracteres) para ajudar na comprovação.",
        )

    def test_usuario_abrir_reivindicacao_sem_caracteristica_oculta_falha(self):
        """Testa se a validação antifraude exige a descrição de uma característica oculta."""
        form = UsuarioAbrirReivindicacaoForm(
            data={
                "pedido": "Mochila preta da marca Dell que deixei perto do auditório principal.",
                "caracteristica_oculta": "",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("caracteristica_oculta", form.errors)

    def test_usuario_abrir_reivindicacao_anexo_acima_de_5mb_falha(self):
        """Testa se o formulário bloqueia arquivos anexos maiores que 5 MB."""
        tamanho_excedido = (5 * 1024 * 1024) + 1  # 5 MB + 1 byte
        arquivo_grande = SimpleUploadedFile(
            name="foto_pesada.jpg",
            content=b"x" * tamanho_excedido,
            content_type="image/jpeg",
        )
        form = UsuarioAbrirReivindicacaoForm(
            data={
                "pedido": "Descrição suficientemente longa para validar apenas o tamanho do arquivo.",
                "caracteristica_oculta": "Adesivo azul colado na tampa traseira.",
            },
            files={"anexos": arquivo_grande},
        )

        self.assertFalse(form.is_valid())
        self.assertIn("anexos", form.errors)
        self.assertEqual(
            form.errors["anexos"][0],
            "O arquivo anexo não pode ultrapassar 5 MB.",
        )        