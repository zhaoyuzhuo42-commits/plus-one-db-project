"""PostgreSQL connections with an explicit transaction and lifetime."""
from contextlib import contextmanager
import os

from dotenv import load_dotenv
import psycopg2

load_dotenv()


def get_connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL before connecting to PostgreSQL")
    return psycopg2.connect(url)


@contextmanager
def transaction():
    connection = get_connection()
    try:
        with connection:
            yield connection
    finally:
        connection.close()
