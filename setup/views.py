from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import JsonResponse
from findlog.forms.auth import LoginForm, EsqueciSenhaForm
from findlog.forms.contato import ContatoForm
from findlog.utils import (
    _serializar_item_vitrine_publica,
    filtrar_itens_feed,
    gerar_senha_provisoria,
    limpar_rate_limit,
    obter_ip_usuario,
    redirecionar_por_perfil,
    registrar_tentativa_rate_limit,
    verificar_rate_limit,
)
from django.contrib.auth import login, logout
from findlog.models import Perfil, Instituicao, Item, Sala
from django.contrib.auth.decorators import login_required
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.utils import timezone

from django.core.mail import send_mail

from django.conf import settings


def index(request):
    if request.method == "POST":
        form_contato = ContatoForm(request.POST)

        if form_contato.is_valid():
            contato = form_contato.save(commit=False)
            contato.ip_contato = obter_ip_usuario(request)
            contato.save()

            messages.success(request, "Mensagem enviada com sucesso! Agradecemos pelo contato.")
            return redirect("home")

        messages.error(
            request, "Não foi possível enviar a mensagem. Verifique os campos e tente novamente."
        )
    else:
        form_contato = ContatoForm()

    return render(request, "public/index.html", {"form_contato": form_contato})


def login_view(request):
    next_url = (request.GET.get("next") or request.POST.get("next") or "").strip()
    inst_cnpj = (request.GET.get("inst") or request.POST.get("inst") or "").strip()

    if request.user.is_authenticated:
        if not getattr(request.user, "ativo", True) or not request.user.is_active:
            logout(request)
            return render(
                request,
                "403.html",
                {"mensagem": "Sua conta de usuário está desativada no sistema."},
                status=403,
            )
        return redirecionar_por_perfil(request, request.user)

    if request.method == "POST":
        ip_cliente = obter_ip_usuario(request) or "desconhecido"
        email_tentativa = (request.POST.get("email") or "").strip().lower()
        chave_conta = f"{ip_cliente}:{email_tentativa}" if email_tentativa else ""
        limite_login = getattr(settings, "LOGIN_RATE_LIMIT_MAX_ATTEMPTS", 5)
        janela_login = getattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 300)

        if verificar_rate_limit("login_ip", ip_cliente, limite_login) or (
            chave_conta and verificar_rate_limit("login_conta", chave_conta, limite_login)
        ):
            messages.error(
                request,
                "Muitas tentativas de login. Aguarde alguns minutos antes de tentar novamente.",
            )
            return render(
                request,
                "public/login.html",
                {"form": LoginForm(), "next_url": next_url, "inst_cnpj": inst_cnpj},
                status=429,
            )

        form = LoginForm(request.POST)
        if form.is_valid():
            limpar_rate_limit("login_ip", ip_cliente)
            if chave_conta:
                limpar_rate_limit("login_conta", chave_conta)

            usuario = form.user

            # Verificação de Perfil Ativo
            if not usuario.ativo or not usuario.is_active:
                return render(
                    request,
                    "403.html",
                    {
                        "mensagem": "Seu perfil está desativado. Entre em contato com a administração para reativar o acesso."
                    },
                    status=403,
                )

            login(request, usuario)

            # 1. Dados essenciais do usuário na sessão
            request.session["username"] = usuario.username
            request.session["primeiro_nome"] = usuario.primeiro_nome
            request.session["foto_url"] = usuario.foto.url if usuario.foto else None

            messages.success(
                request,
                f"Bem-vindo(a) de volta, {usuario.primeiro_nome or usuario.nome or usuario.username}!",
            )
            if getattr(usuario, "senha_provisoria_expira_em", None):
                messages.warning(
                    request,
                    "Você acessou com uma senha provisória de curta duração. Altere sua senha nas configurações do seu perfil.",
                )

            # 2. Fluxo direto para Superusuário / Administrador (sem vínculo fixo na sessão)
            is_admin = usuario.is_superuser or usuario.tipo == Perfil.TipoUsuario.ADMINISTRADOR
            if is_admin:
                request.session.pop("instituicao_cnpj", None)
                request.session.pop("instituicao_nome", None)
                request.session["total_instituicoes"] = Instituicao.objects.filter(
                    ativo=True
                ).count()
                return redirecionar_por_perfil(request, usuario)

            # 3. Resolução das Instituições para Usuários e Servidores
            instituicoes_disponiveis = usuario.instituicao.filter(ativo=True)
            total_inst = instituicoes_disponiveis.count()
            request.session["total_instituicoes"] = total_inst

            inst_param = (request.GET.get("inst") or request.POST.get("inst") or "").strip()
            if inst_param:
                inst_pre_selecionada = instituicoes_disponiveis.filter(cnpj=inst_param).first()
                if inst_pre_selecionada:
                    request.session["instituicao_cnpj"] = inst_pre_selecionada.cnpj
                    request.session["instituicao_nome"] = inst_pre_selecionada.nome
                    return redirecionar_por_perfil(request, usuario)

            if total_inst > 1:
                # Mais de uma instituição vinculada: escolhe primeiro
                return redirect("selecionar_instituicao")
            elif total_inst == 1:
                # Exatamente uma: fixa na sessão e entra direto
                unica_inst = instituicoes_disponiveis.first()
                request.session["instituicao_cnpj"] = unica_inst.cnpj
                request.session["instituicao_nome"] = unica_inst.nome
                return redirecionar_por_perfil(request, usuario)
            else:
                # Nenhuma instituição vinculada
                request.session["instituicao_cnpj"] = None
                request.session["instituicao_nome"] = None
                return redirecionar_por_perfil(request, usuario)
        else:
            registrar_tentativa_rate_limit("login_ip", ip_cliente, janela_login)
            if chave_conta:
                registrar_tentativa_rate_limit("login_conta", chave_conta, janela_login)
            messages.error(request, "Falha na autenticação. Verifique os dados informados.")
    else:
        form = LoginForm()

    return render(
        request,
        "public/login.html",
        {"form": form, "next_url": next_url, "inst_cnpj": inst_cnpj},
    )


