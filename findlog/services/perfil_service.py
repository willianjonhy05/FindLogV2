from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from ..utils import apenas_digitos


# ==============================================================================
# CONTEXTO INSTITUCIONAL E PERMISSÕES
# ==============================================================================


def obter_instituicao_ativa(request, usuario=None):
    """
    Retorna a instituição ativa vinculada ao usuário com base no CNPJ salvo
    na sessão, fazendo fallback para a primeira instituição ativa.
    """
    user = usuario or request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")
    instituicao = None

    if cnpj_sessao:
        instituicao = user.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()

    if not instituicao:
        instituicao = user.instituicao.filter(ativo=True).first()

    return instituicao


def obter_perfil_servidor(usuario):
    """Valida e retorna o perfil se o usuário autenticado for um SERVIDOR."""
    from ..models import Perfil

    if not usuario.is_authenticated or usuario.tipo != Perfil.TipoUsuario.SERVIDOR:
        return None
    return usuario


def obter_perfil_da_instituicao(instituicao, username):
    """
    Busca um usuário comum ou servidor pelo username vinculado à instituição,
    bloqueando o acesso a superusuários e administradores da plataforma.
    """
    from ..models import Perfil

    return get_object_or_404(
        Perfil.objects.select_related("sala"),
        username=username,
        instituicao=instituicao,
        is_superuser=False,
        tipo__in=[Perfil.TipoUsuario.USUARIO, Perfil.TipoUsuario.SERVIDOR],
    )


def atualizar_sessao_perfil(request, usuario):
    """Sincroniza na sessão os dados exibidos após edição do perfil ou login."""
    if usuario.nome:
        request.session["primeiro_nome"] = usuario.nome.split()[0]

    request.session["username"] = usuario.username
    if usuario.foto:
        request.session["foto_url"] = usuario.foto.url
    else:
        request.session.pop("foto_url", None)


# ==============================================================================
# CRIAÇÃO DE PERFIS E VÍNCULOS INSTITUCIONAIS
# ==============================================================================


@transaction.atomic
def criar_perfil_com_vinculo(
    *,
    perfil,
    senha=None,
    instituicao=None,
    tipo=None,
    sala=None,
    ativo=None,
    is_staff=None,
    is_superuser=None,
):
    """
    Persiste um novo perfil com hash de senha, regras de papel/sala e
    cria o vínculo institucional correspondente dentro de transação atômica.
    """
    from ..models import Perfil, VinculoInstituicao

    if senha:
        perfil.set_password(senha)
    if tipo is not None:
        perfil.tipo = tipo
    if ativo is not None:
        perfil.ativo = ativo
    if is_staff is not None:
        perfil.is_staff = is_staff
    if is_superuser is not None:
        perfil.is_superuser = is_superuser

    if perfil.tipo == Perfil.TipoUsuario.SERVIDOR:
        if sala is not None:
            perfil.sala = sala
    else:
        perfil.sala = None

    perfil.save()
    if instituicao is not None:
        VinculoInstituicao.objects.get_or_create(
            perfil=perfil,
            instituicao=instituicao,
        )
    return perfil


@transaction.atomic
def autocadastrar_usuario(*, perfil, senha, instituicao=None):
    """Registra um usuário comum via link de convite institucional."""
    from ..models import Perfil

    return criar_perfil_com_vinculo(
        perfil=perfil,
        senha=senha,
        instituicao=instituicao,
        tipo=Perfil.TipoUsuario.USUARIO,
        sala=None,
        ativo=True,
        is_staff=False,
        is_superuser=False,
    )


@transaction.atomic
def autocadastrar_servidor(*, perfil, senha, instituicao=None):
    """Registra um servidor via convite (nasce inativo aguardando aprovação)."""
    from ..models import Perfil

    return criar_perfil_com_vinculo(
        perfil=perfil,
        senha=senha,
        instituicao=instituicao,
        tipo=Perfil.TipoUsuario.SERVIDOR,
        ativo=False,
        is_staff=False,
        is_superuser=False,
    )


@transaction.atomic
def concluir_alteracao_senha(*, usuario):
    """Remove a expiração de senha provisória após troca bem-sucedida."""
    if getattr(usuario, "senha_provisoria_expira_em", None) is not None:
        usuario.senha_provisoria_expira_em = None
        usuario.save(update_fields=["senha_provisoria_expira_em"])
    return usuario


# ==============================================================================
# GESTÃO DE STATUS, CONTAS E MÉTRICAS
# ==============================================================================


@transaction.atomic
def alterar_status_usuario_admin(*, admin_executor, usuario_alvo, ativar=None):
    """
    Ativa, desativa ou alterna o status de um usuário na visão administrativa,
    impedindo autodesativação acidental.
    """
    if usuario_alvo == admin_executor and (ativar is False or (ativar is None and usuario_alvo.ativo)):
        raise ValidationError("Você não pode desativar seu próprio usuário logado.")

    novo_status = (not usuario_alvo.ativo) if ativar is None else bool(ativar)
    usuario_alvo.ativo = novo_status
    usuario_alvo.is_active = novo_status
    usuario_alvo.save(update_fields=["ativo", "is_active"])
    return usuario_alvo


