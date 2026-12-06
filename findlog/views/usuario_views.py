from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..decorators import usuario_required
from ..forms.perfil import UsuarioEditarPerfilForm
from ..forms.reivindicacao import UsuarioAbrirReivindicacaoForm
from ..models import Categoria, Item, Perfil, Reivindicacao
from ..services import item_service, perfil_service, reivindicacao_service
from ..utils import extrair_mensagem_validacao, redirecionar_origem

MSG_SEM_INSTITUICAO = "Você não possui vínculo com nenhuma instituição ativa."


@usuario_required
def usuario_feed(request):
    """Feed principal do usuário autenticado com paginação incremental (scroll infinito)."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    termo_busca = request.GET.get("q", "").strip()
    categoria_filtro = request.GET.get("categoria", "").strip()
    ordem = request.GET.get("ordem", "recent").strip()
    codigos_salvos = request.GET.get("salvos", "").strip()

    feed = item_service.obter_feed_usuario(
        instituicao,
        termo_busca=termo_busca,
        categoria_filtro=categoria_filtro,
        codigos_salvos=codigos_salvos,
        ordem=ordem,
        pagina=request.GET.get("page", 1),
    )
    page_obj = feed["page_obj"]

    if request.GET.get("format") == "json":
        return JsonResponse(
            {
                "itens": [item_service.serializar_item_feed(item) for item in page_obj],
                "has_next": page_obj.has_next(),
                "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
                "total_itens": feed["total_itens"],
            }
        )

    contexto = {
        "instituicao": instituicao,
        "instituicao_nome": instituicao.nome,
        "itens": page_obj,
        "total_itens": feed["total_itens"],
        "has_next": page_obj.has_next(),
        "next_page": page_obj.next_page_number() if page_obj.has_next() else "",
        "categorias_disponiveis": feed["categorias_disponiveis"],
        "termo_busca": termo_busca,
    }
    return render(request, "usuario/feed.html", contexto)


@usuario_required
def usuario_feed_por_categoria(request, slug):
    """Exibe itens encontrados na instituição filtrados por uma categoria específica."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    categoria = get_object_or_404(Categoria, slug=slug, ativa=True)
    termo_busca = request.GET.get("q", "").strip()

    itens = item_service.listar_itens_unidade(
        instituicao,
        categoria=categoria,
        status_filtro=Item.StatusItem.ENCONTRADO,
        termo_busca="",
    )
    if termo_busca:
        itens = itens.filter(nome__icontains=termo_busca)

    categorias = Categoria.objects.filter(ativa=True).order_by("nome")
    return render(
        request,
        "usuario/feed.html",
        {
            "instituicao": instituicao,
            "categoria_ativa": categoria,
            "categorias": categorias,
            "itens": itens,
            "termo_busca": termo_busca,
        },
    )


@usuario_required
def detalhar_item(request, uuid):
    """Redireciona para a reivindicação aberta, formulário de abertura ou feed."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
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
    """Permite ao usuário reivindicar um item através do código dentro da instituição ativa."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    item = get_object_or_404(
        Item,
        codigo=codigo_item,
        instituicao=instituicao,
        **(
            {}
            if request.method == "POST"
            else {"status": Item.StatusItem.ENCONTRADO}
        ),
    )

    if request.method == "POST":
        pedido = request.POST.get("pedido", "").strip()
        if not pedido:
            messages.error(
                request,
                "Informe os motivos pelos quais você acredita que o item é seu.",
            )
            return redirect("reivindicar_item", codigo_item=codigo_item)

        try:
            reivindicacao_service.abrir_reivindicacao(
                autor=request.user,
                item=item,
                instituicao=instituicao,
                pedido=pedido,
                anexos=request.FILES.get("anexos"),
            )
            messages.success(request, "Sua reivindicação foi enviada com sucesso!")
            return redirect("minhas_reivindicacoes")
        except ValidationError as exc:
            if getattr(exc, "code", None) == "duplicada":
                messages.warning(request, "Você já possui uma reivindicação para este item.")
                return redirect("minhas_reivindicacoes")
            messages.error(
                request,
                extrair_mensagem_validacao(exc, "Este item não está disponível para reivindicação."),
            )
            return redirect("usuario_feed")

    if item.usuario_registro_id == request.user.pk or item.dono_id == request.user.pk:
        messages.error(
            request,
            "Você não pode reivindicar um item que já está associado à sua conta.",
        )
        return redirect("usuario_feed")

    return render(request, "usuario/reivindicar_item.html", {"item": item})


@usuario_required
def meu_perfil(request):
    """Exibe os dados cadastrais do usuário, vínculos institucionais e métricas de reivindicações."""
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

    reivindicacoes_qs, metricas = reivindicacao_service.obter_resumo_reivindicacoes_usuario(
        usuario, instituicao_ativa
    )
    ultimas_reivindicacoes = reivindicacoes_qs.select_related("item", "instituicao").order_by(
        "-data"
    )[:5]

    return render(
        request,
        "usuario/meu_perfil.html",
        {
            "usuario": usuario,
            "perfil": usuario,
            "instituicao": instituicao_ativa,
            "instituicao_nome": instituicao_ativa.nome,
            "instituicoes": instituicoes,
            "quantidade_reivindicacoes": metricas["total"] or 0,
            "reivindicacoes_pendentes": metricas["abertas"] or 0,
            "reivindicacoes_aprovadas": (
                (metricas["aprovadas"] or 0) + (metricas["concluidas"] or 0)
            ),
            "ultimas_reivindicacoes": ultimas_reivindicacoes,
        },
    )


