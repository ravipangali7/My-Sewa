from django.db import connection, models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import FileExtensionValidator, MinValueValidator, MaxValueValidator
from decimal import Decimal
import json
import os
import uuid


_authtoken_table_ready = False


def _ensure_authtoken_table():
    """
    Create authtoken_token if deploy skipped `migrate authtoken`.
    TokenAuthentication queries this table on every authenticated request;
    a missing table 500s wallet history, login token create, and all APIs.
    """
    global _authtoken_table_ready
    if _authtoken_table_ready:
        return False

    table = 'authtoken_token'
    try:
        names = connection.introspection.table_names()
        if table in names:
            _authtoken_table_ready = True
            return False
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.db.migrations.loader import MigrationLoader
    from django.db.migrations.recorder import MigrationRecorder
    from rest_framework.authtoken.models import Token

    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(Token)
    except Exception:
        if table in connection.introspection.table_names():
            _authtoken_table_ready = True
            return False
        raise

    recorder = MigrationRecorder(connection)
    try:
        loader = MigrationLoader(connection, ignore_no_migrations=True)
        for app_label, name in loader.disk_migrations:
            if app_label != 'authtoken':
                continue
            if not recorder.migration_qs.filter(app=app_label, name=name).exists():
                recorder.record_applied(app_label, name)
    except Exception:
        if not recorder.migration_qs.filter(app='authtoken', name='0001_initial').exists():
            recorder.record_applied('authtoken', '0001_initial')

    _authtoken_table_ready = True
    return True


_settings_table_ready = False


def _ensure_settings_table():
    """
    Create core_settings if the connected DB is empty or migrate was skipped.
    /api/settings/ calls Settings.load() on every page load; a missing table 500s the SPA.
    """
    global _settings_table_ready
    if _settings_table_ready:
        return False

    table = 'core_settings'
    try:
        names = connection.introspection.table_names()
        if table in names:
            _settings_table_ready = True
            return False
        # Empty/wrong sqlite file (no users) — do not create a decoy settings row.
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.apps import apps
    from django.db.migrations.recorder import MigrationRecorder

    model = apps.get_model('core', 'Settings')
    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
    except Exception:
        if table in connection.introspection.table_names():
            _settings_table_ready = True
            return False
        raise

    recorder = MigrationRecorder(connection)
    if not recorder.migration_qs.filter(app='core', name='0006_settings_config').exists():
        if recorder.migration_qs.filter(app='core', name='0005_deposit_rejection_reason').exists():
            recorder.record_applied('core', '0006_settings_config')

    _settings_table_ready = True
    return True


_settings_app_update_columns_ready = False


def _ensure_settings_app_update_columns():
    """Add Settings auto-update columns if deploy skipped migrate 0038."""
    global _settings_app_update_columns_ready
    if _settings_app_update_columns_ready:
        return False

    table = 'core_settings'
    try:
        names = connection.introspection.table_names()
        if table not in names:
            return False
        with connection.cursor() as cursor:
            existing = {
                col.name
                for col in connection.introspection.get_table_description(cursor, table)
            }
    except Exception:
        return False

    needed = ('auto_update_enabled', 'app_version', 'apk')
    missing = [name for name in needed if name not in existing]
    if not missing:
        _settings_app_update_columns_ready = True
        return False

    from django.apps import apps

    model = apps.get_model('core', 'Settings')
    try:
        with connection.schema_editor() as schema_editor:
            for name in missing:
                schema_editor.add_field(model, model._meta.get_field(name))
    except Exception:
        try:
            with connection.cursor() as cursor:
                existing = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, table)
                }
            if all(name in existing for name in needed):
                _settings_app_update_columns_ready = True
                return False
        except Exception:
            pass
        raise

    _settings_app_update_columns_ready = True
    return True


_remittance_citizenship_columns_ready = False


def _record_remittance_citizenship_migration():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    name = '0040_remittance_citizenship_images'
    if recorder.migration_qs.filter(app='core', name=name).exists():
        return
    if recorder.migration_qs.filter(app='core', name='0039_wallet_transaction_block_statement').exists():
        recorder.record_applied('core', name)


def _ensure_remittance_citizenship_columns():
    """Add remittance citizenship image columns if deploy skipped migrate 0040."""
    global _remittance_citizenship_columns_ready
    if _remittance_citizenship_columns_ready:
        return False

    table = 'core_remittancetransaction'
    try:
        names = connection.introspection.table_names()
        if table not in names:
            return False
        with connection.cursor() as cursor:
            existing = {
                col.name
                for col in connection.introspection.get_table_description(cursor, table)
            }
    except Exception:
        return False

    needed = ('citizenship_front', 'citizenship_back')
    missing = [name for name in needed if name not in existing]
    if not missing:
        _remittance_citizenship_columns_ready = True
        _record_remittance_citizenship_migration()
        return False

    from django.apps import apps

    model = apps.get_model('core', 'RemittanceTransaction')
    try:
        with connection.schema_editor() as schema_editor:
            for name in missing:
                schema_editor.add_field(model, model._meta.get_field(name))
    except Exception:
        try:
            with connection.cursor() as cursor:
                existing = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, table)
                }
            if all(name in existing for name in needed):
                _remittance_citizenship_columns_ready = True
                _record_remittance_citizenship_migration()
                return False
        except Exception:
            pass
        raise

    _remittance_citizenship_columns_ready = True
    _record_remittance_citizenship_migration()
    return True


def _ensure_electricity_bill_table():
    """
    Create core_electricitybilltransaction if deploy skipped migrate 0031.
    Wallet history queries this model; a missing table 500s the whole endpoint.
    """
    from django.db.migrations.recorder import MigrationRecorder

    table = 'core_electricitybilltransaction'

    def _record_0031_if_possible():
        recorder = MigrationRecorder(connection)
        if recorder.migration_qs.filter(app='core', name='0031_electricity_bill').exists():
            return
        # Only safe to mark applied when 0030 is already recorded (matches deps).
        if recorder.migration_qs.filter(app='core', name='0030_home_popup').exists():
            recorder.record_applied('core', '0031_electricity_bill')

    if table in connection.introspection.table_names():
        _record_0031_if_possible()
        return False

    from django.apps import apps

    model = apps.get_model('core', 'ElectricityBillTransaction')
    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
    except Exception:
        if table in connection.introspection.table_names():
            _record_0031_if_possible()
            return False
        raise

    _record_0031_if_possible()
    return True



_saved_device_table_ready = False


def _ensure_saved_device_table():
    """Create core_saveddeviceaccount if migration is not yet applied."""
    global _saved_device_table_ready
    if _saved_device_table_ready:
        return False
    table = 'core_saveddeviceaccount'
    try:
        names = connection.introspection.table_names()
        if table in names:
            _saved_device_table_ready = True
            return False
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.apps import apps
    try:
        model = apps.get_model('core', 'SavedDeviceAccount')
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
        _saved_device_table_ready = True
        return True
    except Exception:
        if table in connection.introspection.table_names():
            _saved_device_table_ready = True
            return False
    return False


def _ensure_push_notification_table():
    """Create core_pushnotification if deploy skipped migrate 0037."""
    table = 'core_pushnotification'
    try:
        if table in connection.introspection.table_names():
            return False
        if 'core_customuser' not in connection.introspection.table_names():
            return False
    except Exception:
        return False

    from django.apps import apps
    from django.db.migrations.recorder import MigrationRecorder

    model = apps.get_model('core', 'PushNotification')
    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
    except Exception:
        if table in connection.introspection.table_names():
            return False
        raise

    recorder = MigrationRecorder(connection)
    if not recorder.migration_qs.filter(app='core', name='0037_push_notification').exists():
        if recorder.migration_qs.filter(
            app='core',
            name='0036_merge_0035_popup_index_user_feature_access',
        ).exists():
            recorder.record_applied('core', '0037_push_notification')
    return True


_wallet_transfer_table_ready = False


def _record_wallet_transfer_migrations():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    if not recorder.migration_qs.filter(app='core', name='0040_wallet_transfer').exists():
        if recorder.migration_qs.filter(
            app='core', name='0039_wallet_transaction_block_statement',
        ).exists():
            recorder.record_applied('core', '0040_wallet_transfer')
    if (
        recorder.migration_qs.filter(app='core', name='0040_wallet_transfer').exists()
        and recorder.migration_qs.filter(
            app='core', name='0040_remittance_citizenship_images',
        ).exists()
        and not recorder.migration_qs.filter(
            app='core', name='0041_merge_wallet_transfer_and_citizenship_images',
        ).exists()
    ):
        recorder.record_applied('core', '0041_merge_wallet_transfer_and_citizenship_images')


def _ensure_wallet_transfer_table():
    """
    Create core_wallettransfer if deploy skipped migrate 0040.
    /api/wallet-transfer/history/ queries this model; a missing table 500s the endpoint.
    """
    global _wallet_transfer_table_ready
    if _wallet_transfer_table_ready:
        return False

    table = 'core_wallettransfer'
    try:
        names = connection.introspection.table_names()
        if table in names:
            _record_wallet_transfer_migrations()
            _wallet_transfer_table_ready = True
            return False
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.apps import apps

    model = apps.get_model('core', 'WalletTransfer')
    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
    except Exception:
        if table in connection.introspection.table_names():
            _record_wallet_transfer_migrations()
            _wallet_transfer_table_ready = True
            return False
        raise

    _record_wallet_transfer_migrations()
    _wallet_transfer_table_ready = True
    return True


_checkout_session_table_ready = False


def _record_checkout_session_migration():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    name = '0065_checkoutsession'
    if recorder.migration_qs.filter(app='core', name=name).exists():
        return
    if recorder.migration_qs.filter(
        app='core', name='0064_merge_0063_alter_and_0063_checkout',
    ).exists():
        recorder.record_applied('core', name)


def _ensure_checkout_session_table():
    """
    Create core_checkoutsession if deploy skipped migrate 0065.
    POST /api/deposit/checkout/initiate/ queries this model; a missing table 500s Deposit.
    """
    global _checkout_session_table_ready
    if _checkout_session_table_ready:
        return False

    table = 'core_checkoutsession'
    try:
        names = connection.introspection.table_names()
        if table in names:
            _record_checkout_session_migration()
            _checkout_session_table_ready = True
            return False
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.apps import apps

    model = apps.get_model('core', 'CheckoutSession')
    try:
        with connection.schema_editor() as schema_editor:
            schema_editor.create_model(model)
    except Exception:
        if table in connection.introspection.table_names():
            _record_checkout_session_migration()
            _checkout_session_table_ready = True
            return False
        raise

    _record_checkout_session_migration()
    _checkout_session_table_ready = True
    return True


_api_fund_transfer_ready = False


def _record_api_fund_transfer_migration():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    name = '0066_api_fund_transfer'
    if recorder.migration_qs.filter(app='core', name=name).exists():
        return
    if recorder.migration_qs.filter(app='core', name='0065_checkoutsession').exists():
        recorder.record_applied('core', name)


def _ensure_api_fund_transfer():
    """Add API user columns and fund-transfer API tables if migrate 0066 was skipped."""
    global _api_fund_transfer_ready
    if _api_fund_transfer_ready:
        return False

    try:
        names = connection.introspection.table_names()
        if 'core_customuser' not in names:
            return False
        with connection.cursor() as cursor:
            user_cols = {
                col.name
                for col in connection.introspection.get_table_description(cursor, 'core_customuser')
            }
    except Exception:
        return False

    from django.apps import apps

    user_model = apps.get_model('core', 'CustomUser')
    needed_user = (
        'is_api_user', 'is_ggr_user', 'api_key', 'api_key_created_at', 'api_key_updated_at', 'api_last_used_at',
        'can_api_payin', 'can_api_payout', 'api_webhook_url', 'api_return_url',
        'pan_no', 'pan_document', 'company_registration_no', 'company_registration_document',
        'citizenship_front', 'citizenship_back',
        'api_deposit_percent', 'api_withdraw_percent',
    )
    missing_user = [name for name in needed_user if name not in user_cols]
    if missing_user:
        try:
            with connection.schema_editor() as schema_editor:
                for name in missing_user:
                    schema_editor.add_field(user_model, user_model._meta.get_field(name))
        except Exception:
            pass

    # Ensure MySQL has database-level DEFAULT values for new columns on core_customuser
    # so strict mode (1364) never trips on missing fields during INSERTs.
    if connection.vendor == 'mysql':
        try:
            with connection.cursor() as cursor:
                for col_name, def_val in (
                    ('can_api_payout', '1'),
                    ('can_api_payin', '0'),
                    ('pan_no', "''"),
                    ('company_registration_no', "''"),
                ):
                    try:
                        cursor.execute(f"ALTER TABLE core_customuser ALTER COLUMN {col_name} SET DEFAULT {def_val}")
                    except Exception:
                        pass
        except Exception:
            pass

    wt_table = 'core_wallettransfer'
    if wt_table in names:
        try:
            with connection.cursor() as cursor:
                wt_cols = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, wt_table)
                }
            wt_model = apps.get_model('core', 'WalletTransfer')
            missing_wt = [name for name in ('source', 'client_reference') if name not in wt_cols]
            if missing_wt:
                with connection.schema_editor() as schema_editor:
                    for name in missing_wt:
                        schema_editor.add_field(wt_model, wt_model._meta.get_field(name))
        except Exception:
            pass

    bt_table = 'core_banktransfertransaction'
    if bt_table in names:
        try:
            with connection.cursor() as cursor:
                bt_cols = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, bt_table)
                }
            bt_model = apps.get_model('core', 'BankTransferTransaction')
            missing_bt = [name for name in ('source', 'client_reference') if name not in bt_cols]
            if missing_bt:
                with connection.schema_editor() as schema_editor:
                    for name in missing_bt:
                        schema_editor.add_field(bt_model, bt_model._meta.get_field(name))
        except Exception:
            pass

    extra_tables = (
        ('core_apiidempotencyrecord', 'ApiIdempotencyRecord'),
        ('core_apifundtransferlog', 'ApiFundTransferLog'),
    )
    try:
        names = connection.introspection.table_names()
        with connection.schema_editor() as schema_editor:
            for table, model_name in extra_tables:
                if table in names:
                    continue
                schema_editor.create_model(apps.get_model('core', model_name))
    except Exception:
        pass

    try:
        names = connection.introspection.table_names()
        with connection.cursor() as cursor:
            user_cols = {
                col.name
                for col in connection.introspection.get_table_description(cursor, 'core_customuser')
            }
        if all(name in user_cols for name in needed_user) and all(
            table in names for table, _ in extra_tables
        ):
            _record_api_fund_transfer_migration()
            _api_fund_transfer_ready = True
            return True
    except Exception:
        return False
    return False


_support_chat_tables_ready = False

_SUPPORT_CHAT_TABLES = (
    ('core_supportchatthread', 'SupportChatThread'),
    ('core_supportchatreadstate', 'SupportChatReadState'),
    ('core_supportchatmessage', 'SupportChatMessage'),
)


