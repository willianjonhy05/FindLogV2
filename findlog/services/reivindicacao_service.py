from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone


# Valores equivalentes a Reivindicacao.StatusReivindicacao para evitar import circular no load
STATUS_REIVINDICACAO_ATIVOS = (1, 2, 3)  # PENDENTE, EM_ANALISE, APROVADA
STATUS_REIVINDICACAO_ABERTOS = (1, 2)  # PENDENTE, EM_ANALISE
STATUS_REIVINDICACAO_CONCLUIDOS = (3, 5)  # APROVADA, CONCLUIDA

TAG_ANTIFRAUDE = "[Característica oculta / antifraude]:"


# ==============================================================================
# CONSULTAS E FILTROS
# ==============================================================================


def filtrar_reivindicacoes_usuario(queryset, termo_busca="", status_filtro=""):
    """
    Filtra reivindicações do usuário por nome/código do item, protocolo ou status.
    Retorna a tupla (queryset_filtrado, status_filtro_normalizado).
    """
    from ..models import Reivindicacao

    if termo_busca:
        termo_limpo = termo_busca.lstrip("#")
        filtro_busca = Q(item__nome__icontains=termo_busca) | Q(
            item__codigo__icontains=termo_limpo
        )
        if termo_limpo.isdigit():
            filtro_busca |= Q(protocolo=int(termo_limpo))
        queryset = queryset.filter(filtro_busca)

    status_validos = set(Reivindicacao.StatusReivindicacao.values)
    if status_filtro and str(status_filtro).isdigit() and int(status_filtro) in status_validos:
        queryset = queryset.filter(status=int(status_filtro))
    else:
        status_filtro = ""

    return queryset, status_filtro


def listar_reivindicacoes_unidade(
    instituicao,
    *,
    usuario=None,
    termo_busca="",
    status_filtro="",
    apenas_meus_itens=True,
):
    """Lista reivindicações da unidade com filtros operacionais e por registrante."""
    from ..models import Reivindicacao

    reivindicacoes_qs = (
        Reivindicacao.objects.filter(instituicao=instituicao)
        .select_related(
            "autor",
            "item",
            "item__categoria",
            "item__usuario_registro",
            "responsavel_admin",
            "local_devolucao",
        )
        .order_by("-data")
    )

    if termo_busca:
        filtro_busca = (
            Q(item__nome__icontains=termo_busca)
            | Q(item__codigo__icontains=termo_busca)
            | Q(autor__nome__icontains=termo_busca)
            | Q(autor__email__icontains=termo_busca)
            | Q(autor__cpf__icontains=termo_busca)
            | Q(pedido__icontains=termo_busca)
        )
        protocolo_limpo = termo_busca.lstrip("#")
        if protocolo_limpo.isdigit():
            filtro_busca |= Q(protocolo=int(protocolo_limpo))
        reivindicacoes_qs = reivindicacoes_qs.filter(filtro_busca)

    if status_filtro and str(status_filtro).isdigit():
        reivindicacoes_qs = reivindicacoes_qs.filter(status=int(status_filtro))

    if apenas_meus_itens and usuario is not None:
        reivindicacoes_qs = reivindicacoes_qs.filter(item__usuario_registro=usuario)

    return reivindicacoes_qs


def listar_reivindicacoes_admin(*, termo_busca="", status_filtro=""):
    """Lista reivindicações globalmente para a interface administrativa."""
    from ..models import Reivindicacao

    reivindicacoes_query = Reivindicacao.objects.select_related(
        "autor", "item", "instituicao"
    ).order_by("-data")

    if termo_busca:
        protocolo_limpo = termo_busca.lstrip("#")
        filtro_busca = (
            Q(autor__nome__icontains=termo_busca)
            | Q(autor__email__icontains=termo_busca)
            | Q(item__nome__icontains=termo_busca)
            | Q(item__codigo__iexact=termo_busca)
            | Q(pedido__icontains=termo_busca)
        )
        if protocolo_limpo.isdigit():
            filtro_busca |= Q(protocolo=int(protocolo_limpo))
        reivindicacoes_query = reivindicacoes_query.filter(filtro_busca)

    if (
        status_filtro
        and str(status_filtro).isdigit()
        and int(status_filtro) in Reivindicacao.StatusReivindicacao.values
    ):
        reivindicacoes_query = reivindicacoes_query.filter(status=int(status_filtro))

    return reivindicacoes_query


