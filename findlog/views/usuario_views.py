from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import JsonResponse
from django.core.exceptions import ValidationError

from ..models import Item, Reivindicacao, Categoria, Perfil
from ..utils import (
    _serializar_item_feed,
    redirecionar_origem,
    obter_instituicao_ativa,
    filtrar_itens_feed,
    atualizar_sessao_perfil,
    extrair_mensagem_validacao,

)
from ..decorators import usuario_required
from ..forms.perfil import UsuarioEditarPerfilForm
from ..forms.reivindicacao import UsuarioAbrirReivindicacaoForm

MSG_SEM_INSTITUICAO = "Você não possui vínculo com nenhuma instituição ativa."


STATUS_REIVINDICACAO_ATIVOS = (
    Reivindicacao.StatusReivindicacao.PENDENTE,
    Reivindicacao.StatusReivindicacao.EM_ANALISE,
    Reivindicacao.StatusReivindicacao.APROVADA,
)

STATUS_REIVINDICACAO_ABERTOS = (
    Reivindicacao.StatusReivindicacao.PENDENTE,
    Reivindicacao.StatusReivindicacao.EM_ANALISE,
)

STATUS_REIVINDICACAO_CONCLUIDOS = (
    Reivindicacao.StatusReivindicacao.APROVADA,
    Reivindicacao.StatusReivindicacao.CONCLUIDA,
)


def filtrar_reivindicacoes_usuario(queryset, termo_busca="", status_filtro=""):
    """
    Filtra reivindicações do usuário por nome/código do item, protocolo ou status.
    Retorna a tupla (queryset_filtrado, status_filtro_normalizado).
    """
    if termo_busca:
        termo_limpo = termo_busca.lstrip("#")
        filtro_busca = Q(item__nome__icontains=termo_busca) | Q(
            item__codigo__icontains=termo_limpo
        )
        if termo_limpo.isdigit():
            filtro_busca |= Q(protocolo=int(termo_limpo))
        queryset = queryset.filter(filtro_busca)

    status_validos = set(Reivindicacao.StatusReivindicacao.values)
    if status_filtro.isdigit() and int(status_filtro) in status_validos:
        queryset = queryset.filter(status=int(status_filtro))
    else:
        status_filtro = ""

    return queryset, status_filtro


@usuario_required
def usuario_feed(request):
    """
    Feed principal do usuário com paginação incremental (scroll infinito),
    filtros por busca/categoria/ordenação e zero queries N+1.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    base_qs = Item.objects.filter(
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    ).select_related("categoria", "local", "local_guardado", "instituicao")

    termo_busca = request.GET.get("q", "").strip()
    categoria_filtro = request.GET.get("categoria", "").strip()
    ordem = request.GET.get("ordem", "recent").strip()
    codigos_salvos = request.GET.get("salvos", "").strip()

    itens_qs = filtrar_itens_feed(
        base_qs,
        termo_busca=termo_busca,
        categoria_filtro=categoria_filtro,
        codigos_salvos=codigos_salvos,
        ordem=ordem,
    )

    paginator = Paginator(itens_qs, 12)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    if request.GET.get("format") == "json":
        return JsonResponse(
            {
                "itens": [_serializar_item_feed(item) for item in page_obj],
                "has_next": page_obj.has_next(),
                "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
                "total_itens": paginator.count,
            }
        )

    categorias_resumo = (
        Item.objects.filter(
            instituicao=instituicao,
            status=Item.StatusItem.ENCONTRADO,
        )
        .values("categoria__nome")
        .annotate(total=Count("pk"))
        .order_by("categoria__nome")
    )
    categorias_disponiveis = [
        {"nome": row["categoria__nome"] or "Sem categoria", "total": row["total"]}
        for row in categorias_resumo
    ]

    contexto = {
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "itens": page_obj,
        "total_itens": paginator.count,
        "has_next": page_obj.has_next(),
        "next_page": page_obj.next_page_number() if page_obj.has_next() else "",
        "categorias_disponiveis": categorias_disponiveis,
        "termo_busca": termo_busca,
    }

    return render(request, "usuario/feed.html", contexto)


@usuario_required
def usuario_feed_por_categoria(request, slug):
    """
    Exibe os itens encontrados na instituição vinculada ao usuário filtrados por
    uma categoria específica, mantendo a pesquisa por nome.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    categoria = get_object_or_404(Categoria, slug=slug, ativa=True)

    itens = (
        Item.objects.filter(
            instituicao=instituicao,
            categoria=categoria,
            status=Item.StatusItem.ENCONTRADO,
        )
        .select_related("categoria", "local")
        .order_by("-data_registro")
    )

    termo_busca = request.GET.get("q", "").strip()
    if termo_busca:
        itens = itens.filter(nome__icontains=termo_busca)

    categorias = Categoria.objects.filter(ativa=True).order_by("nome")

    contexto = {
        "instituicao": instituicao,
        "categoria_ativa": categoria,
        "categorias": categorias,
        "itens": itens,
        "termo_busca": termo_busca,
    }

    return render(request, "usuario/feed.html", contexto)


