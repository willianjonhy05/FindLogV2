from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html
from ..models import Perfil
from .inlines import VinculoInstituicaoInline


@admin.register(Perfil)
class PerfilAdmin(UserAdmin):
    inlines = [VinculoInstituicaoInline]
    list_display = (
        "username",
        "nome",
        "email",
        "tipo",
        "cpf_exibicao",
        "idade_exibicao",
        "ativo",
        "miniatura_foto",
    )
    list_filter = ("tipo", "ativo", "is_staff", "is_superuser")
    search_fields = ("username", "nome", "email", "cpf", "codigo")
    autocomplete_fields = ["sala"]
    readonly_fields = (
        "criado_em",
        "last_login",
        "date_joined",
        "idade_exibicao",
        "cpf_formatado",
        "telefone_formatado",
        "preview_foto",
    )
    ordering = ("nome", "email")

    fieldsets = (
        ("Credenciais", {"fields": ("username", "password")}),
        (
            "Dados Pessoais",
            {
                "fields": (
                    "nome",
                    "email",
                    "cpf",
                    "cpf_formatado",
                    "data_nascimento",
                    "idade_exibicao",
                    "telefone",
                    "telefone_formatado",
                    "foto",
                    "preview_foto",
                )
            },
        ),
        ("Função Institucional", {"fields": ("tipo", "codigo", "sala", "ativo")}),
        (
            "Permissões do Sistema",
            {
                "fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions"),
                "classes": ("collapse",),
            },
        ),
        (
            "Datas de Acesso",
            {"fields": ("criado_em", "last_login", "date_joined"), "classes": ("collapse",)},
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "username", "cpf", "password", "tipo"),
            },
        ),
    )

    @admin.display(description="CPF")
    def cpf_exibicao(self, obj):
        return obj.cpf_formatado

    @admin.display(description="Idade")
    def idade_exibicao(self, obj):
        return f"{obj.idade} anos" if obj.idade is not None else "-"

    @admin.display(description="Foto")
    def miniatura_foto(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="width: 36px; height: 36px; object-fit: cover; border-radius: 50%;" />',
                obj.foto.url,
            )
        return "-"

    @admin.display(description="Visualização da Foto")
    def preview_foto(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="max-height: 180px; border-radius: 8px;" />', obj.foto.url
            )
        return "Sem foto anexada"