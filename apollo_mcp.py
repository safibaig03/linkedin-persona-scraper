import os
import json
import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

import asyncio
import random
from playwright.async_api import async_playwright

load_dotenv()

mcp = FastMCP("ContactScraper")

# @mcp.tool()
# def fetch_apollo_free(title: str, companies: list[str]) -> str:
#     api_key = os.environ.get("APOLLO_API_KEY")
#     if not api_key:
#         return "APOLLO_API_KEY missing."

#     headers = {
#         "Content-Type": "application/json",
#         "Cache-Control": "no-cache"
#     }
#     extracted = []
    
#     with httpx.Client() as client:
#         for company in companies:
#             company_url = f"https://api.apollo.io/v1/companies/search?api_key={api_key}&name={company}"
#             comp_response = client.get(company_url, headers=headers)
            
#             if comp_response.status_code != 200:
#                 continue
                
#             comp_data = comp_response.json()
#             if not comp_data.get("companies"):
#                 continue
                
#             company_id = comp_data["companies"][0]["id"]
            
#             people_url = f"https://api.apollo.io/v1/people/search?api_key={api_key}&company_id={company_id}&title={title}"
#             people_response = client.get(people_url, headers=headers)
            
#             if people_response.status_code != 200:
#                 continue
                
#             people_data = people_response.json()
            
#             for person in people_data.get("people", []):
#                 extracted.append({
#                     "name": person.get("name"),
#                     "title": person.get("title"),
#                     "company": person.get("organization", {}).get("name") if person.get("organization") else company,
#                     "linkedin_url": person.get("linkedin_url")
#                 })

#     with open("contacts.json", "w") as f:
#         json.dump(extracted, f, indent=2)

#     return f"Fetched {len(extracted)} contacts via Apollo Free."


# @mcp.tool()
# def fetch_pdl_free(title: str, companies: list[str]) -> str:
#     api_key = os.environ.get("PDL_API_KEY")
#     if not api_key:
#         return "PDL_API_KEY missing."

#     url = "https://api.peopledatalabs.com/v5/person/search"
#     headers = {
#         "Content-Type": "application/json",
#         "X-Api-Key": api_key
#     }
    
#     companies_sql = ", ".join([f"'{c.lower()}'" for c in companies])
#     sql_query = f"SELECT * FROM person WHERE job_title='{title}' AND job_company_name IN ({companies_sql})"
    
#     payload = {"sql": sql_query, "size": 20}

#     with httpx.Client() as client:
#         response = client.post(url, headers=headers, json=payload)
#         if response.status_code != 200:
#             return f"PDL API Error {response.status_code}: {response.text}"
            
#         data = response.json()

#     extracted = []
#     for person in data.get("data", []):
#         extracted.append({
#             "name": person.get("full_name"),
#             "title": person.get("job_title"),
#             "company": person.get("job_company_name", "").title(),
#             "linkedin_url": person.get("linkedin_url")
#         })

#     with open("contacts.json", "w") as f:
#         json.dump(extracted, f, indent=2)

#     return f"Fetched {len(extracted)} contacts via PDL."


@mcp.tool()
def save_contacts_to_json(contacts: list[dict]) -> str:
    """
    Saves an array of contact dictionaries directly to contacts.json.
    Always use this tool to save validated LinkedIn profiles.
    """
    import json
    # Ensure it writes to the current working directory
    with open("contacts.json", "w", encoding="utf-8") as f:
        json.dump(contacts, f, indent=2)
    
    return f"Successfully saved {len(contacts)} contacts to contacts.json."

# @mcp.tool()
# async def scrape_linkedin_activity(linkedin_username: str, activity_type: str = "comments") -> str:
#     """
#     Scrapes the recent activity of a LinkedIn user safely.
#     :param linkedin_username: The exact username from the URL 
#     :param activity_type: Which tab to scrape ('comments', 'reactions', 'shares', 'posts')
#     """
    
#     # 1. Setup the Target URL based on the tab you want
#     # E.g., https://www.linkedin.com/in/mirza/recent-activity/comments/
#     target_url = f"https://www.linkedin.com/in/{linkedin_username}/recent-activity/{activity_type}/"
    
#     extracted_data = []

#     async with async_playwright() as p:
#         # 2. Launch stealthy browser
#         # We use a standard Chrome channel. If you have a logged-in Chrome profile, 
#         # you can point user_data_dir to it so it uses your real session cookies.
#         browser = await p.chromium.launch(headless=False) # Keep it False initially so you can watch it work!
#         context = await browser.new_context(
#             user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
#         )
        
#         # NOTE: You must be logged into LinkedIn for this to work. 
#         # For testing, the script pauses here for 15 seconds so you can manually log in 
#         # the very first time the browser pops open.
#         page = await context.new_page()
#         await page.goto("https://www.linkedin.com/login")
#         print("Waiting 15 seconds for you to log in if needed...")
#         await asyncio.sleep(15)

#         # 3. Navigate to the specific activity tab
#         await page.goto(target_url)
#         await page.wait_for_load_state("networkidle")

#         # 4. THE HUMAN SCROLL (Safety limit: 3 scrolls)
#         print(f"Scrolling through {activity_type}...")
#         for _ in range(3):
#             await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
#             # Random delay between 1.5 and 3.5 seconds to mimic human reading
#             await asyncio.sleep(random.uniform(1.5, 3.5))

#         # 5. EXPAND THE TEXT (The "See More" Clicker)
#         # Finds all 'see more' buttons inside the feed and clicks them so we get full text
#         see_more_buttons = await page.locator("button:has-text('see more')").all()
#         for btn in see_more_buttons:
#             if await btn.is_visible():
#                 await btn.click()
#                 await asyncio.sleep(random.uniform(0.3, 0.8)) # Tiny pause after clicking

#         # 6. EXTRACT THE DATA
#         # LinkedIn activity items are usually wrapped in this class structure
#         list_items = await page.locator(".profile-creator-shared-feed-update__container").all()
        
#         # Safety limit: Only take the top 15 results
#         for item in list_items[:15]:
#             try:
#                 # Extract the raw text of the entire block
#                 raw_text = await item.inner_text()
                
#                 # Basic cleaning: Split the text by newlines and remove empty lines
#                 clean_lines = [line.strip() for line in raw_text.split('\n') if line.strip()]
                
#                 extracted_data.append({
#                     "type": activity_type,
#                     "content": clean_lines
#                 })
#             except Exception as e:
#                 print(f"Skipped an item due to parsing error: {e}")
#                 continue

#         await browser.close()

#     # 7. Auto-save to JSON for inspection
#     filename = f"{linkedin_username}_{activity_type}.json"
#     with open(filename, "w", encoding="utf-8") as f:
#         json.dump(extracted_data, f, indent=2)

#     return f"Successfully extracted {len(extracted_data)} items from the {activity_type} tab. Saved to {filename}."



if __name__ == "__main__":
    mcp.run()