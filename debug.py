"""
debug.py — run this to diagnose why activity/summaries are empty.

Usage:
    python debug.py

It will test each stage independently and tell you exactly what's broken.
"""

from dotenv import load_dotenv
load_dotenv()

import os, json, sys, requests, re

# ── 1. Check env vars ─────────────────────────────────────────────────────────
print("=" * 60)
print("STEP 1: Checking environment variables")
print("=" * 60)

required = {
    "LINKEDIN_SCRAPER_DB_URL": os.getenv("LINKEDIN_SCRAPER_DB_URL") or os.getenv("DATABASE_URL"),
    "PHANTOMBUSTER_API_KEY":   os.getenv("PHANTOMBUSTER_API_KEY"),
    "PHANTOMBUSTER_AGENT_ID":  os.getenv("PHANTOMBUSTER_AGENT_ID"),
    "GEMINI_API_KEY":          os.getenv("GEMINI_API_KEY"),
}
all_ok = True
for k, v in required.items():
    if v:
        masked = v[:8] + "..." + v[-4:] if len(v) > 12 else "***"
        print(f"  ✅ {k} = {masked}")
    else:
        print(f"  ❌ {k} = NOT SET")
        all_ok = False

if not all_ok:
    print("\nFix missing env vars in your .env file then re-run.")
    sys.exit(1)

# ── 2. Check DB connection & row counts ───────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 2: Checking DB connection and row counts")
print("=" * 60)

import psycopg2, psycopg2.extras

db_url = os.getenv("LINKEDIN_SCRAPER_DB_URL") or os.getenv("DATABASE_URL")
try:
    conn = psycopg2.connect(db_url, cursor_factory=psycopg2.extras.RealDictCursor)
    cur = conn.cursor()
    for table in ("persons", "activity", "summaries"):
        cur.execute(f"SELECT COUNT(*) as n FROM {table}")
        n = cur.fetchone()["n"]
        status = "✅" if (table == "persons" and n > 0) or table != "persons" else "⚠️"
        print(f"  {status} {table}: {n} rows")
    
    # Show persons
    cur.execute("SELECT id, name, linkedin_url FROM persons")
    persons = cur.fetchall()
    print(f"\n  Persons in DB:")
    for p in persons:
        print(f"    id={p['id']} | {p['name']} | {p['linkedin_url']}")
    conn.close()
except Exception as e:
    print(f"  ❌ DB connection failed: {e}")
    sys.exit(1)

# ── 3. Check PhantomBuster — fetch last agent output ─────────────────────────
print("\n" + "=" * 60)
print("STEP 3: Checking PhantomBuster last run output")
print("=" * 60)

PB_BASE = "https://api.phantombuster.com/api/v2"
headers = {"X-Phantombuster-Key": os.getenv("PHANTOMBUSTER_API_KEY")}
agent_id = os.getenv("PHANTOMBUSTER_AGENT_ID")

try:
    # Get agent info
    r = requests.get(f"{PB_BASE}/agents/fetch", params={"id": agent_id}, headers=headers, timeout=15)
    r.raise_for_status()
    agent = r.json()
    print(f"  Agent name: {agent.get('name', 'unknown')}")
    print(f"  Last ended at: {agent.get('lastEndMessage', 'never')}")
    
    # Get last output
    r2 = requests.get(f"{PB_BASE}/agents/fetch-output",
                      params={"id": agent_id, "mode": "most-recent"},
                      headers=headers, timeout=15)
    r2.raise_for_status()
    out = r2.json()
    
    output_text = out.get("output", "") or ""
    print(f"\n  Last run output (last 1000 chars):")
    print("  " + output_text[-1000:].replace("\n", "\n  "))
    
    # Look for S3 URL in output
    urls = re.findall(r"https://phantombuster[^\s\"']+\.(?:csv|json)", output_text)
    if urls:
        result_url = urls[-1]
        print(f"\n  ✅ Found result URL in output: {result_url}")
        
        # Download and inspect
        print("\n  Downloading result file...")
        resp = requests.get(result_url, timeout=60)
        resp.raise_for_status()
        
        content = resp.text.strip()
        if content.startswith("["):
            rows = resp.json()
        else:
            import csv, io
            rows = list(csv.DictReader(io.StringIO(content)))
        
        print(f"  ✅ Downloaded {len(rows)} rows from PhantomBuster")
        
        if rows:
            print(f"\n  First row keys: {list(rows[0].keys())}")
            print(f"  First row sample:")
            for k, v in list(rows[0].items())[:8]:
                print(f"    {k}: {str(v)[:80]}")
            
            # Test normalization
            print("\n" + "=" * 60)
            print("STEP 4: Testing normalization on first row")
            print("=" * 60)
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from normalizer import normalize_activity, NormalizationError
            ok = err = 0
            for raw in rows[:10]:
                try:
                    normalized = normalize_activity(raw)
                    ok += 1
                except NormalizationError as e:
                    print(f"  ❌ NormalizationError: {e}")
                    print(f"     Raw keys: {list(raw.keys())}")
                    err += 1
            print(f"  Result: {ok} ok, {err} errors out of first 10 rows")
            
            # Test profile URL matching
            print("\n" + "=" * 60)
            print("STEP 5: Testing profile URL matching")
            print("=" * 60)
            
            conn2 = psycopg2.connect(db_url, cursor_factory=psycopg2.extras.RealDictCursor)
            cur2 = conn2.cursor()
            cur2.execute("SELECT id, linkedin_url FROM persons")
            person_ids = {row["linkedin_url"]: row["id"] for row in cur2.fetchall()}
            conn2.close()
            
            print(f"  LinkedIn URLs in DB: {list(person_ids.keys())}")
            
            matched = unmatched = 0
            for raw in rows[:5]:
                try:
                    norm = normalize_activity(raw)
                    pb_profile = norm["person_id"]
                    found = person_ids.get(pb_profile)
                    if not found:
                        for url, pid in person_ids.items():
                            if pb_profile in url or url in pb_profile:
                                found = pid
                                break
                    if found:
                        matched += 1
                    else:
                        print(f"  ❌ NO MATCH for PB profile: '{pb_profile}'")
                        print(f"     DB has: {list(person_ids.keys())}")
                        unmatched += 1
                except NormalizationError:
                    pass
            print(f"  Matched: {matched}, Unmatched: {unmatched}")
        else:
            print("  ⚠️  PhantomBuster returned 0 rows — scrape found no activity!")
            print("  Possible causes:")
            print("    - LinkedIn session cookie expired")
            print("    - Profile URLs not accessible")
            print("    - Days limit too narrow")
    else:
        print("  ⚠️  No S3 result URL found in output")
        print("  Full output:")
        print(out)

except Exception as e:
    print(f"  ❌ PhantomBuster check failed: {e}")

# ── 5. Test Gemini connection ─────────────────────────────────────────────────
print("\n" + "=" * 60)
print("STEP 6: Testing Gemini API")
print("=" * 60)

try:
    import google.generativeai as genai
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel("gemini-2.5-flash")
    resp = model.generate_content("Say OK in one word.")
    print(f"  ✅ Gemini working: '{resp.text.strip()}'")
except Exception as e:
    print(f"  ❌ Gemini failed: {e}")

print("\n" + "=" * 60)
print("DONE. Share the output above to diagnose further.")
print("=" * 60)