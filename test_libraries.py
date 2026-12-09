from faker import Faker
import psycopg

# Inicjalizacja generatora danych w języku polskim
fake = Faker("pl_PL")

# Generowanie przykładowych danych
print("=== TEST FAKER ===")
print("Imię i nazwisko:", fake.name())
print("Miasto:", fake.city())
print("Adres:", fake.address())

# Sprawdzenie biblioteki Psycopg
print("\n=== TEST PSYCOPG ===")
print("Wersja Psycopg:", psycopg.__version__)

print("\nWszystkie testy zakończone.")
