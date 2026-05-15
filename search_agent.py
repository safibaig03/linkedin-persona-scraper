
# import os
# import json
# import re
# import streamlit as st
# from groq import Groq
# from mcp_agent import run_mcp_tool
# from dotenv import load_dotenv
# load_dotenv()

# client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
# MODEL = "llama-3.1-8b-instant"

# def parse_llm_json(response_text):
#     """Safely extracts JSON from Llama's response, ignoring markdown wrappers."""
#     cleaned = re.sub(r"^```json", "", response_text, flags=re.IGNORECASE).strip()
#     cleaned = re.sub(r"^```", "", cleaned).strip()
#     cleaned = re.sub(r"```$", "", cleaned).strip()
#     try:
#         return json.loads(cleaned)
#     except json.JSONDecodeError:
#         return {}

# async def run_intelligent_mcp_pipeline(user_query: str):
#     # --- TASK 1: Natural Language Search Query ---
#     st.write("🧠 Step 1: Optimizing search phrase...")
#     prompt1 = f"Convert '{user_query}' into a simple LinkedIn search phrase. Example: 'ceo of praval' -> 'CEO at Praval company'. Return ONLY the phrase, no quotes."
    
#     res1 = client.chat.completions.create(
#         model=MODEL, messages=[{"role": "user", "content": prompt1}], temperature=0.1
#     )
#     search_phrase = res1.choices[0].message.content.strip().strip('"').strip("'")

#     # --- TASK 2: Call the MCP Search Tool ---
#     st.write(f"🔌 Step 2: Searching MCP for: '{search_phrase}'")
#     search_text = await run_mcp_tool("search_people", {"keywords": search_phrase})

#     if not search_text:
#         raise ValueError("MCP Server returned no search results. Try a broader search.")

#     # --- TASK 3: Bulletproof Regex Extraction ---
#     st.write("🧹 Step 3: Extracting profile IDs natively...")
#     usernames = []
#     # This regex catches ANY standard LinkedIn username or auto-generated ID hash
#     for match in re.finditer(r'/in/([a-zA-Z0-9\-_]+)', search_text):
#         uname = match.group(1)
#         if uname not in usernames:
#             usernames.append(uname)

#     if not usernames:
#         raise ValueError("Could not find any valid LinkedIn profile links in the search results.")

#     # --- TASK 4: Deep Validation Loop ---
#     valid_contacts = []
    
#     for i, username in enumerate(usernames[:3]):
#         st.write(f"🔬 Step 4: Deep-inspecting candidate {i+1}/3: @{username}...")
        
#         try:
#             # We explicitly pull their experience using the exact parameter the MCP tool requires
#             profile_details = await run_mcp_tool("get_person_profile", {
#                 "linkedin_username": username,
#                 "sections": "experience,main_profile"
#             })
            
#             prompt2 = f"""
#             Target we are looking for: "{user_query}"
            
#             Here is the raw experience section of the profile:
#             {profile_details[:3000]} 
            
#             Based ONLY on the text above, does this person CURRENTLY hold the target role?
#             Respond ONLY with a JSON object containing these keys:
#             "is_match" (true or false), "name" (their full name), "title" (their exact current title), "company" (their exact current company)
#             """
            
#             res2 = client.chat.completions.create(
#                 model=MODEL, messages=[{"role": "user", "content": prompt2}],
#                 temperature=0.0, response_format={"type": "json_object"}
#             )
#             validation = parse_llm_json(res2.choices[0].message.content)
            
#             if validation.get("is_match"):
#                 st.write(f"✅ Verified Match: {validation.get('name', username)}!")
#                 valid_contacts.append({
#                     "name": validation.get("name", username),
#                     "title": validation.get("title", "Unknown"),
#                     "company": validation.get("company", "Unknown"),
#                     "username": username,
#                     "linkedin_url": f"[https://www.linkedin.com/in/](https://www.linkedin.com/in/){username}/"
#                 })
#                 # Once we find a verified match, we can stop searching to save time!
#                 break 
#             else:
#                 st.write(f"❌ Rejected: @{username} (Does not currently hold target role).")
                
#         except Exception as e:
#             st.write(f"⚠️ Failed to inspect @{username}: {str(e)}")
#             continue

#     if not valid_contacts:
#         raise ValueError("No candidates matched the target after deep validation. Try adjusting your query.")

