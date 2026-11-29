from django.shortcuts import render, redirect, get_object_or_404
from django.utils.dateparse import parse_date
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.http import JsonResponse
from django.core.exceptions import ValidationError

from ..models import Item, Reivindicacao, Categoria, Perfil
from ..utils import _serializar_item_feed, redirecionar_origem
from ..decorators import usuario_required
from ..forms.perfil import UsuarioEditarPerfilForm
from ..forms.reivindicacao import UsuarioAbrirReivindicacaoForm


@usuario_required
def usuario_feed(request):
    """
    Feed principal do usuário com paginação incremental (scroll infinito),
    filtros por busca/categoria/ordenação e zero queries N+1.
    """
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")
    instituicao = None

    if cnpj_sessao:
        instituicao = usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()

    if not instituicao:
        instituicao = usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    base_qs = Item.objects.filter(
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    ).select_related("categoria", "local", "local_guardado", "instituicao")

    # Filtros vindos da query string (usados tanto no SSR quanto no scroll infinito)
    termo_busca = request.GET.get("q", "").strip()
    categoria_filtro = request.GET.get("categoria", "").strip()
    ordem = request.GET.get("ordem", "recent").strip()
    codigos_salvos = request.GET.get("salvos", "").strip()

    itens_qs = base_qs

    if termo_busca:
        itens_qs = itens_qs.filter(
            Q(nome__icontains=termo_busca)
            | Q(codigo__icontains=termo_busca)
            | Q(categoria__nome__icontains=termo_busca)
            | Q(local__nome__icontains=termo_busca)
            | Q(marca_ou_modelo__icontains=termo_busca)
            | Q(cor__icontains=termo_busca)
            | Q(material__icontains=termo_busca)
            | Q(descricao__icontains=termo_busca)
        )

    if categoria_filtro:
        if categoria_filtro == "Sem categoria":
            itens_qs = itens_qs.filter(categoria__isnull=True)
        else:
            itens_qs = itens_qs.filter(categoria__nome=categoria_filtro)

    if codigos_salvos:
        lista_codigos = [c.strip() for c in codigos_salvos.split(",") if c.strip()]
        itens_qs = itens_qs.filter(codigo__in=lista_codigos)

    itens_qs = itens_qs.order_by("data_registro" if ordem == "old" else "-data_registro")

    paginator = Paginator(itens_qs, 12)  # 12 cards por lote
    page_obj = paginator.get_page(request.GET.get("page", 1))

    # Resposta leve em JSON para o scroll infinito / filtros dinâmicos
    if request.GET.get("format") == "json":
        return JsonResponse(
            {
                "itens": [_serializar_item_feed(item) for item in page_obj],
                "has_next": page_obj.has_next(),
                "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
                "total_itens": paginator.count,
            }
        )

    # Agregação única no banco para listar categorias reais e totais da instituição
    categorias_resumo = list(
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
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")
    instituicao = None

    if cnpj_sessao:
        instituicao = usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()

    if not instituicao:
        instituicao = usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    # Busca a categoria pelo slug garantindo que esteja ativa
    categoria = get_object_or_404(Categoria, slug=slug, ativa=True)

    # Filtra os itens disponíveis daquela instituição e categoria
    itens = (
        Item.objects.filter(
            instituicao=instituicao,
            categoria=categoria,
            status=Item.StatusItem.ENCONTRADO,
        )
        .select_related("categoria", "local")
        .order_by("-data_registro")
    )

    # Pesquisa por nome do item dentro da categoria selecionada
    termo_busca = request.GET.get("q", "").strip()
    if termo_busca:
        itens = itens.filter(nome__icontains=termo_busca)

    # Lista de categorias ativas para renderizar filtros/chips no feed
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
    Exibe os detalhes de um item da instituição vinculada ao usuário
    e verifica se ele já possui uma reivindicação ativa para este objeto.
    """
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")
    instituicao = None

    if cnpj_sessao:
        instituicao = usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()

    if not instituicao:
        instituicao = usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("login")

    # Busca o item garantindo que pertence à mesma instituição do usuário
    item = get_object_or_404(
        Item.objects.select_related("categoria", "local"),
        instituicao=instituicao,
        uuid=uuid,
    )

    # Verifica se o usuário já abriu uma reivindicação para este item
    reivindicacao_existente = Reivindicacao.objects.filter(
        autor=usuario,
        item=item,
        instituicao=instituicao,
    ).first()

    context = {
        "instituicao": instituicao,
        "item": item,
        "reivindicacao_existente": reivindicacao_existente,
        "pode_reivindicar": (
            item.status == Item.StatusItem.ENCONTRADO and not reivindicacao_existente
        ),
    }

    return render(request, "usuario/item.html", context)


@usuario_required
def reivindicar_item(request, codigo_item):

    if request.method == "POST":

        with transaction.atomic():

            item = get_object_or_404(
                Item.objects.select_for_update(),
                codigo=codigo_item,
                instituicao__in=request.user.instituicao.filter(ativo=True),
            )

            if item.status != Item.StatusItem.ENCONTRADO:
                messages.error(
                    request, "Este item não está disponível para reivindicação."
                )
                return redirect("usuario_feed")

            # Impede que o usuário reivindique um item associado à própria conta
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

            # Verifica se já existe uma reivindicação ativa
            status_ativos = [
                Reivindicacao.StatusReivindicacao.PENDENTE,
                Reivindicacao.StatusReivindicacao.EM_ANALISE,
                Reivindicacao.StatusReivindicacao.APROVADA,
            ]

            existe_reivindicacao = Reivindicacao.objects.filter(
                autor=request.user, item=item, status__in=status_ativos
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
        instituicao__in=request.user.instituicao.filter(ativo=True),
        status=Item.StatusItem.ENCONTRADO,
    )

    # Também impede que o usuário acesse a página de reivindicação
    # de um item associado à própria conta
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
        Perfil.objects.select_related("sala")
        .filter(pk=request.user.pk)
        .first()
        or request.user
    )

    instituicoes = list(usuario.instituicao.filter(ativo=True).order_by("nome"))
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao_ativa = next(
        (inst for inst in instituicoes if inst.cnpj == cnpj_sessao),
        instituicoes[0] if instituicoes else None,
    )

    if not instituicao_ativa:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    # Filtra reivindicações do usuário (na unidade ativa) e agrega os totais em 1 única query
    reivindicacoes_qs = Reivindicacao.objects.filter(
        autor=usuario,
        instituicao=instituicao_ativa,
    )

    metricas = reivindicacoes_qs.aggregate(
        total=Count("pk"),
        pendentes=Count(
            "pk",
            filter=Q(
                status__in=[
                    Reivindicacao.StatusReivindicacao.PENDENTE,
                    Reivindicacao.StatusReivindicacao.EM_ANALISE,
                ]
            ),
        ),
        aprovadas=Count(
            "pk",
            filter=Q(
                status__in=[
                    Reivindicacao.StatusReivindicacao.APROVADA,
                    Reivindicacao.StatusReivindicacao.CONCLUIDA,
                ]
            ),
        ),
    )

    ultimas_reivindicacoes = (
        reivindicacoes_qs.select_related("item", "instituicao")
        .order_by("-data")[:5]
    )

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
        form = UsuarioEditarPerfilForm(
            request.POST,
            request.FILES,
            instance=usuario,
        )
        if form.is_valid():
            usuario_atualizado = form.save()

            # Atualiza dados exibidos no cabeçalho/sidebar do usuario/base.html
            if usuario_atualizado.nome:
                request.session["primeiro_nome"] = usuario_atualizado.nome.split()[0]
            if usuario_atualizado.foto:
                request.session["foto_url"] = usuario_atualizado.foto.url
            else:
                request.session.pop("foto_url", None)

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
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao = (
        usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()
        if cnpj_sessao
        else None
    ) or usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    # Queryset base da unidade ativa
    base_qs = Reivindicacao.objects.filter(autor=usuario, instituicao=instituicao)

    # Contadores por status (antes dos filtros de busca/status) para os chips da interface
    resumo_status = base_qs.aggregate(
        total=Count("pk"),
        abertas=Count(
            "pk",
            filter=Q(
                status__in=[
                    Reivindicacao.StatusReivindicacao.PENDENTE,
                    Reivindicacao.StatusReivindicacao.EM_ANALISE,
                ]
            ),
        ),
        aprovadas=Count(
            "pk",
            filter=Q(status=Reivindicacao.StatusReivindicacao.APROVADA),
        ),
        concluidas=Count(
            "pk",
            filter=Q(status=Reivindicacao.StatusReivindicacao.CONCLUIDA),
        ),
    )

    reivindicacoes_qs = base_qs.select_related(
        "item",
        "item__categoria",
        "item__local",
        "local_devolucao",
    ).order_by("-data")

    # 1. Pesquisa por nome/código do item ou número de protocolo
    termo_busca = request.GET.get("q", "").strip()
    if termo_busca:
        termo_limpo = termo_busca.lstrip("#")
        filtro_busca = (
            Q(item__nome__icontains=termo_busca)
            | Q(item__codigo__icontains=termo_limpo)
        )
        if termo_limpo.isdigit():
            filtro_busca |= Q(protocolo=int(termo_limpo))
        reivindicacoes_qs = reivindicacoes_qs.filter(filtro_busca)

    # 2. Filtro por status da reivindicação (validado contra os choices do model)
    status_filtro = request.GET.get("status", "").strip()
    status_validos = set(Reivindicacao.StatusReivindicacao.values)
    if status_filtro.isdigit() and int(status_filtro) in status_validos:
        reivindicacoes_qs = reivindicacoes_qs.filter(status=int(status_filtro))
    else:
        status_filtro = ""

    # 3. Paginação (10 itens por página)
    paginator = Paginator(reivindicacoes_qs, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    contexto = {
        "usuario": usuario,
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "reivindicacoes": page_obj,
        "page_obj": page_obj,
        "termo_busca": termo_busca,
        "status_filtro": status_filtro,
        "status_choices": Reivindicacao.StatusReivindicacao.choices,
        "status_cancelaveis": [
            Reivindicacao.StatusReivindicacao.PENDENTE,
            Reivindicacao.StatusReivindicacao.EM_ANALISE,
        ],
        "total_reivindicacoes": paginator.count,
        "resumo_status": resumo_status,
    }

    return render(request, "usuario/minhas_reivindicacoes.html", contexto)

@usuario_required
def usuario_detalhar_reivindicacao(request, protocolo):
    """
    Exibe os detalhes completos de uma reivindicação específica feita pelo usuário autenticado.
    """
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao = (
        usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()
        if cnpj_sessao
        else None
    ) or usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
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
        autor=usuario,
        instituicao=instituicao,
    )

    pode_cancelar = reivindicacao.status in {
        Reivindicacao.StatusReivindicacao.PENDENTE,
        Reivindicacao.StatusReivindicacao.EM_ANALISE,
    }

    contexto = {
        "usuario": usuario,
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "reivindicacao": reivindicacao,
        "pode_cancelar": pode_cancelar,
    }

    return render(request, "usuario/detalhar_reivindicacao.html", contexto)



@usuario_required
def abrir_reivindicacao(request, uuid_item):
    """
    Exibe os detalhes do item selecionado no feed e permite ao usuário autenticado
    registrar uma reivindicação preenchendo a descrição do pedido e anexando comprovantes.
    """
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao = (
        usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()
        if cnpj_sessao
        else None
    ) or usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    # Busca o item garantindo que pertence à instituição ativa do usuário
    item = get_object_or_404(
        Item.objects.select_related("categoria", "local", "instituicao"),
        uuid=uuid_item,
        instituicao=instituicao,
    )

    # 1. Bloqueia se o item não estiver disponível (ex.: já devolvido)
    if item.status != Item.StatusItem.ENCONTRADO:
        messages.warning(
            request,
            "Este item não está mais disponível para reivindicação.",
        )
        return redirect("usuario_feed")

    # 2. Evita que o mesmo usuário abra reivindicação duplicada em andamento para o mesmo item
    reivindicacao_aberta = Reivindicacao.objects.filter(
        autor=usuario,
        item=item,
        instituicao=instituicao,
        status__in=[
            Reivindicacao.StatusReivindicacao.PENDENTE,
            Reivindicacao.StatusReivindicacao.EM_ANALISE,
            Reivindicacao.StatusReivindicacao.APROVADA,
        ],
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
            reivindicacao.autor = usuario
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
                mensagem = (
                    exc.messages[0]
                    if exc.messages
                    else "Não foi possível registrar a reivindicação."
                )
                messages.error(request, mensagem)
        else:
            messages.error(
                request,
                "Verifique os campos destacados antes de enviar sua reivindicação.",
            )
    else:
        form = UsuarioAbrirReivindicacaoForm()

    contexto = {
        "usuario": usuario,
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
    usuario = request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")

    instituicao = (
        usuario.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()
        if cnpj_sessao
        else None
    ) or usuario.instituicao.filter(ativo=True).first()

    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    reivindicacao = get_object_or_404(
        Reivindicacao.objects.select_related("item", "instituicao"),
        protocolo=protocolo,
        autor=usuario,
        instituicao=instituicao,
    )

    status_cancelaveis = {
        Reivindicacao.StatusReivindicacao.PENDENTE,
        Reivindicacao.StatusReivindicacao.EM_ANALISE,
    }

    if reivindicacao.status not in status_cancelaveis:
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
        mensagem = (
            exc.messages[0]
            if exc.messages
            else "Não foi possível cancelar a reivindicação."
        )
        messages.error(request, mensagem)

    return redirecionar_origem(request, fallback="minhas_reivindicacoes")