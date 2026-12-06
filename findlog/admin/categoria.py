from django.contrib import admin
from ..models import Categoria


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "slug", "ativa")
    list_filter = ("ativa",)
    search_fields = ("nome", "codigo", "slug")
    readonly_fields = ("codigo", "slug")
    fieldsets = (
        ("Informações Principais", {"fields": ("codigo", "nome", "slug", "ativa")}),
        ("Detalhes", {"fields": ("descricao",)}),
    )