import json
import asyncio
import random
from playwright.async_api import async_playwright
import os

TARGET_TABS = ["shares", "comments", "reactions"]
SESSION_DIR = "./linkedin_session"

def parse_activity_card(raw_content_list, tab_type, target_username="Target"):
    cleaned_raw_list = []
    for line in raw_content_list:
        if line.lower().startswith("feed post number"):
            continue
        cleaned_raw_list.append(line.strip())

    parsed_data = {
        "source_tab": tab_type,
        "action_context": "unknown",
        "author": "unknown",
        "original_post_text": "",
        "candidate_comment": ""
    }

    if not cleaned_raw_list:
        return parsed_data

    reaction_keywords = [
        "likes this", "loves this", "celebrates this", "supports this", 
        "finds this insightful", "commented on this", "reposted this", 
        "posted this", "shared this"
    ]
    
    content_start_idx = 0
    for i, line in enumerate(cleaned_raw_list[:5]):
        if any(x in line.lower() for x in reaction_keywords):
            parsed_data["action_context"] = line
            content_start_idx = i + 1
            break
            
    if parsed_data["action_context"] == "unknown":
        if tab_type == "shares":
            parsed_data["action_context"] = f"@{target_username} posted this"
        elif tab_type == "comments":
            parsed_data["action_context"] = f"@{target_username} commented on this"

    if content_start_idx < len(cleaned_raw_list):
        parsed_data["author"] = cleaned_raw_list[content_start_idx]

    post_start_idx = content_start_idx + 1
    for i in range(content_start_idx, min(content_start_idx + 10, len(cleaned_raw_list))):
        lower_line = cleaned_raw_list[i].lower()
        if "visible to anyone" in lower_line or ("ago" in lower_line and "•" in lower_line) or "edited •" in lower_line:
            post_start_idx = i + 1
            break
    
    if post_start_idx < len(cleaned_raw_list) and cleaned_raw_list[post_start_idx].lower() == "follow":
        post_start_idx += 1

    post_lines = []
    comment_lines = []
    current_section = "POST" 
    
    ignore_exact = [
        "Follow", "…more", "...more", "see more", "Activate to view larger image,", "Reply"
    ]
    ignore_partial = [
        "Play Loaded:", "Remaining time", "1x Pl", 
        "Replies on", "See previous replies", "reactions •", "comments •" 
    ]
    inline_strippers = ["Load more comments", "Load previous comments"]
    
    for line in cleaned_raw_list[post_start_idx:]:
        clean_line = line.strip()
        if not clean_line: continue
        
        if clean_line in ["Like", "Comment", "Repost", "Send"]:
            if tab_type == "comments":
                current_section = "COMMENT"
            continue
            
        if clean_line in ignore_exact or any(p in clean_line for p in ignore_partial):
            continue
            
        if clean_line.isdigit() or clean_line.endswith("replies"):
            continue
            
        for stripper in inline_strippers:
            if stripper in clean_line:
                clean_line = clean_line.replace(stripper, "").strip()
                
        if not clean_line: continue

        if current_section == "POST":
            post_lines.append(clean_line)
        else:
            comment_lines.append(clean_line)
            
    def clean_text_block(lines):
        cleaned = []
        for l in lines:
            if len(l) <= 3 and l[-1] in ['h', 'd', 'w', 'm'] and l[:-1].isdigit():
                continue 
            cleaned.append(l)
        
        return "\n\n".join(cleaned).strip()

    parsed_data["original_post_text"] = clean_text_block(post_lines)
    
    if tab_type == "comments":
        parsed_data["candidate_comment"] = clean_text_block(comment_lines)
            
    return parsed_data

async def authenticate_session():
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=SESSION_DIR,
            headless=False,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
        
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto("https://www.linkedin.com/")
        
        if "feed" in page.url:
            await context.close()
            return True
            
        await page.goto("https://www.linkedin.com/login")
        try:
            await page.wait_for_url("**/feed/**", timeout=0)
            await asyncio.sleep(2)
            await context.close()
            return True
        except Exception:
            await context.close()
            return False

async def run_engine_a(username: str, max_scrolls: int, max_items: int):
    all_tab_data = {}
    
    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=SESSION_DIR,
            headless=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
        
        page = context.pages[0] if context.pages else await context.new_page()

        try:
            await page.goto("https://www.linkedin.com/", timeout=15000)
            await page.wait_for_load_state("domcontentloaded")
            await asyncio.sleep(3)
        except Exception as e:
            await context.close()
            return {"error": f"Failed to load LinkedIn: {str(e)}"}
            
        if "feed" not in page.url:
            await context.close()
            return {"error": "Not logged in. Please click the 'Log in to LinkedIn' button first."}

        for tab in TARGET_TABS:
            target_url = f"https://www.linkedin.com/in/{username}/recent-activity/{tab}/"
            await page.goto(target_url)
            await page.wait_for_load_state("domcontentloaded")
            await asyncio.sleep(4)
            
            css_target = ".profile-creator-shared-feed-update__container, .feed-shared-update-v2, div[data-urn]"
            initial_count = await page.locator(css_target).count()
            
            if initial_count == 0:
                all_tab_data[tab] = []
                continue

            for scroll_num in range(1, max_scrolls + 1):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(random.uniform(2.0, 3.5))

            more_locators = [
                page.locator("button:has-text('…more')"),
                page.locator("button:has-text('...more')"),
                page.locator("button:has-text('see more')")
            ]
            for locator in more_locators:
                buttons = await locator.all()
                for btn in buttons:
                    if await btn.is_visible():
                        try:
                            await btn.click()
                            await asyncio.sleep(random.uniform(0.1, 0.3))
                        except Exception:
                            continue

            list_items = await page.locator(css_target).all()
            
            tab_extracted_data = []
            for i, item in enumerate(list_items[:max_items]): 
                try:
                    raw_text = await item.inner_text()
                    clean_lines = [line.strip() for line in raw_text.split('\n') if line.strip()]
                    
                    structured_data = parse_activity_card(clean_lines, tab, target_username=username)
                    
                    tab_extracted_data.append({
                        "item_number": i + 1,
                        "parsed_data": structured_data
                    })
                except Exception:
                    continue
            
            all_tab_data[tab] = tab_extracted_data
            
            if tab != TARGET_TABS[-1]:
                await asyncio.sleep(random.uniform(5.0, 8.0))

        await context.close()
        return all_tab_data