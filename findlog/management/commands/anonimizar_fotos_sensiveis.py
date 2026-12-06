"""
Reprocessa as fotos de itens marcados com dados sensíveis (LGPD),
borrando as sequências numéricas via RapidOCR.

Uso:
    python manage.py anonimizar_fotos_sensiveis --dry-run     # só lista
    python manage.py anonimizar_fotos_sensiveis               # processa todos
    python manage.py anonimizar_fotos_sensiveis --codigo AB12CD34
"""
from django.core.management.base import BaseCommand

from findlog.models import Item


class Command(BaseCommand):
    help = "Reprocessa fotos de itens com dados sensíveis, borrando sequências numéricas."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Só lista, não altera nada.")
        parser.add_argument("--codigo", help="Processa apenas o item com este código.")

    def handle(self, *args, **opts):
        qs = Item.objects.filter(contem_dados_sensiveis=True).exclude(foto="").exclude(foto__isnull=True)
        if opts["codigo"]:
            qs = qs.filter(codigo=opts["codigo"])

        total = qs.count()
        self.stdout.write(f"{total} item(ns) com foto e dados sensíveis.")

        if opts["dry_run"]:
            for item in qs:
                self.stdout.write(f"  - {item.codigo}  {item.foto.name}")
            return

        ok = falhas = 0
        for item in qs.iterator():
            try:
                # força o reprocessamento: o save() reprocessa quando o flag "muda"
                item._dados_sensiveis_original = False
                item.save(update_fields=["foto", "thumbnail", "contem_dados_sensiveis"])
                ok += 1
                self.stdout.write(f"  ✓ {item.codigo}")
            except Exception as exc:
                falhas += 1
                self.stderr.write(f"  ✗ {item.codigo}: {type(exc).__name__}: {exc}")

        self.stdout.write(self.style.SUCCESS(f"Concluído: {ok} processado(s), {falhas} falha(s)."))
