import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# Ustalenie głównego katalogu projektu
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Wczytanie konfiguracji z pliku .env
load_dotenv(PROJECT_ROOT / ".env")


def get_connection() -> psycopg.Connection:
    """
    Tworzy i zwraca połączenie z bazą PostgreSQL.
    Dane dostępowe pobiera z pliku .env.
    """

    required_variables = [
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
    ]

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise RuntimeError(
            f"Brakuje ustawień w pliku .env: {', '.join(missing_variables)}"
        )

    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    )
    
def get_warehouse_connection() -> psycopg.Connection:
    """
    Tworzy połączenie z hurtownią danych PostgreSQL.
    """

    required_variables = [
        "DB_HOST",
        "DB_PORT",
        "DB_USER",
        "DB_PASSWORD",
        "DW_DB_NAME",
    ]

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise RuntimeError(
            f"Brakuje ustawień: {', '.join(missing_variables)}"
        )

    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DW_DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    )

def get_spatial_connection() -> psycopg.Connection:
    """
    Tworzy połączenie z przestrzenną bazą danych PostgreSQL.
    """

    required_variables = [
        "DB_HOST",
        "DB_PORT",
        "DB_USER",
        "DB_PASSWORD",
        "SPATIAL_DB_NAME",
    ]

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise RuntimeError(
            f"Brakuje ustawień: {', '.join(missing_variables)}"
        )

    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("SPATIAL_DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=5,
    )