@usuario_required
def detalhar_item(request, uuid):
    """
    Direciona o usuário para os detalhes da sua reivindicação existente ou
    para a página de abertura de reivindicação do item (que exibe os detalhes
    completos do objeto na instituição ativa).
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("login")

    item = get_object_or_404(
        Item.objects.select_related("categoria", "local"),
        instituicao=instituicao,
        uuid=uuid,
    )

    reivindicacao_existente = Reivindicacao.objects.filter(
        autor=request.user,
        item=item,
        instituicao=instituicao,
    ).first()

    if reivindicacao_existente:
        return redirect(
            "usuario_detalhar_reivindicacao",
            protocolo=reivindicacao_existente.protocolo,
        )

    if item.status == Item.StatusItem.ENCONTRADO:
        return redirect("usuario_abrir_reivindicacao", uuid_item=item.uuid)

    messages.warning(request, "Este item não está mais disponível para reivindicação.")
    return redirect("usuario_feed")


@usuario_required
def reivindicar_item(request, codigo_item):
    """
    Permite ao usuário reivindicar um item através do código do objeto
    exclusivamente dentro da instituição ativa na sessão.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    if request.method == "POST":
        with transaction.atomic():
            item = get_object_or_404(
                Item.objects.select_for_update(),
                codigo=codigo_item,
                instituicao=instituicao,
            )

            if item.status != Item.StatusItem.ENCONTRADO:
                messages.error(
                    request, "Este item não está disponível para reivindicação."
                )
                return redirect("usuario_feed")

            if item.usuario_registro == request.user or item.dono == request.user:
                messages.error(
                    request,
                    "Você não pode reivindicar um item que já está associado à sua conta.",
                )
                return redirect("usuario_feed")

            pedido = request.POST.get("pedido", "").strip()
            if not pedido:
                messages.error(
                    request,
                    "Informe os motivos pelos quais você acredita que o item é seu.",
                )
                return redirect("reivindicar_item", codigo_item=codigo_item)

            existe_reivindicacao = Reivindicacao.objects.filter(
                autor=request.user,
                item=item,
                status__in=STATUS_REIVINDICACAO_ATIVOS,
            ).exists()

            if existe_reivindicacao:
                messages.warning(
                    request, "Você já possui uma reivindicação para este item."
                )
                return redirect("minhas_reivindicacoes")

            Reivindicacao.objects.create(
                autor=request.user,
                item=item,
                instituicao=item.instituicao,
                pedido=pedido,
                anexos=request.FILES.get("anexos"),
            )

        messages.success(request, "Sua reivindicação foi enviada com sucesso!")
        return redirect("minhas_reivindicacoes")

    item = get_object_or_404(
        Item,
        codigo=codigo_item,
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    )

    if item.usuario_registro == request.user or item.dono == request.user:
        messages.error(
            request,
            "Você não pode reivindicar um item que já está associado à sua conta.",
        )
        return redirect("usuario_feed")

    return render(request, "usuario/reivindicar_item.html", {"item": item})


