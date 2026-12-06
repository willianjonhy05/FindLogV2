from unittest.mock import MagicMock

from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.test import SimpleTestCase

from findlog.utils import (
    apenas_digitos,
    formatar_cnpj,
    formatar_cpf,
    formatar_telefone,
    gerar_codigo_aleatorio,
    gerar_qrcode_base64,
    gerar_senha_provisoria,
    gerar_slug_unico,
    higienizar_dados_post,
    remover_acentos,
    validar_cnpj,
    validar_cpf,
)


class FormatacaoEValidacaoUtilsTestCase(SimpleTestCase):
    """Testes para sanitização, formatação, validação documental e geradores utilitários."""

    def test_apenas_digitos(self):
        self.assertEqual(apenas_digitos("123.456.789-00"), "12345678900")
        self.assertEqual(apenas_digitos("abc123xyz"), "123")
        self.assertEqual(apenas_digitos(""), "")
        self.assertEqual(apenas_digitos(None), "")

    def test_higienizar_dados_post_remove_mascaras(self):
        """Testa se a função remove pontuações e mantém apenas dígitos nos campos informados."""
        post_data = QueryDict(
            "cpf=123.456.789-01&telefone=(86)99999-8888&cnpj=12.345.678/0001-95&nome=Teste",
            mutable=True,
        )

        dados_limpos = higienizar_dados_post(post_data)

        self.assertEqual(dados_limpos["cpf"], "12345678901")
        self.assertEqual(dados_limpos["telefone"], "86999998888")
        self.assertEqual(dados_limpos["cnpj"], "12345678000195")
        self.assertEqual(dados_limpos["nome"], "Teste")

    def test_higienizar_dados_post_campos_vazios(self):
        """Testa se a higienização lida corretamente com campos vazios ou ausentes."""
        post_data = QueryDict("cpf=&nome=Sem Telefone", mutable=True)

        dados_limpos = higienizar_dados_post(post_data)

        self.assertEqual(dados_limpos["cpf"], "")
        self.assertEqual(dados_limpos["nome"], "Sem Telefone")

    def test_formatar_cnpj(self):
        self.assertEqual(formatar_cnpj("12345678000195"), "12.345.678/0001-95")
        self.assertEqual(formatar_cnpj("12.345.678/0001-95"), "12.345.678/0001-95")
        self.assertEqual(formatar_cnpj("123"), "123")
        self.assertEqual(formatar_cnpj(""), "")

    def test_formatar_cpf(self):
        self.assertEqual(formatar_cpf("12345678901"), "123.456.789-01")
        self.assertEqual(formatar_cpf("123"), "123")
        self.assertEqual(formatar_cpf(""), "")

    def test_formatar_telefone(self):
        self.assertEqual(formatar_telefone("11987654321"), "(11) 98765-4321")
        self.assertEqual(formatar_telefone("1133334444"), "(11) 3333-4444")
        self.assertEqual(formatar_telefone("123"), "123")
        self.assertEqual(formatar_telefone(""), "")

    def test_remover_acentos(self):
        self.assertEqual(
            remover_acentos("Álvaro d'Ávila, pão e café"),
            "Alvaro d'Avila, pao e cafe",
        )
        self.assertEqual(remover_acentos(""), "")

    def test_gerar_slug_unico(self):
        mock_model = MagicMock()
        mock_queryset = MagicMock()
        mock_queryset.exists.side_effect = [True, False]
        mock_model.objects.filter.return_value = mock_queryset

        instancia = MagicMock()
        instancia.pk = None
        instancia.nome = "Teste de Slug"

        slug = gerar_slug_unico(mock_model, instancia, campo_origem="nome", campo_slug="slug")
        self.assertEqual(slug, "teste-de-slug-2")

    def test_validar_cnpj_valido_e_invalido(self):
        try:
            validar_cnpj("12.345.678/0001-95")
        except ValidationError:
            self.fail("validar_cnpj lançou ValidationError inesperado para 14 dígitos.")

        with self.assertRaises(ValidationError):
            validar_cnpj("123")

    def test_validar_cpf_invalido(self):
        with self.assertRaises(ValidationError):
            validar_cpf("11111111111")

        with self.assertRaises(ValidationError):
            validar_cpf("123456789")

    def test_gerar_codigo_aleatorio(self):
        codigo = gerar_codigo_aleatorio(tamanho=10)
        self.assertEqual(len(codigo), 10)

        codigo_custom = gerar_codigo_aleatorio(tamanho=5, caracteres="ABC")
        self.assertEqual(len(codigo_custom), 5)
        for char in codigo_custom:
            self.assertIn(char, "ABC")

    def test_gerar_senha_provisoria(self):
        senha = gerar_senha_provisoria(tamanho=12)
        self.assertEqual(len(senha), 12)
        self.assertIsInstance(senha, str)

    def test_gerar_qrcode_base64(self):
        qrcode_str = gerar_qrcode_base64("https://exemplo.com")
        self.assertTrue(qrcode_str.startswith("data:image/png;base64,"))
