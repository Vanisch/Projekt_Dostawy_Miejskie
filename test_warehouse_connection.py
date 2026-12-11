import psycopg

from src.database import get_warehouse_connection


try:
    with get_warehouse_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute("""
                SELECT
                    current_database(),
                    current_user,
                    current_setting('server_version');
            """)

            database, user, version = cursor.fetchone()

    print("=== TEST POŁĄCZENIA Z HURTOWNIĄ ===")
    print("Status: POŁĄCZENIE OK")
    print("Baza danych:", database)
    print("Użytkownik:", user)
    print("Wersja PostgreSQL:", version)

    if database != "dostawy_hurtownia":
        raise RuntimeError("Połączono z niewłaściwą bazą!")

except (psycopg.Error, RuntimeError, ValueError) as error:
    print("BŁĄD:", error)
    raise SystemExit(1)