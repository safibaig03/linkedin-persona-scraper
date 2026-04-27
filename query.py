import os
import psycopg2
from llm_gateway import LLMGateway

SCHEMA = """
Tables:
persons(id, name, title, company)
summaries(person_id, summary, top_themes, post_count)
"""

def ask(question: str):
    gw = LLMGateway()

    prompt = f"""
Convert the question into SQL.

{SCHEMA}

Question: {question}

Return only SQL.
"""

    sql = gw.chat([
        {"role": "system", "content": "You generate SQL only."},
        {"role": "user", "content": prompt},
    ])

    conn = psycopg2.connect(os.getenv("LINKEDIN_SCRAPER_DB_URL"))
    cur = conn.cursor()
    cur.execute(sql)
    rows = cur.fetchall()

    return rows