"""Reconcile pending/processing PayBridgeNP deposits and retry missed developer webhooks."""
from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Deposit
from core.services.api_payin_webhook import deliver_developer_payin_webhook
from core.services.paybridge_deposit import (
    FAILED_PAYMENT,
    SETTLED,
    verify_deposit,
)
from core.services.paybridgenp import is_paybridgenp_configured


class Command(BaseCommand):
    help = (
        'Verify pending/processing PayBridgeNP deposits with PayBridgeNP API '
        'and deliver any pending developer payin webhooks.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--hours',
            type=int,
            default=48,
            help='Look back window in hours (default: 48).',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Maximum number of pending deposits to check per run (default: 50).',
        )
        parser.add_argument(
            '--timeout',
            type=float,
            default=8.0,
            help='Upstream PayBridgeNP request timeout in seconds (default: 8.0).',
        )

    def handle(self, *args, **options):
        if not is_paybridgenp_configured():
            self.stdout.write('PayBridgeNP is not configured; skipping.')
            return

        hours = max(1, int(options['hours']))
        limit = max(1, int(options['limit']))
        timeout = max(1.0, float(options['timeout']))
        since = timezone.now() - timedelta(hours=hours)

        pending_qs = (
            Deposit.objects.filter(
                provider=Deposit.PROVIDER_PAYBRIDGENP,
                status__in=(Deposit.STATUS_PENDING, Deposit.STATUS_PROCESSING),
                created_at__gte=since,
            )
            .exclude(process_id='')
            .order_by('-created_at')[:limit]
        )

        checked = 0
        settled = 0
        failed = 0
        errors = 0

        for deposit in pending_qs:
            checked += 1
            try:
                outcome, updated = verify_deposit(
                    deposit,
                    upstream_timeout=timeout,
                    notify=True,
                )
                if outcome == SETTLED:
                    settled += 1
                    self.stdout.write(
                        self.style.SUCCESS(
                            f'Settled deposit={updated.pk} order={updated.purchase_order_identifier} amount={updated.amount}'
                        )
                    )
                elif outcome == FAILED_PAYMENT:
                    failed += 1
            except Exception as exc:
                errors += 1
                self.stderr.write(f'Error verifying deposit={deposit.pk}: {exc}')

        # Also retry developer webhooks for recently approved API deposits that were not delivered yet.
        undelivered_qs = (
            Deposit.objects.select_related('initiated_by', 'user')
            .filter(
                provider=Deposit.PROVIDER_PAYBRIDGENP,
                source=Deposit.SOURCE_API,
                status=Deposit.STATUS_APPROVED,
                developer_webhook_delivered_at__isnull=True,
                developer_webhook_attempts__lt=5,
                created_at__gte=since,
            )
            .order_by('-created_at')[:limit]
        )
        retried = 0
        for deposit in undelivered_qs:
            if not getattr(deposit.initiated_by, 'api_webhook_url', ''):
                continue
            res = deliver_developer_payin_webhook(deposit)
            if res.get('delivered'):
                retried += 1

        self.stdout.write(
            f'Reconcile complete: checked={checked} settled={settled} failed={failed} errors={errors} webhooks_retried={retried}'
        )