def _record_support_chat_migration():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    name = '0047_support_chat'
    if recorder.migration_qs.filter(app='core', name=name).exists():
        return
    if recorder.migration_qs.filter(app='core', name='0046_merge_0045_apk_and_hierarchy').exists():
        recorder.record_applied('core', name)


def _ensure_support_chat_tables():
    """
    Create support-chat tables if deploy skipped migrate 0047.
    GET /api/support-chat/unread/ queries SupportChatThread on every poll;
    a missing table 500s the SPA.
    """
    global _support_chat_tables_ready
    if _support_chat_tables_ready:
        return False

    try:
        names = set(connection.introspection.table_names())
        missing = [item for item in _SUPPORT_CHAT_TABLES if item[0] not in names]
        if not missing:
            _record_support_chat_migration()
            _support_chat_tables_ready = True
            return False
        if 'core_customuser' not in names:
            return False
    except Exception:
        return False

    from django.apps import apps

    created_any = False
    for table, model_name in missing:
        model = apps.get_model('core', model_name)
        try:
            with connection.schema_editor() as schema_editor:
                schema_editor.create_model(model)
            created_any = True
        except Exception:
            if table in connection.introspection.table_names():
                continue
            raise

    names = set(connection.introspection.table_names())
    if all(table in names for table, _model in _SUPPORT_CHAT_TABLES):
        _record_support_chat_migration()
        _support_chat_tables_ready = True
    return created_any


_support_chat_attachment_columns_ready = False
_SUPPORT_CHAT_ATTACHMENT_COLUMNS = (
    'kind',
    'attachment',
    'attachment_name',
    'attachment_size',
    'attachment_content_type',
    'client_nonce',
)


def _record_support_chat_attachment_migration():
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connection)
    name = '0055_support_chat_attachments'
    if recorder.migration_qs.filter(app='core', name=name).exists():
        return
    if recorder.migration_qs.filter(app='core', name='0054_wallet_balance_issue').exists():
        recorder.record_applied('core', name)


def _ensure_support_chat_attachment_columns():
    """Add attachment columns if deploy skipped migrate 0055."""
    global _support_chat_attachment_columns_ready
    if _support_chat_attachment_columns_ready:
        return False

    _ensure_support_chat_tables()
    table = 'core_supportchatmessage'
    try:
        names = connection.introspection.table_names()
        if table not in names:
            return False
        with connection.cursor() as cursor:
            existing = {
                col.name
                for col in connection.introspection.get_table_description(cursor, table)
            }
    except Exception:
        return False

    missing = [name for name in _SUPPORT_CHAT_ATTACHMENT_COLUMNS if name not in existing]
    if not missing:
        _support_chat_attachment_columns_ready = True
        _record_support_chat_attachment_migration()
        return False

    from django.apps import apps

    model = apps.get_model('core', 'SupportChatMessage')
    try:
        with connection.schema_editor() as schema_editor:
            for name in missing:
                schema_editor.add_field(model, model._meta.get_field(name))
    except Exception:
        try:
            with connection.cursor() as cursor:
                existing = {
                    col.name
                    for col in connection.introspection.get_table_description(cursor, table)
                }
            if all(name in existing for name in _SUPPORT_CHAT_ATTACHMENT_COLUMNS):
                _support_chat_attachment_columns_ready = True
                _record_support_chat_attachment_migration()
                return False
        except Exception:
            pass
        raise

    _support_chat_attachment_columns_ready = True
    _record_support_chat_attachment_migration()
    return True


def _support_chat_file_storage():
    from django.conf import settings
    from django.core.files.storage import FileSystemStorage

    root = os.path.join(
        getattr(settings, 'PRIVATE_MEDIA_ROOT', os.path.join(settings.BASE_DIR, 'private_media')),
        'support_chat',
    )
    os.makedirs(root, exist_ok=True)
    return FileSystemStorage(location=root, base_url=None)


def support_chat_attachment_upload_to(instance, filename):
    ext = os.path.splitext(filename or '')[1].lower()[:16]
    thread_id = getattr(instance, 'thread_id', None) or 'new'
    return f'{thread_id}/{uuid.uuid4().hex}{ext}'


class CustomUserManager(BaseUserManager):
    """Custom user manager where phone is the unique identifier"""
    
    def create_user(self, phone, password=None, **extra_fields):
        """Create and save a regular user with the given phone and password"""
        if not phone:
            raise ValueError('The phone field must be set')
        # Ensure is_active and default partner fields are set if not explicitly provided
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('can_api_payout', True)
        extra_fields.setdefault('can_api_payin', False)
        extra_fields.setdefault('pan_no', '')
        extra_fields.setdefault('company_registration_no', '')
        user = self.model(phone=phone, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra_fields):
        """Create and save a superuser with the given phone and password"""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(phone, password, **extra_fields)


class CustomUser(AbstractUser):
    """Custom User model with phone number as authentication field"""
    ACCOUNT_STATUS_PENDING = 'pending'
    ACCOUNT_STATUS_APPROVED = 'approved'  # displayed as "Active" in the UI
    ACCOUNT_STATUS_CHOICES = [
        (ACCOUNT_STATUS_PENDING, 'Pending'),
        (ACCOUNT_STATUS_APPROVED, 'Active'),
    ]

    # Make username nullable since we're using phone as USERNAME_FIELD
    username = models.CharField(max_length=150, blank=True, null=True)
    
    phone = models.CharField(
        max_length=50,
        unique=True,
        help_text="Phone number (any length, any starting digit)"
    )
    email = models.EmailField(blank=True, null=True)
    first_name = models.CharField(max_length=30, blank=True)
    last_name = models.CharField(max_length=30, blank=True)
    nickname = models.CharField(
        max_length=60,
        blank=True,
        default='',
        help_text="Display / profile nickname (editable after KYC).",
    )
    business_name = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text="Business or shop name shown on the profile.",
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        null=True,
        blank=True,
        help_text="Profile picture",
    )
    account_status = models.CharField(
        max_length=20,
        choices=ACCOUNT_STATUS_CHOICES,
        default=ACCOUNT_STATUS_APPROVED,
        db_index=True,
        help_text="Pending users can log in but cannot perform transactions until set to Active.",
    )
    can_fund_transfer = models.BooleanField(
        default=True,
        db_index=True,
        help_text="When enabled, this user can perform fund transfers.",
    )
    can_wallet_adjust = models.BooleanField(
        default=True,
        db_index=True,
        help_text=(
            "When enabled, this user can transfer wallet balance to another MySewa user. "
            "Staff with this enabled can also perform admin wallet adjustments (manual load / debit)."
        ),
    )
    can_remittance_transfer = models.BooleanField(
        default=True,
        db_index=True,
        help_text="When enabled, this user can look up and receive remittance fund transfers.",
    )
    can_api_payin = models.BooleanField(
        default=False,
        db_default=False,
        db_index=True,
        help_text=(
            "When enabled (and is_api_user), this account may call the Payin / Wallet Load API "
            "to initiate PayBridgeNP checkout that credits another MySewa user's wallet."
        ),
    )
    can_api_payout = models.BooleanField(
        default=True,
        db_default=True,
        db_index=True,
        help_text=(
            "When enabled (and is_api_user), this account may call the Fund Transfer / Payout API "
            "to transfer funds or request bank payouts."
        ),
    )

    pan_no = models.CharField(
        max_length=50,
        blank=True,
        default='',
        db_default='',
        help_text="Business PAN / Tax ID number for API Partner.",
    )
    pan_document = models.FileField(
        upload_to='api_partners/pan/',
        null=True,
        blank=True,
        help_text="Business PAN certificate / document.",
    )
    company_registration_no = models.CharField(
        max_length=100,
        blank=True,
        default='',
        db_default='',
        help_text="Company / Business registration number.",
    )
    company_registration_document = models.FileField(
        upload_to='api_partners/company/',
        null=True,
        blank=True,
        help_text="Company registration certificate / document.",
    )
    citizenship_front = models.FileField(
        upload_to='api_partners/citizenship/',
        null=True,
        blank=True,
        help_text="Citizenship / ID card front image.",
    )
    citizenship_back = models.FileField(
        upload_to='api_partners/citizenship/',
        null=True,
        blank=True,
        help_text="Citizenship / ID card back image.",
    )

    @property
    def citizenship_no(self):
        return self.citizenship_number or ''

    @citizenship_no.setter
    def citizenship_no(self, value):
        self.citizenship_number = (value or '').strip()

    ROLE_CUSTOMER = 'customer'
    ROLE_USER = 'customer'
    ROLE_DEALER = 'dealer'
    ROLE_SHAREHOLDER = 'shareholder'
    ROLE_AGENT = 'agent'  # legacy; migrated to User
    ROLE_SUB_AGENT = 'sub_agent'  # legacy; migrated to User
    ROLE_CHOICES = [
        (ROLE_CUSTOMER, 'User'),
        (ROLE_DEALER, 'Dealer'),
        (ROLE_SHAREHOLDER, 'Shareholder'),
    ]
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_CUSTOMER,
        db_index=True,
        help_text="Business role: Admin (staff) → Dealer → User. A User may optionally be assigned to a Dealer.",
    )
    share_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Percentage share of platform service fees allocated to this shareholder.",
    )
    assigned_dealer = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='network_users',
        limit_choices_to={'role': 'dealer'},
        help_text="Optional Dealer this User belongs to. Used for commission. Not required.",
    )
    parent_agent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sub_agents',
        limit_choices_to={'role': 'agent'},
        help_text="Parent Agent for nested Sub-Agent accounts. Optional when a Dealer creates a Sub-Agent directly.",
    )
    assigned_sub_agent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_customers',
        limit_choices_to={'role': 'sub_agent'},
        help_text="Sub-Agent this customer belongs to, if any. Dealer is still assigned_dealer.",
    )
    transaction_pin = models.CharField(
        max_length=128,
        blank=True,
        default='',
        help_text="Hashed transaction PIN (exactly 4 digits). Empty if not set.",
    )
    login_biometric_enabled = models.BooleanField(
        default=False,
        help_text="User preference: allow biometric login on enrolled devices. No biometric templates are stored.",
    )
    transaction_pin_biometric_enabled = models.BooleanField(
        default=False,
        help_text="User preference: allow biometric confirmation instead of typing the transaction PIN. No biometric templates are stored.",
    )
    date_of_birth = models.DateField(
        null=True,
        blank=True,
        help_text="Date of birth (AD). Required for new registrations; nullable for legacy users.",
    )

    KYC_STATUS_NOT_SUBMITTED = 'not_submitted'
    KYC_STATUS_PENDING = 'pending'
    KYC_STATUS_APPROVED = 'approved'
    KYC_STATUS_REJECTED = 'rejected'
    KYC_STATUS_CHOICES = [
        (KYC_STATUS_NOT_SUBMITTED, 'Not Submitted'),
        (KYC_STATUS_PENDING, 'Pending'),
        (KYC_STATUS_APPROVED, 'Approved'),
        (KYC_STATUS_REJECTED, 'Rejected'),
    ]

    kyc_status = models.CharField(
        max_length=20,
        choices=KYC_STATUS_CHOICES,
        default=KYC_STATUS_NOT_SUBMITTED,
        db_index=True,
        help_text="Denormalized KYC status for fast access checks and field locking.",
    )
    citizenship_number = models.CharField(
        max_length=50,
        blank=True,
        default='',
        help_text="Citizenship / national ID number from the latest KYC submission.",
    )
    is_api_user = models.BooleanField(
        default=False,
        db_index=True,
        help_text="When True, this user may authenticate to the Fund Transfer API with an API key.",
    )
    api_deposit_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Custom Deposit API percentage cut for this user (default 2.50% if not set).",
    )
    api_withdraw_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Custom Withdraw API percentage cut for this user (default 3.00% if not set).",
    )

    @property
    def is_api(self):
        return bool(self.is_api_user)

    @is_api.setter
    def is_api(self, value):
        self.is_api_user = bool(value)

    def get_api_deposit_percent(self) -> Decimal:
        if self.api_deposit_percent is not None:
            return Decimal(str(self.api_deposit_percent))
        try:
            from .services.ggr_service import get_service_fee_config
            cfg = get_service_fee_config()
            if cfg and cfg.payment_api_deposit_percent is not None:
                return Decimal(str(cfg.payment_api_deposit_percent))
        except Exception:
            pass
        return Decimal('2.50')

    def get_api_withdraw_percent(self) -> Decimal:
        if self.api_withdraw_percent is not None:
            return Decimal(str(self.api_withdraw_percent))
        try:
            from .services.ggr_service import get_service_fee_config
            cfg = get_service_fee_config()
            if cfg and cfg.payment_api_withdraw_percent is not None:
                return Decimal(str(cfg.payment_api_withdraw_percent))
        except Exception:
            pass
        return Decimal('3.00')

    is_ggr_user = models.BooleanField(
        default=False,
        db_index=True,
        help_text="When True, this user is permitted to use GGR Coin services and game event APIs.",
    )

    @property
    def is_ggr(self):
        return bool(self.is_ggr_user)

    @is_ggr.setter
    def is_ggr(self, value):
        self.is_ggr_user = bool(value)
    api_key = models.CharField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
        help_text="Unique API credential. Empty for non-API users. Never log this value.",
    )
    api_key_created_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the first API key was issued for this user.",
    )
    api_key_updated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the API key was last generated or regenerated.",
    )
    api_last_used_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this API key last authenticated successfully.",
    )
    api_webhook_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        help_text=(
            "Developer callback URL for Payin (PayBridgeNP) results. "
            "MySewa POSTs the verified payment outcome here after wallet credit. "
            "Mapped via deposit.initiated_by — never taken from client redirect alone. "
            "This is server-to-server only; the player browser is never sent here."
        ),
    )
    api_return_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        help_text=(
            "Optional player browser return URL after a successful API Payin. "
            "Use a game/app page (not the webhook API). Leave empty to show "
            "MySewa's Payment Successful page."
        ),
    )

    # Use phone as the authentication field
    USERNAME_FIELD = 'phone'
    REQUIRED_FIELDS = []  # Remove email from required fields

    @property
    def is_account_approved(self):
        """Staff/superusers are always treated as approved for business activity."""
        if self.is_staff or self.is_superuser:
            return True
        return self.account_status == self.ACCOUNT_STATUS_APPROVED

    @property
    def is_kyc_approved(self):
        if self.is_staff or self.is_superuser:
            return True
        return self.kyc_status == self.KYC_STATUS_APPROVED

    @property
    def is_kyc_verified(self):
        """True when KYC is approved (no staff bypass — used for identity field locks)."""
        return self.kyc_status == self.KYC_STATUS_APPROVED

    @property
    def profile_locked(self):
        """Identity fields (name, DOB, citizenship, KYC docs) are locked after verification."""
        return self.is_kyc_verified

    def save(self, *args, **kwargs):
        # Automatically set username = phone for compatibility
        if self.phone:
            self.username = self.phone
        if self.role == self.ROLE_SHAREHOLDER:
            self.is_staff = True
        # Ensure is_active defaults to True for new users
        if self.pk is None and not hasattr(self, '_is_active_set'):
            self.is_active = True
        super().save(*args, **kwargs)
    
    def __str__(self):
        return self.phone
    
    objects = CustomUserManager()

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"
        indexes = [
            models.Index(fields=['assigned_dealer', 'role'], name='core_user_dealer_role_idx'),
            models.Index(fields=['assigned_sub_agent', 'role'], name='core_user_subag_role_idx'),
            models.Index(fields=['parent_agent', 'role'], name='core_user_parent_role_idx'),
        ]


