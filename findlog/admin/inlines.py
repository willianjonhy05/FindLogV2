from django.contrib import admin
from ..models import VinculoInstituicao, Reivindicacao


class VinculoInstituicaoInline(admin.TabularInline):
    model = VinculoInstituicao
    extra = 1
    autocomplete_fields = ["instituicao"]


class ReivindicacaoItemInline(admin.StackedInline):
    model = Reivindicacao
    extra = 0
    show_change_link = True
    fields = ("protocolo", "autor", "status", "data", "data_devolucao")
    readonly_fields = ("protocolo", "data")
    can_delete = False