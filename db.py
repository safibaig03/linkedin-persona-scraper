"""
Neon Postgres operations.

Connection string loaded from DATABASE_URL env var.
Run schema.sql once before first use.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Optional

import psycopg2
import psycopg2.extras


def _get_conn():
    url = os.environ.get("LINKEDIN_SCRAPER_DB_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Set LINKEDIN_SCRAPER_DB_URL or DATABASE_URL to your Neon connection string."
        )
    return psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)


@contextmanager
def get_conn():
    conn = _get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Persons ──────────────────────────────────────────────────────────────────

def upsert_person(conn, person: dict) -> int:
    """Insert or update a person record. Returns the internal person_id."""
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO persons (apollo_id, name, title, company, company_domain, linkedin_url, email)
        VALUES (%(apollo_id)s, %(name)s, %(title)s, %(company)s, %(company_domain)s,
                %(linkedin_url)s, %(email)s)
        ON CONFLICT (linkedin_url) DO UPDATE SET
            name           = EXCLUDED.name,
            title          = EXCLUDED.title,
            company        = EXCLUDED.company,
            company_domain = EXCLUDED.company_domain,
            email          = COALESCE(EXCLUDED.email, persons.email),
            updated_at     = NOW()
        RETURNING id
        """,
        {
            "apollo_id":       person.get("apollo_id"),
            "name":            person["name"],
            "title":           person.get("title"),
            "company":         person.get("company"),
            "company_domain":  person.get("company_domain"),
            "linkedin_url":    person["linkedin_url"],
            "email":           person.get("email"),
        },
    )
    return cur.fetchone()["id"]


def get_all_persons(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM persons ORDER BY company, name")
    return cur.fetchall()


def get_person(conn, person_id: int) -> Optional[dict]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM persons WHERE id = %s", (person_id,))
    return cur.fetchone()


def find_person_by_name(conn, query: str) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM persons WHERE name ILIKE %s ORDER BY name",
        (f"%{query}%",),
    )
    return cur.fetchall()


# ── Activity ──────────────────────────────────────────────────────────────────

def insert_activity(conn, person_id: int, row: dict) -> bool:
    """
    Insert a normalized activity row. Returns True if inserted, False if duplicate.
    UNIQUE(person_id, post_url) prevents double-inserts on re-runs.
    """
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO activity (person_id, post_url, post_text, post_date, post_type, likes, comments)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (person_id, post_url) DO NOTHING
        """,
        (
            person_id,
            row["post_url"],
            row["post_text"],
            row["post_date"],
            row["post_type"],
            row["likes"],
            row["comments"],
        ),
    )
    return cur.rowcount == 1


def get_activity(conn, person_id: int, days: int = 90) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM activity
        WHERE person_id = %s
          AND post_date >= NOW() - (%s * INTERVAL '1 day')
        ORDER BY post_date DESC
        """,
        (person_id, days),
    )
    return cur.fetchall()


# ── Summaries ─────────────────────────────────────────────────────────────────

def store_summary(conn, person_id: int, status: str, summary: str,
                  top_themes: list[str], post_count: int, window_days: int):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO summaries (person_id, status, summary, top_themes, post_count, window_days)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (person_id) DO UPDATE SET
            status       = EXCLUDED.status,
            summary      = EXCLUDED.summary,
            top_themes   = EXCLUDED.top_themes,
            post_count   = EXCLUDED.post_count,
            window_days  = EXCLUDED.window_days,
            generated_at = NOW()
        """,
        (person_id, status, summary, top_themes, post_count, window_days),
    )


def get_summary(conn, person_id: int) -> Optional[dict]:
    cur = conn.cursor()
    cur.execute("SELECT * FROM summaries WHERE person_id = %s", (person_id,))
    return cur.fetchone()


def persons_without_summaries(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT p.* FROM persons p
        LEFT JOIN summaries s ON s.person_id = p.id
        WHERE s.id IS NULL
        ORDER BY p.company, p.name
        """
    )
    return cur.fetchall()
