from django import forms
from django.db.models import Q
from ..models import Perfil, Reivindicacao, Sala


class ReivindicacaoUpdateForm(forms.ModelForm):
    class Meta:
        model = Reivindicacao
        fields = [
            "status",
            "resposta_admin",
            "responsavel_admin",
            "local_devolucao",
            "data_devolucao",
        ]
        widgets = {
            "status": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "resposta_admin": forms.Textarea(attrs={
                "class": "form-control form-control-custom",
                "rows": 4,
                "placeholder": "Parecer ou orientações da administração para o solicitante..."
            }),
            "responsavel_admin": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "local_devolucao": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "data_devolucao": forms.DateTimeInput(attrs={"class": "form-control form-control-custom", "type": "datetime-local"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        instituicao = getattr(self.instance, "instituicao", None) if self.instance and self.instance.pk else None
        if instituicao:
            self.fields["local_devolucao"].queryset = Sala.objects.filter(
                instituicao=instituicao,
                ativa=True,
            ).order_by("predio", "nome")
            self.fields["responsavel_admin"].queryset = Perfil.objects.filter(
                Q(is_superuser=True)
                | Q(instituicao=instituicao, tipo=Perfil.TipoUsuario.SERVIDOR),
                ativo=True,
            ).distinct().order_by("nome")


class ServidorAnaliseReivindicacaoForm(forms.ModelForm):
    class Meta:
        model = Reivindicacao
        fields = [
            "status",
            "local_devolucao",
            "resposta_admin",
        ]
        widgets = {
            "status": forms.Select(attrs={
                "class": "form-select form-select-custom",
                "id": "id_status_reivindicacao",
            }),
            "local_devolucao": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "id": "id_local_devolucao",
                "list": "lista-salas-devolucao",
                "placeholder": "Digite para buscar a sala de retirada...",
                "autocomplete": "off",
            }),
            "resposta_admin": forms.Textarea(attrs={
                "class": "form-control form-control-custom",
                "rows": 4,
                "placeholder": "Informe o parecer da análise, instruções de retirada ou motivo da recusa...",
            }),
        }

    def __init__(self, *args, instituicao=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instituicao = instituicao

        if instituicao:
            self.salas_disponiveis = Sala.objects.filter(
                instituicao=instituicao,
                ativa=True,
            ).order_by("predio", "nome")
        else:
            self.salas_disponiveis = Sala.objects.none()

        # Converte o campo 'local_devolucao' para CharField para aceitar texto do <datalist>
        campo_local_antigo = self.fields["local_devolucao"]
        self.fields["local_devolucao"] = forms.CharField(
            required=False,
            label=campo_local_antigo.label,
            widget=campo_local_antigo.widget,
        )
        self.fields["local_devolucao"].queryset = self.salas_disponiveis

        # Mapeia "Nome - Prédio" (ou nome da sala) -> objeto Sala
        self._mapa_salas = {}
        for sala in self.salas_disponiveis:
            rotulo = self._formatar_rotulo_sala(sala)
            self._mapa_salas[rotulo.lower()] = sala
            self._mapa_salas.setdefault(sala.nome.strip().lower(), sala)

        if not self.is_bound and self.instance and self.instance.pk and self.instance.local_devolucao:
            self.initial["local_devolucao"] = self._formatar_rotulo_sala(self.instance.local_devolucao)

    @staticmethod
    def _formatar_rotulo_sala(sala):
        return f"{sala.nome} - {sala.predio}" if sala.predio else sala.nome

    @property
    def opcoes_datalist_salas(self):
        """Retorna a lista de rótulos formatados para renderizar no <datalist> da template."""
        return [self._formatar_rotulo_sala(sala) for sala in self.salas_disponiveis]

    def clean_local_devolucao(self):
        valor = str(self.data.get(self.add_prefix("local_devolucao")) or "").strip()
        if not valor:
            return None

        sala = self._mapa_salas.get(valor.lower())
        if not sala:
            raise forms.ValidationError(
                "Selecione uma sala válida da lista de sugestões da instituição."
            )
        return sala

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        local_devolucao = cleaned_data.get("local_devolucao")
        resposta_admin = str(cleaned_data.get("resposta_admin") or "").strip()

        if status == Reivindicacao.StatusReivindicacao.APROVADA and not local_devolucao:
            self.add_error(
                "local_devolucao",
                "Informe a sala onde o usuário deverá comparecer para retirar o item.",
            )

        if status == Reivindicacao.StatusReivindicacao.REJEITADA and not resposta_admin:
            self.add_error(
                "resposta_admin",
                "É obrigatório informar o motivo da rejeição para o solicitante.",
            )

        return cleaned_data
    


class UsuarioAbrirReivindicacaoForm(forms.ModelForm):
    caracteristica_oculta = forms.CharField(
        label="Característica oculta do objeto (validação antifraude)",
        required=True,
        min_length=8,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "usr-opn-textarea",
                "placeholder": (
                    "Descreva um detalhe que NÃO aparece na foto "
                    "(ex: adesivo interno, chave específica, conteúdo, senha/papel de parede, marca na base)..."
                ),
                "required": True,
            }
        ),
        error_messages={
            "required": "Informe uma característica oculta do objeto que não apareça na foto para validação antifraude.",
            "min_length": "Descreva a característica oculta com mais detalhes (mínimo de 8 caracteres).",
        },
    )

    class Meta:
        model = Reivindicacao
        fields = ["pedido", "anexos"]
        widgets = {
            "pedido": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": (
                        "Descreva outros detalhes que comprovem que o item é seu "
                        "(local e data aproximada em que perdeu, uso, marca/modelo)..."
                    ),
                    "required": True,
                }
            ),
            "anexos": forms.ClearableFileInput(
                attrs={
                    "accept": "image/jpeg,image/png,image/webp,application/pdf",
                }
            ),
        }

    def clean_pedido(self):
        pedido = (self.cleaned_data.get("pedido") or "").strip()
        if len(pedido) < 15:
            raise forms.ValidationError(
                "Forneça uma descrição mais detalhada (mínimo de 15 caracteres) para ajudar na comprovação."
            )
        return pedido

    def clean_caracteristica_oculta(self):
        detalhe = (self.cleaned_data.get("caracteristica_oculta") or "").strip()
        if len(detalhe) < 8:
            raise forms.ValidationError(
                "Descreva a característica oculta com mais detalhes (mínimo de 8 caracteres)."
            )
        return detalhe

    def clean_anexos(self):
        arquivo = self.cleaned_data.get("anexos")
        if arquivo:
            limite_mb = 5
            if arquivo.size > limite_mb * 1024 * 1024:
                raise forms.ValidationError(
                    f"O arquivo anexo não pode ultrapassar {limite_mb} MB."
                )
        return arquivo

    def save(self, commit=True):
        reivindicacao = super().save(commit=False)
        caracteristica = (self.cleaned_data.get("caracteristica_oculta") or "").strip()
        pedido_base = (reivindicacao.pedido or "").strip()
        if caracteristica:
            tag = "[Característica oculta / antifraude]:"
            if tag not in pedido_base:
                reivindicacao.pedido = f"{pedido_base}\n\n{tag} {caracteristica}".strip()
        if commit:
            reivindicacao.save()
        return reivindicacao