class Wallet(models.Model):
    """User wallet to store balance"""
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='wallet')
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, validators=[MinValueValidator(0)])
    transactions_blocked = models.BooleanField(
        default=False,
        db_index=True,
        help_text=(
            "When True, outbound payments (top-up, bills, fund transfer, data pack) "
            "are blocked until a Super Admin unblocks. Used when HimalPay already "
            "debited but MySewa did not apply the wallet movement."
        ),
    )
    blocked_reason = models.TextField(blank=True, default='')
    blocked_at = models.DateTimeField(null=True, blank=True)
    blocked_merchant_txn_id = models.CharField(max_length=100, blank=True, default='')
    unblocked_at = models.DateTimeField(null=True, blank=True)
    unblocked_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallets_unblocked',
        help_text="Admin who last unblocked this wallet.",
    )
    is_frozen = models.BooleanField(
        default=False,
        db_index=True,
        help_text=(
            "When True, all wallet debit/credit operations are blocked until an admin unfreezes. "
            "Separate from transactions_blocked (HimalPay mismatch lock)."
        ),
    )
    freeze_reason = models.TextField(blank=True, default='')
    frozen_at = models.DateTimeField(null=True, blank=True)
    frozen_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallets_frozen',
        help_text="Admin who last froze this wallet.",
    )
    freeze_unfrozen_at = models.DateTimeField(null=True, blank=True)
    freeze_unfrozen_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallets_freeze_unfrozen',
        help_text="Admin who last unfroze this wallet.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def freeze_status(self):
        return 'frozen' if self.is_frozen else 'unfrozen'

    def __str__(self):
        return f"{self.user.phone} - Rs. {self.balance}"

    class Meta:
        verbose_name = "Wallet"
        verbose_name_plural = "Wallets"


class WalletAdjustment(models.Model):
    """Wallet credit/debit row in transaction history (manual, cashback, dealer earning, or system charge)."""
    ADJUSTMENT_TYPE_CHOICES = [
        ('credit', 'Manual Load (Add Fund)'),
        ('debit', 'Debit'),
    ]
    KIND_MANUAL = 'manual'
    KIND_CASHBACK = 'cashback'
    KIND_DEALER_COMMISSION = 'dealer_commission'
    KIND_SYSTEM_CHARGE = 'system_charge'
    KIND_CHOICES = [
        (KIND_MANUAL, 'Manual load / debit'),
        (KIND_CASHBACK, 'Cashback'),
        (KIND_DEALER_COMMISSION, 'Dealer commission'),
        (KIND_SYSTEM_CHARGE, 'System charge'),
    ]

    wallet = models.ForeignKey(
        Wallet, on_delete=models.CASCADE, related_name='adjustments',
    )
    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='wallet_adjustments',
        help_text="Denormalized wallet owner for easy querying",
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Signed delta: positive for credit, negative for debit",
    )
    adjustment_type = models.CharField(max_length=10, choices=ADJUSTMENT_TYPE_CHOICES)
    kind = models.CharField(
        max_length=20,
        choices=KIND_CHOICES,
        default=KIND_MANUAL,
        db_index=True,
        help_text="manual = admin load; cashback = user rebate; dealer_commission = dealer earning; system_charge = Super Admin leftover.",
    )
    source_txn_type = models.CharField(max_length=40, blank=True, default='')
    source_txn_id = models.PositiveIntegerField(null=True, blank=True)
    balance_before = models.DecimalField(max_digits=10, decimal_places=2)
    balance_after = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallet_adjustments_created',
        help_text="Admin who performed the adjustment",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reference = models.CharField(max_length=100, unique=True, null=True, blank=True)

    def __str__(self):
        sign = '+' if self.amount >= 0 else ''
        return f"{self.user.phone} {sign}{self.amount} ({self.adjustment_type})"

    class Meta:
        verbose_name = "Wallet Adjustment"
        verbose_name_plural = "Wallet Adjustments"
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['kind', 'source_txn_type', 'source_txn_id'],
                name='core_walletadj_src_idx',
            ),
        ]


class WalletTransfer(models.Model):
    """Instant MySewa wallet-to-wallet transfer between two users."""
    STATUS_CHOICES = [
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    sender = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='wallet_transfers_sent',
    )
    recipient = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='wallet_transfers_received',
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))],
    )
    remarks = models.CharField(max_length=255, blank=True, default='')
    SOURCE_APP = 'app'
    SOURCE_API = 'api'
    SOURCE_CHOICES = [
        (SOURCE_APP, 'App'),
        (SOURCE_API, 'API'),
    ]
    source = models.CharField(
        max_length=10,
        choices=SOURCE_CHOICES,
        default=SOURCE_APP,
        db_index=True,
        help_text="Whether this transfer was created from the app or the Fund Transfer API.",
    )
    client_reference = models.CharField(
        max_length=64,
        blank=True,
        default='',
        db_index=True,
        help_text="Client-supplied idempotency/reference for API transfers.",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='success')
    reference = models.CharField(max_length=100, unique=True)
    sender_balance_before = models.DecimalField(max_digits=12, decimal_places=2)
    sender_balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    recipient_balance_before = models.DecimalField(max_digits=12, decimal_places=2)
    recipient_balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    is_check = models.BooleanField(
        default=False,
        db_index=True,
        help_text='Super Admin verification flag for API transactions.',
    )
    checked_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checked_wallet_transfers',
    )
    checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return (
            f"{self.sender.phone} → {self.recipient.phone} "
            f"Rs. {self.amount} ({self.status})"
        )

    class Meta:
        verbose_name = "Wallet Transfer"
        verbose_name_plural = "Wallet Transfers"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['sender', '-created_at'], name='core_wallet_sender__bf643e_idx'),
            models.Index(fields=['recipient', '-created_at'], name='core_wallet_recipie_d42619_idx'),
        ]


def default_landing_page_config():
    """Default configuration for MySewa single page landing website."""
    return {
        'hero_badge': 'NRB Licensed PSP • NCHL-IPS Integrated',
        'hero_title': "Nepal’s Premier Sovereign Digital Wallet & Payment Super-App",
        'hero_subtitle': 'Instant mobile top-up (NTC & Ncell), NEA electricity, Khanepani water, fiber internet, instant 24/7 bank transfer via NCHL-IPS rails, and global inward remittance — zero hidden fees.',
        'hero_cta_primary_text': 'Download MySewa App',
        'hero_cta_primary_url': '#download-app',
        'hero_cta_secondary_text': 'Explore Services',
        'hero_cta_secondary_url': '#services',
        'announcement_enabled': True,
        'announcement_text': '⚡ 2% Instant Cashback on NTC & Ncell Mobile Recharges this month! ⚡',
        'announcement_link': '#services',
        'stat_1_value': '4.8M+',
        'stat_1_label': 'Active Verified Citizens',
        'stat_1_sub': '+22.4% YoY · 77 Districts',
        'stat_2_value': 'रू 182B+',
        'stat_2_label': 'Annual Settlement Vol',
        'stat_2_sub': 'NCHL Interoperable Rails',
        'stat_3_value': '99.98%',
        'stat_3_label': 'Payment Rail Uptime',
        'stat_3_sub': 'Tier 4 Sovereign Data Center',
        'stat_4_value': '< 1.2s',
        'stat_4_label': 'Avg Transaction Finality',
        'stat_4_sub': 'Sub-Second IPS Pipeline',
        'app_title': "Carry Nepal's Digital Economy in Your Pocket",
        'app_subtitle': 'Download the official MySewa app on Android or iOS. Experience instant biometric authentication, NepalPay dynamic QR payments, and real-time transaction receipts.',
        'play_store_url': 'https://play.google.com/store/apps/details?id=com.mysewa.wallet',
        'app_store_url': 'https://apps.apple.com/app/mysewa-nepal/id123456789',
        'direct_apk_url': '',
        'support_hours': '24/7 Toll-Free & Helpdesk',
        'toll_free_number': '1660-01-MYSEWA',
        'office_location': 'Nagpokhari, Ward 1, Kathmandu, Bagmati Province, Nepal',
        'social_facebook': 'https://facebook.com/mysewanepal',
        'social_whatsapp': 'https://wa.me/9779800000000',
        'social_telegram': 'https://t.me/mysewa_official',
        'social_twitter': 'https://twitter.com/mysewanepal',
        'show_testimonials': True,
        'show_faqs': True,
        'faqs': [
            {
                'question': 'How do I complete biometric KYC verification in MySewa?',
                'answer': 'You can complete your KYC in under 90 seconds by scanning your Nepali Citizenship (Nagarikta), National Identity Card (NID), or Passport along with a live selfie verification directly in the MySewa app.'
            },
            {
                'question': 'Are bank transfers via NCHL-IPS available on public holidays and weekends?',
                'answer': 'Yes. All bank transfers on MySewa operate on NCHL-IPS 24/7 real-time settlement rails and are credited instantly, including Saturdays, public holidays, and midnight.'
            },
            {
                'question': 'What are the charges for mobile top-up and utility bills?',
                'answer': 'Mobile recharge on NTC, Ncell, and Smart Cell has 0% service charge and comes with up to 2% instant cashback. NEA electricity and Khanepani water bill payments have zero service fees.'
            },
            {
                'question': 'Can I receive international remittances directly into my wallet?',
                'answer': 'Yes, MySewa partners with leading international money transfer operators across the GCC, USA, UK, Japan, Australia, Malaysia, and Korea for direct inward wallet deposits.'
            },
            {
                'question': 'How does MySewa protect my funds and personal data?',
                'answer': 'MySewa is regulated under the Nepal Rastra Bank Payment Systems Department, with bank-grade 256-bit encryption, biometric device binding, and real-time AI fraud detection.'
            }
        ]
    }


def default_app_config():
    """Default application-wide settings used by the Settings singleton."""
    return {
        'site': {
            'site_name': 'MySewa',
            'tagline': 'Digital wallet & bill payments',
            'support_email': '',
            'support_phone': '',
            'address': '',
            'currency': 'NPR',
            'timezone': 'Asia/Kathmandu',
        },
        'landing_page': default_landing_page_config(),
        'payment': {
            'deposits_enabled': True,
            'topups_enabled': True,
            'transfers_enabled': True,
            'remittances_enabled': True,
            'internet_bills_enabled': True,
            'data_packs_enabled': True,
            'water_bills_enabled': True,
            'electricity_bills_enabled': True,
            'community_electricity_enabled': True,
            'min_deposit': 100,
            'max_deposit': 100000,
            'deposit_instructions': '',
        },
        'transactions': {
            'min_topup': 10,
            'max_topup': 5000,
            'min_transfer': 10,
            'max_transfer': 100000,
            'topup_charge_percent': 0,
            'transfer_charge_enabled': True,
            'transfer_charge_flat': 0,
            'cashback_enabled': True,
            'transfer_cashback_flat': 0,
            'transfer_cashback_percent': 0,
            'daily_transfer_limit': 200000,
            'auto_status_verified': False,
        },
        'commission': {
            # Default dealer commission in Rs when no service row or per-dealer amount exists.
            'default_commission_rate': 0,
            # Nepal TDS on dealer commission; per-dealer config can override.
            'default_tds_rate': 15,
        },
        'notifications': {
            'email_on_deposit': True,
            'email_on_topup': True,
            'sms_on_deposit_approved': True,
            'email_on_wallet_credit': True,
            'email_on_wallet_debit': True,
            'email_on_transfer': True,
            'email_on_wallet_adjustment': True,
            'admin_alert_email': '',
            'notify_low_balance': False,
            'low_balance_threshold': 100,
        },
        'security': {
            'require_deposit_screenshot': True,
            'max_failed_logins': 5,
            'session_timeout_minutes': 60,
            'maintenance_mode': False,
            'maintenance_message': '',
            'allow_new_registrations': True,
            # When True, login requires email/SMS OTP after password check.
            'otp_login_enabled': True,
        },
        'integrations': {
            'himalpay_api_key': '',
            'himalpay_base_url': 'https://api.himalpay.com.np/api/v1',
            # Optional: HimalPay app/portal login for LIVE statement + balance
            # when reseller ledger routes are not deployed yet.
            'himalpay_portal_phone': '',
            'himalpay_portal_email': '',
            'himalpay_portal_password': '',
            # N-Cash Merchant Checkout (wallet deposit / payin). Distinct from
            # reseller X-API-Key. Generate under merchant portal → Web Checkout.
            'himalpay_checkout_api_key': '',
            'himalpay_checkout_base_url': 'https://api.himalpay.com.np/api/v1',
            'himalpay_checkout_return_url': '',
            # PayBridgeNP hosted checkout (eSewa + Khalti + Fonepay).
            # Secret key + webhook signing secret — never expose to clients.
            'paybridgenp_api_key': '',
            'paybridgenp_webhook_secret': '',
            'paybridgenp_base_url': 'https://api.paybridgenp.com',
            'paybridgenp_return_url': '',
        },
        'smtp': {
            'enabled': True,
            'host': 'smtp.gmail.com',
            'port': 587,
            'encryption': 'tls',  # tls | ssl | none
            'smtp_email': 'targetdubai2026@gmail.com',
            'smtp_password': 'kzti fxem jltr wakm',
            'smtp_email_from': 'targetdubai2026@gmail.com',
            'smtp_name': 'MySewa',
            'username': 'targetdubai2026@gmail.com',
            'password': 'kzti fxem jltr wakm',
            'from_email': 'targetdubai2026@gmail.com',
            'from_name': 'MySewa',
        },
        # Agent / branch defaults sent with SAMSARA_PAY (not collected from the user)
        'remittance': {
            'payout_location_name': 'MySewa',
            'payout_agent_state': 'Bagmati',
            'payout_agent_district': 'Kathmandu',
            'payout_agent_municipality': 'Kathmandu Metropolitan City',
            'payout_agent_ward_number': '10',
            'payout_agent_pan_number': '',
            'teller_contact': '',
            'payout_payment_type': 'Cash',
            'payout_payment_number': '',
            'payout_payment_bank_name': '',
            'payout_payment_bank_branch': '',
        },
    }


