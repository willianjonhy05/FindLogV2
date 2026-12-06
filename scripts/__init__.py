# Pacote de scripts utilitários para popular o banco de dados do FindLog


def garantir_ambiente_desenvolvimento():
    """Impede a execução dos scripts de população quando DEBUG=False (produção)."""
    from django.conf import settings

    if not settings.DEBUG:
        raise RuntimeError(
            "Execução bloqueada: scripts de população não podem ser executados com DEBUG=False."
        )
