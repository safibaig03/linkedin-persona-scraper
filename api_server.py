from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import asyncio
import re

from scraper_engine import run_engine_a
from persona_agent import generate_persona_brief_stream

app = FastAPI(title="LinkedIn Persona API")
scraper_lock = asyncio.Lock()

class ScrapeRequest(BaseModel):
    target: str 
    max_scrolls: int = 2
    max_items: int = 5
    include_summary: bool = True  # Set to True to trigger the LLM


@app.get("/")
async def health_check():
    """A simple ping to check if the server is alive."""
    return {"status": "online", "message": "Stealth Scraper is ready."}

@app.post("/api/scrape")
async def scrape_profile(request: ScrapeRequest):
    async with scraper_lock:
        try:
            # --- THE URL CLEANER ---
            raw_target = request.target.strip()
            
            # Check if it's a full LinkedIn URL
            match = re.search(r'/in/([a-zA-Z0-9\-_]+)', raw_target)
            if match:
                clean_username = match.group(1)
            else:
                # Fallback: Assume it's already just a username
                clean_username = raw_target.strip(' /').split('/')[-1]
                
            print(f"🕵️‍♂️ Starting scrape for: {clean_username}")
            
            # 1. Run the engine using the cleaned username
            data = await run_engine_a(
                username=clean_username, 
                max_scrolls=request.max_scrolls, 
                max_items=request.max_items
            )
            
            if "error" in data:
                raise HTTPException(status_code=400, detail=data["error"])
                
            # 2. Run the AI Summary (Optional)
            summary_text = None
            if request.include_summary:
                print(f"🧠 Generating AI Persona Summary for: {clean_username}...")
                try:
                    # Consume the generator and join all streamed chunks into one solid block of text
                    chunks = [chunk for chunk in generate_persona_brief_stream(data, username=clean_username)]
                    summary_text = "".join(chunks)
                except Exception as llm_error:
                    print(f"⚠️ LLM Error: {llm_error}")
                    summary_text = f"Warning: Scraping succeeded, but AI generation failed: {str(llm_error)}"

            print(f"✅ Finished processing for: {clean_username}")
            
            # 3. Return the ultimate payload
            return {
                "status": "success", 
                "username": clean_username, 
                "summary": summary_text, 
                "data": data
            }
            
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")