#!/usr/bin/env python3
"""
LinkedIn Persona Activity Scraper — main entry point.

Pipeline:
    contacts JSON (from Apollo via ClaudeCode skill)
        → PhantomBuster (LinkedIn activity, polls until done)
            → Neon Postgres (normalized, deduped)
                → LLM summaries (ThreadPoolExecutor, 5 workers)

Usage:
    python run.py scrape  --contacts contacts.json [--days 90]
    python run.py summarize                        [--days 90]
    python run.py full    --contacts contacts.json [--days 90]

contacts.json format (produced by the ClaudeCode Apollo skill):
    [
      {
        "name": "Jane Smith",
        "title": "CPO",
        "company": "Acme Corp",
        "company_domain": "acme.com",
        "linkedin_url": "https://linkedin.com/in/janesmith",
        "email": "jane@acme.com",
        "apollo_id": "..."
      },
      ...
    ]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import db
import phantom_client
import summarizer
from normalizer import normalize_activity, NormalizationError
from dotenv import load_dotenv
load_dotenv()

# ── Subcommands ───────────────────────────────────────────────────────────────

def cmd_scrape(args):
    """Load contacts → PhantomBuster → ingest activity to Neon."""
    contacts_path = Path(args.contacts)
    if not contacts_path.exists():
        print(f"ERROR: contacts file not found: {contacts_path}", file=sys.stderr)
        sys.exit(1)

    contacts = json.loads(contacts_path.read_text())
    print(f"[run] Loaded {len(contacts)} contacts from {contacts_path}")

    with db.get_conn() as conn:
        person_ids = {}
        for c in contacts:
            if not c.get("linkedin_url"):
                print(f"[run] Skipping {c.get('name', '?')} — no linkedin_url")
                continue
            pid = db.upsert_person(conn, c)
            person_ids[c["linkedin_url"]] = pid
        print(f"[run] Upserted {len(person_ids)} persons to DB.")

    linkedin_urls = list(person_ids.keys())
    raw_rows = phantom_client.run(linkedin_urls, days=args.days)

    inserted = skipped = errors = 0
    with db.get_conn() as conn:
        for raw in raw_rows:
            try:
                row = normalize_activity(raw)
            except NormalizationError as e:
                print(f"[run] Normalization error (skipping row): {e} | raw={e.raw_row}")
                errors += 1
                continue

            # Map PhantomBuster's profile ID/URL back to our internal person_id
            pb_profile = row["person_id"]
            # Try direct URL match first, then substring match
            matched_pid = person_ids.get(pb_profile)
            if not matched_pid:
                for url, pid in person_ids.items():
                    if pb_profile in url or url in pb_profile:
                        matched_pid = pid
                        break

            if not matched_pid:
                print(f"[run] No person match for profile '{pb_profile}' — skipping row")
                skipped += 1
                continue

            ok = db.insert_activity(conn, matched_pid, row)
            if ok:
                inserted += 1
            else:
                skipped += 1  # duplicate

    print(f"[run] Activity ingested: {inserted} new, {skipped} skipped, {errors} errors.")


def cmd_summarize(args):
    """Summarize all persons who don't yet have a summary."""
    with db.get_conn() as conn:
        persons = db.persons_without_summaries(conn)

    if not persons:
        print("[run] All persons already have summaries. Nothing to do.")
        return

    print(f"[run] {len(persons)} persons need summaries.")
    summarizer.run_all(list(persons), window_days=args.days, workers=5)


def cmd_full(args):
    """Run scrape then summarize."""
    cmd_scrape(args)
    cmd_summarize(args)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Persona Activity Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # scrape
    p_scrape = sub.add_parser("scrape", help="PhantomBuster scrape + DB ingest")
    p_scrape.add_argument("--contacts", required=True, help="Path to contacts.json")
    p_scrape.add_argument("--days", type=int, default=90, help="Activity window in days (default: 90)")
    p_scrape.set_defaults(func=cmd_scrape)

    # summarize
    p_sum = sub.add_parser("summarize", help="LLM summarize persons without a summary")
    p_sum.add_argument("--days", type=int, default=90, help="Activity window in days (default: 90)")
    p_sum.set_defaults(func=cmd_summarize)

    # full
    p_full = sub.add_parser("full", help="scrape + summarize in one shot")
    p_full.add_argument("--contacts", required=True, help="Path to contacts.json")
    p_full.add_argument("--days", type=int, default=90, help="Activity window in days (default: 90)")
    p_full.set_defaults(func=cmd_full)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
