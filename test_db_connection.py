import os
import psycopg
from dotenv import load_dotenv

# Wczytanie konfiguracji
load_dotenv()

try:
    # Nawiązanie połączenia z PostgreSQL
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    ) as connection:

        # Wykonanie testowego zapytania SQL
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    current_database(),
                    current_user,
                    current_setting('server_version');
            """)

            result = cursor.fetchone()

    # Wyświetlenie wyników
    print("=== POŁĄCZENIE Z POSTGRESQL ===")
    print("Status: POŁĄCZENIE OK")
    print("Baza danych:", result[0])
    print("Użytkownik:", result[1])
    print("Wersja PostgreSQL:", result[2])

except psycopg.Error as error:
    print("BŁĄD POŁĄCZENIA:", error)
    raise SystemExit(1)