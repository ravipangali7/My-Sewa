"""Dedicated API Partner Portal views: dashboard, reports, transactions, and Super Admin is_check toggle."""
from __future__ import annotations

import csv
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.timezone import get_current_timezone, make_aware
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import (
    BankTransferTransaction,
    Deposit,
    Wallet,
    WalletTransfer,
)
from ..services.security import log_security_event
from .admin_views import IsStaffOrShareholder, IsStaffUser

User = get_user_model()


def _api_partners_qs():
    return User.objects.filter(
        Q(is_api_user=True) | Q(is_ggr_user=True) | Q(can_api_payin=True)
    )


def _api_deposits_qs():
    return Deposit.objects.filter(
        Q(source=Deposit.SOURCE_API) | Q(user__is_api_user=True) | Q(initiated_by__is_api_user=True)
    )


def _api_bank_transfers_qs():
    return BankTransferTransaction.objects.filter(
        Q(source=BankTransferTransaction.SOURCE_API) | Q(user__is_api_user=True)
    )


def _api_wallet_transfers_qs():
    return WalletTransfer.objects.filter(
        Q(source=WalletTransfer.SOURCE_API) | Q(sender__is_api_user=True)
    )


def _parse_range(request):
    start_raw = (request.query_params.get('start_date') or '').strip()
    end_raw = (request.query_params.get('end_date') or '').strip()
    start = parse_date(start_raw) if start_raw else None
    end = parse_date(end_raw) if end_raw else None
    return start, end


def _apply_range(qs, start, end):
    tz = get_current_timezone()
    if start:
        qs = qs.filter(created_at__gte=make_aware(datetime.combine(start, time.min), tz))
    if end:
        qs = qs.filter(created_at__lte=make_aware(datetime.combine(end, time.max), tz))
    return qs


def _deposit_customer(d: Deposit) -> tuple[str, str, str]:
    raw_p = d.provider_payload if isinstance(d.provider_payload, dict) else {}
    cust = raw_p.get('customer') if isinstance(raw_p.get('customer'), dict) else {}
    phone = str(d.customer_phone or cust.get('phone') or '').strip()
    name = str(d.customer_name or cust.get('name') or '').strip()
    email = str(cust.get('email') or '').strip()
    if not phone and d.user:
        phone = getattr(d.user, 'phone', '') or ''
    return phone, name, email


def _serialize_deposit_row(d: Deposit) -> dict:
    partner = d.initiated_by or d.user
    cust_phone, cust_name, cust_email = _deposit_customer(d)
    raw_p = d.provider_payload if isinstance(d.provider_payload, dict) else {}
    bal_before = str(d.balance_before) if d.balance_before is not None else None
    bal_after = (
        str(d.balance_after)
        if d.balance_after is not None
        else (str(raw_p.get('merchant_balance_after')) if raw_p.get('merchant_balance_after') else None)
    )
    return {
        'uid': f'dep-{d.pk}',
        'model_type': 'deposit',
        'object_id': d.pk,
        'kind': 'deposit',
        'kind_label': 'API Deposit',
        'partner_id': getattr(partner, 'pk', None),
        'partner_phone': getattr(partner, 'phone', '') or '',
        'partner_name': (
            f"{getattr(partner, 'first_name', '')} {getattr(partner, 'last_name', '')}".strip()
            or getattr(partner, 'phone', '')
        ),
        'partner_business_name': getattr(partner, 'business_name', '') or '',
        'customer_phone': cust_phone,
        'customer_name': cust_name,
        'customer_detail': cust_email or d.bank_name or d.provider or '',
        'amount': str(d.amount),
        'charge': str(d.platform_fee or Decimal('0.00')),
        'balance_before': bal_before,
        'balance_after': bal_after,
        'status': d.status,
        'reference': d.client_reference or d.purchase_order_identifier or f'DEP-{d.pk}',
        'order_id': d.purchase_order_identifier or '',
        'provider': d.provider or '',
        'is_check': bool(d.is_check),
        'checked_by_phone': getattr(d.checked_by, 'phone', None) if d.checked_by else None,
        'checked_at': d.checked_at.isoformat() if d.checked_at else None,
        'created_at': d.created_at.isoformat(),
    }


