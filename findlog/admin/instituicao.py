from django.contrib import admin
from ..models import Instituicao


@admin.register(Instituicao)
class InstituicaoAdmin(admin.ModelAdmin):
    list_display = (
        "nome",
        "slug",
        "cnpj_exibicao",
        "prazo_arquivamento_dias",
        "telefone_formatado",
        "email",
        "ativo",
        "data_criacao",
    )
    list_filter = ("ativo", "data_criacao")
    search_fields = ("nome", "slug", "cnpj", "email")
    readonly_fields = ("slug", "data_criacao", "cnpj_formatado", "telefone_formatado")
    fieldsets = (
        ("Identificação", {"fields": ("nome", "slug", "cnpj", "cnpj_formatado", "ativo")}),
        (
            "Contato, Localização e Ciclo de Vida",
            {"fields": ("endereco", "telefone", "telefone_formatado", "email", "prazo_arquivamento_dias")},
        ),
        ("Metadados", {"fields": ("data_criacao",), "classes": ("collapse",)}),
    )

    @admin.display(description="CNPJ")
    def cnpj_exibicao(self, obj):
        return obj.cnpj_formatado