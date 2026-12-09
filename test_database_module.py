import psycopg

from src.database import get_connection


try:
    # Pobranie połączenia z naszego modułu
    with get_connection() as connection:

        # Wykonanie testowego zapytania
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT current_database(), current_user;
            """)

            database, user = cursor.fetchone()

    print("=== TEST MODUŁU DATABASE ===")
    print("Status: POŁĄCZENIE OK")
    print("Baza danych:", database)
    print("Użytkownik:", user)

except (psycopg.Error, RuntimeError, ValueError) as error:
    print("BŁĄD:", error)
    raise SystemExit(1)