def _serialize_bank_transfer_row(b: BankTransferTransaction) -> dict:
    partner = b.user
    return {
        'uid': f'wth-{b.pk}',
        'model_type': 'bank_transfer',
        'object_id': b.pk,
        'kind': 'withdraw',
        'kind_label': 'API Bank Withdraw',
        'partner_id': getattr(partner, 'pk', None),
        'partner_phone': getattr(partner, 'phone', '') or '',
        'partner_name': (
            f"{getattr(partner, 'first_name', '')} {getattr(partner, 'last_name', '')}".strip()
            or getattr(partner, 'phone', '')
        ),
        'partner_business_name': getattr(partner, 'business_name', '') or '',
        'customer_phone': b.customer_phone or '',
        'customer_name': b.customer_name or b.destination_acc_name or '',
        'customer_detail': f"{b.destination_bank_name or b.destination_bank} · {b.destination_acc_no}",
        'amount': str(b.amount),
        'charge': str(b.charge or Decimal('0.00')),
        'balance_before': str(b.balance_before) if b.balance_before is not None else None,
        'balance_after': str(b.balance_after) if b.balance_after is not None else None,
        'status': b.status,
        'reference': b.client_reference or b.merchant_txn_id or f'WTH-{b.pk}',
        'order_id': b.merchant_txn_id or '',
        'provider': 'himalpay',
        'is_check': bool(b.is_check),
        'checked_by_phone': getattr(b.checked_by, 'phone', None) if b.checked_by else None,
        'checked_at': b.checked_at.isoformat() if b.checked_at else None,
        'created_at': b.created_at.isoformat(),
    }


