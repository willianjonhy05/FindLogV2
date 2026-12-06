"""
URL configuration for setup project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include, re_path
from django.conf.urls.static import static
from django.conf import settings
from .views import (
    esqueci_senha_view,
    index,
    login_view,
    logout_view,
    selecionar_instituicao,
    vitrine_publica_view,
)
from findlog.views.adm_views import novo_usuario_instituicao, novo_servidor_instituicao
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("adm/", include("findlog.urls.adm_urls")),
    path("painel/", include("findlog.urls.servidor_urls")),
    path("findlog/", include("findlog.urls.usuario_urls")),
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("selecionar-instituicao/", selecionar_instituicao, name="selecionar_instituicao"),
    path(
        "convite/<str:token>/novo-usuario/",
        novo_usuario_instituicao,
        name="novo_usuario_instituicao",
    ),
    path(
        "convite/<str:token>/novo-servidor/",
        novo_servidor_instituicao,
        name="novo_servidor_instituicao",
    ),
    path("esqueci-senha/", esqueci_senha_view, name="recuperar_senha"),
    path("vitrine/<slug:slug_instituicao>/", vitrine_publica_view, name="vitrine_publica"),
    path("", index, name="home"),
]


if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [
        re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.STATIC_ROOT}),
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]
