from django.contrib import admin
from django.utils.html import format_html
from ..models import Item
from .inlines import ReivindicacaoItemInline


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    inlines = [ReivindicacaoItemInline]
    list_display = (
        "codigo",
        "nome",
        "categoria",
        "instituicao",
        "status",
        "data_registro",
        "miniatura_foto",
    )
    list_filter = ("status", "categoria", "instituicao", "data_registro")
    search_fields = ("codigo", "nome", "marca_ou_modelo", "descricao")
    autocomplete_fields = [
        "categoria",
        "instituicao",
        "usuario_registro",
        "servidor_guarda",
        "dono",
        "local",
        "local_guardado",
    ]
    readonly_fields = ("uuid", "codigo", "criado_em", "data_registro", "preview_foto")
    date_hierarchy = "data_registro"

    fieldsets = (
        (
            "Identificação do Item",
            {"fields": ("uuid", "codigo", "status", "nome", "categoria", "instituicao", "contem_dados_sensiveis")},
        ),
        (
            "Características Físicas",
            {
                "fields": (
                    "marca_ou_modelo",
                    "tamanho",
                    "cor",
                    "material",
                    "descricao",
                    "foto",
                    "thumbnail",
                    "preview_foto",
                )
            },
        ),
        (
            "Rastreamento e Pessoas",
            {"fields": ("local", "local_guardado", "usuario_registro", "servidor_guarda", "dono")},
        ),
        ("Prazos", {"fields": ("data_hora_encontrado", "criado_em", "data_registro", "data_devolucao")}),
    )

    @admin.display(description="Foto")
    def miniatura_foto(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="width: 40px; height: 40px; object-fit: cover; border-radius: 4px;" />',
                obj.foto.url,
            )
        return "-"

    @admin.display(description="Foto do Item")
    def preview_foto(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="max-height: 220px; border-radius: 6px;" />', obj.foto.url
            )
        return "Sem foto anexada"