def _serialize_wallet_transfer_row(wt: WalletTransfer) -> dict:
    partner = wt.sender
    recip = wt.recipient
    recip_name = (
        f"{getattr(recip, 'first_name', '')} {getattr(recip, 'last_name', '')}".strip()
        if recip else ''
    )
    return {
        'uid': f'wt-{wt.pk}',
        'model_type': 'wallet_transfer',
        'object_id': wt.pk,
        'kind': 'withdraw',
        'kind_label': 'API Wallet Transfer',
        'partner_id': getattr(partner, 'pk', None),
        'partner_phone': getattr(partner, 'phone', '') or '',
        'partner_name': (
            f"{getattr(partner, 'first_name', '')} {getattr(partner, 'last_name', '')}".strip()
            or getattr(partner, 'phone', '')
        ),
        'partner_business_name': getattr(partner, 'business_name', '') or '',
        'customer_phone': getattr(recip, 'phone', '') or '',
        'customer_name': recip_name,
        'customer_detail': 'MySewa Wallet',
        'amount': str(wt.amount),
        'charge': str(wt.charge or Decimal('0.00')),
        'balance_before': str(wt.sender_balance_before),
        'balance_after': str(wt.sender_balance_after),
        'status': wt.status,
        'reference': wt.client_reference or wt.reference or f'WT-{wt.pk}',
        'order_id': wt.reference or '',
        'provider': 'mysewa_wallet',
        'is_check': bool(wt.is_check),
        'checked_by_phone': getattr(wt.checked_by, 'phone', None) if wt.checked_by else None,
        'checked_at': wt.checked_at.isoformat() if wt.checked_at else None,
        'created_at': wt.created_at.isoformat(),
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsStaffOrShareholder])
def admin_api_portal_dashboard(request):
    today = timezone.localdate()
    week_start = today - timedelta(days=6)

    partners = _api_partners_qs()
    partner_ids = list(partners.values_list('id', flat=True))
    wallet_float = (
        Wallet.objects.filter(user_id__in=partner_ids).aggregate(t=Sum('balance'))['t']
        or Decimal('0.00')
    )

    deps = _api_deposits_qs()
    dep_ok = deps.filter(status=Deposit.STATUS_APPROVED)
    dep_vol = dep_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    dep_today_vol = dep_ok.filter(created_at__date=today).aggregate(t=Sum('amount'))['t'] or Decimal('0.00')

    bts = _api_bank_transfers_qs()
    bt_ok = bts.filter(status='success')
    bt_vol = bt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    bt_today_vol = bt_ok.filter(created_at__date=today).aggregate(t=Sum('amount'))['t'] or Decimal('0.00')

    wts = _api_wallet_transfers_qs()
    wt_ok = wts.filter(status='success')
    wt_vol = wt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    wt_today_vol = wt_ok.filter(created_at__date=today).aggregate(t=Sum('amount'))['t'] or Decimal('0.00')

    unchecked_count = (
        deps.filter(is_check=False).count()
        + bts.filter(is_check=False).count()
        + wts.filter(is_check=False).count()
    )
    checked_count = (
        deps.filter(is_check=True).count()
        + bts.filter(is_check=True).count()
        + wts.filter(is_check=True).count()
    )

    days = [week_start + timedelta(days=i) for i in range(7)]
    dep_by_day = {
        r['day']: float(r['total'] or 0)
        for r in dep_ok.filter(created_at__date__gte=week_start)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(total=Sum('amount'))
    }
    bt_by_day = {
        r['day']: float(r['total'] or 0)
        for r in bt_ok.filter(created_at__date__gte=week_start)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(total=Sum('amount'))
    }
    wt_by_day = {
        r['day']: float(r['total'] or 0)
        for r in wt_ok.filter(created_at__date__gte=week_start)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(total=Sum('amount'))
    }
    volume_series = [
        {
            'date': d.isoformat(),
            'label': d.strftime('%d %b'),
            'deposits': dep_by_day.get(d, 0.0),
            'withdraws': round(bt_by_day.get(d, 0.0) + wt_by_day.get(d, 0.0), 2),
        }
        for d in days
    ]

    recent = []
    for d in deps.select_related('user', 'initiated_by', 'checked_by').order_by('-created_at')[:15]:
        recent.append(_serialize_deposit_row(d))
    for b in bts.select_related('user', 'checked_by').order_by('-created_at')[:15]:
        recent.append(_serialize_bank_transfer_row(b))
    for wt in wts.select_related('sender', 'recipient', 'checked_by').order_by('-created_at')[:10]:
        recent.append(_serialize_wallet_transfer_row(wt))
    recent.sort(key=lambda x: x['created_at'], reverse=True)

    return Response({
        'partners': {
            'total': partners.count(),
            'active': partners.filter(is_api_user=True, is_active=True).count(),
            'payin_enabled': partners.filter(can_api_payin=True).count(),
            'payout_enabled': partners.filter(can_api_payout=True).count(),
            'wallet_float': str(wallet_float),
        },
        'deposits': {
            'total': deps.count(),
            'approved': dep_ok.count(),
            'pending': deps.filter(status__in=(Deposit.STATUS_PENDING, Deposit.STATUS_PROCESSING)).count(),
            'failed': deps.filter(status__in=(Deposit.STATUS_FAILED, Deposit.STATUS_REJECTED, Deposit.STATUS_EXPIRED, Deposit.STATUS_CANCELLED)).count(),
            'volume': str(dep_vol),
            'today_volume': str(dep_today_vol),
        },
        'withdraws': {
            'total': bts.count() + wts.count(),
            'success': bt_ok.count() + wt_ok.count(),
            'pending': bts.filter(status='pending').count(),
            'failed': bts.filter(status='failed').count() + wts.filter(status='failed').count(),
            'volume': str(bt_vol + wt_vol),
            'today_volume': str(bt_today_vol + wt_today_vol),
        },
        'checks': {
            'checked': checked_count,
            'unchecked': unchecked_count,
        },
        'volume_series': volume_series,
        'recent_transactions': recent[:20],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsStaffOrShareholder])
