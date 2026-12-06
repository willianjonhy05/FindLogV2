import os
from datetime import timedelta
from io import BytesIO

from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.timesince import timesince

from ..utils.anonimizacao_imagem import anonimizar_numeros_imagem


EXTENSOES_IMAGEM_PERMITIDAS = {".jpg", ".jpeg", ".png", ".webp"}
FORMATOS_IMAGEM_PERMITIDOS = {"JPEG", "PNG", "WEBP"}
TAMANHO_MAXIMO_IMAGEM_BYTES = 5 * 1024 * 1024  # 5 MB


# ==============================================================================
# PROCESSAMENTO DE IMAGEM, EXIF E LGPD
# ==============================================================================


def validar_imagem_upload(arquivo):
    """
    Valida extensão, tamanho máximo e assinatura real da imagem com Pillow.
    Lança ValidationError se o arquivo for inválido ou corrompido.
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


def remover_exif_imagem(img: Image.Image) -> Image.Image:
    """
    Corrige a orientação via EXIF antes de descartar todos os metadados
    (GPS, câmera, EXIF) criando uma cópia limpa apenas dos pixels.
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
    anonimizar_numeros=False,
):
    """
    Remove metadados EXIF, redimensiona e gera:
      - imagem principal otimizada em .webp
      - thumbnail leve em .webp para exibição no feed (com blur pesado quando LGPD ativo)
    """
    if hasattr(arquivo, "seek"):
        arquivo.seek(0)

    with Image.open(arquivo) as img_original:
        img_limpa = remover_exif_imagem(img_original)

    if anonimizar_numeros:
        img_limpa = anonimizar_numeros_imagem(img_limpa)

    stem = os.path.splitext(os.path.basename(str(nome_base or "item")))[0] or "item"

    img_principal = img_limpa.copy()
    img_principal.thumbnail(max_size, Image.Resampling.LANCZOS)
    buffer_principal = BytesIO()
    img_principal.save(buffer_principal, format="WEBP", quality=82, method=4)
    conteudo_principal = ContentFile(buffer_principal.getvalue(), name=f"{stem}.webp")

    img_thumb = img_limpa.copy()
    img_thumb.thumbnail(thumb_size, Image.Resampling.LANCZOS)
    if ofuscar_thumbnail:
        img_thumb = img_thumb.filter(ImageFilter.GaussianBlur(radius=30))
    buffer_thumb = BytesIO()
    img_thumb.save(buffer_thumb, format="WEBP", quality=75, method=4)
    conteudo_thumb = ContentFile(buffer_thumb.getvalue(), name=f"{stem}_thumb.webp")

    return conteudo_principal, conteudo_thumb


# ==============================================================================
# FILTROS, VITRINE PÚBLICA, FEED E SERIALIZAÇÃO
# ==============================================================================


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


def serializar_item_feed(item):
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


