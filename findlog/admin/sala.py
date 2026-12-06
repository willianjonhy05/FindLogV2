from django.contrib import admin
from ..models import Sala


@admin.register(Sala)
class SalaAdmin(admin.ModelAdmin):
    list_display = (
        "codigo",
        "nome",
        "instituicao",
        "predio",
        "andar",
        "sala_de_aula",
        "laboratorio",
        "ativa",
    )
    list_filter = ("ativa", "sala_de_aula", "laboratorio", "predio", "instituicao")
    search_fields = ("nome", "codigo", "descricao")
    autocomplete_fields = ["instituicao"]
    readonly_fields = ("codigo", "telefone_formatado")
    fieldsets = (
        ("Localização", {"fields": ("codigo", "nome", "instituicao", "predio", "andar")}),
        ("Classificação e Status", {"fields": ("sala_de_aula", "laboratorio", "ativa")}),
        ("Contato e Detalhes", {"fields": ("telefone", "telefone_formatado", "descricao")}),
    )