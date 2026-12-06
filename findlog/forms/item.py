from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone
from ..models import Item, Categoria, Sala, Perfil
from ..utils import validar_imagem_upload


class ItemUpdateForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = [
            "nome",
            "categoria",
            "instituicao",
            "status",
            "dono",
            "servidor_guarda",
            "data_hora_encontrado",
            "contem_dados_sensiveis",
            "tamanho",
            "cor",
            "material",
            "marca_ou_modelo",
            "local",
            "local_guardado",
            "data_devolucao",
            "foto",
            "descricao",
        ]
        widgets = {
            "nome": forms.TextInput(attrs={"class": "form-control form-control-custom", "placeholder": "Ex: Chaveiro com 3 chaves"}),
            "categoria": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "instituicao": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "status": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "dono": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "servidor_guarda": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "data_hora_encontrado": forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"class": "form-control form-control-custom", "type": "datetime-local"}),
            "contem_dados_sensiveis": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "tamanho": forms.TextInput(attrs={"class": "form-control form-control-custom", "placeholder": "Ex: Pequeno, Médio, 15cm"}),
            "cor": forms.TextInput(attrs={"class": "form-control form-control-custom", "placeholder": "Ex: Preto, Azul metálico"}),
            "material": forms.TextInput(attrs={"class": "form-control form-control-custom", "placeholder": "Ex: Plástico, Couro, Metal"}),
            "marca_ou_modelo": forms.TextInput(attrs={"class": "form-control form-control-custom", "placeholder": "Ex: Samsung Galaxy S21"}),
            "local": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "local_guardado": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "data_devolucao": forms.DateTimeInput(attrs={"class": "form-control form-control-custom", "type": "datetime-local"}),
            "foto": forms.FileInput(attrs={"class": "form-control form-control-custom", "accept": "image/jpeg,image/png,image/webp"}),
            "descricao": forms.Textarea(attrs={"class": "form-control form-control-custom", "rows": 4, "placeholder": "Descreva detalhes específicos do item..."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data_hora_encontrado"].required = False

    def clean_data_hora_encontrado(self):
        return self.cleaned_data.get("data_hora_encontrado") or (
            self.instance.data_hora_encontrado if self.instance and self.instance.pk else timezone.now()
        )

    def clean_data_hora_encontrado(self):
        return self.cleaned_data.get("data_hora_encontrado") or (
            self.instance.data_hora_encontrado if self.instance and self.instance.pk else timezone.now()
        )

    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if isinstance(foto, UploadedFile):
            validar_imagem_upload(foto)
        return foto


class ItemDatalistMixin:
    """
    Configura campos de datalist para 'categoria', 'local' e 'local_guardado',
    garantindo isolamento multi-tenant para os locais/salas da instituição do servidor.
    """

    def _configurar_datalists_item(self, instituicao=None, user=None):
        # 1. Categorias ativas
        self.categorias_disponiveis = Categoria.objects.filter(ativa=True).order_by("nome")
        self._mapa_categorias = {
            cat.nome.strip().lower(): cat for cat in self.categorias_disponiveis
        }

        if "categoria" in self.fields:
            campo_antigo = self.fields["categoria"]
            self.fields["categoria"] = forms.CharField(
                required=True,
                label=campo_antigo.label,
                widget=campo_antigo.widget,
            )
            self.fields["categoria"].queryset = self.categorias_disponiveis

            if not self.is_bound and self.instance and self.instance.pk and self.instance.categoria:
                self.initial["categoria"] = self.instance.categoria.nome

        # 2. Salas/locais ativos restritos à instituição (ou instituições vinculadas ao usuário)
        if instituicao is None and self.instance and self.instance.pk and self.instance.instituicao_id:
            instituicao = self.instance.instituicao

        if instituicao is not None:
            self.salas_disponiveis = Sala.objects.filter(
                instituicao=instituicao,
                ativa=True,
            ).order_by("predio", "nome")
        elif user is not None and getattr(user, "is_authenticated", False):
            self.salas_disponiveis = Sala.objects.filter(
                instituicao__in=user.instituicao.filter(ativo=True),
                ativa=True,
            ).order_by("instituicao__nome", "predio", "nome")
        else:
            self.salas_disponiveis = Sala.objects.none()

        self._mapa_salas = {}
        for sala in self.salas_disponiveis:
            rotulo = self._formatar_rotulo_sala(sala)
            self._mapa_salas[rotulo.lower()] = sala
            self._mapa_salas.setdefault(sala.nome.strip().lower(), sala)

        for campo_sala in ("local", "local_guardado"):
            if campo_sala in self.fields:
                campo_antigo = self.fields[campo_sala]
                self.fields[campo_sala] = forms.CharField(
                    required=False,
                    label=campo_antigo.label,
                    widget=campo_antigo.widget,
                )
                self.fields[campo_sala].queryset = self.salas_disponiveis

                if not self.is_bound and self.instance and self.instance.pk:
                    sala_atual = getattr(self.instance, campo_sala, None)
                    if sala_atual:
                        self.initial[campo_sala] = self._formatar_rotulo_sala(sala_atual)

    @staticmethod
    def _formatar_rotulo_sala(sala):
        return f"{sala.nome} - {sala.predio}" if sala.predio else sala.nome

    @property
    def opcoes_datalist_categorias(self):
        return [cat.nome for cat in self.categorias_disponiveis]

    @property
    def opcoes_datalist_salas(self):
        return [self._formatar_rotulo_sala(sala) for sala in self.salas_disponiveis]

    def clean_categoria(self):
        valor = str(self.data.get(self.add_prefix("categoria")) or "").strip()
        if not valor:
            if self.fields["categoria"].required:
                raise forms.ValidationError("Selecione uma categoria válida da lista.")
            return None

        categoria = self._mapa_categorias.get(valor.lower())
        if not categoria:
            raise forms.ValidationError("Selecione uma categoria válida da lista de sugestões.")
        return categoria

    def _resolver_sala(self, nome_campo):
        valor = str(self.data.get(self.add_prefix(nome_campo)) or "").strip()
        if not valor:
            return None

        sala = self._mapa_salas.get(valor.lower())
        if not sala:
            raise forms.ValidationError(
                "Selecione uma sala válida da lista de sugestões da instituição."
            )
        return sala

    def clean_local(self):
        return self._resolver_sala("local")

    def clean_local_guardado(self):
        return self._resolver_sala("local_guardado")


class ServidorItemForm(ItemDatalistMixin, forms.ModelForm):
    class Meta:
        model = Item
        fields = [
            "nome",
            "categoria",
            "status",
            "local",
            "local_guardado",
            "servidor_guarda",
            "data_hora_encontrado",
            "contem_dados_sensiveis",
            "marca_ou_modelo",
            "cor",
            "tamanho",
            "material",
            "foto",
            "descricao",
        ]
        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Garrafa térmica, Mochila preta...",
                "required": True,
            }),
            "categoria": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-categorias-item",
                "placeholder": "Digite para buscar a categoria...",
                "autocomplete": "off",
                "required": True,
            }),
            "status": forms.Select(attrs={
                "class": "form-select form-select-custom",
                "required": True,
            }),
            "foto": forms.FileInput(attrs={
                "class": "form-control form-control-custom",
                "accept": "image/*",
                "capture": "environment",
                "required": True,
            }),
            "descricao": forms.Textarea(attrs={
                "class": "form-control form-control-custom",
                "rows": 3,
                "placeholder": "Descreva características gerais de onde foi encontrado e também do item sem revelar segredos que apenas o dono saberia...",
                "required": True,
            }),
            "local": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-salas-item",
                "placeholder": "Digite para buscar onde foi encontrado... (Opcional)",
                "autocomplete": "off",
            }),
            "local_guardado": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-salas-item",
                "placeholder": "Digite para buscar onde está guardado... (Opcional)",
                "autocomplete": "off",
            }),
            "servidor_guarda": forms.Select(attrs={
                "class": "form-select form-select-custom",
            }),
            "data_hora_encontrado": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "form-control form-control-custom",
                    "type": "datetime-local",
                },
            ),
            "contem_dados_sensiveis": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "marca_ou_modelo": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Invicta, Dell, Samsung...",
            }),
            "cor": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Azul, Preto, Cinza...",
            }),
            "tamanho": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Médio, 500ml, 15 polegadas...",
            }),
            "material": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Inox, Plástico, Tecido...",
            }),
        }

    def __init__(self, *args, instituicao=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._configurar_datalists_item(instituicao=instituicao, user=user)

        if "servidor_guarda" in self.fields:
            if instituicao:
                self.fields["servidor_guarda"].queryset = Perfil.objects.filter(
                    instituicao=instituicao,
                    tipo=Perfil.TipoUsuario.SERVIDOR,
                    ativo=True,
                ).order_by("nome")
            else:
                self.fields["servidor_guarda"].queryset = Perfil.objects.none()
            self.fields["servidor_guarda"].required = False

        if "data_hora_encontrado" in self.fields:
            self.fields["data_hora_encontrado"].required = False

        # Garante obrigatoriedade no servidor além dos atributos HTML
        campos_obrigatorios = {
            "nome": "Informe a identificação ou nome do item.",
            "categoria": "Selecione uma categoria válida para o item.",
            "status": "Selecione o status inicial do item.",
            "foto": "É obrigatório anexar uma fotografia do objeto.",
            "descricao": "Informe uma descrição detalhada do item e do contexto em que foi encontrado.",
        }
        for campo, mensagem in campos_obrigatorios.items():
            self.fields[campo].required = True
            self.fields[campo].error_messages["required"] = mensagem

    def clean_nome(self):
        nome = (self.cleaned_data.get("nome") or "").strip()
        if not nome:
            raise forms.ValidationError("Informe a identificação ou nome do item.")
        return nome

    def clean_descricao(self):
        descricao = (self.cleaned_data.get("descricao") or "").strip()
        if not descricao:
            raise forms.ValidationError(
                "Informe uma descrição detalhada do item e do contexto em que foi encontrado."
            )
        return descricao

    def clean_data_hora_encontrado(self):
        return self.cleaned_data.get("data_hora_encontrado") or (
            self.instance.data_hora_encontrado if self.instance and self.instance.pk else timezone.now()
        )

    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if not foto:
            raise forms.ValidationError("É obrigatório anexar uma fotografia do objeto.")
        validar_imagem_upload(foto)
        return foto

class ServidorAtualizarItemForm(ItemDatalistMixin, forms.ModelForm):
    class Meta:
        model = Item
        fields = [
            "categoria",
            "nome",
            "dono",
            "servidor_guarda",
            "data_hora_encontrado",
            "contem_dados_sensiveis",
            "cor",
            "tamanho",
            "material",
            "marca_ou_modelo",
            "local",
            "local_guardado",
            "foto",
            "descricao",
        ]
        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Garrafa térmica, Mochila preta...",
                "required": True,
            }),
            "categoria": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-categorias-item",
                "placeholder": "Digite para buscar a categoria...",
                "autocomplete": "off",
                "required": True,
            }),
            "foto": forms.FileInput(attrs={
                "class": "form-control form-control-custom",
                "accept": "image/*",
                "capture": "environment",
            }),
            "descricao": forms.Textarea(attrs={
                "class": "form-control form-control-custom",
                "rows": 4,
                "placeholder": "Descreva características gerais de onde foi encontrado e do item sem revelar segredos que apenas o dono saberia...",
                "required": True,
            }),
            "dono": forms.Select(attrs={"class": "form-select form-select-custom"}),
            "local": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-salas-item",
                "placeholder": "Digite para buscar onde foi encontrado... (Opcional)",
                "autocomplete": "off",
            }),
            "local_guardado": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "list": "lista-salas-item",
                "placeholder": "Digite para buscar onde está guardado... (Opcional)",
                "autocomplete": "off",
            }),
            "servidor_guarda": forms.Select(attrs={
                "class": "form-select form-select-custom",
            }),
            "data_hora_encontrado": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "form-control form-control-custom",
                    "type": "datetime-local",
                },
            ),
            "contem_dados_sensiveis": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "marca_ou_modelo": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Invicta, Dell, Samsung...",
            }),
            "cor": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Azul, Preto, Cinza...",
            }),
            "tamanho": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Médio, 500ml, 15 polegadas...",
            }),
            "material": forms.TextInput(attrs={
                "class": "form-control form-control-custom",
                "placeholder": "Ex: Inox, Plástico, Tecido...",
            }),
        }

    def __init__(self, *args, **kwargs):
        instituicao = kwargs.pop("instituicao", None)
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        self._configurar_datalists_item(instituicao=instituicao, user=user)

        # Restringe também o select de dono e servidor_guarda aos membros da mesma instituição
        if "dono" in self.fields:
            if instituicao:
                self.fields["dono"].queryset = Perfil.objects.filter(
                    instituicao=instituicao,
                    ativo=True,
                ).order_by("nome")
            else:
                self.fields["dono"].queryset = Perfil.objects.none()

        if "servidor_guarda" in self.fields:
            if instituicao:
                self.fields["servidor_guarda"].queryset = Perfil.objects.filter(
                    instituicao=instituicao,
                    tipo=Perfil.TipoUsuario.SERVIDOR,
                    ativo=True,
                ).order_by("nome")
            else:
                self.fields["servidor_guarda"].queryset = Perfil.objects.none()
            self.fields["servidor_guarda"].required = False

        if "data_hora_encontrado" in self.fields:
            self.fields["data_hora_encontrado"].required = False

        # Obrigatoriedade explícita no servidor
        tem_foto_atual = bool(self.instance and self.instance.pk and self.instance.foto)

        self.fields["nome"].required = True
        self.fields["nome"].error_messages["required"] = "Informe a identificação ou nome do item."

        self.fields["categoria"].required = True
        self.fields["categoria"].error_messages["required"] = "Selecione uma categoria válida para o item."

        self.fields["descricao"].required = True
        self.fields["descricao"].error_messages["required"] = (
            "Informe uma descrição detalhada do item e do contexto em que foi encontrado."
        )

        # Só exige upload novo se o item ainda não tiver foto salva
        self.fields["foto"].required = not tem_foto_atual
        self.fields["foto"].error_messages["required"] = "É obrigatório manter ou anexar uma fotografia do objeto."
        if not tem_foto_atual:
            self.fields["foto"].widget.attrs["required"] = True

    def clean_nome(self):
        nome = (self.cleaned_data.get("nome") or "").strip()
        if not nome:
            raise forms.ValidationError("Informe a identificação ou nome do item.")
        return nome

    def clean_descricao(self):
        descricao = (self.cleaned_data.get("descricao") or "").strip()
        if not descricao:
            raise forms.ValidationError(
                "Informe uma descrição detalhada do item e do contexto em que foi encontrado."
            )
        return descricao

    def clean_data_hora_encontrado(self):
        return self.cleaned_data.get("data_hora_encontrado") or (
            self.instance.data_hora_encontrado if self.instance and self.instance.pk else timezone.now()
        )

    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if not foto and not (self.instance and self.instance.foto):
            raise forms.ValidationError("É obrigatório anexar uma fotografia do objeto.")
        if isinstance(foto, UploadedFile):
            validar_imagem_upload(foto)
        return foto