def merge_app_config(stored):
    """Deep-merge stored config onto defaults so new keys appear automatically."""
    defaults = default_app_config()
    if not isinstance(stored, dict):
        return defaults
    merged = {}
    for section, section_defaults in defaults.items():
        stored_section = stored.get(section) if isinstance(stored.get(section), dict) else {}
        merged[section] = {**section_defaults, **stored_section}
    # Preserve any custom top-level sections admins may have added
    for key, value in stored.items():
        if key not in merged:
            merged[key] = value
    payment = merged.get('payment')
    if isinstance(payment, dict):
        payment.pop('citizenship_matching_enabled', None)
    return merged


class Settings(models.Model):
    """Singleton model for QR code, bank details, and global app configuration"""
    qr_code = models.ImageField(
        upload_to='settings/',
        null=True,
        blank=True,
        help_text="Bank deposit QR code image shown to customers",
    )
    khalti_qr_code = models.ImageField(
        upload_to='settings/',
        null=True,
        blank=True,
        help_text="Khalti deposit QR code image shown to customers",
    )
    esewa_qr_code = models.ImageField(
        upload_to='settings/',
        null=True,
        blank=True,
        help_text="eSewa deposit QR code image shown to customers",
    )
    logo = models.ImageField(
        upload_to='settings/logo/',
        null=True,
        blank=True,
        help_text="Brand logo used across the app and as the favicon",
    )
    auto_update_enabled = models.BooleanField(
        default=False,
        help_text="When enabled, the Android app downloads and installs the APK if the remote version is newer",
    )
    app_version = models.CharField(
        max_length=32,
        blank=True,
        default='',
        help_text="Latest Android app semver (e.g. 3.0.1). Compared with Flutter AppConstant.appVersion; equal forms like 3 and 3.0.0 do not re-prompt",
    )
    apk = models.FileField(
        upload_to='settings/apk/',
        null=True,
        blank=True,
        max_length=255,
        validators=[FileExtensionValidator(allowed_extensions=['apk'])],
        help_text="Latest Android APK used for in-app auto updates",
    )
    bank_details = models.JSONField(
        default=dict,
        help_text="Deposit payment accounts JSON: legacy bank_* fields plus accounts[] (bank/khalti/esewa)",
    )
    config = models.JSONField(default=default_app_config, blank=True, help_text="Application-wide configuration")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # Ensure only one instance exists
        self.pk = 1
        self.config = merge_app_config(self.config)
        from .services.app_version import normalize_app_version

        self.app_version = normalize_app_version(self.app_version)[:32]
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Prevent deletion
        pass

    @classmethod
    def load(cls):
        from django.db.utils import OperationalError, ProgrammingError

        def _is_missing_table(exc):
            msg = str(exc).lower()
            return 'core_settings' in msg or 'no such table' in msg or "doesn't exist" in msg

        def _is_missing_column(exc):
            msg = str(exc).lower()
            return any(
                name in msg
                for name in ('auto_update_enabled', 'app_version', 'unknown column', 'no such column')
            )

        try:
            _ensure_settings_app_update_columns()
            obj, _created = cls.objects.get_or_create(pk=1)
            return obj
        except (OperationalError, ProgrammingError) as exc:
            if _is_missing_table(exc):
                _ensure_settings_table()
                _ensure_settings_app_update_columns()
                obj, _created = cls.objects.get_or_create(pk=1)
                return obj
            if _is_missing_column(exc):
                _ensure_settings_app_update_columns()
                obj, _created = cls.objects.get_or_create(pk=1)
                return obj
            raise

    def get_config(self):
        return merge_app_config(self.config)

    def __str__(self):
        return "Application Settings"

    class Meta:
        verbose_name = "Settings"
        verbose_name_plural = "Settings"


def dealer_payout_qr_upload_to(instance, filename):
    ext = os.path.splitext(filename or '')[1].lower() or '.jpg'
    if ext == '.jpeg':
        ext = '.jpg'
    if ext not in ('.jpg', '.png', '.webp', '.gif'):
        ext = '.jpg'
    dealer_id = getattr(instance, 'dealer_id', None) or 'new'
    return f'dealer_payout/{dealer_id}/{uuid.uuid4().hex}{ext}'


class DealerPayoutAccount(models.Model):
    """Dealer collection accounts (eSewa, Khalti, bank) used to load assigned user wallets."""

    METHOD_BANK = 'bank'
    METHOD_KHALTI = 'khalti'
    METHOD_ESEWA = 'esewa'
    METHOD_CHOICES = [
        (METHOD_BANK, 'Bank Account'),
        (METHOD_KHALTI, 'Khalti'),
        (METHOD_ESEWA, 'eSewa'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    dealer = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='payout_accounts',
        limit_choices_to={'role': 'dealer'},
    )
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, db_index=True)
    label = models.CharField(max_length=120, blank=True, default='')
    account_name = models.CharField(max_length=150)
    account_number = models.CharField(max_length=80, help_text='Bank account number, eSewa ID, or Khalti ID')
    bank_name = models.CharField(max_length=120, blank=True, default='')
    branch = models.CharField(max_length=120, blank=True, default='')
    qr_code = models.ImageField(
        upload_to=dealer_payout_qr_upload_to,
        null=True,
        blank=True,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp', 'gif'])],
        help_text='QR code for this payout account',
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True,
    )
    rejection_reason = models.TextField(blank=True, default='')
    reviewed_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payout_accounts_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.dealer.phone} {self.method} {self.account_number} ({self.status})'

    class Meta:
        verbose_name = 'Dealer Payout Account'
        verbose_name_plural = 'Dealer Payout Accounts'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['dealer', 'status'], name='core_payout_dealer_st_idx'),
        ]


class Deposit(models.Model):
    """User deposit requests (manual proof + Himal Pay / PayBridgeNP payin)."""
    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_EXPIRED = 'expired'
    STATUS_REFUNDED = 'refunded'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_EXPIRED, 'Expired'),
        (STATUS_REFUNDED, 'Refunded'),
    ]

    PROVIDER_MANUAL = 'manual'
    PROVIDER_HIMALPAY_CHECKOUT = 'himalpay_checkout'
    PROVIDER_PAYBRIDGENP = 'paybridgenp'
    PROVIDER_CHOICES = [
        (PROVIDER_MANUAL, 'Manual'),
        (PROVIDER_HIMALPAY_CHECKOUT, 'Himal Pay Checkout'),
        (PROVIDER_PAYBRIDGENP, 'PayBridgeNP'),
    ]

    VERIFY_UNVERIFIED = 'unverified'
    VERIFY_VERIFIED = 'verified'
    VERIFY_MISMATCH = 'mismatch'
    VERIFY_FAILED = 'failed'
    VERIFICATION_CHOICES = [
        (VERIFY_UNVERIFIED, 'Unverified'),
        (VERIFY_VERIFIED, 'Verified'),
        (VERIFY_MISMATCH, 'Amount / order mismatch'),
        (VERIFY_FAILED, 'Verification failed'),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='deposits')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    currency = models.CharField(max_length=10, blank=True, default='NPR')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    provider = models.CharField(
        max_length=32,
        choices=PROVIDER_CHOICES,
        default=PROVIDER_MANUAL,
        db_index=True,
        help_text=(
            'manual = screenshot proof; himalpay_checkout = N-Cash Checkout; '
            'paybridgenp = PayBridgeNP hosted checkout'
        ),
    )
    purchase_order_identifier = models.CharField(
        max_length=120,
        unique=True,
        null=True,
        blank=True,
        help_text='Internal order / Checkout purchase_order_identifier',
    )
    process_id = models.CharField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
        help_text='Provider session id (HimalPay process_id or PayBridgeNP cs_…)',
    )
    payment_url = models.TextField(blank=True, default='')
    expires_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=20,
        choices=VERIFICATION_CHOICES,
        default=VERIFY_UNVERIFIED,
        db_index=True,
    )
    verified_amount = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
    )
    provider_payload = models.JSONField(default=dict, blank=True)
    failure_reason = models.TextField(blank=True, default='')
    payout_account = models.ForeignKey(
        'DealerPayoutAccount',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deposits',
        help_text='Dealer payout account used for this load, if the user paid a Dealer.',
    )
    transaction_id = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text="Bank / payment transaction ID provided by the user",
    )
    deposit_date = models.DateField(
        null=True,
        blank=True,
        help_text="Date the user deposited funds to the company account",
    )
    bank_name = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text="Payment method / source used for the deposit (bank name, Khalti, or eSewa)",
    )
    screenshot_proof = models.ImageField(
        upload_to='deposits/',
        null=True,
        blank=True,
        help_text="Screenshot proof of payment (required when security.require_deposit_screenshot is on)",
    )
    note = models.TextField(blank=True, null=True, help_text="Optional remarks from user")
    rejection_reason = models.TextField(
        blank=True,
        null=True,
        help_text="Reason provided by admin when rejecting the deposit",
    )
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    platform_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Platform service fee deducted on deposit for shareholders",
    )
    SOURCE_APP = 'app'
    SOURCE_API = 'api'
    SOURCE_CHOICES = [
        (SOURCE_APP, 'App'),
        (SOURCE_API, 'API'),
    ]
    source = models.CharField(
        max_length=10,
        choices=SOURCE_CHOICES,
        default=SOURCE_APP,
        db_index=True,
        help_text='Whether this deposit was created from the app or the Payin API.',
    )
    client_reference = models.CharField(
        max_length=64,
        blank=True,
        default='',
        db_index=True,
        help_text='Client-supplied idempotency/reference for API payin deposits.',
    )
    initiated_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='initiated_deposits',
        help_text='API user that initiated this payin (wallet credit still goes to user).',
    )
    developer_webhook_delivered_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text='When the developer Payin webhook was delivered successfully (idempotent).',
    )
    developer_webhook_attempts = models.PositiveIntegerField(
        default=0,
        help_text='Number of developer webhook delivery attempts.',
    )
    developer_webhook_last_error = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text='Last developer webhook delivery error (truncated).',
    )
    customer_phone = models.CharField(
        max_length=30,
        blank=True,
        default='',
        db_index=True,
        help_text='Real end-customer phone number for API payin deposits.',
    )
    customer_name = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text='Real end-customer name for API payin deposits.',
    )
    is_check = models.BooleanField(
        default=False,
        db_index=True,
        help_text='Super Admin verification flag for API transactions.',
    )
    checked_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checked_deposits',
    )
    checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.phone} - Rs. {self.amount} - {self.status}"

    class Meta:
        verbose_name = "Deposit"
        verbose_name_plural = "Deposits"
        ordering = ['-created_at']


class CheckoutSession(models.Model):
    """Himal Pay Checkout QR session. Not a wallet transaction until payment settles."""

    STATUS_AWAITING = 'awaiting_payment'
    STATUS_SETTLED = 'settled'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_EXPIRED = 'expired'
    STATUS_CHOICES = [
        (STATUS_AWAITING, 'Awaiting payment'),
        (STATUS_SETTLED, 'Settled'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_EXPIRED, 'Expired'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='checkout_sessions',
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    currency = models.CharField(max_length=10, blank=True, default='NPR')
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_AWAITING, db_index=True,
    )
    purchase_order_identifier = models.CharField(max_length=120, unique=True)
    process_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    payment_url = models.TextField(blank=True, default='')
    expires_at = models.DateTimeField(null=True, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    failure_reason = models.TextField(blank=True, default='')
    deposit = models.OneToOneField(
        Deposit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checkout_session',
        help_text='Created only after Himal Pay confirms payment.status=completed',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.phone} - Rs. {self.amount} - {self.status}"

    class Meta:
        verbose_name = "Checkout session"
        verbose_name_plural = "Checkout sessions"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'status', 'amount'], name='core_checko_user_id_d81a4a_idx'),
        ]


class TopupTransaction(models.Model):
    """Mobile topup transactions (NTC / NCELL via HimalPay)"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    PRODUCT_CHOICES = [
        (1, 'NTC'),
        (2, 'NCELL'),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='topup_transactions')
    mobile_number = models.CharField(max_length=50, help_text="Mobile number to topup (any length)")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    product_id = models.IntegerField(choices=PRODUCT_CHOICES, help_text="1 for NTC, 2 for NCELL")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    service_hub_txn_id = models.CharField(
        max_length=100, blank=True, null=True,
        help_text="Provider transaction ID (HimalPay / legacy Service Hub)",
    )
    merchant_txn_id = models.CharField(max_length=100, unique=True, help_text="Unique merchant transaction ID")
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        product_name = dict(self.PRODUCT_CHOICES).get(self.product_id, 'Unknown')
        return f"{self.user.phone} - {product_name} - {self.mobile_number} - Rs. {self.amount}"

    class Meta:
        verbose_name = "Topup Transaction"
        verbose_name_plural = "Topup Transactions"
        ordering = ['-created_at']


class BankTransferTransaction(models.Model):
    """Outbound bank transfer via HimalPay"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='bank_transfers')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    destination_bank = models.CharField(max_length=50, help_text="Bank code (e.g. LXBLNPKA)")
    destination_bank_name = models.CharField(max_length=150, blank=True, default='')
    destination_acc_no = models.CharField(max_length=50)
    destination_acc_name = models.CharField(max_length=150)
    is_destination_mobile = models.BooleanField(default=False)
    transaction_remarks = models.CharField(max_length=255, default='Fund Transfer')
    transaction_remarks_2 = models.CharField(max_length=255, blank=True, default='')
    transaction_remarks_3 = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    provider_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    provider_charge = models.DecimalField(
        max_digits=10, decimal_places=2, default=0.00,
        help_text="HimalPay / provider fee included in charge",
    )
    platform_charge = models.DecimalField(
        max_digits=10, decimal_places=2, default=0.00,
        help_text="MySewa commission collected on this transfer",
    )
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    verified = models.BooleanField(default=False)
    SOURCE_APP = 'app'
    SOURCE_API = 'api'
    SOURCE_CHOICES = [
        (SOURCE_APP, 'App'),
        (SOURCE_API, 'API'),
    ]
    source = models.CharField(
        max_length=10,
        choices=SOURCE_CHOICES,
        default=SOURCE_APP,
        db_index=True,
        help_text='Whether this bank transfer was created from the app or the Bank Transfer API.',
    )
    client_reference = models.CharField(
        max_length=64,
        blank=True,
        default='',
        db_index=True,
        help_text='Client-supplied idempotency/reference for API bank transfers.',
    )
    customer_phone = models.CharField(
        max_length=30,
        blank=True,
        default='',
        db_index=True,
        help_text='Real end-customer phone number for API bank payouts.',
    )
    customer_name = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text='Real end-customer name for API bank payouts.',
    )
    is_check = models.BooleanField(
        default=False,
        db_index=True,
        help_text='Super Admin verification flag for API transactions.',
    )
    checked_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='checked_bank_transfers',
    )
    checked_at = models.DateTimeField(null=True, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.phone} - {self.destination_bank} "
            f"{self.destination_acc_no} - Rs. {self.amount} - {self.status}"
        )

    class Meta:
        verbose_name = "Bank Transfer Transaction"
        verbose_name_plural = "Bank Transfer Transactions"
        ordering = ['-created_at']