@usuario_required
def meu_perfil(request):
    """
    Exibe as informações cadastrais do usuário autenticado, vínculos institucionais
    e métricas resumidas de reivindicações em consulta única.
    """
    usuario = (
        Perfil.objects.select_related("sala").filter(pk=request.user.pk).first()
        or request.user
    )

    instituicoes = list(usuario.instituicao.filter(ativo=True).order_by("nome"))
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao_ativa = next(
        (inst for inst in instituicoes if inst.cnpj == cnpj_sessao),
        instituicoes[0] if instituicoes else None,
    )

    if not instituicao_ativa:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    reivindicacoes_qs = Reivindicacao.objects.filter(
        autor=usuario,
        instituicao=instituicao_ativa,
    )

    metricas = reivindicacoes_qs.aggregate(
        total=Count("pk"),
        pendentes=Count("pk", filter=Q(status__in=STATUS_REIVINDICACAO_ABERTOS)),
        aprovadas=Count("pk", filter=Q(status__in=STATUS_REIVINDICACAO_CONCLUIDOS)),
    )

    ultimas_reivindicacoes = reivindicacoes_qs.select_related(
        "item", "instituicao"
    ).order_by("-data")[:5]

    contexto = {
        "usuario": usuario,
        "perfil": usuario,
        "instituicao": instituicao_ativa,
        "instituicao_nome": instituicao_ativa.nome,
        "instituicoes": instituicoes,
        "quantidade_reivindicacoes": metricas["total"] or 0,
        "reivindicacoes_pendentes": metricas["pendentes"] or 0,
        "reivindicacoes_aprovadas": metricas["aprovadas"] or 0,
        "ultimas_reivindicacoes": ultimas_reivindicacoes,
    }

    return render(request, "usuario/meu_perfil.html", contexto)


@usuario_required
def editar_meu_perfil(request):
    """
    Permite ao usuário autenticado atualizar foto, nome, data de nascimento e telefone.
    CPF e e-mail são exibidos apenas para leitura.
    """
    usuario = request.user

    if request.method == "POST":
        form = UsuarioEditarPerfilForm(request.POST, request.FILES, instance=usuario)
        if form.is_valid():
            usuario_atualizado = form.save()
            atualizar_sessao_perfil(request, usuario_atualizado)
            messages.success(request, "Seu perfil foi atualizado com sucesso!")
            return redirect("usuario_meu_perfil")

        messages.error(
            request,
            "Não foi possível atualizar o perfil. Verifique os campos destacados.",
        )
    else:
        form = UsuarioEditarPerfilForm(instance=usuario)

    contexto = {
        "form": form,
        "usuario": usuario,
        "instituicao_nome": request.session.get("instituicao_nome", "Minha instituição"),
    }
    return render(request, "usuario/editar_perfil.html", contexto)


@usuario_required
def trocar_senha(request):
    """
    Permite ao usuário autenticado alterar sua senha de acesso ao sistema.
    """
    if request.method == "POST":
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            usuario = form.save()
            if getattr(usuario, "senha_provisoria_expira_em", None) is not None:
                usuario.senha_provisoria_expira_em = None
                usuario.save(update_fields=["senha_provisoria_expira_em"])
            update_session_auth_hash(request, usuario)
            messages.success(request, "Sua senha foi alterada com sucesso!")
            return redirect("usuario_meu_perfil")

        messages.error(
            request,
            "Não foi possível alterar a senha. Verifique os campos destacados abaixo.",
        )
    else:
        form = PasswordChangeForm(user=request.user)

    contexto = {
        "form": form,
        "usuario": request.user,
        "instituicao_nome": request.session.get("instituicao_nome", "Minha instituição"),
    }
    return render(request, "usuario/trocar_senha.html", contexto)


@usuario_required
def minhas_reivindicacoes(request):
    """
    Exibe as reivindicações feitas pelo usuário autenticado na instituição ativa,
    com suporte a busca por nome do item, código ou protocolo, filtro de status e paginação.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    base_qs = Reivindicacao.objects.filter(autor=request.user, instituicao=instituicao)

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

    reivindicacoes_qs = base_qs.select_related(
        "item",
        "item__categoria",
        "item__local",
        "local_devolucao",
    ).order_by("-data")

    termo_busca = request.GET.get("q", "").strip()
    status_filtro = request.GET.get("status", "").strip()

    reivindicacoes_qs, status_filtro = filtrar_reivindicacoes_usuario(
        reivindicacoes_qs,
        termo_busca=termo_busca,
        status_filtro=status_filtro,
    )

    paginator = Paginator(reivindicacoes_qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    contexto = {
        "usuario": request.user,
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "reivindicacoes": page_obj,
        "page_obj": page_obj,
        "termo_busca": termo_busca,
        "status_filtro": status_filtro,
        "status_choices": Reivindicacao.StatusReivindicacao.choices,
        "status_cancelaveis": list(STATUS_REIVINDICACAO_ABERTOS),
        "total_reivindicacoes": paginator.count,
        "resumo_status": resumo_status,
    }

    return render(request, "usuario/minhas_reivindicacoes.html", contexto)


@usuario_required
def usuario_detalhar_reivindicacao(request, protocolo):
    """
    Exibe os detalhes completos de uma reivindicação específica feita pelo usuário autenticado.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    reivindicacao = get_object_or_404(
        Reivindicacao.objects.select_related(
            "item",
            "item__categoria",
            "item__local",
            "instituicao",
            "local_devolucao",
            "responsavel_admin",
        ),
        protocolo=protocolo,
        autor=request.user,
        instituicao=instituicao,
    )

    contexto = {
        "usuario": request.user,
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "reivindicacao": reivindicacao,
        "pode_cancelar": reivindicacao.status in STATUS_REIVINDICACAO_ABERTOS,
    }

    return render(request, "usuario/detalhar_reivindicacao.html", contexto)


