import base64
import re
import unicodedata
from io import BytesIO

import qrcode
from django.utils.text import slugify


def apenas_digitos(valor: str) -> str:
    """Remove qualquer caractere não numérico da string."""
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))


def formatar_cnpj(cnpj: str) -> str:
    """Formata CNPJ no padrão XX.XXX.XXX/XXXX-XX."""
    digitos = apenas_digitos(cnpj)
    if len(digitos) == 14:
        return (
            f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"
        )
    return cnpj or ""


def formatar_cpf(cpf: str) -> str:
    """Retorna o CPF no formato de máscara XXX.XXX.XXX-XX."""
    digitos = apenas_digitos(cpf)
    if len(digitos) == 11:
        return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"
    return cpf or ""


def formatar_telefone(telefone: str) -> str:
    """Formata telefone para fixo (XX) XXXX-XXXX ou celular (XX) XXXXX-XXXX."""
    digitos = apenas_digitos(telefone)
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    elif len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return telefone or ""


def remover_acentos(texto: str) -> str:
    """Remove caracteres com acento de uma string."""
    if not texto:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )


def gerar_slug_unico(
    model_class, instancia, campo_origem="nome", campo_slug="slug"
) -> str:
    """Gera um slug único para instâncias de um model."""
    valor_origem = getattr(instancia, campo_origem, "") or "item"
    slug_base = slugify(valor_origem) or "item"
    slug_candidato = slug_base
    contador = 2

    qs = model_class.objects.filter(**{campo_slug: slug_candidato})
    if instancia.pk:
        qs = qs.exclude(pk=instancia.pk)

    while qs.exists():
        slug_candidato = f"{slug_base}-{contador}"
        qs = model_class.objects.filter(**{campo_slug: slug_candidato})
        if instancia.pk:
            qs = qs.exclude(pk=instancia.pk)
        contador += 1

    return slug_candidato


def gerar_qrcode_base64(texto, fill_color="#0B2347", back_color="#FFFFFF"):
    """Gera uma imagem PNG de QR Code em Base64 (Data URI)."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(texto)
    qr.make(fit=True)

    img = qr.make_image(fill_color=fill_color, back_color=back_color)
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    img_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{img_str}"