@usuario_required
def editar_meu_perfil(request):
    """Atualiza os dados básicos do usuário autenticado."""
    usuario = request.user
    if request.method == "POST":
        form = UsuarioEditarPerfilForm(request.POST, request.FILES, instance=usuario)
        if form.is_valid():
            usuario_atualizado = form.save()
            perfil_service.atualizar_sessao_perfil(request, usuario_atualizado)
            messages.success(request, "Seu perfil foi atualizado com sucesso!")
            return redirect("usuario_meu_perfil")

        messages.error(
            request,
            "Não foi possível atualizar o perfil. Verifique os campos destacados.",
        )
    else:
        form = UsuarioEditarPerfilForm(instance=usuario)

    return render(
        request,
        "usuario/editar_perfil.html",
        {
            "form": form,
            "usuario": usuario,
            "instituicao_nome": request.session.get("instituicao_nome", "Minha instituição"),
        },
    )


@usuario_required
def trocar_senha(request):
    """Permite ao usuário autenticado alterar sua senha de acesso."""
    if request.method == "POST":
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            usuario = form.save()
            perfil_service.concluir_alteracao_senha(usuario=usuario)
            update_session_auth_hash(request, usuario)
            messages.success(request, "Sua senha foi alterada com sucesso!")
            return redirect("usuario_meu_perfil")

        messages.error(
            request,
            "Não foi possível alterar a senha. Verifique os campos destacados abaixo.",
        )
    else:
        form = PasswordChangeForm(user=request.user)

    return render(
        request,
        "usuario/trocar_senha.html",
        {
            "form": form,
            "usuario": request.user,
            "instituicao_nome": request.session.get("instituicao_nome", "Minha instituição"),
        },
    )


@usuario_required
def minhas_reivindicacoes(request):
    """Exibe as reivindicações feitas pelo usuário autenticado na instituição ativa."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    base_qs, resumo_status = reivindicacao_service.obter_resumo_reivindicacoes_usuario(
        request.user, instituicao
    )

    reivindicacoes_qs = base_qs.select_related(
        "item",
        "item__categoria",
        "item__local",
        "local_devolucao",
    ).order_by("-data")

    termo_busca = request.GET.get("q", "").strip()
    status_filtro = request.GET.get("status", "").strip()

    reivindicacoes_qs, status_filtro = reivindicacao_service.filtrar_reivindicacoes_usuario(
        reivindicacoes_qs,
        termo_busca=termo_busca,
        status_filtro=status_filtro,
    )

    paginator = Paginator(reivindicacoes_qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "usuario/minhas_reivindicacoes.html",
        {
            "usuario": request.user,
            "instituicao": instituicao,
            "instituicao_nome": instituicao.nome,
            "reivindicacoes": page_obj,
            "page_obj": page_obj,
            "termo_busca": termo_busca,
            "status_filtro": status_filtro,
            "status_choices": Reivindicacao.StatusReivindicacao.choices,
            "status_cancelaveis": list(reivindicacao_service.STATUS_REIVINDICACAO_ABERTOS),
            "total_reivindicacoes": paginator.count,
            "resumo_status": resumo_status,
        },
    )


@usuario_required
def usuario_detalhar_reivindicacao(request, protocolo):
    """Exibe os detalhes completos de uma reivindicação do usuário autenticado."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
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

    return render(
        request,
        "usuario/detalhar_reivindicacao.html",
        {
            "usuario": request.user,
            "instituicao": instituicao,
            "instituicao_nome": instituicao.nome,
            "reivindicacao": reivindicacao,
            "pode_cancelar": reivindicacao.status
            in reivindicacao_service.STATUS_REIVINDICACAO_ABERTOS,
        },
    )


@usuario_required
def abrir_reivindicacao(request, uuid_item):
    """Exibe os detalhes do item e delega a abertura antifraude para o serviço."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    item = get_object_or_404(
        Item.objects.select_related("categoria", "local", "local_guardado", "instituicao"),
        uuid=uuid_item,
        instituicao=instituicao,
    )

    reivindicacao_aberta, motivo_bloqueio = (
        reivindicacao_service.verificar_elegibilidade_reivindicacao(
            autor=request.user,
            item=item,
            instituicao=instituicao,
        )
    )
    if motivo_bloqueio:
        nivel = messages.warning if item.status != Item.StatusItem.ENCONTRADO else messages.error
        nivel(request, motivo_bloqueio)
        return redirect("usuario_feed")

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
            try:
                reivindicacao = reivindicacao_service.abrir_reivindicacao(
                    autor=request.user,
                    item=item,
                    instituicao=instituicao,
                    pedido=form.cleaned_data["pedido"],
                    caracteristica_oculta=form.cleaned_data["caracteristica_oculta"],
                    anexos=form.cleaned_data.get("anexos"),
                )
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

    return render(
        request,
        "usuario/abrir_reivindicacao.html",
        {
            "usuario": request.user,
            "instituicao": instituicao,
            "instituicao_nome": instituicao.nome,
            "item": item,
            "form": form,
        },
    )


@usuario_required
@require_POST
def usuario_cancelar_reivindicacao(request, protocolo):
    """Cancela uma reivindicação pendente ou em análise via POST."""
    instituicao = perfil_service.obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, MSG_SEM_INSTITUICAO)
        return redirect("login")

    reivindicacao = get_object_or_404(
        Reivindicacao.objects.select_related("item", "instituicao"),
        protocolo=protocolo,
        autor=request.user,
        instituicao=instituicao,
    )

    try:
        reivindicacao_service.cancelar_reivindicacao_usuario(reivindicacao=reivindicacao)
        messages.success(
            request,
            f"Reivindicação #{reivindicacao.protocolo} cancelada com sucesso.",
        )
    except ValidationError as exc:
        messages.warning(
            request,
            extrair_mensagem_validacao(exc, "Não foi possível cancelar a reivindicação."),
        )

    return redirecionar_origem(request, fallback="minhas_reivindicacoes")