@login_required
def selecionar_instituicao(request):
    usuario = request.user

    if usuario.tipo == Perfil.TipoUsuario.ADMINISTRADOR or usuario.is_superuser:
        instituicoes = Instituicao.objects.filter(ativo=True)
    else:
        instituicoes = usuario.instituicao.filter(ativo=True)

    total_inst = instituicoes.count()
    request.session["total_instituicoes"] = total_inst

    # Se por acaso só tiver 1 instituição, fixa e já redireciona
    if total_inst == 1:
        inst = instituicoes.first()
        request.session["instituicao_cnpj"] = inst.cnpj
        request.session["instituicao_nome"] = inst.nome
        return redirecionar_por_perfil(request, usuario)

    if request.method == "POST":
        cnpj_escolhido = request.POST.get("instituicao_cnpj")
        inst = get_object_or_404(instituicoes, cnpj=cnpj_escolhido)

        request.session["instituicao_cnpj"] = inst.cnpj
        request.session["instituicao_nome"] = inst.nome
        messages.success(request, f"Instituição ativa alterada para: {inst.nome}")

        return redirecionar_por_perfil(request, usuario)

    context = {
        "instituicoes": instituicoes,
        "instituicao_atual": request.session.get("instituicao_cnpj"),
    }
    return render(request, "public/selecionar_instituicao.html", context)


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "Sua sessão foi encerrada com segurança.")
    return redirect("login")