@transaction.atomic
def alterar_status_perfil_unidade(*, servidor_executor, perfil_alvo, ativar=True):
    """
    Ativa/aprova ou desativa um membro da unidade, garantindo que o servidor
    não altere o próprio status nem execute transições redundantes sem aviso.
    """
    if perfil_alvo.pk == servidor_executor.pk:
        raise ValidationError(
            "Você não pode alterar o status do seu próprio perfil.",
            code="self_modification",
        )

    desejado = bool(ativar)
    if perfil_alvo.ativo == desejado:
        return perfil_alvo, False

    perfil_alvo.ativo = desejado
    perfil_alvo.is_active = desejado
    perfil_alvo.save(update_fields=["ativo", "is_active"])
    return perfil_alvo, True


def listar_perfis_admin(*, termo_busca=""):
    """Lista todos os perfis ordenados por data de ingresso para o admin global."""
    from ..models import Perfil

    usuarios_query = Perfil.objects.all().order_by("-date_joined")

    if termo_busca:
        digitos_cpf = apenas_digitos(termo_busca)
        filtro = (
            Q(nome__icontains=termo_busca)
            | Q(email__icontains=termo_busca)
            | Q(username__icontains=termo_busca)
        )
        if digitos_cpf:
            filtro |= Q(cpf__icontains=digitos_cpf)
        usuarios_query = usuarios_query.filter(filtro)

    return usuarios_query


def listar_perfis_unidade(
    instituicao,
    *,
    termo_busca="",
    tipo_filtro="",
    status_filtro="",
):
    """Lista usuários e servidores vinculados à instituição ativa."""
    from ..models import Perfil

    perfis_qs = (
        Perfil.objects.filter(
            instituicao=instituicao,
            is_superuser=False,
            tipo__in=[Perfil.TipoUsuario.USUARIO, Perfil.TipoUsuario.SERVIDOR],
        )
        .select_related("sala")
        .distinct()
        .order_by("ativo", "-criado_em")
    )

    if termo_busca:
        q_digitos = apenas_digitos(termo_busca)
        filtro_busca = (
            Q(nome__icontains=termo_busca)
            | Q(email__icontains=termo_busca)
            | Q(username__icontains=termo_busca)
            | Q(codigo__icontains=termo_busca)
        )
        if q_digitos:
            filtro_busca |= Q(cpf__icontains=q_digitos) | Q(telefone__icontains=q_digitos)
        perfis_qs = perfis_qs.filter(filtro_busca)

    if tipo_filtro and str(tipo_filtro).isdigit() and int(tipo_filtro) in [
        Perfil.TipoUsuario.USUARIO,
        Perfil.TipoUsuario.SERVIDOR,
    ]:
        perfis_qs = perfis_qs.filter(tipo=int(tipo_filtro))

    if status_filtro == "ativo":
        perfis_qs = perfis_qs.filter(ativo=True)
    elif status_filtro == "inativo":
        perfis_qs = perfis_qs.filter(ativo=False)

    return perfis_qs


def obter_metricas_painel_servidor(instituicao):
    """Calcula métricas e últimos itens exibidos no painel do servidor."""
    from ..models import Item, Perfil, Reivindicacao, Sala

    qtde_reivindicacoes = Reivindicacao.objects.filter(instituicao=instituicao).count()
    qtde_itens = Item.objects.filter(instituicao=instituicao).count()
    qtde_salas = Sala.objects.filter(instituicao=instituicao).count()

    contagem_perfis = Perfil.objects.filter(instituicao=instituicao).aggregate(
        usuarios=Count("id", filter=Q(tipo=Perfil.TipoUsuario.USUARIO), distinct=True),
        servidores=Count("id", filter=Q(tipo=Perfil.TipoUsuario.SERVIDOR), distinct=True),
    )

    ultimos_itens = (
        Item.objects.filter(instituicao=instituicao)
        .select_related("categoria", "local")
        .order_by("-data_registro")[:5]
    )

    return {
        "qtde_reivindicacoes": qtde_reivindicacoes,
        "qtde_itens": qtde_itens,
        "qtde_usuarios": contagem_perfis["usuarios"],
        "qtde_servidores": contagem_perfis["servidores"],
        "qtde_salas": qtde_salas,
        "ultimos_itens": ultimos_itens,
    }


def obter_resumo_servidor(instituicao, perfil):
    """Calcula estatísticas de atuação do servidor autenticado na unidade."""
    from ..models import Item, Reivindicacao

    return {
        "total_itens_registrados": Item.objects.filter(
            instituicao=instituicao,
            usuario_registro=perfil,
        ).count(),
        "total_reivindicacoes_atendidas": Reivindicacao.objects.filter(
            instituicao=instituicao,
            responsavel_admin=perfil,
        ).count(),
    }
