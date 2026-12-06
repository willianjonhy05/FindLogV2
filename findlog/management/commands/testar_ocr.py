"""
Testa a anonimização LGPD (RapidOCR) sem precisar cadastrar um item.

Uso:
    python manage.py testar_ocr                      # imagem sintética
    python manage.py testar_ocr caminho\\foto.jpg     # sua própria foto

Gera <nome>_anonimizado.png ao lado da imagem (ou na pasta atual).
"""
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageDraw, ImageFont, ImageOps

from findlog.utils.anonimizacao_imagem import (
    anonimizar_numeros_imagem,
    detectar_regioes_numericas,
)


def _imagem_sintetica():
    img = Image.new("RGB", (1000, 420), (225, 235, 220))
    d = ImageDraw.Draw(img)
    try:
        fonte = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        fonte = ImageFont.load_default(size=34)
    linhas = [
        "NOME: MARIA DA SILVA SOUZA",
        "CPF: 123.456.789-00",
        "RG: 12.345.678-9",
        "Rua das Flores, 1234 - CEP 60115-170",
        "Tel: (85) 98765-4321",
    ]
    for i, linha in enumerate(linhas):
        d.text((40, 40 + i * 70), linha, font=fonte, fill="black")
    return img


class Command(BaseCommand):
    help = "Testa o OCR (RapidOCR) e a anonimização de números em uma imagem."

    def add_arguments(self, parser):
        parser.add_argument("imagem", nargs="?", help="Caminho de uma foto (opcional).")

    def handle(self, *args, **opts):
        self.stdout.write("1) Carregando RapidOCR...")
        try:
            from rapidocr_onnxruntime import RapidOCR  # noqa: F401
        except ImportError as exc:
            raise CommandError(
                f"RapidOCR não instalado ({exc}). Rode: pip install rapidocr-onnxruntime"
            )

        if opts["imagem"]:
            caminho = Path(opts["imagem"])
            if not caminho.exists():
                raise CommandError(f"Arquivo não encontrado: {caminho}")
            img = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
            saida = caminho.with_name(f"{caminho.stem}_anonimizado.png")
        else:
            img = _imagem_sintetica()
            img.save("ocr_teste_original.png")
            saida = Path("ocr_teste_anonimizado.png")

        self.stdout.write("2) Detectando regiões numéricas...")
        inicio = time.perf_counter()
        try:
            caixas = detectar_regioes_numericas(img)
        except Exception as exc:
            raise CommandError(f"OCR falhou: {type(exc).__name__}: {exc}")
        self.stdout.write(
            f"   {len(caixas)} região(ões) em {time.perf_counter() - inicio:.1f}s"
        )

        anonimizar_numeros_imagem(img).save(saida)
        self.stdout.write(self.style.SUCCESS(f"3) OK! Abra o resultado: {saida.resolve()}"))
