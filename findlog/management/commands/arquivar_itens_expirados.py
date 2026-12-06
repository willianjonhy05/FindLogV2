from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from findlog.models import (
    HistoricoMovimentacaoItem,
    Instituicao,
    Item,
    Reivindicacao,
)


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
        agora = timezone.now()
        total_arquivados = 0

        status_reiv_ativas = [
            Reivindicacao.StatusReivindicacao.PENDENTE,
            Reivindicacao.StatusReivindicacao.EM_ANALISE,
            Reivindicacao.StatusReivindicacao.APROVADA,
        ]

        for inst in Instituicao.objects.all().order_by("nome"):
            prazo = dias_override if dias_override is not None else inst.prazo_arquivamento_dias
            data_limite = agora - timedelta(days=prazo)

            itens_expirados = (
                Item.objects.filter(
                    instituicao=inst,
                    status=Item.StatusItem.ENCONTRADO,
                    data_hora_encontrado__lt=data_limite,
                )
                .exclude(reivindicacoes__status__in=status_reiv_ativas)
                .distinct()
            )

            for item in itens_expirados:
                if dry_run:
                    self.stdout.write(
                        f"[DRY-RUN] Arquivaria {item} ({inst.nome}, prazo {prazo}d)"
                    )
                    total_arquivados += 1
                    continue

                with transaction.atomic():
                    status_anterior = item.status
                    item.status = Item.StatusItem.ARQUIVADO
                    item.save(update_fields=["status"])
                    item.registrar_movimentacao(
                        tipo_evento=HistoricoMovimentacaoItem.TipoEvento.ARQUIVAMENTO,
                        autor=None,
                        local_destino=item.local_guardado,
                        servidor_responsavel=item.servidor_guarda,
                        status_anterior=status_anterior,
                        status_novo=Item.StatusItem.ARQUIVADO,
                        observacao=(
                            f"Item arquivado automaticamente após {prazo} dias sem reivindicação."
                        ),
                    )
                total_arquivados += 1

        prefixo = "[DRY-RUN] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefixo}Arquivamento concluído: {total_arquivados} item(ns) processado(s)."
            )
        )
