from src.database import get_connection

from faker import Faker
from src.generator_config import TARGET_COUNTS, RANDOM_SEED

from datetime import date
from src.generator_config import DATA_END

import random
from decimal import Decimal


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

def generate_couriers():
    """Uzupełnia tabelę kurierów do docelowych 10 rekordów."""

    fake = Faker("pl_PL")

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute("SELECT COUNT(*) FROM couriers;")
            total = cursor.fetchone()[0]

            while total < TARGET_COUNTS["couriers"]:
                fake.seed_instance(RANDOM_SEED + total + 1000)

                number = total + 1

                cursor.execute(
                    """
                    INSERT INTO couriers (
                        first_name,
                        last_name,
                        phone,
                        email,
                        hired_at
                    )
                    VALUES (%s, %s, %s, %s, %s);
                    """,
                    (
                        fake.first_name(),
                        fake.last_name(),
                        fake.numerify("+48 5## ### ###"),
                        f"kurier{number}@example.com",
                        fake.date_between(
                            start_date=date(2020, 1, 1),
                            end_date=DATA_END,
                        ),
                    ),
                )

                total += 1

    print("=== GENEROWANIE KURIERÓW ===")
    print("Liczba kurierów w bazie:", total)
    
def generate_products():
    """Uzupełnia tabelę produktów do docelowych 50 rekordów."""

    fake = Faker("pl_PL")

    product_types = {
        "Elektronika": [
            "Monitor LED", "Telewizor", "Głośnik Bluetooth",
            "Aparat cyfrowy", "Projektor", "Radio cyfrowe",
        ],
        "AGD": [
            "Czajnik elektryczny", "Blender", "Ekspres do kawy",
            "Odkurzacz", "Toster", "Mikrofalówka",
        ],
        "Dom i ogród": [
            "Lampa biurkowa", "Zestaw narzędzi", "Doniczka",
            "Krzesło ogrodowe", "Wąż ogrodowy",
        ],
        "Odzież": [
            "Koszulka", "Bluza", "Kurtka", "Spodnie", "Sweter",
        ],
        "Obuwie": [
            "Buty sportowe", "Trzewiki", "Sandały", "Półbuty",
        ],
        "Sport i rekreacja": [
            "Mata treningowa", "Hantel", "Piłka",
            "Plecak turystyczny",
        ],
        "Artykuły biurowe": [
            "Zeszyt", "Długopis", "Segregator", "Papier do drukarki",
        ],
        "Akcesoria komputerowe": [
            "Mysz komputerowa", "Klawiatura", "Podkładka",
            "Kamera internetowa", "Hub USB",
        ],
    }

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Pobranie istniejących kategorii
            cursor.execute("""
                SELECT category_id, name
                FROM categories
                ORDER BY category_id;
            """)

            categories = cursor.fetchall()

            if not categories:
                raise RuntimeError("Brak kategorii w bazie danych.")

            # Sprawdzenie aktualnej liczby produktów
            cursor.execute("SELECT COUNT(*) FROM products;")
            total = cursor.fetchone()[0]

            while total < TARGET_COUNTS["products"]:
                number = total + 1

                fake.seed_instance(RANDOM_SEED + number + 2000)

                # Przypisanie produktu do istniejącej kategorii
                category_id, category_name = categories[
                    (total - 1) % len(categories)
                ]

                product_name = fake.random_element(
                    elements=product_types.get(
                        category_name, ["Produkt"]
                    )
                )

                cursor.execute(
                    """
                    INSERT INTO products (
                        category_id,
                        sku,
                        name,
                        description,
                        unit,
                        sale_price
                    )
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    (
                        category_id,
                        f"GEN-PRD-{number:04d}",
                        f"{product_name} {number:03d}",
                        fake.sentence(nb_words=8),
                        "szt.",
                        fake.pydecimal(
                            left_digits=4,
                            right_digits=2,
                            positive=True,
                            min_value=5,
                            max_value=2500,
                        ),
                    ),
                )

                total += 1

    print("=== GENEROWANIE PRODUKTÓW ===")
    print("Liczba produktów w bazie:", total)
    
    
def generate_product_suppliers():
    """Przypisuje co najmniej dwóch dostawców do każdego produktu."""

    rng = random.Random(RANDOM_SEED + 3000)

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Pobranie dostawców
            cursor.execute("""
                SELECT supplier_id
                FROM suppliers
                ORDER BY supplier_id;
            """)
            supplier_ids = [row[0] for row in cursor.fetchall()]

            if len(supplier_ids) < 2:
                raise RuntimeError("Potrzeba co najmniej dwóch dostawców.")

            # Pobranie produktów i ich cen sprzedaży
            cursor.execute("""
                SELECT product_id, sale_price
                FROM products
                ORDER BY product_id;
            """)
            products = cursor.fetchall()

            for product_id, sale_price in products:

                # Sprawdzenie obecnych dostawców produktu
                cursor.execute("""
                    SELECT supplier_id
                    FROM product_suppliers
                    WHERE product_id = %s;
                """, (product_id,))

                existing = {
                    row[0] for row in cursor.fetchall()
                }

                # Uzupełnienie do minimum dwóch dostawców
                missing = max(0, 2 - len(existing))

                candidates = [
                    supplier_id
                    for supplier_id in supplier_ids
                    if supplier_id not in existing
                ]

                rng.shuffle(candidates)

                for supplier_id in candidates[:missing]:

                    # Cena zakupu wynosi 55–90% ceny sprzedaży
                    percentage = Decimal(rng.randint(5500, 9000))
                    purchase_price = (
                        sale_price * percentage / Decimal(10000)
                    ).quantize(Decimal("0.01"))

                    cursor.execute("""
                        INSERT INTO product_suppliers (
                            product_id,
                            supplier_id,
                            purchase_price
                        )
                        VALUES (%s, %s, %s)
                        ON CONFLICT (product_id, supplier_id)
                        DO NOTHING;
                    """, (
                        product_id,
                        supplier_id,
                        purchase_price,
                    ))

            cursor.execute("""
                SELECT COUNT(*)
                FROM product_suppliers;
            """)
            total = cursor.fetchone()[0]

    print("=== POWIĄZANIA PRODUKTÓW Z DOSTAWCAMI ===")
    print("Liczba powiązań:", total)
    
    
def generate_customers():
    """Uzupełnia tabelę klientów do docelowych 200 rekordów."""

    fake = Faker("pl_PL")

    with get_connection() as connection:
        with connection.cursor() as cursor:

            cursor.execute("SELECT COUNT(*) FROM customers;")
            total = cursor.fetchone()[0]

            while total < TARGET_COUNTS["customers"]:
                number = total + 1

                fake.seed_instance(RANDOM_SEED + number + 4000)

                cursor.execute(
                    """
                    INSERT INTO customers (
                        first_name,
                        last_name,
                        email,
                        phone
                    )
                    VALUES (%s, %s, %s, %s);
                    """,
                    (
                        fake.first_name(),
                        fake.last_name(),
                        f"klient{number}@example.com",
                        fake.numerify("+48 6## ### ###"),
                    ),
                )

                total += 1

    print("=== GENEROWANIE KLIENTÓW ===")
    print("Liczba klientów w bazie:", total)
    
    
def generate_delivery_points():
    """Uzupełnia punkty dostaw do docelowych 215 rekordów."""

    fake = Faker("pl_PL")
    fake.seed_instance(RANDOM_SEED + 5000)

    rng = random.Random(RANDOM_SEED + 5000)

    with get_connection() as connection:
        with connection.cursor() as cursor:

            # Znalezienie klientów bez adresu dostawy
            cursor.execute("""
                SELECT c.customer_id
                FROM customers c
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM delivery_points dp
                    WHERE dp.customer_id = c.customer_id
                      AND dp.point_type = 'CUSTOMER_ADDRESS'
                )
                ORDER BY c.customer_id;
            """)

            customers_without_address = [
                row[0] for row in cursor.fetchall()
            ]

            # Wygenerowanie adresów klientów
            for customer_id in customers_without_address:

                latitude = round(
                    rng.uniform(51.70, 51.83), 6
                )
                longitude = round(
                    rng.uniform(19.35, 19.60), 6
                )

                apartment = (
                    fake.numerify("##")
                    if rng.random() < 0.35
                    else None
                )

                cursor.execute("""
                    INSERT INTO delivery_points (
                        customer_id,
                        point_type,
                        street,
                        building_number,
                        apartment_number,
                        postal_code,
                        city,
                        latitude,
                        longitude
                    )
                    VALUES (
                        %s, 'CUSTOMER_ADDRESS', %s, %s,
                        %s, %s, 'Łódź', %s, %s
                    );
                """, (
                    customer_id,
                    fake.street_name(),
                    fake.building_number(),
                    apartment,
                    fake.numerify("90-###"),
                    latitude,
                    longitude,
                ))

            # Sprawdzenie aktualnej liczby punktów dostaw
            cursor.execute("""
                SELECT COUNT(*)
                FROM delivery_points;
            """)

            total = cursor.fetchone()[0]

            # Uzupełnienie brakujących punktów odbioru
            while total < TARGET_COUNTS["delivery_points"]:

                number = total + 1

                latitude = round(
                    rng.uniform(51.70, 51.83), 6
                )
                longitude = round(
                    rng.uniform(19.35, 19.60), 6
                )

                cursor.execute("""
                    INSERT INTO delivery_points (
                        point_type,
                        point_name,
                        street,
                        building_number,
                        postal_code,
                        city,
                        latitude,
                        longitude
                    )
                    VALUES (
                        'PICKUP_POINT', %s, %s, %s,
                        %s, 'Łódź', %s, %s
                    );
                """, (
                    f"Punkt odbioru {number:03d}",
                    fake.street_name(),
                    fake.building_number(),
                    fake.numerify("90-###"),
                    latitude,
                    longitude,
                ))

                total += 1

    print("=== GENEROWANIE PUNKTÓW DOSTAW ===")
    print("Liczba punktów dostaw:", total)
    
    
if __name__ == "__main__":
    generate_categories()
    generate_suppliers()
    generate_couriers()
    generate_products()
    generate_customers()
    generate_product_suppliers()
    generate_delivery_points()