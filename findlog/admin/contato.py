from django.contrib import admin
from ..models import Contato


@admin.register(Contato)
class ContatoAdmin(admin.ModelAdmin):
    list_display = (
        "assunto",
        "nome",
        "email",
        "telefone_formatado",
        "data",
        "ip_contato",
    )
    list_filter = ("assunto", "data")
    search_fields = ("nome", "email", "telefone", "assunto", "mensagem", "ip_contato")
    readonly_fields = (
        "uuid",
        "nome",
        "email",
        "telefone",
        "telefone_formatado",
        "assunto",
        "mensagem",
        "data",
        "ip_contato",
    )
    date_hierarchy = "data"

    fieldsets = (
        (
            "Remetente",
            {
                "fields": (
                    "uuid",
                    "nome",
                    "email",
                    ("telefone", "telefone_formatado"),
                    "ip_contato",
                )
            },
        ),
        ("Conteúdo", {"fields": ("assunto", "mensagem", "data")}),
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False