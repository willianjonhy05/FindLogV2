from django.core.management.base import BaseCommand

from findlog.services import item_service


class Command(BaseCommand):
    help = (
        "Arquiva/expira itens encontrados não reclamados após o prazo configurável "
        "por instituição (padrão: 90 dias)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dias",
            type=int,
            default=None,
            help="Sobrescreve o prazo em dias configurado em cada instituição.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simula o arquivamento sem persistir alterações no banco de dados.",
        )

    def handle(self, *args, **options):
        dias_override = options["dias"]
        dry_run = options["dry_run"]

        processados = item_service.arquivar_itens_expirados(
            dias_override=dias_override,
            dry_run=dry_run,
        )

        if dry_run:
            for entry in processados:
                self.stdout.write(
                    f"[DRY-RUN] Arquivaria {entry['item']} ({entry['instituicao'].nome}, prazo {entry['prazo']}d)"
                )

        prefixo = "[DRY-RUN] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefixo}Arquivamento concluído: {len(processados)} item(ns) processado(s)."
            )
        )