def obter_resumo_reivindicacoes_usuario(autor, instituicao):
    """Calcula métricas resumidas das reivindicações do usuário na instituição."""
    from ..models import Reivindicacao

    base_qs = Reivindicacao.objects.filter(autor=autor, instituicao=instituicao)
    resumo_status = base_qs.aggregate(
        total=Count("pk"),
        abertas=Count("pk", filter=Q(status__in=STATUS_REIVINDICACAO_ABERTOS)),
        aprovadas=Count(
            "pk", filter=Q(status=Reivindicacao.StatusReivindicacao.APROVADA)
        ),
        concluidas=Count(
            "pk", filter=Q(status=Reivindicacao.StatusReivindicacao.CONCLUIDA)
        ),
    )
    return base_qs, resumo_status


# ==============================================================================
# REGRAS DE NEGÓCIO E TRANSAÇÕES DE REIVINDICAÇÃO
# ==============================================================================


def montar_pedido_com_antifraude(pedido, caracteristica_oculta=""):
    """
    Combina a justificativa principal e a característica oculta antifraude no texto
    da reivindicação de forma padronizada.
    """
    pedido_base = (pedido or "").strip()
    caracteristica = (caracteristica_oculta or "").strip()
    if caracteristica and TAG_ANTIFRAUDE not in pedido_base:
        return f"{pedido_base}\n\n{TAG_ANTIFRAUDE} {caracteristica}".strip()
    return pedido_base


def verificar_elegibilidade_reivindicacao(*, autor, item, instituicao):
    """
    Verifica se o usuário pode abrir uma reivindicação para o item.
    Retorna `(reivindicacao_aberta, motivo_bloqueio)` se houver impedimento.
    """
    from ..models import Item, Reivindicacao

    if item.status != Item.StatusItem.ENCONTRADO:
        return None, "Este item não está mais disponível para reivindicação."

    if item.usuario_registro_id == autor.pk or item.dono_id == autor.pk:
        return None, "Você não pode reivindicar um item que já está associado à sua conta."

    reivindicacao_aberta = Reivindicacao.objects.filter(
        autor=autor,
        item=item,
        instituicao=instituicao,
        status__in=STATUS_REIVINDICACAO_ATIVOS,
    ).first()
    return reivindicacao_aberta, None


@transaction.atomic
def abrir_reivindicacao(
    *,
    autor,
    item,
    instituicao,
    pedido,
    caracteristica_oculta="",
    anexos=None,
    bloquear_item=True,
):
    """
    Abre uma reivindicação validando disponibilidade, bloqueio de auto-reivindicação,
    duplicidade ativa e composição da validação antifraude.
    """
    from ..models import Item, Reivindicacao

    alvo_item = (
        Item.objects.select_for_update().get(pk=item.pk)
        if bloquear_item
        else item
    )

    if alvo_item.status != Item.StatusItem.ENCONTRADO:
        raise ValidationError(
            "Este item não está mais disponível para reivindicação.",
            code="indisponivel",
        )

    if alvo_item.usuario_registro_id == autor.pk or alvo_item.dono_id == autor.pk:
        raise ValidationError(
            "Você não pode reivindicar um item que já está associado à sua conta.",
            code="auto_reivindicacao",
        )

    existe_aberta = Reivindicacao.objects.filter(
        autor=autor,
        item=alvo_item,
        instituicao=instituicao,
        status__in=STATUS_REIVINDICACAO_ATIVOS,
    ).first()
    if existe_aberta:
        erro = ValidationError(
            f"Você já possui uma reivindicação em andamento (#{existe_aberta.protocolo}) para este item.",
            code="duplicada",
        )
        erro.reivindicacao_existente = existe_aberta
        raise erro

    pedido_final = montar_pedido_com_antifraude(pedido, caracteristica_oculta)
    if len(pedido_final) < 15:
        raise ValidationError(
            "Forneça uma descrição mais detalhada (mínimo de 15 caracteres) para ajudar na comprovação.",
            code="pedido_curto",
        )

    reivindicacao = Reivindicacao(
        autor=autor,
        item=alvo_item,
        instituicao=instituicao,
        pedido=pedido_final,
        anexos=anexos,
        status=Reivindicacao.StatusReivindicacao.PENDENTE,
    )
    reivindicacao.save()
    return reivindicacao


