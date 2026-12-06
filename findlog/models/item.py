from django.db import models
from django.utils import timezone
from ..utils import (
    gerar_codigo_aleatorio,
    processar_imagem_item_webp,
    validar_imagem_upload,
)
from .instituicao import Instituicao
from .sala import Sala
from .categoria import Categoria
from .perfil import Perfil

import base64
from io import BytesIO
import qrcode

import uuid

class Item(models.Model):
    class StatusItem(models.IntegerChoices):
        PERDIDO = 1, "Perdido"
        ENCONTRADO = 2, "Encontrado"
        DEVOLVIDO = 3, "Devolvido"
        OUTRO = 4, "Outro"
        ARQUIVADO = 5, "Arquivado"

    uuid = models.UUIDField("UUID", default=uuid.uuid4, editable=False, unique=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.SET_NULL, blank=True, null=True, verbose_name="Categoria")
    instituicao = models.ForeignKey(Instituicao, verbose_name="Instituição onde foi encontrado", on_delete=models.CASCADE)
    nome = models.CharField("Nome do item", max_length=100, blank=True, null=True)
    usuario_registro = models.ForeignKey(
        Perfil,
        on_delete=models.SET_NULL,
        related_name='itens_registrados',
        verbose_name="Usuário responsável",
        blank=True,
        null=True
    )
    servidor_guarda = models.ForeignKey(
        Perfil,
        on_delete=models.SET_NULL,
        related_name='itens_sob_guarda',
        verbose_name="Servidor responsável pela guarda atual",
        blank=True,
        null=True,
    )
    dono = models.ForeignKey(
        Perfil,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='itens_recuperados',
        verbose_name="Dono do item"
    )
    tamanho = models.CharField("Tamanho do item", max_length=20, blank=True, null=True)
    cor = models.CharField("Cor do item", max_length=20, blank=True, null=True)
    material = models.CharField("Material do item", max_length=50, blank=True, null=True)
    codigo = models.CharField("Código do item", max_length=10, unique=True, blank=True)
    marca_ou_modelo = models.CharField("Marca ou modelo do item", max_length=50, blank=True, null=True)
    local = models.ForeignKey(Sala, on_delete=models.SET_NULL, blank=True, null=True, verbose_name="Local que foi encontrado")
    local_guardado = models.ForeignKey(Sala, on_delete=models.SET_NULL, blank=True, null=True, related_name="itens_guardados", verbose_name="Local guardado")
    data_hora_encontrado = models.DateTimeField(
        "Data e hora em que foi encontrado",
        default=timezone.now,
    )
    criado_em = models.DateTimeField("Criado em (sistema)", auto_now_add=True)
    data_registro = models.DateTimeField("Data de registro", auto_now_add=True)
    data_devolucao = models.DateTimeField("Data de devolução", blank=True, null=True)
    foto = models.ImageField(
        "Foto do item",
        upload_to="itens/fotos/",
        blank=True,
        null=True,
        validators=[validar_imagem_upload],
    )
    thumbnail = models.ImageField(
        "Thumbnail do item",
        upload_to="itens/thumbnails/",
        blank=True,
        null=True,
    )
    contem_dados_sensiveis = models.BooleanField(
        "Contém dados pessoais sensíveis (LGPD)?",
        default=False,
        help_text="Marque para documentos pessoais (RG, CPF, CNH), cartões bancários ou crachás.",
    )
    descricao = models.TextField("Descrição do item", blank=True, null=True)
    status = models.PositiveSmallIntegerField("Status", choices=StatusItem.choices, default=StatusItem.PERDIDO)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._foto_original_name = self.foto.name if self.foto else None
        self._dados_sensiveis_original = self.contem_dados_sensiveis

    def save(self, *args, **kwargs):
        if not self.codigo:
            codigo = gerar_codigo_aleatorio(tamanho=8)
            while Item.objects.filter(codigo=codigo).exists():
                codigo = gerar_codigo_aleatorio(tamanho=8)
            self.codigo = codigo

        update_fields = kwargs.get("update_fields")
        deve_processar_foto = (
            update_fields is None
            or "foto" in update_fields
            or "contem_dados_sensiveis" in update_fields
        )

        if deve_processar_foto:
            if self.foto:
                foto_alterada = (
                    getattr(self.foto, "_committed", True) is False
                    or self.foto.name != self._foto_original_name
                    or self.contem_dados_sensiveis != self._dados_sensiveis_original
                    or not str(self.foto.name).lower().endswith(".webp")
                    or not self.thumbnail
                )
                if foto_alterada:
                    if getattr(self.foto, "_committed", True) is False:
                        validar_imagem_upload(self.foto)
                    foto_webp, thumb_webp = processar_imagem_item_webp(
                        self.foto,
                        nome_base=str(self.uuid),
                        ofuscar_thumbnail=self.contem_dados_sensiveis,
                        anonimizar_numeros=self.contem_dados_sensiveis,
                    )
                    self.foto.save(foto_webp.name, foto_webp, save=False)
                    self.thumbnail.save(thumb_webp.name, thumb_webp, save=False)
                    if update_fields is not None:
                        campos = set(update_fields)
                        campos.add("foto")
                        campos.add("thumbnail")
                        kwargs["update_fields"] = list(campos)
            elif self.thumbnail:
                self.thumbnail = None
                if update_fields is not None:
                    campos = set(update_fields)
                    campos.add("thumbnail")
                    kwargs["update_fields"] = list(campos)

        super().save(*args, **kwargs)
        self._foto_original_name = self.foto.name if self.foto else None
        self._dados_sensiveis_original = self.contem_dados_sensiveis

    @property
    def titulo_publico(self):
        if self.contem_dados_sensiveis:
            if self.categoria:
                return f"{self.categoria.nome} (Documento / Item com dados sensíveis)"
            return "Documento / Cartão com dados sensíveis"
        return self.nome or "Item sem identificação"

    @property
    def descricao_publica(self):
        if self.contem_dados_sensiveis:
            local_ref = (
                f"Prédio {self.local.predio} ({self.local.nome})"
                if self.local
                else "nas dependências da instituição"
            )
            return (
                f"Objeto contendo dados pessoais sensíveis encontrado {local_ref}. "
                "Por conformidade com a LGPD, a fotografia e os dados detalhados ficam ocultos; "
                "solicite a reivindicação apresentando documento oficial para conferência."
            )
        return self.descricao or ""

    def registrar_movimentacao(
        self,
        tipo_evento,
        autor=None,
        observacao="",
        local_origem=None,
        local_destino=None,
        servidor_responsavel=None,
        status_anterior=None,
        status_novo=None,
    ):
        from .historico import HistoricoMovimentacaoItem

        return HistoricoMovimentacaoItem.objects.create(
            item=self,
            tipo_evento=tipo_evento,
            autor=autor,
            local_origem=local_origem,
            local_destino=local_destino,
            servidor_responsavel=servidor_responsavel,
            status_anterior=status_anterior,
            status_novo=status_novo,
            observacao=observacao or "Movimentação registrada.",
        )


    @property
    def qr_code(self):
        dados = self.uuid
        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(dados)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        string_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{string_b64}"


    def __str__(self):
        return f"{self.nome} ({self.codigo})" if self.nome else f"Item {self.codigo}"

    class Meta:
        verbose_name = "Item"
        verbose_name_plural = "Itens"
        indexes = [
            models.Index(fields=["instituicao", "status", "-data_registro"], name="idx_item_feed_inst"),
        ]