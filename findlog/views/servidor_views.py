from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..decorators import servidor_required
from ..forms.item import ServidorAtualizarItemForm, ServidorItemForm
from ..forms.perfil import (
    ServidorAlterarSenhaForm,
    ServidorCadastroColegaForm,
    ServidorEditarUserForm,
)
from ..forms.reivindicacao import ServidorAnaliseReivindicacaoForm
from ..forms.sala import ServidorSalaForm, ServidorUpdateSalaForm
from ..models import Categoria, Item, Perfil, Reivindicacao, Sala
from ..services import item_service, perfil_service, reivindicacao_service
from ..utils import (
    _obter_instituicao_servidor,
    _obter_perfil_servidor,
    _paginar_queryset,
    extrair_mensagem_validacao,
    gerar_qrcode_base64,
    higienizar_dados_post,
    redirecionar_origem,
)


def _obter_instituicao_ativa(request):
    return _obter_instituicao_servidor(request)


# ==============================================================================
# 1. DASHBOARD / PAINEL DO SERVIDOR
# ==============================================================================


@servidor_required
def servidor_painel(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    metricas = perfil_service.obter_metricas_painel_servidor(instituicao)

    token = instituicao.token_convite
    link_convite_usuario = request.build_absolute_uri(
        reverse("novo_usuario_instituicao", kwargs={"token": token})
    )
    link_convite_servidor = request.build_absolute_uri(
        reverse("novo_servidor_instituicao", kwargs={"token": token})
    )
    link_vitrine_publica = (
        request.build_absolute_uri(
            reverse("vitrine_publica", kwargs={"slug_instituicao": instituicao.slug})
        )
        if instituicao.slug
        else ""
    )

    context = {
        "instituicao": instituicao,
        **metricas,
        "link_convite_usuario": link_convite_usuario,
        "link_convite_servidor": link_convite_servidor,
        "link_vitrine_publica": link_vitrine_publica,
        "qrcode_usuario": gerar_qrcode_base64(link_convite_usuario),
        "qrcode_servidor": gerar_qrcode_base64(link_convite_servidor),
        "qrcode_vitrine_publica": (
            gerar_qrcode_base64(link_vitrine_publica) if link_vitrine_publica else ""
        ),
    }
    return render(request, "serv/index.html", context)


# ==============================================================================
# 2. GESTÃO DE SALAS E AMBIENTES
# ==============================================================================


@servidor_required
def servidor_listar_salas(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo ativo com nenhuma instituição parceira.")
        return redirect("login")

    salas_qs = Sala.objects.filter(instituicao=instituicao).order_by("predio", "andar", "nome")
    termo_busca = request.GET.get("q", "").strip()
    if termo_busca:
        salas_qs = salas_qs.filter(
            Q(nome__icontains=termo_busca)
            | Q(predio__icontains=termo_busca)
            | Q(codigo__icontains=termo_busca)
            | Q(andar__icontains=termo_busca)
        )

    page_obj, total_salas = _paginar_queryset(request, salas_qs, por_pagina=9)
    return render(
        request,
        "serv/salas.html",
        {
            "instituicao": instituicao,
            "page_obj": page_obj,
            "termo_busca": termo_busca,
            "total_salas": total_salas,
        },
    )


@servidor_required
def servidor_cadastrar_sala(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo ativo com nenhuma instituição parceira.")
        return redirect("servidor_painel")

    if request.method == "POST":
        form = ServidorSalaForm(request.POST)
        if form.is_valid():
            sala = form.save(commit=False)
            sala.instituicao = instituicao
            sala.ativa = True
            sala.save()
            messages.success(
                request,
                f"Sala '{sala.nome}' cadastrada com sucesso na unidade {instituicao.nome}!",
            )
            return redirect("servidor_listar_salas")
        messages.error(request, "Não foi possível cadastrar a sala. Verifique os dados destacados.")
    else:
        form = ServidorSalaForm()

    return render(request, "serv/cadastrar_sala.html", {"form": form, "instituicao": instituicao})


@servidor_required
def servidor_detalhar_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    return render(request, "serv/detalhar_sala.html", {"sala": sala})


@servidor_required
def servidor_editar_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Vínculo institucional não encontrado para este usuário.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    if request.method == "POST":
        form = ServidorUpdateSalaForm(request.POST, instance=sala)
        if form.is_valid():
            form.save()
            messages.success(request, f'Sala "{sala.nome}" atualizada com sucesso!')
            return redirect("servidor_listar_salas")
    else:
        form = ServidorUpdateSalaForm(instance=sala)

    return render(
        request,
        "serv/editar_sala.html",
        {"form": form, "sala": sala, "instituicao": instituicao},
    )


@servidor_required
@require_POST
def servidor_alternar_status_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    sala.ativa = not sala.ativa
    sala.save(update_fields=["ativa"])

    status_str = "ativada" if sala.ativa else "desativada"
    messages.success(request, f"A sala '{sala.nome}' foi {status_str} com sucesso.")
    return redirecionar_origem(request, fallback="servidor_listar_salas")


@servidor_required
@require_POST
def servidor_ativar_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    if not sala.ativa:
        sala.ativa = True
        sala.save(update_fields=["ativa"])
        messages.success(request, f'A sala "{sala.nome}" foi reativada com sucesso.')
    else:
        messages.info(request, f'A sala "{sala.nome}" já se encontra ativa.')

    return redirecionar_origem(request, fallback="servidor_listar_salas")


@servidor_required
@require_POST
def servidor_desativar_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    if sala.ativa:
        sala.ativa = False
        sala.save(update_fields=["ativa"])
        messages.success(request, f'A sala "{sala.nome}" foi desativada com sucesso.')
    else:
        messages.info(request, f'A sala "{sala.nome}" já está inativa.')

    return redirecionar_origem(request, fallback="servidor_detalhar_sala", codigo=sala.codigo)


@servidor_required
@require_POST
def servidor_excluir_sala(request, codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    sala = get_object_or_404(Sala, codigo=codigo, instituicao=instituicao)
    nome_sala = sala.nome
    sala.delete()
    messages.success(request, f'A sala "{nome_sala}" foi excluída permanentemente.')
    return redirect("servidor_listar_salas")


# ==============================================================================
# 3. GESTÃO DE ITENS ACHADOS E PERDIDOS
# ==============================================================================


@servidor_required
def servidor_listar_itens(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    q = request.GET.get("q", "").strip()
    categoria_filtro = request.GET.get("categoria", "").strip()
    status_filtro = request.GET.get("status", "").strip()
    apenas_meus_itens = request.GET.get("meus_itens", "").strip() == "1"

    itens_qs = item_service.listar_itens_unidade(
        instituicao,
        termo_busca=q,
        categoria_id=categoria_filtro,
        status_filtro=status_filtro,
        usuario_registro=request.user,
        apenas_meus_itens=apenas_meus_itens,
    )
    page_obj, total_itens = _paginar_queryset(request, itens_qs, por_pagina=9)
    categorias = Categoria.objects.filter(ativa=True).order_by("nome")

    return render(
        request,
        "serv/listar_itens.html",
        {
            "titulo": "Todos os Itens Registrados",
            "subtitulo": f"Itens achados e perdidos da unidade: {instituicao.nome}",
            "instituicao": instituicao,
            "page_obj": page_obj,
            "termo_busca": q,
            "categoria_filtro": categoria_filtro,
            "categorias": categorias,
            "status_filtro": status_filtro,
            "apenas_meus_itens": apenas_meus_itens,
            "status_choices": Item.StatusItem.choices,
            "total_itens": total_itens,
        },
    )


@servidor_required
def servidor_itens_por_sala(request, sala_codigo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    sala = get_object_or_404(Sala, codigo=sala_codigo, instituicao=instituicao)
    q = request.GET.get("q", "").strip()
    status_filtro = request.GET.get("status", "").strip()

    itens_qs = item_service.listar_itens_unidade(
        instituicao,
        termo_busca=q,
        status_filtro=status_filtro,
        sala=sala,
    )
    page_obj, total_itens = _paginar_queryset(request, itens_qs, por_pagina=12)

    return render(
        request,
        "serv/listar_itens.html",
        {
            "titulo": f"Itens na Sala: {sala.nome}",
            "subtitulo": f"Prédio {sala.predio}, Andar {sala.andar} - {instituicao.nome}",
            "instituicao": instituicao,
            "sala": sala,
            "page_obj": page_obj,
            "termo_busca": q,
            "status_filtro": status_filtro,
            "status_choices": Item.StatusItem.choices,
            "total_itens": total_itens,
        },
    )


@servidor_required
def servidor_itens_por_categoria(request, categoria_id):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    categoria = get_object_or_404(Categoria, pk=categoria_id)
    q = request.GET.get("q", "").strip()
    status_filtro = request.GET.get("status", "").strip()

    itens_qs = item_service.listar_itens_unidade(
        instituicao,
        termo_busca=q,
        status_filtro=status_filtro,
        categoria=categoria,
    )
    page_obj, total_itens = _paginar_queryset(request, itens_qs, por_pagina=12)

    return render(
        request,
        "serv/listar_itens.html",
        {
            "titulo": f"Categoria: {categoria.nome}",
            "subtitulo": f"Itens classificados como '{categoria.nome}' em {instituicao.nome}",
            "instituicao": instituicao,
            "categoria": categoria,
            "page_obj": page_obj,
            "termo_busca": q,
            "status_filtro": status_filtro,
            "status_choices": Item.StatusItem.choices,
            "total_itens": total_itens,
        },
    )


@servidor_required
def servidor_cadastra_item(request):
    usuario = request.user
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo ativo com nenhuma instituição parceira.")
        return redirect("login")

    if request.method == "POST":
        form = ServidorItemForm(
            request.POST,
            request.FILES,
            instituicao=instituicao,
            user=usuario,
        )
        if form.is_valid():
            item = item_service.cadastrar_item_servidor(
                item=form.save(commit=False),
                instituicao=instituicao,
                usuario=usuario,
            )

            if item.local_guardado:
                request.session[f"ultimo_local_guardado_{instituicao.cnpj}"] = (
                    ServidorItemForm._formatar_rotulo_sala(item.local_guardado)
                )
            if item.local:
                request.session[f"ultimo_local_encontrado_{instituicao.cnpj}"] = (
                    ServidorItemForm._formatar_rotulo_sala(item.local)
                )

            messages.success(
                request,
                f"Item '{item.nome or item.codigo}' cadastrado com sucesso! Código gerado: {item.codigo}",
            )
            return redirect("servidor_listar_itens")

        messages.error(request, "Por favor, corrija os erros apontados no formulário.")
    else:
        ultimo_local_guardado = request.session.get(
            f"ultimo_local_guardado_{instituicao.cnpj}", ""
        )
        ultimo_local_encontrado = request.session.get(
            f"ultimo_local_encontrado_{instituicao.cnpj}", ""
        )

        dados_iniciais = {
            "status": Item.StatusItem.ENCONTRADO,
            "data_hora_encontrado": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
        }
        if usuario.tipo == Perfil.TipoUsuario.SERVIDOR:
            dados_iniciais["servidor_guarda"] = usuario.pk
        if ultimo_local_guardado:
            dados_iniciais["local_guardado"] = ultimo_local_guardado
        elif usuario.sala and usuario.sala.instituicao == instituicao and usuario.sala.ativa:
            dados_iniciais["local_guardado"] = ServidorItemForm._formatar_rotulo_sala(usuario.sala)
        if ultimo_local_encontrado:
            dados_iniciais["local"] = ultimo_local_encontrado

        form = ServidorItemForm(
            initial=dados_iniciais,
            instituicao=instituicao,
            user=usuario,
        )

    return render(
        request,
        "serv/cadastrar_item.html",
        {"form": form, "instituicao": instituicao},
    )


@servidor_required
def servidor_detalhes_item(request, uuid):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    item = get_object_or_404(
        Item.objects.select_related(
            "categoria",
            "local",
            "local_guardado",
            "usuario_registro",
            "servidor_guarda",
            "dono",
        ),
        uuid=uuid,
        instituicao=instituicao,
    )

    reivindicacoes_qs = (
        Reivindicacao.objects.filter(item=item, instituicao=instituicao)
        .select_related("autor", "responsavel_admin", "local_devolucao")
        .order_by("-data")
    )
    historicos = item.historicos_movimentacao.select_related(
        "autor", "local_origem", "local_destino", "servidor_responsavel"
    )

    status_filtro = request.GET.get("status", "").strip()
    if status_filtro.isdigit() and int(status_filtro) in Reivindicacao.StatusReivindicacao.values:
        reivindicacoes_qs = reivindicacoes_qs.filter(status=int(status_filtro))

    page_obj, total_reivindicacoes = _paginar_queryset(request, reivindicacoes_qs, por_pagina=10)

    return render(
        request,
        "serv/detalhar_item.html",
        {
            "instituicao": instituicao,
            "item": item,
            "historicos": historicos,
            "reivindicacoes": page_obj,
            "page_obj": page_obj,
            "status_filtro": status_filtro,
            "status_choices": Reivindicacao.StatusReivindicacao.choices,
            "total_reivindicacoes": total_reivindicacoes,
        },
    )


@servidor_required
def servidor_atualizar_item(request, uuid):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    item = get_object_or_404(
        Item.objects.select_related("categoria", "local", "local_guardado", "dono"),
        uuid=uuid,
        instituicao=instituicao,
    )

    if request.method == "POST":
        local_guardado_anterior = item.local_guardado
        servidor_guarda_anterior = item.servidor_guarda
        status_anterior = item.status

        form = ServidorAtualizarItemForm(
            request.POST,
            request.FILES,
            instance=item,
            instituicao=instituicao,
            user=request.user,
        )
        if form.is_valid():
            item_atualizado = item_service.atualizar_item_com_custodia(
                item=form.save(commit=False),
                autor=request.user,
                local_guardado_anterior=local_guardado_anterior,
                servidor_guarda_anterior=servidor_guarda_anterior,
                status_anterior=status_anterior,
            )
            messages.success(
                request,
                f'Os dados do item "{item_atualizado.nome or item_atualizado.codigo}" foram atualizados com sucesso.',
            )
            return redirect("servidor_detalhes_item", uuid=item_atualizado.uuid)

        messages.error(request, "Verifique os erros no formulário antes de salvar.")
    else:
        form = ServidorAtualizarItemForm(
            instance=item,
            instituicao=instituicao,
            user=request.user,
        )

    return render(
        request,
        "serv/atualizar_item.html",
        {"form": form, "item": item, "instituicao": instituicao},
    )


@servidor_required
@require_POST
def servidor_apagar_item(request, uuid):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    item = get_object_or_404(Item, uuid=uuid, instituicao=instituicao)
    try:
        nome_item = item_service.excluir_item_servidor(item=item)
        messages.success(request, f'O item "{nome_item}" foi removido com sucesso.')
        return redirect("servidor_listar_itens")
    except ValidationError as exc:
        messages.warning(
            request,
            extrair_mensagem_validacao(exc, "Não foi possível apagar este item."),
        )
        return redirect("servidor_detalhes_item", uuid=item.uuid)


# ==============================================================================
# 4. GESTÃO DE USUÁRIOS & EQUIPE DA UNIDADE
# ==============================================================================


@servidor_required
def servidor_cadastrar_usuario(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não está vinculado a nenhuma instituição ativa.")
        return redirect("login")

    if request.method == "POST":
        dados_post = higienizar_dados_post(request.POST, campos=("cpf", "telefone"))
        form = ServidorCadastroColegaForm(dados_post, instituicao=instituicao)
        if form.is_valid():
            novo_usuario = form.save()
            tipo_label = novo_usuario.get_tipo_display()
            messages.success(
                request,
                f"{tipo_label} '{novo_usuario.nome or novo_usuario.username}' cadastrado(a) com sucesso!",
            )
            return redirect("servidor_usuarios_instituicao")

        messages.error(request, "Verifique os erros nos campos antes de continuar.")
    else:
        form = ServidorCadastroColegaForm(instituicao=instituicao)

    return render(
        request,
        "serv/cadastrar_usuario.html",
        {"form": form, "instituicao": instituicao},
    )


@servidor_required
def servidor_usuarios_instituicao(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    q = request.GET.get("q", "").strip()
    tipo_filtro = request.GET.get("tipo", "").strip()
    status_filtro = request.GET.get("status", "").strip()

    perfis_qs = perfil_service.listar_perfis_unidade(
        instituicao,
        termo_busca=q,
        tipo_filtro=tipo_filtro,
        status_filtro=status_filtro,
    )
    page_obj, total_perfis = _paginar_queryset(request, perfis_qs, por_pagina=12)

    return render(
        request,
        "serv/usuarios_instituicao.html",
        {
            "titulo": "Usuários & Equipe da Unidade",
            "subtitulo": f"Perfis vinculados à instituição: {instituicao.nome}",
            "instituicao": instituicao,
            "page_obj": page_obj,
            "termo_busca": q,
            "tipo_filtro": tipo_filtro,
            "status_filtro": status_filtro,
            "tipos_choices": [
                (Perfil.TipoUsuario.USUARIO, "Usuário"),
                (Perfil.TipoUsuario.SERVIDOR, "Servidor"),
            ],
            "total_perfis": total_perfis,
        },
    )


@servidor_required
def servidor_visualizar_usuario(request, username):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    perfil = perfil_service.obter_perfil_da_instituicao(instituicao, username)
    reivindicacoes = (
        Reivindicacao.objects.filter(autor=perfil, instituicao=instituicao)
        .select_related("item")
        .order_by("-data")[:10]
    )
    itens_registrados = (
        Item.objects.filter(usuario_registro=perfil, instituicao=instituicao)
        .select_related("categoria", "local")
        .order_by("-data_registro")[:10]
    )

    return render(
        request,
        "serv/visualizar_usuario.html",
        {
            "titulo": "Detalhes do Perfil",
            "subtitulo": f"Visualização de vínculo na unidade: {instituicao.nome}",
            "instituicao": instituicao,
            "perfil": perfil,
            "reivindicacoes": reivindicacoes,
            "itens_registrados": itens_registrados,
        },
    )


@servidor_required
@require_POST
def servidor_ativar_usuario(request, username):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    perfil = perfil_service.obter_perfil_da_instituicao(instituicao, username)
    try:
        perfil_atualizado, alterado = perfil_service.alterar_status_perfil_unidade(
            servidor_executor=request.user,
            perfil_alvo=perfil,
            ativar=True,
        )
    except ValidationError as exc:
        messages.warning(request, extrair_mensagem_validacao(exc))
        return redirect("servidor_usuarios_instituicao")

    if alterado:
        papel = "Servidor" if perfil_atualizado.tipo == Perfil.TipoUsuario.SERVIDOR else "Usuário"
        messages.success(
            request,
            f"{papel} {perfil_atualizado.nome or perfil_atualizado.username} ativado(a) com sucesso!",
        )
    else:
        messages.info(
            request,
            f"O perfil de {perfil_atualizado.nome or perfil_atualizado.username} já está ativo.",
        )

    return redirecionar_origem(request, fallback="servidor_usuarios_instituicao")


@servidor_required
@require_POST
def servidor_desativar_usuario(request, username):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição associada ao seu perfil.")
        return redirect("login")

    perfil = perfil_service.obter_perfil_da_instituicao(instituicao, username)
    try:
        perfil_atualizado, alterado = perfil_service.alterar_status_perfil_unidade(
            servidor_executor=request.user,
            perfil_alvo=perfil,
            ativar=False,
        )
    except ValidationError:
        messages.error(request, "Operação bloqueada: você não pode desativar sua própria conta.")
        return redirect("servidor_usuarios_instituicao")

    if alterado:
        papel = "Servidor" if perfil_atualizado.tipo == Perfil.TipoUsuario.SERVIDOR else "Usuário"
        messages.warning(
            request,
            f"O acesso de {papel.lower()} {perfil_atualizado.nome or perfil_atualizado.username} foi desativado.",
        )
    else:
        messages.info(
            request,
            f"O perfil de {perfil_atualizado.nome or perfil_atualizado.username} já encontra-se desativado.",
        )

    return redirecionar_origem(request, fallback="servidor_usuarios_instituicao")


# ==============================================================================
# 5. ANÁLISE E LISTAGEM DE REIVINDICAÇÕES
# ==============================================================================


@servidor_required
def servidor_listar_reivindicacoes(request):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo ativo com nenhuma instituição.")
        return redirect("servidor_painel")

    termo_busca = request.GET.get("q", "").strip()
    status_filtro = request.GET.get("status", "").strip()
    meus_itens_param = request.GET.get("meus_itens", "").strip()
    foi_filtrado = request.GET.get("filtrar", "").strip() == "1"

    if meus_itens_param == "0":
        apenas_meus_itens = False
    elif foi_filtrado:
        apenas_meus_itens = meus_itens_param == "1"
    else:
        apenas_meus_itens = True

    reivindicacoes_qs = reivindicacao_service.listar_reivindicacoes_unidade(
        instituicao,
        usuario=request.user,
        termo_busca=termo_busca,
        status_filtro=status_filtro,
        apenas_meus_itens=apenas_meus_itens,
    )
    page_obj, total_reivindicacoes = _paginar_queryset(request, reivindicacoes_qs, por_pagina=12)

    return render(
        request,
        "serv/listar_reivindicacoes.html",
        {
            "titulo": (
                "Reivindicações dos Meus Itens"
                if apenas_meus_itens
                else "Reivindicações da Unidade"
            ),
            "subtitulo": f"Solicitações de devolução registradas em {instituicao.nome}",
            "instituicao": instituicao,
            "reivindicacoes": page_obj,
            "page_obj": page_obj,
            "termo_busca": termo_busca,
            "status_filtro": status_filtro,
            "apenas_meus_itens": apenas_meus_itens,
            "status_choices": Reivindicacao.StatusReivindicacao.choices,
            "total_reivindicacoes": total_reivindicacoes,
        },
    )


@servidor_required
def servidor_detalhar_reivindicacao(request, protocolo):
    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Ação não permitida: vínculo institucional ausente.")
        return redirect("servidor_painel")

    reivindicacao = get_object_or_404(
        Reivindicacao.objects.select_related(
            "autor",
            "item",
            "item__categoria",
            "item__local",
            "item__local_guardado",
            "responsavel_admin",
            "local_devolucao",
        ),
        protocolo=protocolo,
        instituicao=instituicao,
    )

    outras_reivindicacoes = (
        Reivindicacao.objects.filter(item=reivindicacao.item, instituicao=instituicao)
        .exclude(protocolo=reivindicacao.protocolo)
        .select_related("autor")
        .order_by("-data")
    )

    if request.method == "POST":
        form = ServidorAnaliseReivindicacaoForm(
            request.POST,
            instance=reivindicacao,
            instituicao=instituicao,
        )
        if form.is_valid():
            try:
                reiv_atualizada = reivindicacao_service.analisar_reivindicacao_servidor(
                    reivindicacao=reivindicacao,
                    responsavel=request.user,
                    status=form.cleaned_data["status"],
                    local_devolucao=form.cleaned_data.get("local_devolucao"),
                    resposta_admin=form.cleaned_data.get("resposta_admin"),
                )
                messages.success(
                    request,
                    f"Reivindicação #{reiv_atualizada.protocolo} atualizada para '{reiv_atualizada.get_status_display()}'.",
                )
                return redirect(
                    "servidor_detalhar_reivindicacao",
                    protocolo=reiv_atualizada.protocolo,
                )
            except ValidationError as exc:
                messages.error(
                    request,
                    extrair_mensagem_validacao(exc, "Não foi possível atualizar a reivindicação."),
                )
        else:
            messages.error(request, "Verifique os erros apontados no formulário de análise.")
    else:
        dados_iniciais = {}
        if not reivindicacao.local_devolucao and reivindicacao.item.local_guardado:
            dados_iniciais["local_devolucao"] = reivindicacao.item.local_guardado

        form = ServidorAnaliseReivindicacaoForm(
            instance=reivindicacao,
            initial=dados_iniciais,
            instituicao=instituicao,
        )

    return render(
        request,
        "serv/detalhar_reivindicacao.html",
        {
            "instituicao": instituicao,
            "reivindicacao": reivindicacao,
            "item": reivindicacao.item,
            "outras_reivindicacoes": outras_reivindicacoes,
            "form": form,
        },
    )


# ==============================================================================
# 6. PERFIL E SEGURANÇA DO SERVIDOR AUTENTICADO
# ==============================================================================


@servidor_required
def servidor_visualizar_meu_perfil(request):
    perfil = _obter_perfil_servidor(request)
    if not perfil:
        messages.error(request, "Acesso negado. Apenas servidores podem acessar esta página.")
        return redirect("login")

    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Você não possui vínculo com nenhuma instituição ativa.")
        return redirect("login")

    resumo = perfil_service.obter_resumo_servidor(instituicao, perfil)
    return render(
        request,
        "serv/meu_perfil.html",
        {
            "instituicao": instituicao,
            "perfil": perfil,
            "usuario": request.user,
            **resumo,
        },
    )


@servidor_required
def servidor_editar_meu_perfil(request):
    perfil = _obter_perfil_servidor(request)
    if not perfil:
        messages.error(request, "Acesso negado. Apenas servidores podem acessar esta página.")
        return redirect("servidor_painel")

    instituicao = _obter_instituicao_ativa(request)
    if not instituicao:
        messages.error(request, "Nenhuma instituição ativa associada à sua sessão.")
        return redirect("servidor_painel")

    if request.method == "POST":
        user_form = ServidorEditarUserForm(
            request.POST,
            request.FILES,
            instance=perfil,
            instituicao=instituicao,
        )
        if user_form.is_valid():
            perfil_salvo = user_form.save()
            perfil_service.atualizar_sessao_perfil(request, perfil_salvo)
            messages.success(request, "Seus dados de perfil foram atualizados com sucesso.")
            return redirect("servidor_visualizar_meu_perfil")

        messages.error(request, "Corrija os erros destacados no formulário antes de salvar.")
    else:
        user_form = ServidorEditarUserForm(instance=perfil, instituicao=instituicao)

    return render(
        request,
        "serv/editar_meu_perfil.html",
        {"perfil": perfil, "instituicao": instituicao, "user_form": user_form},
    )


@servidor_required
def servidor_alterar_senha(request):
    perfil = _obter_perfil_servidor(request)
    if not perfil:
        messages.error(request, "Acesso negado. Apenas servidores podem acessar esta página.")
        return redirect("servidor_painel")

    if request.method == "POST":
        form = ServidorAlterarSenhaForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            perfil_service.concluir_alteracao_senha(usuario=user)
            update_session_auth_hash(request, user)
            messages.success(request, "Sua senha foi alterada com sucesso.")
            return redirect("servidor_visualizar_meu_perfil")

        messages.error(request, "Não foi possível alterar a senha. Verifique os erros abaixo.")
    else:
        form = ServidorAlterarSenhaForm(user=request.user)

    return render(request, "serv/alterar_senha.html", {"perfil": perfil, "form": form})