def remittance_citizenship_upload_to(instance, filename, side):
    import os
    import re

    ext = os.path.splitext(filename or '')[1].lower() or '.jpg'
    if ext == '.jpeg':
        ext = '.jpg'
    if ext not in ('.jpg', '.png', '.webp', '.gif'):
        ext = '.jpg'
    ref = re.sub(
        r'[^A-Za-z0-9_-]+',
        '_',
        str(getattr(instance, 'ref_no', '') or 'unknown').strip().upper(),
    )
    user_id = getattr(instance, 'user_id', None) or 'unknown'
    return f'remittance_citizenship/{user_id}/{ref}/{side}{ext}'


def remittance_citizenship_front_upload(instance, filename):
    return remittance_citizenship_upload_to(instance, filename, 'front')


def remittance_citizenship_back_upload(instance, filename):
    return remittance_citizenship_upload_to(instance, filename, 'back')


class RemittanceTransaction(models.Model):
    """Inbound remittance payout via HimalPay Samsara (SAMSARA_GET / SAMSARA_PAY)."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='remittance_transactions',
    )
    ref_no = models.CharField(max_length=100, db_index=True, help_text="Remittance reference number")
    samsara_link_id = models.CharField(
        max_length=100, blank=True, default='',
        help_text="core_transaction_uuid from SAMSARA_GET",
    )
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)],
        help_text="Payout amount in NPR (rupees)",
    )
    payout_currency = models.CharField(max_length=10, blank=True, default='NPR')

    sender_name = models.CharField(max_length=200, blank=True, default='')
    sender_address = models.CharField(max_length=255, blank=True, default='')
    sender_city = models.CharField(max_length=100, blank=True, default='')
    sender_country = models.CharField(max_length=100, blank=True, default='')
    receiver_name = models.CharField(max_length=200, blank=True, default='')
    receiver_phone = models.CharField(max_length=50, blank=True, default='')
    receiver_country = models.CharField(max_length=100, blank=True, default='')
    payment_type = models.CharField(max_length=50, blank=True, default='')
    txn_date = models.CharField(max_length=80, blank=True, default='')

    beneficiary_gender = models.CharField(max_length=20, blank=True, default='')
    beneficiary_nationality = models.CharField(max_length=50, blank=True, default='Nepali')
    beneficiary_state = models.CharField(max_length=100, blank=True, default='')
    beneficiary_district = models.CharField(max_length=100, blank=True, default='')
    beneficiary_municipality = models.CharField(max_length=150, blank=True, default='')
    beneficiary_ward_number = models.CharField(max_length=20, blank=True, default='')
    beneficiary_city = models.CharField(max_length=100, blank=True, default='')
    beneficiary_address = models.CharField(max_length=255, blank=True, default='')
    beneficiary_relation = models.CharField(max_length=50, blank=True, default='SELF')
    beneficiary_occupation = models.CharField(max_length=100, blank=True, default='')
    beneficiary_citizenship_number = models.CharField(max_length=100, blank=True, default='')
    beneficiary_citizenship_issuing_district = models.CharField(max_length=100, blank=True, default='')
    beneficiary_id_type = models.CharField(max_length=50, blank=True, default='Citizenship')
    beneficiary_id_number = models.CharField(max_length=100, blank=True, default='')
    beneficiary_id_issue_date = models.CharField(max_length=30, blank=True, default='')
    beneficiary_id_issue_by = models.CharField(max_length=100, blank=True, default='')
    beneficiary_mobile_no = models.CharField(max_length=50, blank=True, default='')
    beneficiary_dob = models.CharField(max_length=30, blank=True, default='')
    remittance_purpose = models.CharField(max_length=80, blank=True, default='FAMILY_SUPPORT')
    citizenship_front = models.ImageField(
        upload_to=remittance_citizenship_front_upload,
        blank=True,
        null=True,
        help_text='Beneficiary citizenship front image submitted with the remittance payout.',
    )
    citizenship_back = models.ImageField(
        upload_to=remittance_citizenship_back_upload,
        blank=True,
        null=True,
        help_text='Beneficiary citizenship back image submitted with the remittance payout.',
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    provider_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_credited = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    wallet_credited = models.BooleanField(default=False)
    lookup_response = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.phone} - {self.ref_no} - Rs. {self.amount} - {self.status}"

    class Meta:
        verbose_name = "Remittance Transaction"
        verbose_name_plural = "Remittance Transactions"
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['ref_no'],
                condition=models.Q(status='success'),
                name='unique_successful_remittance_ref_no',
            ),
        ]


class InternetBillTransaction(models.Model):
    """Internet / ISP bill payment via HimalPay."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='internet_bills',
    )
    isp_id = models.CharField(max_length=50)
    isp_name = models.CharField(max_length=100)
    customer_id = models.CharField(max_length=100)
    customer_name = models.CharField(max_length=200, blank=True, default='')
    package_name = models.CharField(max_length=255, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    pay_service = models.CharField(max_length=80)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    service_hub_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    inquiry_response = models.JSONField(default=dict, blank=True)
    pay_payload = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.phone} - {self.isp_name} - {self.customer_id} - Rs. {self.amount}"

    class Meta:
        verbose_name = "Internet Bill Transaction"
        verbose_name_plural = "Internet Bill Transactions"
        ordering = ['-created_at']


class WaterBillTransaction(models.Model):
    """KUKL (Khane Pani) water bill payment via HimalPay."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='water_bills',
    )
    connection_no = models.CharField(max_length=50)
    customer_code = models.CharField(max_length=50)
    counter = models.CharField(max_length=100)
    customer_name = models.CharField(max_length=200, blank=True, default='')
    session_id = models.CharField(max_length=100, blank=True, default='')
    payment_type = models.CharField(max_length=50, blank=True, default='Bill Payment')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    pay_service = models.CharField(max_length=80, default='KUKL_PAY')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    service_hub_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    inquiry_response = models.JSONField(default=dict, blank=True)
    pay_payload = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.phone} - KUKL - {self.connection_no}/{self.customer_code} "
            f"- Rs. {self.amount}"
        )

    class Meta:
        verbose_name = "Water Bill Transaction"
        verbose_name_plural = "Water Bill Transactions"
        ordering = ['-created_at']


class ElectricityBillTransaction(models.Model):
    """NEA electricity bill payment via HimalPay."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='electricity_bills',
    )
    sc_no = models.CharField(max_length=50)
    consumer_id = models.CharField(max_length=50)
    office_code = models.CharField(max_length=100)
    office_name = models.CharField(max_length=200, blank=True, default='')
    customer_name = models.CharField(max_length=200, blank=True, default='')
    session_id = models.CharField(max_length=100, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    pay_service = models.CharField(max_length=80, default='NEA_PAY')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    service_hub_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    inquiry_response = models.JSONField(default=dict, blank=True)
    pay_payload = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.phone} - NEA - {self.sc_no}/{self.consumer_id} "
            f"- Rs. {self.amount}"
        )

    class Meta:
        verbose_name = "Electricity Bill Transaction"
        verbose_name_plural = "Electricity Bill Transactions"
        ordering = ['-created_at']


class CommunityElectricityTransaction(models.Model):
    """Community electricity bill payment via HimalPay (Himchuli, Watermark, Dreamer, Softlab, BPC)."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='community_electricity_bills',
    )
    platform_id = models.CharField(max_length=50)
    platform_name = models.CharField(max_length=100)
    service_slug = models.CharField(max_length=150, blank=True, default='')
    counter_code = models.CharField(max_length=100, blank=True, default='')
    customer_ref = models.CharField(
        max_length=100,
        help_text='customer_number / customer_code / customer_no / consumer_no',
    )
    consumer_id = models.CharField(max_length=50, blank=True, default='')
    customer_name = models.CharField(max_length=200, blank=True, default='')
    month = models.IntegerField(null=True, blank=True)
    session_id = models.CharField(max_length=100, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    pay_service = models.CharField(max_length=80)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    service_hub_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    inquiry_response = models.JSONField(default=dict, blank=True)
    pay_payload = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.phone} - {self.platform_name} - {self.customer_ref} "
            f"- Rs. {self.amount}"
        )

    class Meta:
        verbose_name = "Community Electricity Transaction"
        verbose_name_plural = "Community Electricity Transactions"
        ordering = ['-created_at']


class DataPackTransaction(models.Model):
    """Mobile data pack top-up (NTC / NCELL) via HimalPay."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    OPERATOR_CHOICES = [
        ('NTC', 'NTC'),
        ('NCELL', 'NCELL'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='data_pack_transactions',
    )
    operator = models.CharField(max_length=10, choices=OPERATOR_CHOICES)
    mobile_number = models.CharField(max_length=50)
    package_name = models.CharField(max_length=255, blank=True, default='')
    package_id = models.CharField(max_length=50, blank=True, default='')
    product_code = models.CharField(max_length=100, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    merchant_txn_id = models.CharField(max_length=100, unique=True)
    service_hub_txn_id = models.CharField(max_length=100, blank=True, null=True)
    reference_id = models.CharField(max_length=100, blank=True, null=True)
    charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    cashback = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_debited = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    inquiry_response = models.JSONField(default=dict, blank=True)
    provider_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.phone} - {self.operator} Data - {self.mobile_number} - Rs. {self.amount}"

    class Meta:
        verbose_name = "Data Pack Transaction"
        verbose_name_plural = "Data Pack Transactions"
        ordering = ['-created_at']


class DealerCommissionConfig(models.Model):
    """Per-dealer (or downline) commission and TDS rates. Null TDS uses Settings.config.commission."""

    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name='dealer_commission_config',
    )
    commission_rate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Flat gross commission in Rs paid to this Dealer per transaction (or downline user).",
    )
    sub_agent_commission_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Default Sub-Agent percent of transaction amount for this Dealer's network.",
    )
    super_admin_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Super Admin profit percent of transaction amount generated through this Dealer.",
    )
    tds_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Percent TDS deducted from gross dealer commission. Null = use global default.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Dealer commission — {self.user.phone} (Rs. {self.commission_rate})'

    class Meta:
        verbose_name = 'Dealer Commission Config'
        verbose_name_plural = 'Dealer Commission Configs'


class ServiceCommissionRule(models.Model):
    """Service-wise commission split for a Dealer. Historical txn rows snapshot the applied amounts."""

    dealer = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='service_commission_rules',
        limit_choices_to={'role': 'dealer'},
    )
    CHARGE_FLAT = 'flat'
    CHARGE_PERCENT = 'percent'
    CHARGE_TYPE_CHOICES = [
        (CHARGE_FLAT, 'Flat amount'),
        (CHARGE_PERCENT, 'Percentage'),
    ]

    txn_type = models.CharField(max_length=40, db_index=True)
    charge_type = models.CharField(
        max_length=10,
        choices=CHARGE_TYPE_CHOICES,
        default=CHARGE_FLAT,
        help_text='How this dealer service charge is calculated (flat Rs or percent of amount).',
    )
    dealer_rate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Flat dealer service charge in Rs when charge type is flat.",
    )
    charge_percent = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Dealer service charge as a percent of the transaction amount.',
    )
    sub_agent_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    super_admin_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.dealer.phone} {self.txn_type} D=Rs. {self.dealer_rate}'

    class Meta:
        verbose_name = 'Service Commission Rule'
        verbose_name_plural = 'Service Commission Rules'
        constraints = [
            models.UniqueConstraint(
                fields=['dealer', 'txn_type'],
                name='uniq_service_commission_dealer_txn',
            ),
        ]
        indexes = [
            models.Index(fields=['dealer', 'txn_type'], name='core_svcrule_dealer_txn_idx'),
        ]


class DealerCommission(models.Model):
    """Immutable transaction-wise Dealer commission ledger (gross / TDS / net)."""

    STATUS_POSTED = 'posted'
    STATUS_REVERSED = 'reversed'
    STATUS_CHOICES = [
        (STATUS_POSTED, 'Posted'),
        (STATUS_REVERSED, 'Reversed'),
    ]

    TXN_TOPUP = 'topup'
    TXN_DATA_PACK = 'data_pack'
    TXN_INTERNET = 'internet'
    TXN_WATER = 'water'
    TXN_ELECTRICITY = 'electricity'
    TXN_COMMUNITY_ELECTRICITY = 'community_electricity'
    TXN_BANK_TRANSFER = 'bank_transfer'
    TXN_REMITTANCE = 'remittance'
    TXN_WALLET_TRANSFER = 'wallet_transfer'
    TXN_TYPE_CHOICES = [
        (TXN_TOPUP, 'Top-up'),
        (TXN_DATA_PACK, 'Data pack'),
        (TXN_INTERNET, 'Internet'),
        (TXN_WATER, 'Water'),
        (TXN_ELECTRICITY, 'Electricity'),
        (TXN_COMMUNITY_ELECTRICITY, 'Community electricity'),
        (TXN_BANK_TRANSFER, 'Bank transfer'),
        (TXN_REMITTANCE, 'Remittance'),
        (TXN_WALLET_TRANSFER, 'Wallet transfer'),
    ]

    dealer = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='dealer_commissions',
    )
    source_user = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_dealer_commissions',
        help_text="Customer (or agent) whose transaction generated this commission.",
    )
    sub_agent = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sub_agent_commissions',
        help_text="Agent or Sub-Agent in the chain at the time of the transaction, if any.",
    )
    txn_type = models.CharField(max_length=40, choices=TXN_TYPE_CHOICES, db_index=True)
    txn_id = models.PositiveIntegerField()
    reference = models.CharField(max_length=100, blank=True, default='')
    txn_amount = models.DecimalField(max_digits=12, decimal_places=2)
    commission_rate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Applied flat dealer commission in Rs snapshotted at posting time.",
    )
    gross_commission = models.DecimalField(max_digits=12, decimal_places=2)
    tds_rate = models.DecimalField(max_digits=7, decimal_places=4)
    tds_amount = models.DecimalField(max_digits=12, decimal_places=2)
    net_commission = models.DecimalField(max_digits=12, decimal_places=2)
    sub_agent_commission_rate = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal('0.0000'),
    )
    sub_agent_commission = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'),
    )
    super_admin_rate = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal('0.0000'),
    )
    super_admin_profit = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'),
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_POSTED, db_index=True,
    )
    wallet_credited = models.BooleanField(
        default=False,
        help_text="True when net dealer commission was credited to the Dealer wallet.",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f'{self.dealer.phone} {self.txn_type}#{self.txn_id} '
            f'net Rs. {self.net_commission} ({self.status})'
        )

    class Meta:
        verbose_name = 'Dealer Commission'
        verbose_name_plural = 'Dealer Commissions'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['txn_type', 'txn_id'],
                name='uniq_dealer_commission_txn',
            ),
        ]
        indexes = [
            models.Index(fields=['dealer', '-created_at'], name='core_dealerc_dealer__idx'),
            models.Index(fields=['source_user', '-created_at'], name='core_dealerc_source__idx'),
            models.Index(fields=['sub_agent', '-created_at'], name='core_dealerc_subag__idx'),
            models.Index(fields=['status', '-created_at'], name='core_dealerc_status__idx'),
            models.Index(fields=['txn_type', '-created_at'], name='core_dealerc_txn_ty__idx'),
        ]


