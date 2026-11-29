from django.urls import path
from ..views.usuario_views import (
    minhas_reivindicacoes,
    usuario_feed_por_categoria,
    usuario_feed,
    detalhar_item,
    usuario_detalhar_reivindicacao,
    trocar_senha,
    editar_meu_perfil,
    meu_perfil,
    abrir_reivindicacao,
    usuario_cancelar_reivindicacao
)

urlpatterns = [
    path("", usuario_feed, name="usuario_feed"),
    path("item/<uuid:uuid>/", detalhar_item, name="usuario_detalhar_item"),
    path("minhas-reivindicacoes/", minhas_reivindicacoes, name="minhas_reivindicacoes"),
    path(
        "minhas-reivindicacoes/<int:protocolo>/",
        usuario_detalhar_reivindicacao,
        name="usuario_detalhar_reivindicacao",
    ),
    path(        
        "minhas-reivindicacoes/<int:protocolo>/cancelar/",
        usuario_cancelar_reivindicacao,
        name="usuario_cancelar_reivindicacao",
    ),
    path("meu-perfil/", meu_perfil, name="usuario_meu_perfil"),
    path("meu-perfil/editar/", editar_meu_perfil, name="usuario_editar_meu_perfil"),
    path("meu-perfil/trocar-senha/", trocar_senha, name="usuario_trocar_senha"),
    path(
        "categoria/<slug:slug>/",
        usuario_feed_por_categoria,
        name="usuario_feed_por_categoria",
    ),
    path("abrir-reivindicacao/<str:uuid_item>/", abrir_reivindicacao, name="usuario_abrir_reivindicacao"),
]