@transaction.atomic
def cancelar_reivindicacao_usuario(*, reivindicacao):
    """Cancela uma reivindicação pendente ou em análise do solicitante."""
    from ..models import Reivindicacao

    if reivindicacao.status not in STATUS_REIVINDICACAO_ABERTOS:
        raise ValidationError(
            f"A reivindicação #{reivindicacao.protocolo} não pode mais ser cancelada "
            f"(status atual: {reivindicacao.get_status_display()})."
        )

    reivindicacao.status = Reivindicacao.StatusReivindicacao.CANCELADA
    reivindicacao.save()
    return reivindicacao


@transaction.atomic
def analisar_reivindicacao_servidor(
    *,
    reivindicacao,
    responsavel,
    status=None,
    local_devolucao=None,
    resposta_admin=None,
):
    """
    Processa análise de reivindicação pelo servidor (aprovação, recusa ou
    conclusão da entrega presencial com atualização do item e log de custódia).
    """
    from ..models import Item, Reivindicacao

    if status is not None:
        reivindicacao.status = status
    if local_devolucao is not None or status == Reivindicacao.StatusReivindicacao.APROVADA:
        reivindicacao.local_devolucao = local_devolucao
    if resposta_admin is not None:
        reivindicacao.resposta_admin = resposta_admin

    if (
        reivindicacao.status == Reivindicacao.StatusReivindicacao.APROVADA
        and not reivindicacao.local_devolucao
    ):
        raise ValidationError(
            {"local_devolucao": "Informe a sala onde o usuário deverá comparecer para retirar o item."}
        )

    if (
        reivindicacao.status == Reivindicacao.StatusReivindicacao.REJEITADA
        and not (reivindicacao.resposta_admin or "").strip()
    ):
        raise ValidationError(
            {"resposta_admin": "É obrigatório informar o motivo da rejeição para o solicitante."}
        )

    reivindicacao.responsavel_admin = responsavel

    if reivindicacao.status == Reivindicacao.StatusReivindicacao.CONCLUIDA:
        agora = timezone.now()
        if not reivindicacao.data_devolucao:
            reivindicacao.data_devolucao = agora

        item = reivindicacao.item
        item.status = Item.StatusItem.DEVOLVIDO
        item.dono = reivindicacao.autor
        item.data_devolucao = agora
        item.save(update_fields=["status", "dono", "data_devolucao"])

    reivindicacao.save()
    return reivindicacao


@transaction.atomic
def atualizar_reivindicacao_admin(*, reivindicacao, admin_user):
    """Atualiza reivindicação no painel administrativo mantendo consistência com o item."""
    from ..models import Item, Perfil, Reivindicacao

    if not reivindicacao.responsavel_admin and admin_user.tipo == Perfil.TipoUsuario.ADMINISTRADOR:
        reivindicacao.responsavel_admin = admin_user

    if reivindicacao.status == Reivindicacao.StatusReivindicacao.CONCLUIDA:
        item = reivindicacao.item
        item.status = Item.StatusItem.DEVOLVIDO
        item.dono = reivindicacao.autor
        if reivindicacao.data_devolucao:
            item.data_devolucao = reivindicacao.data_devolucao
        item.save(update_fields=["status", "dono", "data_devolucao"])

    reivindicacao.save()
    return reivindicacao
