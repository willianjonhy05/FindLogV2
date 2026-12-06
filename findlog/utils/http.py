from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from .formatters import apenas_digitos


def higienizar_dados_post(post_data, campos=("cpf", "telefone", "cnpj")):
    """Retorna uma cópia mutável do QueryDict mantendo apenas dígitos nos campos informados."""
    dados = post_data.copy()
    for campo in campos:
        if dados.get(campo):
            dados[campo] = apenas_digitos(dados[campo])
    return dados


def paginar_queryset(request, queryset, por_pagina=10):
    """Pagina qualquer QuerySet usando get_page() (trata páginas inválidas ou vazias)."""
    paginator = Paginator(queryset, por_pagina)
    return paginator.get_page(request.GET.get("page"))


def _paginar_queryset(request, queryset, por_pagina=12):
    """Helper centralizado para paginar querysets de listagem."""
    paginator = Paginator(queryset, por_pagina)
    return paginator.get_page(request.GET.get("page")), paginator.count


def obter_ip_usuario(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def exibir_erros_formulario(request, form):
    """Envia cada erro de validação do formulário como mensagem flash de erro."""
    for campo, erros in form.errors.items():
        prefixo = "" if campo == "__all__" else f"{campo.capitalize()}: "
        for erro in erros:
            messages.error(request, f"{prefixo}{erro}")


def redirecionar_origem(request, fallback="servidor_listar_salas", **fallback_kwargs):
    """
    Retorna para a URL informada em POST['next'] ou HTTP_REFERER se pertencer
    ao mesmo host. Caso contrário, vai para o fallback.
    """
    destino = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if destino and url_has_allowed_host_and_scheme(
        url=destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect(fallback, **fallback_kwargs)


def extrair_mensagem_validacao(exc, fallback="Não foi possível concluir a operação."):
    """Extrai a primeira mensagem de um ValidationError de forma segura."""
    return exc.messages[0] if getattr(exc, "messages", None) else fallback