def admin_api_portal_reports(request):
    today = timezone.localdate()
    start, end = _parse_range(request)
    if not end:
        end = today
    if not start:
        start = end - timedelta(days=29)
    if (end - start).days > 365:
        start = end - timedelta(days=365)

    partner_id = (request.query_params.get('partner_id') or '').strip()

    deps = _apply_range(_api_deposits_qs(), start, end)
    bts = _apply_range(_api_bank_transfers_qs(), start, end)
    wts = _apply_range(_api_wallet_transfers_qs(), start, end)
    if partner_id.isdigit():
        pid = int(partner_id)
        deps = deps.filter(Q(initiated_by_id=pid) | Q(user_id=pid))
        bts = bts.filter(user_id=pid)
        wts = wts.filter(sender_id=pid)

    dep_ok = deps.filter(status=Deposit.STATUS_APPROVED)
    bt_ok = bts.filter(status='success')
    wt_ok = wts.filter(status='success')

    dep_vol = dep_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    dep_fees = dep_ok.aggregate(t=Sum('platform_fee'))['t'] or Decimal('0.00')
    bt_vol = bt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    bt_fees = bt_ok.aggregate(t=Sum('charge'))['t'] or Decimal('0.00')
    wt_vol = wt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
    wt_fees = wt_ok.aggregate(t=Sum('charge'))['t'] or Decimal('0.00')

    # Per-partner breakdown
    partners = _api_partners_qs().select_related('wallet').order_by('-date_joined')
    if partner_id.isdigit():
        partners = partners.filter(pk=int(partner_id))

    partner_rows = []
    for p in partners:
        p_deps = deps.filter(Q(initiated_by=p) | Q(user=p))
        p_dep_ok = p_deps.filter(status=Deposit.STATUS_APPROVED)
        p_bts = bts.filter(user=p)
        p_bt_ok = p_bts.filter(status='success')
        p_wts = wts.filter(sender=p)
        p_wt_ok = p_wts.filter(status='success')

        p_dep_vol = p_dep_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
        p_wth_vol = (p_bt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')) + (
            p_wt_ok.aggregate(t=Sum('amount'))['t'] or Decimal('0.00')
        )
        p_checked = (
            p_deps.filter(is_check=True).count()
            + p_bts.filter(is_check=True).count()
            + p_wts.filter(is_check=True).count()
        )
        p_unchecked = (
            p_deps.filter(is_check=False).count()
            + p_bts.filter(is_check=False).count()
            + p_wts.filter(is_check=False).count()
        )
        bal = getattr(getattr(p, 'wallet', None), 'balance', Decimal('0.00')) or Decimal('0.00')
        partner_rows.append({
            'partner_id': p.pk,
            'phone': p.phone,
            'name': f"{p.first_name} {p.last_name}".strip() or p.phone,
            'business_name': getattr(p, 'business_name', '') or '',
            'wallet_balance': str(bal),
            'deposit_count': p_dep_ok.count(),
            'deposit_volume': str(p_dep_vol),
            'withdraw_count': p_bt_ok.count() + p_wt_ok.count(),
            'withdraw_volume': str(p_wth_vol),
            'checked_count': p_checked,
            'unchecked_count': p_unchecked,
        })

    dep_daily = {
        r['day']: float(r['total'] or 0)
        for r in dep_ok.annotate(day=TruncDate('created_at')).values('day').annotate(total=Sum('amount'))
    }
    bt_daily = {
        r['day']: float(r['total'] or 0)
        for r in bt_ok.annotate(day=TruncDate('created_at')).values('day').annotate(total=Sum('amount'))
    }
    wt_daily = {
        r['day']: float(r['total'] or 0)
        for r in wt_ok.annotate(day=TruncDate('created_at')).values('day').annotate(total=Sum('amount'))
    }
    series = []
    cur = start
    while cur <= end:
        series.append({
            'date': cur.isoformat(),
            'label': cur.strftime('%d %b'),
            'deposits': dep_daily.get(cur, 0.0),
            'withdraws': round(bt_daily.get(cur, 0.0) + wt_daily.get(cur, 0.0), 2),
        })
        cur += timedelta(days=1)

    return Response({
        'start_date': start.isoformat(),
        'end_date': end.isoformat(),
        'summary': {
            'deposit_count': deps.count(),
            'deposit_success_count': dep_ok.count(),
            'deposit_volume': str(dep_vol),
            'deposit_fees': str(dep_fees),
            'withdraw_count': bts.count() + wts.count(),
            'withdraw_success_count': bt_ok.count() + wt_ok.count(),
            'withdraw_volume': str(bt_vol + wt_vol),
            'withdraw_fees': str(bt_fees + wt_fees),
            'checked_count': (
                deps.filter(is_check=True).count()
                + bts.filter(is_check=True).count()
                + wts.filter(is_check=True).count()
            ),
            'unchecked_count': (
                deps.filter(is_check=False).count()
                + bts.filter(is_check=False).count()
                + wts.filter(is_check=False).count()
            ),
        },
        'partner_breakdown': partner_rows,
        'volume_series': series,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsStaffOrShareholder])
