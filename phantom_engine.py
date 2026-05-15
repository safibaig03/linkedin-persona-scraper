import os
import asyncio
import aiohttp
import json
import re
import csv
import io
from playwright.async_api import async_playwright

PB_BASE = "https://api.phantombuster.com/api/v2"
SESSION_DIR = "./linkedin_session"

async def get_local_linkedin_cookie():
    """Extracts the 'li_at' cookie from the local Playwright session."""
    try:
        async with async_playwright() as p:
            # Launch a headless instance just to read the cookies
            context = await p.chromium.launch_persistent_context(
                user_data_dir=SESSION_DIR,
                headless=True
            )
            cookies = await context.cookies()
            await context.close()
            
            for cookie in cookies:
                if cookie['name'] == 'li_at':
                    return cookie['value']
    except Exception as e:
        print(f"DEBUG: Failed to extract local cookie: {e}")
    return None

def _extract_result_url(data: dict) -> str | None:
    """Robustly hunts down the result URL from PhantomBuster's responses."""
    for key in ("resultObject", "outputObject", "s3Folder", "awsFolder", "output"):
        val = data.get(key)
        if not val or not isinstance(val, str):
            continue
        if "phantombuster" in val and (".csv" in val or ".json" in val):
            return val.strip()
        urls = re.findall(r"https://phantombuster[^\s\"']+\.(?:csv|json)", val)
        if urls:
            return urls[-1]
    return None
async def run_phantom_engine(target_username: str, days: int = 2, manual_cookie: str = ""):
    """
    Triggers the PhantomBuster agent, polls for completion, and maps data.
    Now matches local browser signature and handles cookie cleaning.
    """
    pb_api_key = os.environ.get("PHANTOMBUSTER_API_KEY")
    pb_agent_id = os.environ.get("PHANTOMBUSTER_AGENT_ID")
    
    # 1. Get the local session cookie
    if manual_cookie:
        print("DEBUG: Using dedicated Service Account cookie for Cloud.")
        li_at_cookie = manual_cookie
    else:
        print("DEBUG: Attempting to sync local LinkedIn session...")
        li_at_cookie = await get_local_linkedin_cookie()
        
    # 2. Clean the cookie (PB needs only the token string)
    if li_at_cookie and "li_at=" in li_at_cookie:
        li_at_cookie = li_at_cookie.split("li_at=")[1].split(";")[0]

    # 3. Hard Stop if missing
    if not li_at_cookie:
        return {"error": "❌ Cloud cookie is missing. Add it in the sidebar."}

    if not pb_api_key or not pb_agent_id:
        return {"error": "PhantomBuster API Key or Agent ID is missing in .env"}

    headers = {
        "X-Phantombuster-Key": pb_api_key,
        "Content-Type": "application/json"
    }

    profile_url = f"https://www.linkedin.com/in/{target_username}/"
    
    # --- FIXED PAYLOAD ---
    # Removed userAgent and takeScreenshot to pass strict schema validation
    launch_payload = {
        "id": pb_agent_id,
        "argument": {
            "sessionCookie": li_at_cookie,
            "profileUrls": [profile_url],
            "numberOfDaysLimit": int(days)
        }
    }

    async with aiohttp.ClientSession() as session:
        try:
            # --- STEP 1: LAUNCH ---
            async with session.post(f"{PB_BASE}/agents/launch", headers=headers, json=launch_payload) as resp:
                launch_data = await resp.json()
                if resp.status != 200:
                    return {"error": f"Launch Failed: {launch_data.get('message', 'Unknown Error')}"}
                container_id = launch_data.get("containerId")
                print(f"DEBUG: Phantom Launched. Container: {container_id}")

            # --- STEP 2: POLL ---
            result_url = None
            for i in range(40): 
                await asyncio.sleep(5)
                async with session.get(f"{PB_BASE}/containers/fetch?id={container_id}", headers=headers) as status_resp:
                    status_data = await status_resp.json()
                    status = status_data.get("status", "")
                    exit_code = status_data.get("exitCode")
                    
                    if i % 2 == 0: print(f"DEBUG: Status = {status}...")

                    if status == "finished":
                        if exit_code != 0:
                            log_output = status_data.get("output", "No log output available.")
                            print(f"DEBUG (Phantom Error Log):\n{log_output[-500:]}")
                            return {"error": "LinkedIn Disconnected. Session likely flagged due to IP jump."}
                        
                        result_url = _extract_result_url(status_data)
                        break
                    if status in ("error", "stopped"):
                        return {"error": f"Phantom failed with status: {status}"}
            else:
                return {"error": "PhantomBuster timed out after 3 minutes."}

            if not result_url:
                return {"error": "Phantom finished but Result URL is missing. Check PB console."}

            # --- STEP 3: DOWNLOAD & MAP ---
            if result_url.startswith("/"):
                result_url = f"https://phantombuster.s3.amazonaws.com{result_url}"

            async with session.get(result_url) as file_resp:
                text_data = await file_resp.text()
                rows = json.loads(text_data) if text_data.strip().startswith("[") else list(csv.DictReader(io.StringIO(text_data)))

            mapped_data = {"shares": [], "comments": [], "reactions": [], "profile_info": {"current_company": ""}}
            
            for idx, row in enumerate(rows):
                # Map PB fields to our UI fields
                parsed_card = {
                    "action_context": row.get("action", "Activity").title(),
                    "author": row.get("postAuthor", row.get("authorName", "Unknown")),
                    "original_post_text": row.get("postContent", row.get("textContent", "")),
                    "candidate_comment": row.get("comment", "")
                }
                
                item = {"item_number": idx + 1, "parsed_data": parsed_card}
                
                if parsed_card["candidate_comment"]:
                    mapped_data["comments"].append(item)
                elif "like" in parsed_card["action_context"].lower():
                    mapped_data["reactions"].append(item)
                else:
                    mapped_data["shares"].append(item)

            return mapped_data

        except Exception as e:
            print(f"DEBUG (Exception): {str(e)}")
            return {"error": f"Critical Cloud Error: {str(e)}"}