import os
import re
from groq import Groq
from dotenv import load_dotenv
load_dotenv()

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
MODEL = "llama-3.3-70b-versatile"

# ─────────────────────────────────────────────
# STAGE 1: Pre-processor — pure Python, no LLM
# Converts raw noisy activity → clean signals
# ─────────────────────────────────────────────

NOISE_PATTERNS = [
    r"https?://\S+",
    r"imp\.\w+\.\w+/\S+",
    r"Your document (has finished loading|is loading)[^\n]*",
    r"\d+\s*comments?\s*\d*\s*reposts?",
    r"hashtag\s*#\w+",
    r"Follow\s+(me|for more)[^\n]*",
    r"Repost to help[^\n]*",
    r"Credit:[^\n]*",
    r"\d+ repl[^\n]*",   # reply thread noise
]

HEADER_SIGNALS = ["3rd+", "2nd+", "1st+", " | ", "K |", "LPA"]

FILLER_COMMENTS = {
    "cfbr", "cfbt", "nice", "great", "wow", "amazing", "interested",
    "love this", "love thiss", "love thiss post", "noted", "thanks",
    "helpful", "insightful", "brilliant", "great post", "nice post",
}

def strip_noise(text: str, max_chars: int = 400) -> str:
    for pattern in NOISE_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_chars]

def extract_comment(raw: str) -> str:
    """
    Pull the actual comment out of the LinkedIn comment blob.
    Format is always:  Name -> degree bullet -> bio/title -> actual comment text
    """
    lines = [l.strip() for l in raw.strip().splitlines() if l.strip()]
    for i, line in enumerate(lines):
        is_header = any(sig in line for sig in HEADER_SIGNALS)
        is_bullet = line.startswith("•")
        looks_like_name = (i == 0 and len(line.split()) <= 4 and line.istitle())
        if is_header or is_bullet or looks_like_name:
            continue
        if re.match(r"\d+ repl", line, re.I):
            break
        return line
    return ""

def extract_signals(scraped_data: dict) -> dict:
    signals = {
        "authored": [],     
        "commented": [],    
        "reacted_to": [],   
    }

    # ── SHARES ──────────────────────────────────────────────────────────────
    seen = set()
    for item in scraped_data.get("shares", []):
        p = item.get("parsed_data", {})
        if "posted this" not in p.get("action_context", "").lower():
            continue
        compressed = strip_noise(p.get("original_post_text", ""), max_chars=400)
        if not compressed or compressed in seen:
            continue
        seen.add(compressed)
        signals["authored"].append(compressed)

    # ── COMMENTS ────────────────────────────────────────────────────────────
    for item in scraped_data.get("comments", []):
        p = item.get("parsed_data", {})
        actual = extract_comment(p.get("candidate_comment", ""))

        if len(actual) < 8:
            continue
        if actual.lower().strip().rstrip("!.,") in FILLER_COMMENTS:
            continue

        post_opener = strip_noise(p.get("original_post_text", ""), max_chars=120)
        post_opener = post_opener.split("\n")[0].strip()

        signals["commented"].append({
            "post_about": post_opener,
            "user_said": actual,
        })

    # ── REACTIONS ───────────────────────────────────────────────────────────
    for item in scraped_data.get("reactions", []):
        p = item.get("parsed_data", {})
        snippet = strip_noise(p.get("original_post_text", ""), max_chars=120)
        opener = snippet.split("\n")[0].strip()
        if opener:
            signals["reacted_to"].append(opener)

    return signals


# ─────────────────────────────────────────────
# STAGE 2: Persona generation from clean signals
# ─────────────────────────────────────────────

def build_prompt(signals: dict, username: str) -> str:

    authored_block = ""
    if signals["authored"]:
        items = "\n".join(f"  [{i+1}] {s}" for i, s in enumerate(signals["authored"]))
        authored_block = f"POSTS THEY AUTHORED (their own voice — highest trust):\n{items}"

    commented_block = ""
    if signals["commented"]:
        items = "\n".join(
            f'  [{i+1}] Context: "{c["post_about"]}"\n       Their words: "{c["user_said"]}"'
            for i, c in enumerate(signals["commented"])
        )
        commented_block = f"COMMENTS THEY WROTE (only the quoted Their words belongs to them):\n{items}"

    reacted_block = ""
    if signals["reacted_to"]:
        items = "\n".join(f"  - {s}" for s in signals["reacted_to"])
        reacted_block = (
            "CONTENT THEY SILENTLY LIKED (weak signal — these are other people's posts.\n"
            "Use only to spot broad passive interests. Never say they wrote or believe anything from here):\n"
            + items
        )

    prompt = f"""You are an elite B2B Sales Analyst. Your job is to extract a hyper-literal, factual persona from the provided LinkedIn activity data.

🚨 CRITICAL ANTI-HALLUCINATION RULES 🚨
1. ZERO INFERENCE: If the data does not explicitly state a fact, DO NOT write it. Do not guess their job title, company, or goals unless explicitly mentioned in THEIR OWN words.
2. NO FLUFF: Do not use generic buzzwords like "leadership", "growth-oriented", or "innovative" unless you can back it up with a direct quote from the data.
3. ACTIVE VS PASSIVE: Only "POSTS THEY AUTHORED" represent their actual thoughts. "CONTENT THEY SILENTLY LIKED" must ONLY be used to identify broad industry topics, NEVER specific beliefs or actions.
4. HONESTY: If the data is too thin to determine their communication style or professional DNA, output exactly: "Insufficient data to determine."

---
ACTIVITY DATA FOR: {username}

{authored_block}

{commented_block}

{reacted_block}

---
Write a Markdown persona report with EXACTLY these three sections. Do not add introductory or concluding sentences.

## 🧠 Professional DNA
[1-3 sentences. What do they actually do and explicitly care about based ONLY on their authored posts? Quote them if helpful.]

## 🗣️ Communication Style
[1-3 sentences. Analyze their tone, format, and vocabulary from their authored posts and comments. Be highly specific.]

## 🔥 Interest Map
- **Actively Promotes:** [Bullet list of specific topics from their authored posts]
- **Passively Follows:** [Bullet list of broad topics from their reactions. Must be labeled clearly as low-confidence]
"""
    return prompt


def generate_persona_brief_stream(scraped_data: dict, username: str = "this prospect"):
    signals = extract_signals(scraped_data)

    total_strong = len(signals["authored"]) + len(signals["commented"])
    if total_strong == 0:
        yield "⚠️ Insufficient signal: no authored posts or substantive comments found. Persona would be speculation only."
        return

    prompt = build_prompt(signals, username)

    stream = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0, # ICE COLD for strict factual extraction
        stream=True,
        max_tokens=700,
    )

    for chunk in stream:
        if chunk.choices[0].delta.content is not None:
            yield chunk.choices[0].delta.content


def debug_signals(scraped_data: dict) -> dict:
    """Inspect exactly what the pre-processor sends to the LLM."""
    return extract_signals(scraped_data)