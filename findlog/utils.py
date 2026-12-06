import os
import re
import string
import random
import secrets
import unicodedata
import base64
from io import BytesIO
import qrcode
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.text import slugify
from django.shortcuts import redirect
from django.http import Http404
from django.contrib import messages
from django.core.paginator import Paginator
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.timesince import timesince
from django.db.models import Q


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
    Lança ValidationError caso seja inválido.
    """
    if not valor:
        return

    cnpj = apenas_digitos(valor)

    if len(cnpj) != 14:
        raise ValidationError("CNPJ inválido: deve conter 14 dígitos.")

    # Bloqueia sequências inválidas de dígitos iguais (ex: 11.111.111/1111-11)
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

    # Verifica tamanho exato e rejeita sequências repetidas (ex: 111.111.111-11)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        raise ValidationError(
            "CPF inválido: certifique-se de que possui 11 dígitos válidos."
        )

    # Validação do primeiro dígito verificador
    soma_1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    resto_1 = (soma_1 * 10) % 11
    digito_1 = 0 if resto_1 == 10 else resto_1

    if int(cpf[9]) != digito_1:
        raise ValidationError("CPF inválido: dígito verificador incorreto.")

    # Validação do segundo dígito verificador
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
    from .models import Perfil

    """
    Encaminha o usuário para o painel correspondente ao seu perfil,
    respeitando o parâmetro ?next= apenas se pertencer ao mesmo host.
    """
    next_url = request.GET.get("next") or request.POST.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    # 1. Superusuário vai direto para o Dashboard Admin
    if usuario.is_superuser:
        return redirect("dashboard_admin")

    # 2. Administrador comum vai para a dashboard personalizada
    if usuario.tipo == Perfil.TipoUsuario.ADMINISTRADOR:
        return redirect("dashboard_admin")
    elif usuario.tipo == Perfil.TipoUsuario.SERVIDOR:
        return redirect("servidor_painel")

    return redirect("usuario_feed")


def _obter_instituicao_do_servidor(request):
    """
    Função auxiliar para recuperar a instituição do servidor autenticado.
    Ajuste de acordo com o relacionamento do seu User (ex: request.user.servidor.instituicao).
    """
    try:
        return request.user.servidor.instituicao
    except AttributeError:
        return getattr(request.user, "instituicao", None)


def gerar_senha_provisoria(tamanho=10):
    """Gera uma senha segura com letras maiúsculas, minúsculas e dígitos."""
    caracteres = string.ascii_letters + string.digits + "@#$%"
    return "".join(secrets.choice(caracteres) for _ in range(tamanho))


def _obter_instituicao_por_token(token):
    from .models import Instituicao

    """Decodifica e valida o token assinado da instituição."""
    # Se quiser que o link expire em 30 dias, passe: max_age=60 * 60 * 24 * 30
    instituicao = Instituicao.obter_por_token(token, max_age=None)
    if not instituicao:
        raise Http404("Link de convite inválido ou expirado.")
    return instituicao


def gerar_qrcode_base64(texto, fill_color="#0B2347", back_color="#FFFFFF"):
    """
    Gera uma imagem PNG de QR Code codificada em Base64 (Data URI)
    pronta para ser renderizada em tags <img src="..."> e baixada.
    """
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
    Retorna para a URL informada em POST['next'] ou HTTP_REFERER,
    desde que pertença ao mesmo host. Caso contrário, vai para o fallback.
    """
    destino = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if destino and url_has_allowed_host_and_scheme(
        url=destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect(fallback, **fallback_kwargs)


def _serializar_item_feed(item):
    """Serializa um Item para carregamento incremental (scroll infinito) no feed."""
    dados_sensiveis = bool(getattr(item, "contem_dados_sensiveis", False))
    foto_url = "" if dados_sensiveis else (item.foto.url if item.foto else "")
    thumb_url = (
        ""
        if dados_sensiveis
        else (
            item.thumbnail.url
            if getattr(item, "thumbnail", None)
            else (item.foto.url if item.foto else "")
        )
    )
    data_ref = getattr(item, "data_hora_encontrado", None) or item.data_registro
    return {
        "uuid": str(item.uuid),
        "codigo": item.codigo or str(item.uuid)[:8],
        "nome": item.titulo_publico if dados_sensiveis else (item.nome or "Item sem identificação"),
        "descricao": item.descricao_publica if dados_sensiveis else (item.descricao or ""),
        "contem_dados_sensiveis": dados_sensiveis,
        "status": item.status,
        "status_label": item.get_status_display(),
        "categoria": item.categoria.nome if item.categoria else "Sem categoria",
        "local": item.local.nome if item.local else "Local não informado",
        "predio": item.local.predio if item.local else "",
        "local_guardado": item.local_guardado.nome if item.local_guardado else "",
        "marca_ou_modelo": "" if dados_sensiveis else (item.marca_ou_modelo or ""),
        "cor": "" if dados_sensiveis else (item.cor or ""),
        "material": "" if dados_sensiveis else (item.material or ""),
        "tamanho": "" if dados_sensiveis else (item.tamanho or ""),
        "foto_url": foto_url,
        "thumbnail_url": thumb_url,
        "data_registro_fmt": data_ref.strftime("%d/%m/%Y"),
        "tempo_atras": f"{timesince(data_ref)} atrás",
        "timestamp": int(data_ref.timestamp()),
        "instituicao_nome": item.instituicao.nome,
        "instituicao_cnpj": item.instituicao.cnpj,
    }


def _serializar_item_vitrine_publica(item):
    """
    Serializa um Item para a vitrine pública somente leitura via QR Code.
    Omite dados pessoais de quem encontrou/cadastrou/guarda o item e aplica
    proteção LGPD quando `contem_dados_sensiveis=True`.
    """
    dados_sensiveis = bool(getattr(item, "contem_dados_sensiveis", False))
    thumb_url = (
        ""
        if dados_sensiveis
        else (
            item.thumbnail.url
            if getattr(item, "thumbnail", None)
            else (item.foto.url if item.foto else "")
        )
    )
    data_ref = getattr(item, "data_hora_encontrado", None) or item.data_registro
    return {
        "uuid": str(item.uuid),
        "codigo": item.codigo or str(item.uuid)[:8],
        "nome": item.titulo_publico,
        "descricao": item.descricao_publica,
        "contem_dados_sensiveis": dados_sensiveis,
        "categoria": item.categoria.nome if item.categoria else "Sem categoria",
        "local": item.local.nome if item.local else "Local não informado",
        "predio": item.local.predio if item.local else "",
        "marca_ou_modelo": "" if dados_sensiveis else (item.marca_ou_modelo or ""),
        "cor": "" if dados_sensiveis else (item.cor or ""),
        "material": "" if dados_sensiveis else (item.material or ""),
        "tamanho": "" if dados_sensiveis else (item.tamanho or ""),
        "thumbnail_url": thumb_url,
        "data_encontrado_fmt": data_ref.strftime("%d/%m/%Y %H:%M"),
        "tempo_atras": f"{timesince(data_ref)} atrás",
        "instituicao_nome": item.instituicao.nome,
    }


# Constantes centralizadas para evitar repetição de listas de status



def obter_instituicao_ativa(request, usuario=None):
    """
    Retorna a instituição ativa vinculada ao usuário com base no CNPJ
    salvo na sessão, fazendo fallback para a primeira instituição ativa.
    """
    user = usuario or request.user
    cnpj_sessao = request.session.get("instituicao_cnpj")
    instituicao = None

    if cnpj_sessao:
        instituicao = user.instituicao.filter(cnpj=cnpj_sessao, ativo=True).first()

    if not instituicao:
        instituicao = user.instituicao.filter(ativo=True).first()

    return instituicao


def filtrar_itens_feed(
    queryset,
    termo_busca="",
    categoria_filtro="",
    codigos_salvos="",
    ordem="recent",
    predio_filtro="",
):
    """
    Aplica filtros de pesquisa textual, categoria, prédio, códigos salvos e ordenação
    ao queryset de itens do feed/vitrine.
    """
    if termo_busca:
        queryset = queryset.filter(
            Q(nome__icontains=termo_busca)
            | Q(codigo__icontains=termo_busca)
            | Q(categoria__nome__icontains=termo_busca)
            | Q(local__nome__icontains=termo_busca)
            | Q(local__predio__icontains=termo_busca)
            | Q(marca_ou_modelo__icontains=termo_busca)
            | Q(cor__icontains=termo_busca)
            | Q(material__icontains=termo_busca)
            | Q(descricao__icontains=termo_busca)
        )

    if predio_filtro:
        queryset = queryset.filter(
            Q(local__predio__iexact=predio_filtro)
            | Q(local__predio__iexact=f"Bloco {predio_filtro}")
            | Q(local__predio__iexact=f"Prédio {predio_filtro}")
            | Q(local__predio__iexact=f"Predio {predio_filtro}")
            | Q(local__predio__iendswith=f" {predio_filtro}")
        )

    if categoria_filtro:
        if categoria_filtro == "Sem categoria":
            queryset = queryset.filter(categoria__isnull=True)
        else:
            queryset = queryset.filter(categoria__nome=categoria_filtro)

    if codigos_salvos:
        lista_codigos = [c.strip() for c in codigos_salvos.split(",") if c.strip()]
        queryset = queryset.filter(codigo__in=lista_codigos)

    return queryset.order_by("data_registro" if ordem == "old" else "-data_registro")



def atualizar_sessao_perfil(request, usuario):
    """
    Sincroniza na sessão os dados exibidos no cabeçalho/sidebar após edição do perfil.
    """
    if usuario.nome:
        request.session["primeiro_nome"] = usuario.nome.split()[0]

    if usuario.foto:
        request.session["foto_url"] = usuario.foto.url
    else:
        request.session.pop("foto_url", None)


def extrair_mensagem_validacao(exc, fallback="Não foi possível concluir a operação."):
    """
    Extrai a primeira mensagem de um ValidationError de forma segura.
    """
    return exc.messages[0] if getattr(exc, "messages", None) else fallback


# ==============================================================================
# SEGURANÇA: UPLOAD DE IMAGENS (PILLOW + EXIF STRIP + WEBP + THUMBNAIL)
# ==============================================================================

EXTENSOES_IMAGEM_PERMITIDAS = {".jpg", ".jpeg", ".png", ".webp"}
FORMATOS_IMAGEM_PERMITIDOS = {"JPEG", "PNG", "WEBP"}
TAMANHO_MAXIMO_IMAGEM_BYTES = 5 * 1024 * 1024  # 5 MB


def validar_imagem_upload(arquivo):
    """
    Valida extensão, tamanho máximo e assinatura real da imagem com Pillow.
    Lança ValidationError se o arquivo for inválido ou potencialmente malicioso.
    """
    if not arquivo:
        return

    nome_arquivo = getattr(arquivo, "name", "") or ""
    extensao = os.path.splitext(nome_arquivo)[1].lower()
    if extensao not in EXTENSOES_IMAGEM_PERMITIDAS:
        raise ValidationError(
            "Formato de arquivo não permitido. Envie uma imagem JPG, JPEG, PNG ou WEBP."
        )

    tamanho = getattr(arquivo, "size", None)
    if tamanho is not None and tamanho > TAMANHO_MAXIMO_IMAGEM_BYTES:
        raise ValidationError("A imagem não pode ultrapassar 5 MB.")

    try:
        posicao_inicial = arquivo.tell() if hasattr(arquivo, "tell") else None
    except Exception:
        posicao_inicial = None

    try:
        if hasattr(arquivo, "seek"):
            arquivo.seek(0)
        with Image.open(arquivo) as img:
            img.verify()
        if hasattr(arquivo, "seek"):
            arquivo.seek(0)
        with Image.open(arquivo) as img:
            img.load()
            formato = (img.format or "").upper()
            largura, altura = img.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValidationError(
            "O arquivo enviado não é uma imagem válida ou está corrompido."
        ) from exc
    finally:
        if hasattr(arquivo, "seek"):
            try:
                arquivo.seek(posicao_inicial if posicao_inicial is not None else 0)
            except Exception:
                pass

    if formato not in FORMATOS_IMAGEM_PERMITIDOS:
        raise ValidationError(
            "Tipo real de imagem não suportado. Utilize apenas arquivos JPG, PNG ou WEBP."
        )

    if largura <= 0 or altura <= 0:
        raise ValidationError("A imagem possui dimensões inválidas.")


def _remover_exif_imagem(img: Image.Image) -> Image.Image:
    """
    Corrige a orientação via EXIF antes de descartar todos os metadados
    (GPS, câmera, ICC/EXIF) criando uma cópia limpa apenas dos pixels.
    """
    img_corrigida = ImageOps.exif_transpose(img)
    tem_alpha = img_corrigida.mode in ("RGBA", "LA") or (
        img_corrigida.mode == "P" and "transparency" in img_corrigida.info
    )
    modo_destino = "RGBA" if tem_alpha else "RGB"
    img_convertida = img_corrigida.convert(modo_destino)

    img_limpa = Image.new(modo_destino, img_convertida.size)
    img_limpa.putdata(list(img_convertida.getdata()))
    return img_limpa


def processar_imagem_item_webp(
    arquivo,
    nome_base="item",
    max_size=(1280, 1280),
    thumb_size=(400, 400),
    ofuscar_thumbnail=False,
):
    """
    Remove metadados EXIF, redimensiona e gera:
      - imagem principal otimizada em .webp
      - thumbnail leve em .webp para exibição no feed (com blur pesado quando LGPD ativo)
    Retorna a tupla (ContentFile_principal, ContentFile_thumbnail).
    """
    if hasattr(arquivo, "seek"):
        arquivo.seek(0)

    with Image.open(arquivo) as img_original:
        img_limpa = _remover_exif_imagem(img_original)

    stem = os.path.splitext(os.path.basename(str(nome_base or "item")))[0] or "item"

    # Imagem principal otimizada
    img_principal = img_limpa.copy()
    img_principal.thumbnail(max_size, Image.Resampling.LANCZOS)
    buffer_principal = BytesIO()
    img_principal.save(buffer_principal, format="WEBP", quality=82, method=4)
    conteudo_principal = ContentFile(buffer_principal.getvalue(), name=f"{stem}.webp")

    # Thumbnail leve para o feed mobile (aplica blur pesado em itens com dados sensíveis)
    img_thumb = img_limpa.copy()
    img_thumb.thumbnail(thumb_size, Image.Resampling.LANCZOS)
    if ofuscar_thumbnail:
        img_thumb = img_thumb.filter(ImageFilter.GaussianBlur(radius=30))
    buffer_thumb = BytesIO()
    img_thumb.save(buffer_thumb, format="WEBP", quality=75, method=4)
    conteudo_thumb = ContentFile(buffer_thumb.getvalue(), name=f"{stem}_thumb.webp")

    return conteudo_principal, conteudo_thumb


# ==============================================================================
# SEGURANÇA: RATE LIMITING EM CACHE PARA AUTENTICAÇÃO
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
