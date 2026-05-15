import os
from tavily import TavilyClient
from duckduckgo_search import DDGS
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
tavily_key = os.environ.get("TAVILY_API_KEY")

def perform_web_search(query: str) -> str:
    """Tries Tavily first for high-quality data. Falls back to DuckDuckGo if it fails."""
    
    # 1. Try Tavily (Premium AI Search)
    if tavily_key:
        try:
            tavily = TavilyClient(api_key=tavily_key)
            # search_depth="advanced" tells it to actually read the websites, not just grab meta descriptions
            response = tavily.search(query=query, search_depth="advanced", max_results=3)
            
            results = [f"Source: {res['url']}\nContent: {res['content']}" for res in response.get('results', [])]
            if results:
                return "\n\n".join(results)
        except Exception as e:
            print(f"⚠️ Tavily search failed: {e}. Falling back to DuckDuckGo...")

    # 2. Fallback to DuckDuckGo (Free, Unmetered Search)
    try:
        ddgs = DDGS()
        results = ddgs.text(query, max_results=3)
        formatted_results = [f"Source: {res.get('href')}\nContent: {res.get('body')}" for res in results]
        return "\n\n".join(formatted_results)
    except Exception as e:
        return f"All search engines failed: {str(e)}"

def generate_company_brief(company_name: str) -> str:
    """Orchestrates the search and uses Llama 3 to write a structured brief."""
    if not company_name or company_name.strip().lower() in ['unknown', 'none', '']:
        return ""

    print(f"🌐 Running Agentic Web Search for: {company_name}...")
    
    # Construct a highly targeted query
    query = f'"{company_name}" company overview what they do target market latest news'
    raw_search_data = perform_web_search(query)

    prompt = f"""You are an elite B2B Sales Analyst.
Your job is to analyze the following live web search results for the company '{company_name}' and write a concise briefing.

SEARCH RESULTS:
{raw_search_data}

🚨 CRITICAL RULES:
1. DO NOT HALLUCINATE. If the data does not explicitly state something, do not invent it.
2. Keep it incredibly concise. Bullet points only. No fluff.

Write a Markdown report with EXACTLY these two sections:

### 🏢 Company Context: {company_name}
[1-2 sentences explaining exactly what this company sells and who their target market is based on the data.]

### 📰 Recent Intelligence
[1-3 bullet points of recent news, funding, product launches, or market shifts mentioned in the data. If there is no recent news in the data, explicitly write: "No recent major news detected in search data."]
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0, # ICE COLD
            max_tokens=350
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"⚠️ Failed to generate company brief: {str(e)}"