def serializar_item_vitrine_publica(item):
    """
    Serializa um Item para a vitrine pública somente leitura via QR Code.
    Omite dados pessoais e aplica proteção LGPD quando `contem_dados_sensiveis=True`.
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


def listar_itens_unidade(
    instituicao,
    *,
    termo_busca="",
    categoria_id="",
    status_filtro="",
    usuario_registro=None,
    apenas_meus_itens=False,
    sala=None,
    categoria=None,
):
    """Retorna o QuerySet de itens de uma instituição aplicando os filtros operacionais."""
    from ..models import Item

    itens_qs = (
        Item.objects.filter(instituicao=instituicao)
        .select_related("categoria", "local", "local_guardado", "usuario_registro")
        .order_by("-data_registro")
    )

    if sala is not None:
        itens_qs = itens_qs.filter(Q(local=sala) | Q(local_guardado=sala))

    if categoria is not None:
        itens_qs = itens_qs.filter(categoria=categoria)

    if termo_busca:
        itens_qs = itens_qs.filter(
            Q(nome__icontains=termo_busca)
            | Q(codigo__icontains=termo_busca)
            | Q(descricao__icontains=termo_busca)
            | Q(marca_ou_modelo__icontains=termo_busca)
            | Q(cor__icontains=termo_busca)
        )

    if categoria_id:
        itens_qs = itens_qs.filter(categoria_id=categoria_id)

    if status_filtro and str(status_filtro).isdigit():
        itens_qs = itens_qs.filter(status=int(status_filtro))

    if apenas_meus_itens and usuario_registro is not None:
        itens_qs = itens_qs.filter(usuario_registro=usuario_registro)

    return itens_qs


def listar_itens_admin(*, termo_busca="", status_filtro=""):
    """Retorna o QuerySet de itens para gestão administrativa global."""
    from ..models import Item

    itens_qs = Item.objects.select_related("categoria", "instituicao", "local").order_by(
        "-data_registro"
    )

    if termo_busca:
        itens_qs = itens_qs.filter(
            Q(nome__icontains=termo_busca)
            | Q(codigo__iexact=termo_busca)
            | Q(marca_ou_modelo__icontains=termo_busca)
            | Q(descricao__icontains=termo_busca)
            | Q(cor__icontains=termo_busca)
        )

    if status_filtro and str(status_filtro).isdigit():
        itens_qs = itens_qs.filter(status=int(status_filtro))

    return itens_qs


def obter_vitrine_publica(
    instituicao,
    *,
    termo_busca="",
    categoria_filtro="",
    ordem="recent",
    predio_filtro="",
    pagina=1,
    por_pagina=12,
):
    """Monta os dados paginados, prédios e categorias disponíveis para a vitrine pública."""
    from ..models import Item, Sala

    base_qs = Item.objects.filter(
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    ).select_related("categoria", "local", "instituicao")

    itens_qs = filtrar_itens_feed(
        base_qs,
        termo_busca=termo_busca,
        categoria_filtro=categoria_filtro,
        ordem=ordem,
        predio_filtro=predio_filtro,
    )

    paginator = Paginator(itens_qs, por_pagina)
    page_obj = paginator.get_page(pagina)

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

    return {
        "page_obj": page_obj,
        "total_itens": paginator.count,
        "predios_disponiveis": predios_disponiveis,
        "categorias_disponiveis": categorias_disponiveis,
    }


def obter_feed_usuario(
    instituicao,
    *,
    termo_busca="",
    categoria_filtro="",
    codigos_salvos="",
    ordem="recent",
    pagina=1,
    por_pagina=12,
):
    """Retorna os itens paginados e categorias para o feed do usuário autenticado."""
    from ..models import Item

    base_qs = Item.objects.filter(
        instituicao=instituicao,
        status=Item.StatusItem.ENCONTRADO,
    ).select_related("categoria", "local", "local_guardado", "instituicao")

    itens_qs = filtrar_itens_feed(
        base_qs,
        termo_busca=termo_busca,
        categoria_filtro=categoria_filtro,
        codigos_salvos=codigos_salvos,
        ordem=ordem,
    )

    paginator = Paginator(itens_qs, por_pagina)
    page_obj = paginator.get_page(pagina)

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

    return {
        "page_obj": page_obj,
        "total_itens": paginator.count,
        "categorias_disponiveis": categorias_disponiveis,
    }


# ==============================================================================
# CRIAÇÃO, CUSTÓDIA, EXCLUSÃO E ARQUIVAMENTO DE ITENS
# ==============================================================================


@transaction.atomic
def cadastrar_item_servidor(*, item, instituicao, usuario):
    """
    Persiste um novo item encontrado na instituição, define o servidor de guarda
    padrão e registra o evento inicial imutável na cadeia de custódia.
    """
    from ..models import HistoricoMovimentacaoItem, Perfil

    item.instituicao = instituicao
    item.usuario_registro = usuario
    if not item.servidor_guarda and getattr(usuario, "tipo", None) == Perfil.TipoUsuario.SERVIDOR:
        item.servidor_guarda = usuario
    item.save()

    local_destino = item.local_guardado or item.local
    partes_obs = ["Item cadastrado no sistema."]
    if item.local:
        partes_obs.append(f"Encontrado em: {item.local.nome} (Prédio {item.local.predio}).")
    if item.local_guardado:
        partes_obs.append(f"Guardado em: {item.local_guardado.nome}.")
    if item.servidor_guarda:
        partes_obs.append(
            f"Guarda atribuída a: {item.servidor_guarda.nome or item.servidor_guarda.username}."
        )

    item.registrar_movimentacao(
        tipo_evento=HistoricoMovimentacaoItem.TipoEvento.CADASTRO,
        autor=usuario,
        local_origem=item.local,
        local_destino=local_destino,
        servidor_responsavel=item.servidor_guarda,
        status_novo=item.status,
        observacao=" ".join(partes_obs),
    )
    return item


@transaction.atomic
def atualizar_item_com_custodia(
    *,
    item,
    autor,
    local_guardado_anterior,
    servidor_guarda_anterior,
    status_anterior,
    modo_admin=False,
):
    """
    Salva as alterações em um item existente e registra automaticamente no log
    de custódia a transferência de guarda, mudança de status ou edição simples.
    """
    from ..models import HistoricoMovimentacaoItem

    item.save()
    mudou_guarda = (
        item.local_guardado != local_guardado_anterior
        or item.servidor_guarda != servidor_guarda_anterior
    )
    mudou_status = item.status != status_anterior

    if modo_admin:
        tipo_evt = (
            HistoricoMovimentacaoItem.TipoEvento.TRANSFERENCIA_GUARDA
            if mudou_guarda
            else (
                HistoricoMovimentacaoItem.TipoEvento.MUDANCA_STATUS
                if mudou_status
                else HistoricoMovimentacaoItem.TipoEvento.EDICAO
            )
        )
        item.registrar_movimentacao(
            tipo_evento=tipo_evt,
            autor=autor,
            local_origem=local_guardado_anterior,
            local_destino=item.local_guardado,
            servidor_responsavel=item.servidor_guarda,
            status_anterior=status_anterior,
            status_novo=item.status,
            observacao="Atualização administrativa do item.",
        )
        return item

    if mudou_guarda:
        obs_guarda = []
        if item.local_guardado != local_guardado_anterior:
            origem_nome = local_guardado_anterior.nome if local_guardado_anterior else "não informado"
            destino_nome = item.local_guardado.nome if item.local_guardado else "não informado"
            obs_guarda.append(
                f"Local de guarda alterado de '{origem_nome}' para '{destino_nome}'."
            )
        if item.servidor_guarda != servidor_guarda_anterior:
            serv_novo = (
                item.servidor_guarda.nome or item.servidor_guarda.username
                if item.servidor_guarda
                else "não atribuído"
            )
            obs_guarda.append(f"Responsável pela guarda atualizado para: {serv_novo}.")

        item.registrar_movimentacao(
            tipo_evento=HistoricoMovimentacaoItem.TipoEvento.TRANSFERENCIA_GUARDA,
            autor=autor,
            local_origem=local_guardado_anterior,
            local_destino=item.local_guardado,
            servidor_responsavel=item.servidor_guarda,
            status_anterior=status_anterior,
            status_novo=item.status,
            observacao=" ".join(obs_guarda),
        )
    elif mudou_status:
        item.registrar_movimentacao(
            tipo_evento=HistoricoMovimentacaoItem.TipoEvento.MUDANCA_STATUS,
            autor=autor,
            local_destino=item.local_guardado,
            servidor_responsavel=item.servidor_guarda,
            status_anterior=status_anterior,
            status_novo=item.status,
            observacao=f"Status atualizado para {item.get_status_display()}.",
        )
    else:
        item.registrar_movimentacao(
            tipo_evento=HistoricoMovimentacaoItem.TipoEvento.EDICAO,
            autor=autor,
            local_destino=item.local_guardado,
            servidor_responsavel=item.servidor_guarda,
            status_anterior=status_anterior,
            status_novo=item.status,
            observacao="Dados cadastrais do item atualizados.",
        )

    return item


@transaction.atomic
def excluir_item_servidor(*, item):
    """Remove um item que ainda não foi devolvido ao proprietário."""
    from ..models import Item

    if item.status == Item.StatusItem.DEVOLVIDO:
        raise ValidationError("Não é possível apagar um item que já foi devolvido.")

    nome_item = item.nome or item.codigo
    item.delete()
    return nome_item


def arquivar_itens_expirados(*, dias_override=None, dry_run=False):
    """
    Marca como ARQUIVADO itens encontrados sem reivindicação ativa após o prazo
    configurado por instituição e grava o evento na cadeia de custódia.
    Retorna lista de dicionários descritivos dos itens processados.
    """
    from ..models import HistoricoMovimentacaoItem, Instituicao, Item, Reivindicacao

    agora = timezone.now()
    resultados = []

    status_reiv_ativas = [
        Reivindicacao.StatusReivindicacao.PENDENTE,
        Reivindicacao.StatusReivindicacao.EM_ANALISE,
        Reivindicacao.StatusReivindicacao.APROVADA,
    ]

    for inst in Instituicao.objects.all().order_by("nome"):
        prazo = dias_override if dias_override is not None else inst.prazo_arquivamento_dias
        data_limite = agora - timedelta(days=prazo)

        itens_expirados = (
            Item.objects.filter(
                instituicao=inst,
                status=Item.StatusItem.ENCONTRADO,
                data_hora_encontrado__lt=data_limite,
            )
            .exclude(reivindicacoes__status__in=status_reiv_ativas)
            .distinct()
        )

        for item in itens_expirados:
            if not dry_run:
                with transaction.atomic():
                    status_anterior = item.status
                    item.status = Item.StatusItem.ARQUIVADO
                    item.save(update_fields=["status"])
                    item.registrar_movimentacao(
                        tipo_evento=HistoricoMovimentacaoItem.TipoEvento.ARQUIVAMENTO,
                        autor=None,
                        local_destino=item.local_guardado,
                        servidor_responsavel=item.servidor_guarda,
                        status_anterior=status_anterior,
                        status_novo=Item.StatusItem.ARQUIVADO,
                        observacao=(
                            f"Item arquivado automaticamente após {prazo} dias sem reivindicação."
                        ),
                    )
            resultados.append(
                {
                    "item": item,
                    "instituicao": inst,
                    "prazo": prazo,
                }
            )

    return resultados