#     return valid_contacts

import os
import json
import re
import streamlit as st
from groq import Groq
from mcp_agent import run_mcp_tool
from dotenv import load_dotenv
load_dotenv()   

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"

def parse_llm_json(response_text):
    cleaned = re.sub(r"^```json", "", response_text, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^```", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {}

# Added max_profiles parameter here
async def run_intelligent_mcp_pipeline(user_query: str, max_profiles: int = 5):
    st.write("🧠 Step 1: Optimizing search phrase...")
    prompt1 = f"""
    Convert the following user request into a highly optimized LinkedIn search phrase.
    
    Rules:
    - Keep it simple, exactly like how a human types into a LinkedIn search bar.
    - If a company is mentioned, append "at [Company]".
    - If a specific person's name is mentioned, prioritize their name.
    - If locations are mentioned, include "in [Location]".
    - Remove conversational filler words (e.g., "find me 3", "I want to see", "look for").
    
    Examples:
    - 'find me 3 vp of engineering at netflix' -> VP of Engineering at Netflix
    - 'John Doe working at Microsoft' -> John Doe at Microsoft
    - 'data scientists in new york' -> Data Scientist in New York
    - 'head of marketing or cmo at stripe' -> Head of Marketing OR CMO at Stripe
    
    User request: '{user_query}'
    
    Return ONLY the extracted search phrase. Do not include quotes, preambles, or explanations.
    """
    
    res1 = client.chat.completions.create(
        model=MODEL, 
        messages=[{"role": "user", "content": prompt1}], 
        temperature=0.0 # Set to 0.0 for strict, deterministic extraction
    )
    search_phrase = res1.choices[0].message.content.strip().strip('"').strip("'")
    search_phrase = res1.choices[0].message.content.strip().strip('"').strip("'")

    st.write(f"🔌 Step 2: Searching MCP for: '{search_phrase}'")
    search_text = await run_mcp_tool("search_people", {"keywords": search_phrase})

    if not search_text:
        raise ValueError("MCP Server returned no search results. Try a broader search.")

    st.write("🧹 Step 3: Extracting profile IDs natively...")
    usernames = []
    for match in re.finditer(r'/in/([a-zA-Z0-9\-_]+)', search_text):
        uname = match.group(1)
        if uname not in usernames:
            usernames.append(uname)

    if not usernames:
        raise ValueError("Could not find any valid LinkedIn profile links in the search results.")

    valid_contacts = []
    
    # Slices the array based on the UI slider value!
    for i, username in enumerate(usernames[:max_profiles]):
        st.write(f"🔬 Step 4: Deep-inspecting candidate {i+1}/{min(max_profiles, len(usernames))}: @{username}...")
        
        try:
            profile_details = await run_mcp_tool("get_person_profile", {
                "linkedin_username": username,
                "sections": "experience,main_profile"
            })
            
            prompt2 = f"""
            Target we are looking for: "{user_query}"
            
            Here is the raw experience section of the profile:
            {profile_details[:3000]} 
            
            Based ONLY on the text above, does this person CURRENTLY hold the target role?
            Respond ONLY with a JSON object containing these keys:
            "is_match" (true or false), "name" (their full name), "title" (their exact current title), "company" (their exact current company)
            """
            
            res2 = client.chat.completions.create(
                model=MODEL, messages=[{"role": "user", "content": prompt2}],
                temperature=0.0, response_format={"type": "json_object"}
            )
            validation = parse_llm_json(res2.choices[0].message.content)
            
            if validation.get("is_match"):
                st.write(f"✅ Verified Match: {validation.get('name', username)}!")
                valid_contacts.append({
                    "name": validation.get("name", username),
                    "title": validation.get("title", "Unknown"),
                    "company": validation.get("company", "Unknown"),
                    "username": username,
                    "linkedin_url": f"[https://www.linkedin.com/in/](https://www.linkedin.com/in/){username}/"
                })
            else:
                st.write(f"❌ Rejected: @{username} (Does not currently hold target role).")
                
        except Exception as e:
            st.write(f"⚠️ Failed to inspect @{username}: {str(e)}")
            continue

    if not valid_contacts:
        raise ValueError("No candidates matched the target after deep validation. Try adjusting your query.")

    return valid_contacts