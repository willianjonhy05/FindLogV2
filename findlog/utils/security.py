import random
import secrets
import string


def gerar_codigo_aleatorio(
    tamanho: int = 8, caracteres: str = string.ascii_uppercase + string.digits
) -> str:
    """Gera uma string aleatória com o comprimento especificado."""
    return "".join(random.choices(caracteres, k=tamanho))


def gerar_senha_provisoria(tamanho=10):
    """Gera uma senha segura com letras maiúsculas, minúsculas e dígitos."""
    caracteres = string.ascii_letters + string.digits + "@#$%"
    return "".join(secrets.choice(caracteres) for _ in range(tamanho))