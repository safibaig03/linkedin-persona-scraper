import subprocess
import re
import requests
from claude_search import run_search_pipeline

def search_google(query):
    url = f"https://www.google.com/search?q={query}"

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    res = requests.get(url, headers=headers)
    return res.text
def generate_search_query(user_query):
    prompt = f"""
Convert this into a LinkedIn Google search query.

Example:
Input: VP Engineering at Netflix
Output: site:linkedin.com/in ("VP Engineering" OR "Head of Engineering") "Netflix"

Now do for:
{user_query}

Return ONLY the search string.
"""

    process = subprocess.run(
        ["claude", "-p", prompt],
        capture_output=True,
        text=True
    )

    output = process.stdout.strip()

    if not output:
        raise Exception("Claude returned empty output")

    return output


def extract_linkedin_urls(search_html):
    links = re.findall(r"https://www\.linkedin\.com/in/[a-zA-Z0-9\-_%]+", search_html)
    return list(set(links))[:5]


def run_search_pipeline(user_query):
    search_query = generate_search_query(user_query)
    html = search_google(search_query)
    urls = extract_linkedin_urls(html)

    results = []

    for url in urls:
        username = url.rstrip('/').split('/')[-1]
        results.append({
            "name": username,
            "headline": "LinkedIn Profile",
            "username": username
        })

    return results