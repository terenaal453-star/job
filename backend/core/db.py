from django.db.backends.signals import connection_created
from django.dispatch import receiver


@receiver(connection_created)
def configure_sqlite_wal(sender, connection, **kwargs):
    """
    Enable SQLite WAL mode and generous busy timeout so background job discovery,
    live Playwright status updates, and foreground API requests do not trigger
    'sqlite3.OperationalError: database is locked'.
    """
    if connection.vendor == "sqlite":
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA busy_timeout=30000;")