def admin_api_portal_transactions(request):
    kind = (request.query_params.get('kind') or 'all').strip().lower()
    status_filter = (request.query_params.get('status') or '').strip().lower()
    check_filter = (request.query_params.get('is_check') or 'all').strip().lower()
    partner_id = (request.query_params.get('partner_id') or '').strip()
    q = (request.query_params.get('q') or '').strip()
    start, end = _parse_range(request)

    rows = []

    if kind in ('all', 'deposit'):
        dqs = _apply_range(
            _api_deposits_qs().select_related('user', 'initiated_by', 'checked_by'),
            start,
            end,
        )
        if partner_id.isdigit():
            pid = int(partner_id)
            dqs = dqs.filter(Q(initiated_by_id=pid) | Q(user_id=pid))
        if status_filter:
            mapped_status = 'approved' if status_filter == 'success' else status_filter
            dqs = dqs.filter(status=mapped_status)
        if check_filter in ('true', '1', 'checked'):
            dqs = dqs.filter(is_check=True)
        elif check_filter in ('false', '0', 'unchecked'):
            dqs = dqs.filter(is_check=False)
        if q:
            dqs = dqs.filter(
                Q(user__phone__icontains=q)
                | Q(initiated_by__phone__icontains=q)
                | Q(initiated_by__business_name__icontains=q)
                | Q(customer_phone__icontains=q)
                | Q(customer_name__icontains=q)
                | Q(client_reference__icontains=q)
                | Q(purchase_order_identifier__icontains=q)
                | Q(transaction_id__icontains=q)
            )
        for d in dqs.order_by('-created_at')[:300]:
            rows.append(_serialize_deposit_row(d))

    if kind in ('all', 'withdraw'):
        bqs = _apply_range(
            _api_bank_transfers_qs().select_related('user', 'checked_by'),
            start,
            end,
        )
        if partner_id.isdigit():
            bqs = bqs.filter(user_id=int(partner_id))
        if status_filter:
            bqs = bqs.filter(status=status_filter)
        if check_filter in ('true', '1', 'checked'):
            bqs = bqs.filter(is_check=True)
        elif check_filter in ('false', '0', 'unchecked'):
            bqs = bqs.filter(is_check=False)
        if q:
            bqs = bqs.filter(
                Q(user__phone__icontains=q)
                | Q(user__business_name__icontains=q)
                | Q(customer_phone__icontains=q)
                | Q(customer_name__icontains=q)
                | Q(destination_acc_no__icontains=q)
                | Q(destination_acc_name__icontains=q)
                | Q(client_reference__icontains=q)
                | Q(merchant_txn_id__icontains=q)
            )
        for b in bqs.order_by('-created_at')[:300]:
            rows.append(_serialize_bank_transfer_row(b))

        wqs = _apply_range(
            _api_wallet_transfers_qs().select_related('sender', 'recipient', 'checked_by'),
            start,
            end,
        )
        if partner_id.isdigit():
            wqs = wqs.filter(sender_id=int(partner_id))
        if status_filter:
            wqs = wqs.filter(status=status_filter)
        if check_filter in ('true', '1', 'checked'):
            wqs = wqs.filter(is_check=True)
        elif check_filter in ('false', '0', 'unchecked'):
            wqs = wqs.filter(is_check=False)
        if q:
            wqs = wqs.filter(
                Q(sender__phone__icontains=q)
                | Q(sender__business_name__icontains=q)
                | Q(recipient__phone__icontains=q)
                | Q(client_reference__icontains=q)
                | Q(reference__icontains=q)
            )
        for wt in wqs.order_by('-created_at')[:200]:
            rows.append(_serialize_wallet_transfer_row(wt))

    rows.sort(key=lambda x: x['created_at'], reverse=True)

    if (request.query_params.get('export') or '').strip().lower() == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="api-partner-transactions.csv"'
        writer = csv.writer(resp)
        writer.writerow([
            'uid', 'kind', 'partner_phone', 'partner_business', 'customer_phone',
            'customer_name', 'customer_detail', 'amount', 'charge',
            'balance_before', 'balance_after', 'status', 'reference', 'is_check', 'created_at',
        ])
        for r in rows:
            writer.writerow([
                r['uid'], r['kind'], r['partner_phone'], r['partner_business_name'],
                r['customer_phone'], r['customer_name'], r['customer_detail'],
                r['amount'], r['charge'], r['balance_before'] or '', r['balance_after'] or '',
                r['status'], r['reference'], r['is_check'], r['created_at'],
            ])
        return resp

    return Response({
        'items': rows,
        'stats': {
            'total': len(rows),
            'checked': sum(1 for r in rows if r['is_check']),
            'unchecked': sum(1 for r in rows if not r['is_check']),
            'deposits': sum(1 for r in rows if r['kind'] == 'deposit'),
            'withdraws': sum(1 for r in rows if r['kind'] == 'withdraw'),
        },
        'can_toggle_check': bool(request.user.is_superuser),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsStaffUser])