@usuario_required
def abrir_reivindicacao(request, uuid_item):
    """
    Exibe os detalhes do item selecionado no feed e permite ao usuário autenticado
    registrar uma reivindicação preenchendo a descrição do pedido e anexando comprovantes.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    item = get_object_or_404(
        Item.objects.select_related("categoria", "local", "instituicao"),
        uuid=uuid_item,
        instituicao=instituicao,
    )

    if item.status != Item.StatusItem.ENCONTRADO:
        messages.warning(
            request,
            "Este item não está mais disponível para reivindicação.",
        )
        return redirect("usuario_feed")

    if item.usuario_registro_id == request.user.pk or item.dono_id == request.user.pk:
        messages.error(
            request,
            "Você não pode reivindicar um item que já está associado à sua conta.",
        )
        return redirect("usuario_feed")

    reivindicacao_aberta = Reivindicacao.objects.filter(
        autor=request.user,
        item=item,
        instituicao=instituicao,
        status__in=STATUS_REIVINDICACAO_ATIVOS,
    ).first()

    if reivindicacao_aberta:
        messages.info(
            request,
            f"Você já possui uma reivindicação em andamento (#{reivindicacao_aberta.protocolo}) para este item.",
        )
        return redirect(
            "usuario_detalhar_reivindicacao",
            protocolo=reivindicacao_aberta.protocolo,
        )

    if request.method == "POST":
        form = UsuarioAbrirReivindicacaoForm(request.POST, request.FILES)
        if form.is_valid():
            reivindicacao = form.save(commit=False)
            reivindicacao.autor = request.user
            reivindicacao.item = item
            reivindicacao.instituicao = instituicao
            reivindicacao.status = Reivindicacao.StatusReivindicacao.PENDENTE

            try:
                reivindicacao.save()
                messages.success(
                    request,
                    f"Reivindicação #{reivindicacao.protocolo} registrada com sucesso! "
                    "Acompanhe o andamento abaixo.",
                )
                return redirect(
                    "usuario_detalhar_reivindicacao",
                    protocolo=reivindicacao.protocolo,
                )
            except ValidationError as exc:
                messages.error(
                    request,
                    extrair_mensagem_validacao(
                        exc, "Não foi possível registrar a reivindicação."
                    ),
                )
        else:
            messages.error(
                request,
                "Verifique os campos destacados antes de enviar sua reivindicação.",
            )
    else:
        form = UsuarioAbrirReivindicacaoForm()

    contexto = {
        "usuario": request.user,
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "item": item,
        "form": form,
    }
    return render(request, "usuario/abrir_reivindicacao.html", contexto)


@usuario_required
@require_POST
def usuario_cancelar_reivindicacao(request, protocolo):
    """
    Cancela uma reivindicação pendente ou em análise do usuário autenticado
    via requisição POST (modal de confirmação) e retorna para a página de origem.
    """
    instituicao = obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    reivindicacao = get_object_or_404(
        Reivindicacao.objects.select_related("item", "instituicao"),
        protocolo=protocolo,
        autor=request.user,
        instituicao=instituicao,
    )

    if reivindicacao.status not in STATUS_REIVINDICACAO_ABERTOS:
        messages.warning(
            request,
            f"A reivindicação #{reivindicacao.protocolo} não pode mais ser cancelada "
            f"(status atual: {reivindicacao.get_status_display()}).",
        )
        return redirecionar_origem(request, fallback="minhas_reivindicacoes")

    try:
        reivindicacao.status = Reivindicacao.StatusReivindicacao.CANCELADA
        reivindicacao.save()
        messages.success(
            request,
            f"Reivindicação #{reivindicacao.protocolo} cancelada com sucesso.",
        )
    except ValidationError as exc:
        messages.error(
            request,
            extrair_mensagem_validacao(exc, "Não foi possível cancelar a reivindicação."),
        )

    return redirecionar_origem(request, fallback="minhas_reivindicacoes")