class UserFeeConfig(models.Model):
    """Per-user overrides for transfer / top-up platform charges (null = use global)."""

    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name='fee_config',
    )
    transfer_charge_enabled = models.BooleanField(
        null=True,
        blank=True,
        help_text="null = use global Settings.config",
    )
    transfer_charge_flat = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
    )
    transfer_charge_percent = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True,
    )
    topup_charge_percent = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True,
    )
    cashback_flat = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Flat cashback in Rs credited to this user after a successful transaction.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Fee config — {self.user.phone}'

    class Meta:
        verbose_name = 'User Fee Config'
        verbose_name_plural = 'User Fee Configs'


class UserServiceCharge(models.Model):
    """Per-user, per-service charge applied when this user uses the matching service."""

    CHARGE_FLAT = 'flat'
    CHARGE_PERCENT = 'percent'
    CHARGE_TYPE_CHOICES = [
        (CHARGE_FLAT, 'Flat amount'),
        (CHARGE_PERCENT, 'Percentage'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='service_charges',
    )
    txn_type = models.CharField(max_length=40, db_index=True)
    charge_type = models.CharField(
        max_length=10,
        choices=CHARGE_TYPE_CHOICES,
        default=CHARGE_FLAT,
        help_text='How this user service charge is calculated (flat Rs or percent of amount).',
    )
    charge_flat = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Flat service charge in Rs for this user on this service.',
    )
    charge_percent = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text='User service charge as a percent of the transaction amount.',
    )
    cashback_type = models.CharField(
        max_length=10,
        choices=CHARGE_TYPE_CHOICES,
        default=CHARGE_FLAT,
        help_text='How customer cashback (customer commission) is calculated.',
    )
    cashback_flat = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Flat customer cashback in Rs for this user on this service.',
    )
    cashback_percent = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Customer cashback as a percent of the transaction amount.',
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Inactive setups skip this user service charge and cashback.',
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} {self.txn_type} Rs. {self.charge_flat}'

    class Meta:
        verbose_name = 'User Service Charge'
        verbose_name_plural = 'User Service Charges'
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'txn_type'],
                name='uniq_user_service_charge_txn',
            ),
        ]
        indexes = [
            models.Index(fields=['user', 'txn_type'], name='core_usrchg_user_txn_idx'),
        ]


class ServiceChargeConfig(models.Model):
    """Legacy global HimalPay amounts. User and dealer charges are set in Commission Setup."""

    CHARGE_FLAT = 'flat'
    CHARGE_PERCENT = 'percent'
    CHARGE_TYPE_CHOICES = [
        (CHARGE_FLAT, 'Flat amount'),
        (CHARGE_PERCENT, 'Percentage'),
    ]

    TXN_TYPE_CHOICES = [
        ('topup', 'Mobile top-up'),
        ('data_pack', 'Data pack'),
        ('internet', 'Internet / WiFi'),
        ('water', 'Water'),
        ('electricity', 'Electricity'),
        ('community_electricity', 'Community electricity'),
        ('bank_transfer', 'Bank / fund transfer'),
        ('remittance', 'Remittance'),
        ('wallet_transfer', 'Wallet transfer'),
    ]

    txn_type = models.CharField(max_length=40, unique=True, choices=TXN_TYPE_CHOICES, db_index=True)
    user_charge_type = models.CharField(
        max_length=10, choices=CHARGE_TYPE_CHOICES, default=CHARGE_FLAT,
        help_text="How the User service charge is calculated.",
    )
    system_charge_flat = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Flat User service charge in Rs (when type is flat).",
    )
    system_charge_percent = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="User service charge as a percent of the transaction amount.",
    )
    dealer_charge_type = models.CharField(
        max_length=10, choices=CHARGE_TYPE_CHOICES, default=CHARGE_FLAT,
        help_text="How the network fee is calculated for dealer-network customers.",
    )
    dealer_commission_flat = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Flat network fee in Rs. Applied when the User has an assigned Dealer.",
    )
    dealer_commission_percent = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Network fee as a percent of the transaction amount (when type is percent).",
    )
    himalpay_charge_flat = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Configured HimalPay charge in Rs. When zero, the live provider charge is used.",
    )
    himalpay_charge_percent = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="HimalPay charge as a percent of the transaction amount.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Service charges — {self.txn_type}'

    class Meta:
        verbose_name = 'Service Charge Config'
        verbose_name_plural = 'Service Charge Configs'
        ordering = ['txn_type']


class TransactionCharge(models.Model):
    """Snapshot of System / Dealer / HimalPay charges applied to a completed transaction."""

    DIRECTION_DEBIT = 'debit'
    DIRECTION_CREDIT = 'credit'
    DIRECTION_CHOICES = [
        (DIRECTION_DEBIT, 'Debit'),
        (DIRECTION_CREDIT, 'Credit'),
    ]

    txn_type = models.CharField(max_length=40, db_index=True)
    txn_id = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    system_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    dealer_commission = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    himalpay_charge = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_charges = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    cashback = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    cashback_credited = models.BooleanField(
        default=False,
        help_text="True when the user cashback has been posted as a separate wallet credit.",
    )
    wallet_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, default=DIRECTION_DEBIT)
    dealer = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='transaction_charges',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.txn_type}#{self.txn_id} charges Rs. {self.total_charges}'

    class Meta:
        verbose_name = 'Transaction Charge'
        verbose_name_plural = 'Transaction Charges'
        constraints = [
            models.UniqueConstraint(fields=['txn_type', 'txn_id'], name='uniq_txn_charge_txn'),
        ]
        indexes = [
            models.Index(fields=['txn_type', '-created_at'], name='core_txnchg_type__idx'),
            models.Index(fields=['dealer', '-created_at'], name='core_txnchg_dealer__idx'),
        ]


class DeviceToken(models.Model):
    """FCM / web push device token registered by the mobile shell or browser."""

    PLATFORM_ANDROID = 'android'
    PLATFORM_IOS = 'ios'
    PLATFORM_WEB = 'web'
    PLATFORM_UNKNOWN = 'unknown'
    PLATFORM_CHOICES = [
        (PLATFORM_ANDROID, 'Android'),
        (PLATFORM_IOS, 'iOS'),
        (PLATFORM_WEB, 'Web'),
        (PLATFORM_UNKNOWN, 'Unknown'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='device_tokens',
    )
    token = models.CharField(max_length=1024, unique=True, db_index=True)
    platform = models.CharField(
        max_length=20, choices=PLATFORM_CHOICES, default=PLATFORM_UNKNOWN,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} ({self.platform})'

    class Meta:
        verbose_name = 'Device Token'
        verbose_name_plural = 'Device Tokens'
        ordering = ['-updated_at']


class BiometricDevice(models.Model):
    """Device-bound secret for native biometric login / PIN confirmation.

    The server stores only a hashed secret and preference flags.
    Fingerprint / Face templates never leave the device OS.
    """

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='biometric_devices',
    )
    device_id = models.UUIDField(unique=True, db_index=True)
    secret_hash = models.CharField(max_length=128)
    login_enabled = models.BooleanField(default=False)
    pin_enabled = models.BooleanField(default=False)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} device {self.device_id}'

    class Meta:
        verbose_name = 'Biometric Device'
        verbose_name_plural = 'Biometric Devices'
        ordering = ['-updated_at']




class SavedDeviceAccount(models.Model):
    """Device-bound authorized account for 1-tap OTP-less login (Facebook-style).

    Survives DRF single-token rotation caused by logins on other devices or account switching.
    """

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='saved_device_accounts',
    )
    device_id = models.CharField(max_length=128, db_index=True)
    device_secret_hash = models.CharField(max_length=128)
    device_name = models.CharField(max_length=128, blank=True, default='')
    platform = models.CharField(max_length=32, blank=True, default='web')
    last_login_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Saved Device Account'
        verbose_name_plural = 'Saved Device Accounts'
        constraints = [
            models.UniqueConstraint(fields=['user', 'device_id'], name='uniq_user_saved_device'),
        ]
        indexes = [
            models.Index(fields=['device_id', 'user'], name='core_saveddev_idx'),
        ]

    def __str__(self):
        return f'{self.user.phone} on {self.device_id[:8]}'


class BiometricAssertion(models.Model):
    """Short-lived, single-use proof that native biometric succeeded on-device."""

    PURPOSE_TRANSACTION_PIN = 'transaction_pin'
    PURPOSE_CHOICES = [
        (PURPOSE_TRANSACTION_PIN, 'Transaction PIN'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='biometric_assertions',
    )
    purpose = models.CharField(
        max_length=32,
        choices=PURPOSE_CHOICES,
        default=PURPOSE_TRANSACTION_PIN,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'{self.user.phone} {self.purpose} assertion'

    class Meta:
        verbose_name = 'Biometric Assertion'
        verbose_name_plural = 'Biometric Assertions'
        indexes = [
            models.Index(
                fields=['user', 'purpose', 'used_at', 'expires_at'],
                name='core_bioassert_lookup_idx',
            ),
        ]


class KYCSubmission(models.Model):
    """User KYC verification submission (supports resubmit after rejection)."""

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='kyc_submissions',
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True,
    )
    citizenship_number = models.CharField(max_length=50)
    rejection_reason = models.TextField(blank=True, default='')
    reviewed_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='kyc_reviews',
        help_text='Admin who approved or rejected this submission',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} — KYC {self.status}'

    class Meta:
        verbose_name = 'KYC Submission'
        verbose_name_plural = 'KYC Submissions'
        ordering = ['-created_at']


class KYCDocument(models.Model):
    """Identity document image attached to a KYC submission."""

    DOC_CITIZENSHIP = 'citizenship'
    DOC_PASSPORT = 'passport'
    DOC_DRIVING_LICENSE = 'driving_license'
    DOC_NATIONAL_ID = 'national_id'
    DOC_OTHER = 'other'
    DOCUMENT_TYPE_CHOICES = [
        (DOC_CITIZENSHIP, 'Citizenship'),
        (DOC_PASSPORT, 'Passport'),
        (DOC_DRIVING_LICENSE, 'Driving License'),
        (DOC_NATIONAL_ID, 'National ID'),
        (DOC_OTHER, 'Other'),
    ]

    SIDE_FRONT = 'front'
    SIDE_BACK = 'back'
    SIDE_SINGLE = 'single'
    SIDE_CHOICES = [
        (SIDE_FRONT, 'Front'),
        (SIDE_BACK, 'Back'),
        (SIDE_SINGLE, 'Single'),
    ]

    submission = models.ForeignKey(
        KYCSubmission, on_delete=models.CASCADE, related_name='documents',
    )
    document_type = models.CharField(max_length=30, choices=DOCUMENT_TYPE_CHOICES)
    side = models.CharField(max_length=10, choices=SIDE_CHOICES, default=SIDE_SINGLE)
    file = models.ImageField(
        upload_to='kyc/',
        help_text='Scanned or photographed identity document',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.submission_id} — {self.document_type}/{self.side}'

    class Meta:
        verbose_name = 'KYC Document'
        verbose_name_plural = 'KYC Documents'
        ordering = ['uploaded_at', 'id']


class KYCAuditLog(models.Model):
    """Audit trail for KYC create / update / review actions."""

    ACTION_CREATED = 'created'
    ACTION_UPDATED = 'updated'
    ACTION_DOCUMENT_UPLOADED = 'document_uploaded'
    ACTION_APPROVED = 'approved'
    ACTION_REJECTED = 'rejected'
    ACTION_STATUS_CHANGED = 'status_changed'
    ACTION_PROFILE_UPDATED = 'profile_updated'
    ACTION_PROFILE_LOCK_BLOCKED = 'profile_lock_blocked'
    ACTION_CHOICES = [
        (ACTION_CREATED, 'Created'),
        (ACTION_UPDATED, 'Updated'),
        (ACTION_DOCUMENT_UPLOADED, 'Document Uploaded'),
        (ACTION_APPROVED, 'Approved'),
        (ACTION_REJECTED, 'Rejected'),
        (ACTION_STATUS_CHANGED, 'Status Changed'),
        (ACTION_PROFILE_UPDATED, 'Profile Updated'),
        (ACTION_PROFILE_LOCK_BLOCKED, 'Profile Lock Blocked'),
    ]

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='kyc_audit_logs',
    )
    submission = models.ForeignKey(
        KYCSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    actor = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='kyc_actions_performed',
        help_text='User or admin who performed the action',
    )
    old_status = models.CharField(max_length=20, blank=True, default='')
    new_status = models.CharField(max_length=20, blank=True, default='')
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.phone} — {self.action} @ {self.created_at}'

    class Meta:
        verbose_name = 'KYC Audit Log'
        verbose_name_plural = 'KYC Audit Logs'
        ordering = ['-created_at']


