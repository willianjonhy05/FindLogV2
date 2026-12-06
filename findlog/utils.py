import base64
import random
import re
import secrets
import string
import unicodedata
from io import BytesIO

import qrcode
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify


def apenas_digitos(valor: str) -> str:
    """Remove qualquer caractere não numérico da string."""
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))


def higienizar_dados_post(post_data, campos=("cpf", "telefone", "cnpj")):
    """Retorna uma cópia mutável do QueryDict mantendo apenas dígitos nos campos informados."""
    dados = post_data.copy()
    for campo in campos:
        if dados.get(campo):
            dados[campo] = apenas_digitos(dados[campo])
    return dados


def verificar_acesso_admin(request, mensagem="Permissão negada.", destino="usuario_home"):
    """
    Valida se o usuário possui papel de Administrador ou Superusuário.
    Retorna um HttpResponseRedirect em caso de bloqueio, ou None se autorizado.
    """
    from .models import Perfil

    if (
        request.user.tipo != Perfil.TipoUsuario.ADMINISTRADOR
        and not request.user.is_superuser
    ):
        messages.error(request, mensagem)
        return redirect(destino)
    return None


def paginar_queryset(request, queryset, por_pagina=10):
    """Pagina qualquer QuerySet usando get_page() (trata páginas inválidas ou vazias)."""
    paginator = Paginator(queryset, por_pagina)
    return paginator.get_page(request.GET.get("page"))


def _paginar_queryset(request, queryset, por_pagina=12):
    """Helper centralizado para paginar querysets de listagem."""
    paginator = Paginator(queryset, por_pagina)
    return paginator.get_page(request.GET.get("page")), paginator.count


def formatar_cnpj(cnpj: str) -> str:
    """Formata CNPJ no padrão XX.XXX.XXX/XXXX-XX."""
    digitos = apenas_digitos(cnpj)
    if len(digitos) == 14:
        return (
            f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"
        )
    return cnpj or ""


def formatar_telefone(telefone: str) -> str:
    """Formata telefone para fixo (XX) XXXX-XXXX ou celular (XX) XXXXX-XXXX."""
    digitos = apenas_digitos(telefone)
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    elif len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return telefone or ""


def remover_acentos(texto: str) -> str:
    """Remove caracteres com acento de uma string."""
    if not texto:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )


def gerar_slug_unico(
    model_class, instancia, campo_origem="nome", campo_slug="slug"
) -> str:
    """Gera um slug único para instâncias de um model."""
    valor_origem = getattr(instancia, campo_origem, "") or "item"
    slug_base = slugify(valor_origem) or "item"
    slug_candidato = slug_base
    contador = 2

    qs = model_class.objects.filter(**{campo_slug: slug_candidato})
    if instancia.pk:
        qs = qs.exclude(pk=instancia.pk)

    while qs.exists():
        slug_candidato = f"{slug_base}-{contador}"
        qs = model_class.objects.filter(**{campo_slug: slug_candidato})
        if instancia.pk:
            qs = qs.exclude(pk=instancia.pk)
        contador += 1

    return slug_candidato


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


def gerar_codigo_aleatorio(
    tamanho: int = 8, caracteres: str = string.ascii_uppercase + string.digits
) -> str:
    """Gera uma string aleatória com o comprimento especificado."""
    return "".join(random.choices(caracteres, k=tamanho))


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


def formatar_cpf(cpf: str) -> str:
    """Retorna o CPF no formato de máscara XXX.XXX.XXX-XX."""
    digitos = apenas_digitos(cpf)
    if len(digitos) == 11:
        return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"
    return cpf or ""


def obter_ip_usuario(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def redirecionar_por_perfil(request, usuario):
    """
    Encaminha o usuário para o painel correspondente ao seu perfil,
    respeitando ?next= apenas se pertencer ao mesmo host.
    """
    from .models import Perfil

    next_url = request.GET.get("next") or request.POST.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    if usuario.is_superuser:
        return redirect("dashboard_admin")

    if usuario.tipo == Perfil.TipoUsuario.ADMINISTRADOR:
        return redirect("dashboard_admin")
    elif usuario.tipo == Perfil.TipoUsuario.SERVIDOR:
        return redirect("servidor_painel")

    return redirect("usuario_feed")


def _obter_instituicao_do_servidor(request):
    """Recupera a instituição do servidor autenticado a partir do objeto request."""
    try:
        return request.user.servidor.instituicao
    except AttributeError:
        return getattr(request.user, "instituicao", None)


def gerar_senha_provisoria(tamanho=10):
    """Gera uma senha segura com letras maiúsculas, minúsculas e dígitos."""
    caracteres = string.ascii_letters + string.digits + "@#$%"
    return "".join(secrets.choice(caracteres) for _ in range(tamanho))


def _obter_instituicao_por_token(token):
    """Decodifica e valida o token assinado da instituição."""
    from .models import Instituicao

    instituicao = Instituicao.obter_por_token(token, max_age=None)
    if not instituicao:
        raise Http404("Link de convite inválido ou expirado.")
    return instituicao


def gerar_qrcode_base64(texto, fill_color="#0B2347", back_color="#FFFFFF"):
    """Gera uma imagem PNG de QR Code em Base64 (Data URI)."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(texto)
    qr.make(fit=True)

    img = qr.make_image(fill_color=fill_color, back_color=back_color)
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    img_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{img_str}"


def exibir_erros_formulario(request, form):
    """Envia cada erro de validação do formulário como mensagem flash de erro."""
    for campo, erros in form.errors.items():
        prefixo = "" if campo == "__all__" else f"{campo.capitalize()}: "
        for erro in erros:
            messages.error(request, f"{prefixo}{erro}")


def _obter_perfil_servidor(request):
    """Helper interno para validar se o usuário logado possui perfil de SERVIDOR."""
    from .models import Perfil

    perfil = request.user
    if not perfil.is_authenticated or perfil.tipo != Perfil.TipoUsuario.SERVIDOR:
        return None
    return perfil


def _obter_instituicao_servidor(request):
    """Retorna a instituição ativa da sessão validada contra o vínculo do servidor."""
    cnpj_sessao = request.session.get("instituicao_cnpj")
    if cnpj_sessao:
        inst = request.user.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()
        if inst:
            return inst
    return request.user.instituicao.filter(ativo=True).first()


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


# ==============================================================================
# RATE LIMITING EM CACHE PARA AUTENTICAÇÃO
# ==============================================================================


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


# ==============================================================================
# COMPATIBILIDADE RETROATIVA COM MIGRAÇÕES E TESTES LEGADOS
# (Implementações reais residem em findlog.services.*)
# ==============================================================================

from .services.item_service import (  # noqa: E402, F401
    EXTENSOES_IMAGEM_PERMITIDAS,
    FORMATOS_IMAGEM_PERMITIDOS,
    TAMANHO_MAXIMO_IMAGEM_BYTES,
    filtrar_itens_feed,
    processar_imagem_item_webp,
    remover_exif_imagem as _remover_exif_imagem,
    serializar_item_feed as _serializar_item_feed,
    serializar_item_vitrine_publica as _serializar_item_vitrine_publica,
    validar_imagem_upload,
)
from .services.perfil_service import (  # noqa: E402, F401
    atualizar_sessao_perfil,
    obter_instituicao_ativa,
)
