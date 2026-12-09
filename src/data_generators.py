from src.database import get_connection
from faker import Faker
from src.generator_config import TARGET_COUNTS, RANDOM_SEED


def generate_categories():
    """Uzupełnia tabelę kategorii do docelowych 8 rekordów."""

    categories = [
        ("Elektronika", "Urządzenia i sprzęt elektroniczny."),
        ("AGD", "Sprzęt gospodarstwa domowego."),
        ("Dom i ogród", "Wyposażenie domu i akcesoria ogrodowe."),
        ("Odzież", "Ubrania i dodatki."),
        ("Obuwie", "Obuwie codzienne i sportowe."),
        ("Sport i rekreacja", "Sprzęt i akcesoria sportowe."),
        ("Artykuły biurowe", "Produkty do pracy i nauki."),
        ("Akcesoria komputerowe", "Peryferia i akcesoria komputerowe."),
    ]

    with get_connection() as connection:
        with connection.cursor() as cursor:

            for name, description in categories:
                cursor.execute(
                    """
                    INSERT INTO categories (name, description)
                    VALUES (%s, %s)
                    ON CONFLICT (name) DO NOTHING;
                    """,
                    (name, description),
                )

            cursor.execute("SELECT COUNT(*) FROM categories;")
            total = cursor.fetchone()[0]

    print("=== GENEROWANIE KATEGORII ===")
    print("Liczba kategorii w bazie:", total)

def generate_suppliers():
    """Uzupełnia tabelę dostawców do docelowych 10 rekordów."""

    fake = Faker("pl_PL")

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute("SELECT COUNT(*) FROM suppliers;")
            total = cursor.fetchone()[0]

            while total < TARGET_COUNTS["suppliers"]:
                fake.seed_instance(RANDOM_SEED + total)

                number = total + 1

                cursor.execute(
                    """
                    INSERT INTO suppliers (
                        company_name,
                        tax_id,
                        contact_name,
                        email,
                        phone,
                        city
                    )
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    (
                        f"{fake.company()} ({number})",
                        f"GEN-SUP-{number:04d}",
                        fake.name(),
                        fake.company_email(),
                        fake.phone_number(),
                        fake.city(),
                    ),
                )

                total += 1

    print("=== GENEROWANIE DOSTAWCÓW ===")
    print("Liczba dostawców w bazie:", total)



if __name__ == "__main__":
    generate_categories()
    generate_suppliers()