class SecurityAuditLog(models.Model):
    """Durable audit trail for sensitive account security actions."""

    ACTION_TRANSACTION_PIN_SET = 'transaction_pin_set'
    ACTION_TRANSACTION_PIN_CHANGED = 'transaction_pin_changed'
    ACTION_TRANSACTION_PIN_RESET = 'transaction_pin_reset'
    ACTION_TRANSACTION_PIN_RESET_OTP_SENT = 'transaction_pin_reset_otp_sent'
    ACTION_TRANSACTION_PIN_ADMIN_SET = 'transaction_pin_admin_set'
    ACTION_PHONE_CHANGE_OTP_SENT = 'phone_change_otp_sent'
    ACTION_PHONE_CHANGED = 'phone_changed'
    ACTION_EMAIL_CHANGE_OTP_SENT = 'email_change_otp_sent'
    ACTION_EMAIL_CHANGED = 'email_changed'
    ACTION_LOGIN_OTP_SENT = 'login_otp_sent'
    ACTION_LOGIN_OTP_VERIFIED = 'login_otp_verified'
    ACTION_DEALER_CREATED = 'dealer_created'
    ACTION_DEALER_UPDATED = 'dealer_updated'
    ACTION_DEALER_STATUS_CHANGED = 'dealer_status_changed'
    ACTION_SUB_AGENT_CREATED = 'sub_agent_created'
    ACTION_CUSTOMER_MAPPED = 'customer_mapped'
    ACTION_CUSTOMER_REASSIGNED = 'customer_reassigned'
    ACTION_COMMISSION_CHANGED = 'commission_changed'
    ACTION_TDS_CHANGED = 'tds_changed'
    ACTION_WALLET_FROZEN = 'wallet_frozen'
    ACTION_WALLET_UNFROZEN = 'wallet_unfrozen'
    ACTION_API_ACCESS_ENABLED = 'api_access_enabled'
    ACTION_API_ACCESS_DISABLED = 'api_access_disabled'
    ACTION_API_KEY_REGENERATED = 'api_key_regenerated'
    ACTION_API_KEY_VIEWED = 'api_key_viewed'
    ACTION_BIOMETRIC_LOGIN = 'biometric_login'
    ACTION_BIOMETRIC_LOGIN_ENABLED = 'biometric_login_enabled'
    ACTION_BIOMETRIC_LOGIN_DISABLED = 'biometric_login_disabled'
    ACTION_BIOMETRIC_PIN_ENABLED = 'biometric_pin_enabled'
    ACTION_BIOMETRIC_PIN_DISABLED = 'biometric_pin_disabled'
    ACTION_CHOICES = [
        (ACTION_TRANSACTION_PIN_SET, 'Transaction PIN Set'),
        (ACTION_TRANSACTION_PIN_CHANGED, 'Transaction PIN Changed'),
        (ACTION_TRANSACTION_PIN_RESET, 'Transaction PIN Reset'),
        (ACTION_TRANSACTION_PIN_RESET_OTP_SENT, 'Transaction PIN Reset OTP Sent'),
        (ACTION_TRANSACTION_PIN_ADMIN_SET, 'Transaction PIN Admin Set'),
        (ACTION_PHONE_CHANGE_OTP_SENT, 'Phone Change OTP Sent'),
        (ACTION_PHONE_CHANGED, 'Phone Changed'),
        (ACTION_EMAIL_CHANGE_OTP_SENT, 'Email Change OTP Sent'),
        (ACTION_EMAIL_CHANGED, 'Email Changed'),
        (ACTION_LOGIN_OTP_SENT, 'Login OTP Sent'),
        (ACTION_LOGIN_OTP_VERIFIED, 'Login OTP Verified'),
        (ACTION_DEALER_CREATED, 'Dealer Created'),
        (ACTION_DEALER_UPDATED, 'Dealer Updated'),
        (ACTION_DEALER_STATUS_CHANGED, 'Dealer Status Changed'),
        (ACTION_SUB_AGENT_CREATED, 'Sub-Agent Created'),
        (ACTION_CUSTOMER_MAPPED, 'Customer Mapped'),
        (ACTION_CUSTOMER_REASSIGNED, 'Customer Reassigned'),
        (ACTION_COMMISSION_CHANGED, 'Commission Changed'),
        (ACTION_TDS_CHANGED, 'TDS Changed'),
        (ACTION_WALLET_FROZEN, 'Wallet Frozen'),
        (ACTION_WALLET_UNFROZEN, 'Wallet Unfrozen'),
        (ACTION_API_ACCESS_ENABLED, 'API Access Enabled'),
        (ACTION_API_ACCESS_DISABLED, 'API Access Disabled'),
        (ACTION_API_KEY_REGENERATED, 'API Key Regenerated'),
        (ACTION_API_KEY_VIEWED, 'API Key Viewed'),
        (ACTION_BIOMETRIC_LOGIN, 'Biometric Login'),
        (ACTION_BIOMETRIC_LOGIN_ENABLED, 'Biometric Login Enabled'),
        (ACTION_BIOMETRIC_LOGIN_DISABLED, 'Biometric Login Disabled'),
        (ACTION_BIOMETRIC_PIN_ENABLED, 'Transaction PIN Biometric Enabled'),
        (ACTION_BIOMETRIC_PIN_DISABLED, 'Transaction PIN Biometric Disabled'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='security_audit_logs',
    )
    action = models.CharField(max_length=40, choices=ACTION_CHOICES, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default='')
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f'{self.user.phone} — {self.action} @ {self.created_at}'

    class Meta:
        verbose_name = 'Security Audit Log'
        verbose_name_plural = 'Security Audit Logs'
        ordering = ['-created_at']


class StatementReconcileRun(models.Model):
    """One HimalPay reseller-statement vs MySewa comparison run."""

    TRIGGER_SCHEDULE = 'schedule'
    TRIGGER_ADMIN = 'admin'
    TRIGGER_POST_TXN = 'post_txn'
    TRIGGER_CHOICES = [
        (TRIGGER_SCHEDULE, 'Schedule'),
        (TRIGGER_ADMIN, 'Admin'),
        (TRIGGER_POST_TXN, 'After transaction'),
    ]

    STATUS_RUNNING = 'running'
    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_RUNNING, 'Running'),
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
    ]

    from_date = models.DateField()
    to_date = models.DateField()
    triggered_by = models.CharField(max_length=20, choices=TRIGGER_CHOICES, default=TRIGGER_ADMIN)
    triggered_by_user = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='statement_reconcile_runs',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    hp_entries = models.PositiveIntegerField(default=0)
    matched = models.PositiveIntegerField(default=0)
    issues_open = models.PositiveIntegerField(default=0)
    issues_new = models.PositiveIntegerField(default=0)
    himalpay_balance_paisa = models.BigIntegerField(null=True, blank=True)
    himalpay_bonus_balance_paisa = models.BigIntegerField(null=True, blank=True)
    himalpay_balance_rupees = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
    )
    # Raw HimalPay reseller/portal statement ledger rows for this run.
    # null=True: SQLite column has no DB default; omitting the value on insert
    # must not raise NOT NULL (e.g. older workers / partial deploys).
    himalpay_statement_logs = models.JSONField(default=list, blank=True, null=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'Statement run {self.from_date}→{self.to_date} ({self.status})'

    class Meta:
        verbose_name = 'Statement Reconcile Run'
        verbose_name_plural = 'Statement Reconcile Runs'
        ordering = ['-created_at']


class StatementDiscrepancy(models.Model):
    """A mismatch between HimalPay reseller statement and a MySewa transaction."""

    ISSUE_STATUS_MISMATCH = 'status_mismatch'
    ISSUE_AMOUNT_MISMATCH = 'amount_mismatch'
    ISSUE_MISSING_LOCAL = 'missing_local'
    ISSUE_MISSING_PROVIDER = 'missing_provider'
    ISSUE_WALLET_NOT_APPLIED = 'wallet_not_applied'
    ISSUE_BALANCE_MISMATCH = 'balance_mismatch'
    ISSUE_TYPE_CHOICES = [
        (ISSUE_STATUS_MISMATCH, 'Status mismatch'),
        (ISSUE_AMOUNT_MISMATCH, 'Amount mismatch'),
        (ISSUE_MISSING_LOCAL, 'Missing in MySewa'),
        (ISSUE_MISSING_PROVIDER, 'Missing in HimalPay'),
        (ISSUE_WALLET_NOT_APPLIED, 'Wallet not applied'),
        (ISSUE_BALANCE_MISMATCH, 'Before/after balance mismatch'),
    ]

    STATUS_OPEN = 'open'
    STATUS_RESOLVED = 'resolved'
    STATUS_IGNORED = 'ignored'
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_IGNORED, 'Ignored'),
    ]

    TXN_TOPUP = 'topup'
    TXN_DATA_PACK = 'data_pack'
    TXN_INTERNET = 'internet'
    TXN_WATER = 'water'
    TXN_ELECTRICITY = 'electricity'
    TXN_COMMUNITY_ELECTRICITY = 'community_electricity'
    TXN_BANK_TRANSFER = 'bank_transfer'
    TXN_REMITTANCE = 'remittance'
    TXN_TYPE_CHOICES = [
        (TXN_TOPUP, 'Top-up'),
        (TXN_DATA_PACK, 'Data pack'),
        (TXN_INTERNET, 'Internet'),
        (TXN_WATER, 'Water'),
        (TXN_ELECTRICITY, 'Electricity'),
        (TXN_COMMUNITY_ELECTRICITY, 'Community electricity'),
        (TXN_BANK_TRANSFER, 'Bank transfer'),
        (TXN_REMITTANCE, 'Remittance'),
    ]

    run = models.ForeignKey(
        StatementReconcileRun,
        on_delete=models.CASCADE,
        related_name='discrepancies',
    )
    issue_type = models.CharField(max_length=40, choices=ISSUE_TYPE_CHOICES, db_index=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True,
    )
    transaction_uuid = models.CharField(max_length=100, blank=True, default='', db_index=True)
    merchant_txn_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    wallet_service_name = models.CharField(max_length=80, blank=True, default='')
    direction = models.CharField(max_length=10, blank=True, default='')
    hp_status = models.CharField(max_length=20, blank=True, default='')
    hp_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    hp_net_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    local_status = models.CharField(max_length=20, blank=True, default='')
    local_amount = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
    )
    txn_type = models.CharField(max_length=40, blank=True, default='', choices=TXN_TYPE_CHOICES)
    txn_id = models.PositiveIntegerField(null=True, blank=True)
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='statement_discrepancies',
    )
    himalpay_snapshot = models.JSONField(default=dict, blank=True)
    suggested_adjustment_type = models.CharField(
        max_length=10,
        blank=True,
        default='',
        choices=WalletAdjustment.ADJUSTMENT_TYPE_CHOICES,
    )
    suggested_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    reason = models.TextField(blank=True, default='')
    resolved_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='statement_discrepancies_resolved',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_adjustment = models.ForeignKey(
        WalletAdjustment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='statement_discrepancies',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        key = self.transaction_uuid or self.merchant_txn_id or self.pk
        return f'{self.issue_type} ({key}) — {self.status}'

    class Meta:
        verbose_name = 'Statement Discrepancy'
        verbose_name_plural = 'Statement Discrepancies'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'issue_type'], name='core_statem_status_e45676_idx'),
            models.Index(
                fields=['transaction_uuid', 'issue_type', 'status'],
                name='core_statem_transac_8f8213_idx',
            ),
        ]


class HomePopup(models.Model):
    """Admin-managed home-screen popup shown to users with a per-user daily cap."""

    title = models.CharField(max_length=200, blank=True, default='')
    body = models.TextField(blank=True, default='')
    image = models.ImageField(
        upload_to='popups/',
        null=True,
        blank=True,
        help_text='Optional image shown in the home popup',
    )
    max_per_24h = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text='Maximum times each user may see this popup within a 24-hour window',
    )
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.IntegerField(
        default=0,
        help_text='Lower values are shown first when multiple popups are active',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def has_content(self):
        return bool((self.title or '').strip() or (self.body or '').strip() or self.image)

    def __str__(self):
        label = (self.title or '').strip() or f'Popup #{self.pk}'
        return label

    class Meta:
        verbose_name = 'Home Popup'
        verbose_name_plural = 'Home Popups'
        ordering = ['sort_order', '-id']


class HomePopupImpression(models.Model):
    """Per-user display tracking for a home popup within a rolling 24-hour window."""

    popup = models.ForeignKey(
        HomePopup, on_delete=models.CASCADE, related_name='impressions',
    )
    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='popup_impressions',
    )
    window_started_at = models.DateTimeField(
        help_text='Start of the current 24-hour counting window for this user',
    )
    view_count = models.PositiveIntegerField(default=0)
    last_shown_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} — popup {self.popup_id} ({self.view_count})'

    class Meta:
        verbose_name = 'Home Popup Impression'
        verbose_name_plural = 'Home Popup Impressions'
        constraints = [
            models.UniqueConstraint(
                fields=['popup', 'user'],
                name='uniq_home_popup_impression_user',
            ),
        ]
        indexes = [
            models.Index(fields=['popup', 'user'], name='core_homepo_popup_i_c3de12_idx'),
        ]


class PushNotification(models.Model):
    """Record of an admin-sent Firebase app push notification."""

    AUDIENCE_ALL = 'all'
    AUDIENCE_USER = 'user'
    AUDIENCE_CHOICES = [
        (AUDIENCE_ALL, 'All devices'),
        (AUDIENCE_USER, 'One user'),
    ]

    title = models.CharField(max_length=120)
    body = models.TextField()
    audience = models.CharField(
        max_length=20, choices=AUDIENCE_CHOICES, default=AUDIENCE_ALL, db_index=True,
    )
    target_user = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='targeted_push_notifications',
    )
    target_phone = models.CharField(max_length=20, blank=True, default='')
    sent_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_push_notifications',
    )
    sent = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    target_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f'{self.title} ({self.audience})'

    class Meta:
        verbose_name = 'Push Notification'
        verbose_name_plural = 'Push Notifications'
        ordering = ['-created_at', '-id']


class SupportChatThread(models.Model):
    """1:1 support conversation between two users, keyed by ordered user ids."""

    user_low = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='support_threads_as_low',
    )
    user_high = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='support_threads_as_high',
    )
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_message_preview = models.CharField(max_length=240, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Support chat {self.user_low_id}:{self.user_high_id}'

    class Meta:
        verbose_name = 'Support Chat Thread'
        verbose_name_plural = 'Support Chat Threads'
        constraints = [
            models.UniqueConstraint(
                fields=['user_low', 'user_high'],
                name='uniq_support_chat_thread_pair',
            ),
        ]
        indexes = [
            models.Index(fields=['user_low', 'last_message_at'], name='core_spt_low_last_idx'),
            models.Index(fields=['user_high', 'last_message_at'], name='core_spt_high_last_idx'),
        ]


class SupportChatReadState(models.Model):
    """Per-user last-read cursor for a support thread."""

    thread = models.ForeignKey(
        SupportChatThread, on_delete=models.CASCADE, related_name='read_states',
    )
    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='support_chat_reads',
    )
    last_read_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Support Chat Read State'
        verbose_name_plural = 'Support Chat Read States'
        constraints = [
            models.UniqueConstraint(
                fields=['thread', 'user'],
                name='uniq_support_chat_read_user',
            ),
        ]


class SupportChatMessage(models.Model):
    KIND_TEXT = 'text'
    KIND_IMAGE = 'image'
    KIND_VIDEO = 'video'
    KIND_FILE = 'file'
    KIND_CHOICES = (
        (KIND_TEXT, 'Text'),
        (KIND_IMAGE, 'Image'),
        (KIND_VIDEO, 'Video'),
        (KIND_FILE, 'File'),
    )

    thread = models.ForeignKey(
        SupportChatThread, on_delete=models.CASCADE, related_name='messages',
    )
    sender = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='support_chat_messages',
    )
    body = models.TextField(blank=True, default='')
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_TEXT, db_index=True)
    attachment = models.FileField(
        upload_to=support_chat_attachment_upload_to,
        storage=_support_chat_file_storage,
        blank=True,
        null=True,
    )
    attachment_name = models.CharField(max_length=255, blank=True, default='')
    attachment_size = models.PositiveIntegerField(default=0)
    attachment_content_type = models.CharField(max_length=128, blank=True, default='')
    client_nonce = models.CharField(max_length=64, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f'Message {self.pk} in thread {self.thread_id}'

    class Meta:
        verbose_name = 'Support Chat Message'
        verbose_name_plural = 'Support Chat Messages'
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(fields=['thread', 'created_at'], name='core_spt_msg_thread_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['thread', 'client_nonce'],
                name='uniq_support_chat_msg_nonce',
            ),
        ]


