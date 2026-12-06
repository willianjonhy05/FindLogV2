from django.core.cache import cache


def _montar_chave_rate_limit(prefixo: str, identificador: str) -> str:
    return f"ratelimit:{prefixo}:{identificador}"


def verificar_rate_limit(prefixo: str, identificador: str, limite: int) -> bool:
    """Retorna True se o limite de tentativas foi atingido/excedido."""
    if not identificador:
        return False
    chave = _montar_chave_rate_limit(prefixo, identificador)
    tentativas = cache.get(chave, 0)
    return int(tentativas) >= int(limite)


def registrar_tentativa_rate_limit(
    prefixo: str, identificador: str, janela_segundos: int
) -> int:
    """Incrementa o contador de tentativas dentro da janela informada."""
    if not identificador:
        return 0
    chave = _montar_chave_rate_limit(prefixo, identificador)
    if cache.add(chave, 1, timeout=janela_segundos):
        return 1
    try:
        return cache.incr(chave)
    except ValueError:
        cache.set(chave, 1, timeout=janela_segundos)
        return 1


def limpar_rate_limit(prefixo: str, identificador: str) -> None:
    """Limpa o contador após autenticação bem-sucedida."""
    if not identificador:
        return
    cache.delete(_montar_chave_rate_limit(prefixo, identificador))