def esqueci_senha_view(request):
    if request.user.is_authenticated:
        return redirect("login")

    if request.method == "POST":
        ip_cliente = obter_ip_usuario(request) or "desconhecido"
        limite_reset = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS", 5)
        janela_reset = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 900)

        if verificar_rate_limit("esqueci_ip", ip_cliente, limite_reset):
            messages.error(
                request,
                "Muitas solicitações de recuperação de senha. Aguarde alguns minutos antes de tentar novamente.",
            )
            return render(
                request,
                "public/esqueci_senha.html",
                {"form": EsqueciSenhaForm()},
                status=429,
            )

        form = EsqueciSenhaForm(request.POST)
        if form.is_valid():
            identificador = form.cleaned_data["identificador"]
            if verificar_rate_limit("esqueci_id", identificador, limite_reset):
                messages.error(
                    request,
                    "Muitas solicitações para esta conta. Aguarde alguns minutos antes de tentar novamente.",
                )
                return render(
                    request,
                    "public/esqueci_senha.html",
                    {"form": form},
                    status=429,
                )

            registrar_tentativa_rate_limit("esqueci_ip", ip_cliente, janela_reset)
            registrar_tentativa_rate_limit("esqueci_id", identificador, janela_reset)

            # Busca por e-mail ou por CPF
            usuario = (
                Perfil.objects.filter(email__iexact=identificador).first()
                or Perfil.objects.filter(cpf=identificador).first()
            )

            # Só processa se o usuário existir e estiver ativo
            if usuario and getattr(usuario, "ativo", True) and usuario.is_active:
                expiracao_minutos = getattr(
                    settings, "PROVISIONAL_PASSWORD_EXPIRATION_MINUTES", 15
                )
                # 1. Gera e grava a senha temporária com expiração curta
                nova_senha = gerar_senha_provisoria()
                usuario.set_password(nova_senha)
                usuario.senha_provisoria_expira_em = timezone.now() + timedelta(
                    minutes=expiracao_minutos
                )
                usuario.save(update_fields=["password", "senha_provisoria_expira_em"])

                # 2. Renderiza o conteúdo do e-mail
                url_login = request.build_absolute_uri(
                    settings.LOGIN_URL if hasattr(settings, "LOGIN_URL") else "/login/"
                )
                contexto_email = {
                    "usuario": usuario,
                    "senha_provisoria": nova_senha,
                    "url_login": url_login,
                    "expiracao_minutos": expiracao_minutos,
                }

                corpo_html = render_to_string("public/senha_provisoria.html", contexto_email)
                corpo_texto = strip_tags(corpo_html)

                # 3. Disparo do e-mail
                try:
                    send_mail(
                        subject="[FindLog] Sua Senha Provisória de Acesso",
                        message=corpo_texto,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[usuario.email],
                        html_message=corpo_html,
                        fail_silently=False,
                    )
                except Exception:
                    messages.error(
                        request,
                        "Houve um problema temporário ao enviar o e-mail. Tente novamente em instantes.",
                    )
                    return render(request, "public/esqueci_senha.html", {"form": form})

            # Resposta genérica contra enumeração de contas
            messages.success(
                request,
                "Se os dados informados estiverem corretos e ativos, uma nova senha provisória foi enviada para o seu e-mail.",
            )
            return redirect("login")
    else:
        form = EsqueciSenhaForm()

    return render(request, "public/esqueci_senha.html", {"form": form})


def vitrine_publica_view(request, slug_instituicao):
    """
    Vitrine pública somente leitura de itens encontrados de uma instituição/campus,
    acessível diretamente via QR Code nos murais dos prédios sem exigir login.
    Oculta dados pessoais de quem encontrou ou cadastrou o item e protege itens LGPD.
    """
    instituicao = get_object_or_404(Instituicao, slug=slug_instituicao, ativo=True)

    base_qs = Item.objects.filter(
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    ).select_related("categoria", "local", "instituicao")

    predio_filtro = request.GET.get("predio", "").strip()
    termo_busca = request.GET.get("q", "").strip()
    categoria_filtro = request.GET.get("categoria", "").strip()
    ordem = request.GET.get("ordem", "recent").strip()

    itens_qs = filtrar_itens_feed(
        base_qs,
        termo_busca=termo_busca,
        categoria_filtro=categoria_filtro,
        ordem=ordem,
        predio_filtro=predio_filtro,
    )

    paginator = Paginator(itens_qs, 12)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    if request.GET.get("format") == "json":
        return JsonResponse(
            {
                "itens": [_serializar_item_vitrine_publica(item) for item in page_obj],
                "has_next": page_obj.has_next(),
                "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
                "total_itens": paginator.count,
            }
        )

    predios_disponiveis = list(
        Sala.objects.filter(instituicao=instituicao, ativa=True)
        .exclude(predio="")
        .values_list("predio", flat=True)
        .distinct()
        .order_by("predio")
    )

    categorias_resumo = (
        base_qs.values("categoria__nome")
        .annotate(total=Count("pk"))
        .order_by("categoria__nome")
    )
    categorias_disponiveis = [
        {"nome": row["categoria__nome"] or "Sem categoria", "total": row["total"]}
        for row in categorias_resumo
    ]

    contexto = {
        "instituicao": instituicao,
        "itens": page_obj,
        "total_itens": paginator.count,
        "has_next": page_obj.has_next(),
        "next_page": page_obj.next_page_number() if page_obj.has_next() else "",
        "predio_filtro": predio_filtro,
        "termo_busca": termo_busca,
        "categoria_filtro": categoria_filtro,
        "ordem": ordem,
        "predios_disponiveis": predios_disponiveis,
        "categorias_disponiveis": categorias_disponiveis,
        "token_convite": instituicao.token_convite,
    }
    return render(request, "public/vitrine.html", contexto)
