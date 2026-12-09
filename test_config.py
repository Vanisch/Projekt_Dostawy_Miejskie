import os
from dotenv import load_dotenv

# Wczytanie ustawień z pliku .env
load_dotenv()

# Wymagane zmienne konfiguracyjne
required_variables = [
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
]

# Sprawdzenie, czy wszystkie zmienne zostały odczytane
missing_variables = [
    variable
    for variable in required_variables
    if not os.getenv(variable)
]

if missing_variables:
    print("BŁĄD: Brakuje następujących ustawień:")
    for variable in missing_variables:
        print(f"- {variable}")
    raise SystemExit(1)

# Wyświetlenie konfiguracji bez ujawniania hasła
print("=== KONFIGURACJA BAZY DANYCH ===")
print("Host:", os.getenv("DB_HOST"))
print("Port:", os.getenv("DB_PORT"))
print("Baza danych:", os.getenv("DB_NAME"))
print("Użytkownik:", os.getenv("DB_USER"))
print("Hasło:", "skonfigurowane")
print("\nKonfiguracja została odczytana poprawnie.")