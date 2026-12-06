from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme


def verificar_acesso_admin(request, mensagem="Permissão negada.", destino="usuario_home"):
    """
    Valida se o usuário possui papel de Administrador ou Superusuário.
    Retorna um HttpResponseRedirect em caso de bloqueio, ou None se autorizado.
    """
    from ..models import Perfil

    if (
        request.user.tipo != Perfil.TipoUsuario.ADMINISTRADOR
        and not request.user.is_superuser
    ):
        messages.error(request, mensagem)
        return redirect(destino)
    return None


def redirecionar_por_perfil(request, usuario):
    """
    Encaminha o usuário para o painel correspondente ao seu perfil,
    respeitando ?next= apenas se pertencer ao mesmo host.
    """
    from ..models import Perfil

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


def _obter_instituicao_por_token(token):
    """Decodifica e valida o token assinado da instituição."""
    from ..models import Instituicao

    instituicao = Instituicao.obter_por_token(token, max_age=None)
    if not instituicao:
        raise Http404("Link de convite inválido ou expirado.")
    return instituicao


def _obter_perfil_servidor(request):
    """Helper interno para validar se o usuário logado possui perfil de SERVIDOR."""
    from ..models import Perfil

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