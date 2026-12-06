from django.core.exceptions import ValidationError
from django.db import models

from .item import Item
from .perfil import Perfil
from .sala import Sala


class HistoricoMovimentacaoItem(models.Model):
    """
    Registro imutável da cadeia de custódia de um Item.
    Documenta criação, transferências de guarda/local, mudanças de status,
    reivindicações, devoluções e arquivamento.
    """

    class TipoEvento(models.TextChoices):
        CADASTRO = "CADASTRO", "Cadastro inicial"
        TRANSFERENCIA_GUARDA = "TRANSFERENCIA_GUARDA", "Transferência de guarda"
        MUDANCA_STATUS = "MUDANCA_STATUS", "Mudança de status"
        REIVINDICACAO = "REIVINDICACAO", "Reivindicação"
        DEVOLUCAO = "DEVOLUCAO", "Entrega / devolução"
        ARQUIVAMENTO = "ARQUIVAMENTO", "Arquivamento por expiração"
        EDICAO = "EDICAO", "Atualização cadastral"

    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name="historicos_movimentacao",
        verbose_name="Item",
    )
    tipo_evento = models.CharField(
        "Tipo de evento",
        max_length=30,
        choices=TipoEvento.choices,
        default=TipoEvento.EDICAO,
    )
    data_hora = models.DateTimeField("Data e hora", auto_now_add=True)
    autor = models.ForeignKey(
        Perfil,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimentacoes_registradas",
        verbose_name="Autor da ação",
    )
    local_origem = models.ForeignKey(
        Sala,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Local de origem",
    )
    local_destino = models.ForeignKey(
        Sala,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Local de destino",
    )
    servidor_responsavel = models.ForeignKey(
        Perfil,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Servidor responsável pela guarda",
    )
    status_anterior = models.PositiveSmallIntegerField(
        "Status anterior",
        choices=Item.StatusItem.choices,
        null=True,
        blank=True,
    )
    status_novo = models.PositiveSmallIntegerField(
        "Status novo",
        choices=Item.StatusItem.choices,
        null=True,
        blank=True,
    )
    observacao = models.TextField("Observação")

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError(
                "Registros do histórico de custódia são imutáveis e não podem ser alterados."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros do histórico de custódia são imutáveis e não podem ser excluídos."
        )

    def __str__(self):
        return f"[{self.get_tipo_evento_display()}] {self.item} em {self.data_hora:%d/%m/%Y %H:%M}"

    class Meta:
        verbose_name = "Histórico de Movimentação de Item"
        verbose_name_plural = "Históricos de Movimentação de Itens"
        ordering = ["-data_hora", "-id"]
