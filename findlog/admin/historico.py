from django.contrib import admin
from ..models import HistoricoMovimentacaoItem


@admin.register(HistoricoMovimentacaoItem)
class HistoricoMovimentacaoItemAdmin(admin.ModelAdmin):
    list_display = (
        "item",
        "tipo_evento",
        "autor",
        "local_origem",
        "local_destino",
        "servidor_responsavel",
        "data_hora",
    )
    list_filter = ("tipo_evento", "data_hora")
    search_fields = ("item__codigo", "item__nome", "observacao", "autor__nome")
    readonly_fields = (
        "item",
        "tipo_evento",
        "data_hora",
        "autor",
        "local_origem",
        "local_destino",
        "servidor_responsavel",
        "status_anterior",
        "status_novo",
        "observacao",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False