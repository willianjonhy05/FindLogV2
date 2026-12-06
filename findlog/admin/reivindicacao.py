from django.contrib import admin
from ..models import Reivindicacao


@admin.register(Reivindicacao)
class ReivindicacaoAdmin(admin.ModelAdmin):
    list_display = (
        "protocolo",
        "item",
        "autor",
        "instituicao",
        "status",
        "data",
        "responsavel_admin",
    )
    list_filter = ("status", "instituicao", "data")
    search_fields = (
        "protocolo",
        "pedido",
        "resposta_admin",
        "autor__nome",
        "autor__email",
        "item__codigo",
    )
    autocomplete_fields = ["autor", "item", "instituicao", "responsavel_admin", "local_devolucao"]
    readonly_fields = ("protocolo", "data")
    date_hierarchy = "data"

    fieldsets = (
        (
            "Cabeçalho da Solicitação",
            {"fields": ("protocolo", "data", "status", "instituicao", "item", "autor")},
        ),
        ("Detalhes do Pedido", {"fields": ("pedido", "anexos")}),
        (
            "Despacho e Devolução",
            {
                "fields": (
                    "responsavel_admin",
                    "resposta_admin",
                    "local_devolucao",
                    "data_devolucao",
                )
            },
        ),
    )