def admin_api_portal_toggle_check(request):
    """Toggle is_check (True/False) on an API deposit or withdraw transaction. Super Admin ONLY."""
    if not getattr(request.user, 'is_superuser', False):
        return Response(
            {'error': 'Only Super Admin can check or uncheck transactions.'},
            status=status.HTTP_403_FORBIDDEN,
        )

    model_type = str(request.data.get('model_type') or '').strip().lower()
    object_id = request.data.get('object_id')
    try:
        object_id = int(object_id)
    except (TypeError, ValueError):
        return Response({'error': 'Valid object_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

    model_map = {
        'deposit': Deposit,
        'bank_transfer': BankTransferTransaction,
        'wallet_transfer': WalletTransfer,
    }
    model_cls = model_map.get(model_type)
    if model_cls is None:
        return Response(
            {'error': 'model_type must be deposit, bank_transfer, or wallet_transfer.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    obj = model_cls.objects.filter(pk=object_id).first()
    if obj is None:
        return Response({'error': 'Transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

    if 'is_check' in request.data and request.data.get('is_check') is not None:
        new_val = request.data.get('is_check') in (True, 'true', 'True', '1', 1)
    else:
        new_val = not bool(obj.is_check)

    obj.is_check = new_val
    if new_val:
        obj.checked_by = request.user
        obj.checked_at = timezone.now()
    else:
        obj.checked_by = None
        obj.checked_at = None
    obj.save(update_fields=['is_check', 'checked_by', 'checked_at'])

    log_security_event(
        user=request.user,
        action='api_txn_check_toggled',
        request=request,
        details={
            'model_type': model_type,
            'object_id': object_id,
            'is_check': new_val,
        },
    )
    return Response({
        'model_type': model_type,
        'object_id': object_id,
        'is_check': bool(obj.is_check),
        'checked_by_phone': getattr(obj.checked_by, 'phone', None) if obj.checked_by else None,
        'checked_at': obj.checked_at.isoformat() if obj.checked_at else None,
    })