class WalletBalanceIssue(models.Model):
    """
    A user-wallet before/after mismatch: a transaction amount was recorded
    but the stored after-balance (and usually the live wallet) did not move.
    """

    TXN_TOPUP = 'topup'
    TXN_DATA_PACK = 'data_pack'
    TXN_INTERNET = 'internet'
    TXN_WATER = 'water'
    TXN_ELECTRICITY = 'electricity'
    TXN_COMMUNITY_ELECTRICITY = 'community_electricity'
    TXN_BANK_TRANSFER = 'bank_transfer'
    TXN_REMITTANCE = 'remittance'
    TXN_DEPOSIT = 'deposit'
    TXN_WALLET_TRANSFER = 'wallet_transfer'
    TXN_WALLET_ADJUSTMENT = 'wallet_adjustment'
    TXN_TYPE_CHOICES = [
        (TXN_TOPUP, 'Top-up'),
        (TXN_DATA_PACK, 'Data pack'),
        (TXN_INTERNET, 'Internet'),
        (TXN_WATER, 'Water'),
        (TXN_ELECTRICITY, 'Electricity'),
        (TXN_COMMUNITY_ELECTRICITY, 'Community electricity'),
        (TXN_BANK_TRANSFER, 'Bank transfer'),
        (TXN_REMITTANCE, 'Remittance'),
        (TXN_DEPOSIT, 'Deposit'),
        (TXN_WALLET_TRANSFER, 'Wallet transfer'),
        (TXN_WALLET_ADJUSTMENT, 'Wallet adjustment'),
    ]

    STATUS_OPEN = 'open'
    STATUS_RESOLVED = 'resolved'
    STATUS_IGNORED = 'ignored'
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_IGNORED, 'Ignored'),
    ]

    DIRECTION_DEBIT = 'debit'
    DIRECTION_CREDIT = 'credit'
    DIRECTION_CHOICES = [
        (DIRECTION_DEBIT, 'Debit'),
        (DIRECTION_CREDIT, 'Credit'),
    ]

    fingerprint = models.CharField(
        max_length=80,
        unique=True,
        db_index=True,
        help_text='Stable id for this txn/user side, e.g. topup:12 or wallet_transfer:9:sender',
    )
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='wallet_balance_issues',
    )
    txn_type = models.CharField(max_length=40, choices=TXN_TYPE_CHOICES, db_index=True)
    txn_id = models.PositiveIntegerField()
    party = models.CharField(
        max_length=16,
        blank=True,
        default='',
        help_text='sender/recipient for wallet transfers; empty otherwise',
    )
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2)
    recorded_balance_after = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text='After-balance stored on the transaction (system-displayed)',
    )
    expected_balance_after = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text='balance_before ± amount',
    )
    current_wallet_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text='Live wallet balance at last scan',
    )
    txn_at = models.DateTimeField(db_index=True)
    txn_reference = models.CharField(max_length=120, blank=True, default='')
    txn_status = models.CharField(max_length=20, blank=True, default='')
    service_name = models.CharField(max_length=80, blank=True, default='')
    description = models.TextField(blank=True, default='')
    txn_snapshot = models.JSONField(default=dict, blank=True)
    suggested_adjustment_type = models.CharField(
        max_length=10,
        blank=True,
        default='',
        choices=WalletAdjustment.ADJUSTMENT_TYPE_CHOICES,
    )
    suggested_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True,
    )
    reason = models.TextField(blank=True, default='')
    detected_at = models.DateTimeField(auto_now_add=True)
    shared_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallet_balance_issues_shared',
        help_text='Super Admin who confirmed Issue Share',
    )
    shared_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallet_balance_issues_resolved',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_adjustment = models.ForeignKey(
        WalletAdjustment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='wallet_balance_issues',
    )
    email_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.fingerprint} ({self.status})'

    class Meta:
        verbose_name = 'Wallet Balance Issue'
        verbose_name_plural = 'Wallet Balance Issues'
        ordering = ['-txn_at', '-id']
        indexes = [
            models.Index(fields=['status', 'txn_at'], name='core_wbi_status_txn_idx'),
            models.Index(fields=['user', 'status'], name='core_wbi_user_status_idx'),
        ]


class ApiIdempotencyRecord(models.Model):
    """One client reference per API user so the same request cannot transfer twice."""

    STATUS_PROCESSING = 'processing'
    STATUS_COMPLETED = 'completed'
    STATUS_CHOICES = [
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='api_idempotency_records',
    )
    reference = models.CharField(max_length=64)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PROCESSING, db_index=True,
    )
    wallet_transfer = models.ForeignKey(
        'WalletTransfer',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='api_idempotency_records',
    )
    deposit = models.ForeignKey(
        'Deposit',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='api_idempotency_records',
    )
    response_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.phone} {self.reference} ({self.status})'

    class Meta:
        verbose_name = 'API Idempotency Record'
        verbose_name_plural = 'API Idempotency Records'
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'reference'],
                name='core_apiidemp_user_ref_uniq',
            ),
        ]


class ApiFundTransferLog(models.Model):
    """Audit trail for Fund Transfer API calls. Never store API keys here."""

    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='api_fund_transfer_logs',
        null=True,
        blank=True,
        help_text='Authenticated API user when known. Null for invalid-key attempts.',
    )
    reference = models.CharField(max_length=64, blank=True, default='')
    receiver = models.CharField(max_length=80, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, db_index=True)
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message = models.CharField(max_length=255, blank=True, default='')
    wallet_transfer = models.ForeignKey(
        'WalletTransfer',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='api_fund_transfer_logs',
    )
    transaction_id = models.CharField(max_length=100, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        who = self.user.phone if self.user_id else 'anonymous'
        return f'{who} {self.reference or "-"} {self.status}'

    class Meta:
        verbose_name = 'API Fund Transfer Log'
        verbose_name_plural = 'API Fund Transfer Logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='core_apiftlog_user_idx'),
            models.Index(fields=['status', '-created_at'], name='core_apiftlog_status_idx'),
        ]


class ApiPayinLog(models.Model):
    """Audit trail for Payin / Wallet Load API calls. Never store API keys here."""

    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_PENDING = 'pending'
    STATUS_CHOICES = [
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_PENDING, 'Pending'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='api_payin_logs',
        null=True,
        blank=True,
        help_text='Authenticated API user when known. Null for invalid-key attempts.',
    )
    reference = models.CharField(max_length=64, blank=True, default='')
    receiver = models.CharField(max_length=80, blank=True, default='')
    amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, db_index=True)
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message = models.CharField(max_length=255, blank=True, default='')
    deposit = models.ForeignKey(
        'Deposit',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='api_payin_logs',
    )
    transaction_id = models.CharField(max_length=120, blank=True, default='')
    order_id = models.CharField(max_length=120, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        who = self.user.phone if self.user_id else 'anonymous'
        return f'{who} payin {self.reference or "-"} {self.status}'

    class Meta:
        verbose_name = 'API Payin Log'
        verbose_name_plural = 'API Payin Logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at'], name='core_apipayinlog_user_idx'),
            models.Index(fields=['status', '-created_at'], name='core_apipayinlog_status_idx'),
        ]


class ApiPayinWebhookLog(models.Model):
    """Delivery attempts of Payin results to a developer's saved webhook URL."""

    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_SKIPPED = 'skipped'
    STATUS_CHOICES = [
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_SKIPPED, 'Skipped'),
    ]

    deposit = models.ForeignKey(
        'Deposit',
        on_delete=models.CASCADE,
        related_name='developer_webhook_logs',
    )
    developer = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='api_payin_webhook_logs',
        help_text='API user (initiated_by) that owns the webhook URL.',
    )
    url = models.URLField(max_length=500)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, db_index=True)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    request_payload = models.JSONField(default=dict, blank=True)
    response_body = models.TextField(blank=True, default='')
    error_message = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f'payin webhook deposit={self.deposit_id} {self.status}'

    class Meta:
        verbose_name = 'API Payin Webhook Log'
        verbose_name_plural = 'API Payin Webhook Logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['developer', '-created_at'], name='core_apipayinwh_dev_idx'),
            models.Index(fields=['deposit', '-created_at'], name='core_apipayinwh_dep_idx'),
        ]


class PlatformServiceFeeConfig(models.Model):
    """Platform-wide service fee configuration for GGR coins and Payment API."""
    ggr_monthly_profit_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('10.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Percentage fee taken from user's monthly net GGR profit.",
    )
    payment_api_deposit_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('2.50'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Percentage fee deducted from Payment API deposits (payins).",
    )
    payment_api_withdraw_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('3.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        help_text="Percentage fee deducted from Payment API withdrawals (payouts).",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Platform Service Fee Config'
        verbose_name_plural = 'Platform Service Fee Configs'

    @classmethod
    def get_config(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ShareholderWallet(models.Model):
    """Stores shareholder balance coming from platform service fee cuts."""
    shareholder = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='shareholder_wallet',
    )
    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Accumulated withdrawable earnings from GGR and Payment API percentage cuts.",
    )
    total_earned = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    total_withdrawn = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Shareholder Wallet ({self.shareholder.phone}) - NPR {self.balance}"

    class Meta:
        verbose_name = 'Shareholder Wallet'
        verbose_name_plural = 'Shareholder Wallets'


class ShareholderRevenueLog(models.Model):
    """Audit trail of revenue distributed to shareholders."""
    SOURCE_GGR = 'ggr_monthly_fee'
    SOURCE_API_DEPOSIT = 'payment_api_deposit_fee'
    SOURCE_API_WITHDRAW = 'payment_api_withdraw_fee'
    SOURCE_ADMIN_DEDUCTION = 'admin_deduction'
    SOURCE_CHOICES = [
        (SOURCE_GGR, 'Monthly GGR Profit Cut'),
        (SOURCE_API_DEPOSIT, 'Payment API Deposit Fee'),
        (SOURCE_API_WITHDRAW, 'Payment API Withdraw Fee'),
        (SOURCE_ADMIN_DEDUCTION, 'Admin Deduction'),
    ]

    shareholder = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='revenue_logs',
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    source = models.CharField(max_length=50, choices=SOURCE_CHOICES, db_index=True)
    reference = models.CharField(max_length=120, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Shareholder Revenue Log'
        verbose_name_plural = 'Shareholder Revenue Logs'
        ordering = ['-created_at']


class ShareholderPayoutAccount(models.Model):
    """Payout accounts (Bank, eSewa, Khalti) configured by shareholders for revenue withdrawal."""
    METHOD_BANK = 'bank'
    METHOD_ESEWA = 'esewa'
    METHOD_KHALTI = 'khalti'
    METHOD_CHOICES = [
        (METHOD_BANK, 'Bank Transfer'),
        (METHOD_ESEWA, 'eSewa'),
        (METHOD_KHALTI, 'Khalti'),
    ]

    shareholder = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='shareholder_payout_accounts',
        limit_choices_to={'role': 'shareholder'},
    )
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_BANK, db_index=True)
    label = models.CharField(max_length=120, blank=True, default='')
    account_name = models.CharField(max_length=150)
    account_number = models.CharField(max_length=80, help_text='Bank account number, eSewa ID, or Khalti mobile')
    bank_name = models.CharField(max_length=120, blank=True, default='')
    branch = models.CharField(max_length=120, blank=True, default='')
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Shareholder Payout Account'
        verbose_name_plural = 'Shareholder Payout Accounts'
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return f"{self.shareholder.phone} - {self.method} - {self.account_number}"


class ShareholderWithdrawal(models.Model):
    """Withdrawal requests executed by shareholders from their service revenue."""
    METHOD_BANK = 'bank'
    METHOD_ESEWA = 'esewa'
    METHOD_KHALTI = 'khalti'
    METHOD_CHOICES = [
        (METHOD_BANK, 'Bank Transfer'),
        (METHOD_ESEWA, 'eSewa'),
        (METHOD_KHALTI, 'Khalti'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_COMPLETED = 'completed'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    shareholder = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='shareholder_withdrawals',
    )
    payout_account = models.ForeignKey(
        'ShareholderPayoutAccount',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='withdrawals',
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('1.00'))],
    )
    payout_method = models.CharField(max_length=30, choices=METHOD_CHOICES, db_index=True)
    account_name = models.CharField(max_length=150)
    account_number = models.CharField(max_length=80)
    bank_name = models.CharField(max_length=120, blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_COMPLETED, db_index=True)
    rejection_reason = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Shareholder Withdrawal'
        verbose_name_plural = 'Shareholder Withdrawals'
        ordering = ['-created_at']


class GgrWallet(models.Model):
    """Dedicated GGR Coin wallet for API users."""
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='ggr_wallet',
    )
    coin_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="Current GGR coin balance held by this API user.",
    )
    total_bought = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    total_won = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    total_lost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
    )
    month_start_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0'))],
        help_text="GGR coin balance snapshot at beginning of current billing month.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"GGR Wallet ({self.user.phone}) - {self.coin_balance} Coins"

    @property
    def balance(self) -> Decimal:
        """Alias for coin_balance."""
        return self.coin_balance or Decimal('0.00')

    class Meta:
        verbose_name = 'GGR Wallet'
        verbose_name_plural = 'GGR Wallets'


class GgrTransaction(models.Model):
    """Transactions affecting GGR coin balance."""
    TXN_BUY = 'buy'
    TXN_PLAYER_WIN = 'player_win'
    TXN_PLAYER_LOSS = 'player_loss'
    TXN_MONTHLY_FEE = 'monthly_fee'
    TXN_ADJUSTMENT = 'adjustment'
    TXN_CHOICES = [
        (TXN_BUY, 'Buy GGR Coins'),
        (TXN_PLAYER_WIN, 'Player Win (+10%)'),
        (TXN_PLAYER_LOSS, 'Player Loss'),
        (TXN_MONTHLY_FEE, 'Monthly Platform Cut'),
        (TXN_ADJUSTMENT, 'Admin Adjustment'),
    ]

    wallet = models.ForeignKey(
        GgrWallet,
        on_delete=models.CASCADE,
        related_name='transactions',
    )
    txn_type = models.CharField(max_length=30, choices=TXN_CHOICES, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, help_text="Amount changed (positive or negative).")
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=120, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'GGR Transaction'
        verbose_name_plural = 'GGR Transactions'
        ordering = ['-created_at']


class MonthlyGgrSettlement(models.Model):
    """Monthly record of net profit and platform service cut for an API user."""
    STATUS_PENDING = 'pending'
    STATUS_SETTLED = 'settled'
    STATUS_SKIPPED = 'skipped'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_SETTLED, 'Settled'),
        (STATUS_SKIPPED, 'Skipped (No Profit)'),
    ]

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='monthly_ggr_settlements',
    )
    month_key = models.CharField(max_length=10, db_index=True, help_text="Format YYYY-MM")
    starting_balance = models.DecimalField(max_digits=14, decimal_places=2)
    ending_balance = models.DecimalField(max_digits=14, decimal_places=2)
    net_profit = models.DecimalField(max_digits=14, decimal_places=2)
    fee_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('10.00'))
    fee_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SETTLED, db_index=True)
    notes = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Monthly GGR Settlement'
        verbose_name_plural = 'Monthly GGR Settlements'
        ordering = ['-created_at']
        unique_together = ('user', 'month_key')
