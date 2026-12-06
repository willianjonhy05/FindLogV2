from django.core.exceptions import ValidationError

from .formatters import apenas_digitos


def validar_cnpj(valor):
    """
    Valida um CNPJ brasileiro (aceitando formatado ou apenas dígitos)
    verificando tamanho, sequências repetidas e dígitos verificadores.
    """
    if not valor:
        return

    cnpj = apenas_digitos(valor)

    if len(cnpj) != 14:
        raise ValidationError("CNPJ inválido: deve conter 14 dígitos.")

    if len(set(cnpj)) == 1:
        raise ValidationError("CNPJ inválido.")

    def _calcular_digito(fatia_cnpj, pesos):
        soma = sum(int(digito) * peso for digito, peso in zip(fatia_cnpj, pesos))
        resto = soma % 11
        return "0" if resto < 2 else str(11 - resto)

    pesos_primeiro_digito = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos_segundo_digito = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    digito_1 = _calcular_digito(cnpj[:12], pesos_primeiro_digito)
    digito_2 = _calcular_digito(cnpj[:13], pesos_segundo_digito)

    if cnpj[-2:] != f"{digito_1}{digito_2}":
        raise ValidationError("CNPJ inválido: dígitos verificadores não conferem.")


def validar_cpf(valor: str) -> None:
    """
    Valida um CPF calculando os dois dígitos verificadores oficiais.
    Lança ValidationError se for inválido.
    """
    cpf = apenas_digitos(valor)

    if len(cpf) != 11 or cpf == cpf[0] * 11:
        raise ValidationError(
            "CPF inválido: certifique-se de que possui 11 dígitos válidos."
        )

    soma_1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    resto_1 = (soma_1 * 10) % 11
    digito_1 = 0 if resto_1 == 10 else resto_1

    if int(cpf[9]) != digito_1:
        raise ValidationError("CPF inválido: dígito verificador incorreto.")

    soma_2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    resto_2 = (soma_2 * 10) % 11
    digito_2 = 0 if resto_2 == 10 else resto_2

    if int(cpf[10]) != digito_2:
        raise ValidationError("CPF inválido: dígito verificador incorreto.")