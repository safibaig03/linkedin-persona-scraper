import streamlit as st
import asyncio
import sys
import re
import json
import html
import os
from dotenv import set_key
from company_agent import generate_company_brief
# Import custom agents and engines
from search_agent import run_intelligent_mcp_pipeline
from scraper_engine import run_engine_a, authenticate_session
from persona_agent import generate_persona_brief_stream
from phantom_engine import run_phantom_engine

# Windows Event Loop Fix
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

st.set_page_config(page_title="Intelligence Hub", layout="wide", initial_sidebar_state="expanded")

# --- Custom Styling ---
st.markdown("""
<style>
    .activity-card { background-color: #1e1e1e; border-left: 5px solid #0077B5; padding: 20px; border-radius: 5px; margin-bottom: 20px; }
    .comment-highlight { background-color: #2b3a4a; padding: 15px; border-radius: 5px; border: 1px solid #0077B5; margin-top: 15px; }
    .stealth-spinner {
        border: 4px solid rgba(255, 255, 255, 0.1); border-left-color: #0077B5; border-radius: 50%;
        width: 50px; height: 50px; animation: spin 1s linear infinite; margin: 0 auto;
    }
    @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
</style>
""", unsafe_allow_html=True)

# --- Sidebar: Configuration & Auth ---
# --- Sidebar: Configuration & Auth ---
with st.sidebar:
    st.header("⚙️ Engine Configuration")
    
    # 1. Engine Selection
    st.subheader("🛠️ Extraction Engine")
    engine_choice = st.radio("Select Scraper:", ["Local Playwright (Free)", "Cloud PhantomBuster (Premium)"])
    
    st.divider()

    # 2. API Keys
    st.subheader("🔑 API Configuration")
    groq_key = st.text_input("Groq API Key", type="password", value=os.environ.get("GROQ_API_KEY", ""))
    tavily_key = st.text_input("Tavily API Key", type="password", value=os.environ.get("TAVILY_API_KEY", ""))
    
    # Optional PhantomBuster Keys
    pb_key = ""
    pb_agent = ""
    if engine_choice == "Cloud PhantomBuster (Premium)":
        pb_key = st.text_input("PhantomBuster API Key", type="password", value=os.environ.get("PHANTOMBUSTER_API_KEY", ""))
        pb_agent = st.text_input("Phantom Agent ID", value=os.environ.get("PHANTOMBUSTER_AGENT_ID", ""))
        
        pb_cookie = st.text_input(
            "Cloud LinkedIn Cookie (li_at)", 
            type="password", 
            value=os.environ.get("PB_LINKEDIN_COOKIE", ""),
            help="Paste the li_at cookie of your SECONDARY account here."
        )

    if st.button("💾 Save Keys Permanently"):
        env_path = ".env"
        if not os.path.exists(env_path): open(env_path, 'a').close()
        
        clean_groq = groq_key.strip("\"'")
        clean_tavily = tavily_key.strip("\"'")
        
        if clean_groq: 
            set_key(env_path, "GROQ_API_KEY", clean_groq, quote_mode="never")
            os.environ["GROQ_API_KEY"] = clean_groq
        if clean_tavily: 
            set_key(env_path, "TAVILY_API_KEY", clean_tavily, quote_mode="never")
            os.environ["TAVILY_API_KEY"] = clean_tavily
        if pb_key:
            set_key(env_path, "PHANTOMBUSTER_API_KEY", pb_key.strip("\"'"), quote_mode="never")
            os.environ["PHANTOMBUSTER_API_KEY"] = pb_key
        if pb_agent:
            set_key(env_path, "PHANTOMBUSTER_AGENT_ID", pb_agent.strip("\"'"), quote_mode="never")
            os.environ["PHANTOMBUSTER_AGENT_ID"] = pb_agent
        if pb_cookie:
            set_key(env_path, "PB_LINKEDIN_COOKIE", pb_cookie.strip("\"'"), quote_mode="never")
            os.environ["PB_LINKEDIN_COOKIE"] = pb_cookie

        st.success("✅ Keys saved permanently!")

    st.divider()

    # 3. Universal Auth (Required for both Playwright and Cookie-Syncing to Phantom)
    st.subheader("LinkedIn Authentication")
    st.caption("Log in here to refresh your session cookie for all engines.")
    if st.button("🔌 Log in to LinkedIn", use_container_width=True):
        with st.spinner("Opening browser... Please log in!"):
            if asyncio.run(authenticate_session()): 
                st.success("✅ Session secured!")
            else: 
                st.error("❌ Login failed.")
    
    st.divider()

    # 4. Scraper Settings
    st.subheader("Scraper Settings")
    ui_max_profiles = st.slider("Max Search Results", 1, 15, 5)
    
    if engine_choice == "Local Playwright (Free)":
        ui_max_scrolls = st.slider("Max Scrolls", 0, 5, 2)
        ui_max_items = st.slider("Max Items per Tab", 1, 15, 5)
    else:
        ui_pb_days = st.slider(
            "Activity Depth (Days)", 
            min_value=1, 
            max_value=30, 
            value=2, 
            help="Limits extraction to the most recent days to protect your account."
        )
# --- Main App Navigation ---
main_tab_prospect, main_tab_company = st.tabs(["👤 Prospect Intelligence", "🏢 Company Deep-Dive"])

# ==========================================
# TAB 1: PROSPECT INTELLIGENCE
# ==========================================
with main_tab_prospect:
    st.title("👤 Prospect Intelligence")
    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("1. Target Selection")
        tab_search, tab_direct = st.tabs(["🤖 Agentic Search", "⚡ Direct Input"])
        
        # We use session state to ensure target_username persists across tab clicks
        if 'current_target_username' not in st.session_state:
            st.session_state['current_target_username'] = ""

        with tab_search:
            search_query = st.text_input("Role / Company Search:", placeholder="e.g. VP Engineering Netflix")
            if st.button("🔍 Run Intelligent Search"):
                if search_query:
                    # Clear direct input to prevent collisions
                    if 'direct_username_input' in st.session_state:
                        st.session_state['direct_username_input'] = ""
                    
                    with st.status("🧠 Searching via Agentic MCP...", expanded=True) as status:
                        try:
                            search_data = asyncio.run(run_intelligent_mcp_pipeline(search_query, ui_max_profiles))
                            st.session_state['search_results'] = [
                                {
                                    "name": p.get("name"), 
                                    "headline": f"{p.get('title')} at {p.get('company')}", 
                                    "username": p.get("username"),
                                    "company": p.get("company")
                                }
                                for p in search_data
                            ]
                            status.update(label="✅ Profiles Found!", state="complete", expanded=False)
                        except Exception as e: st.error(f"Search Crash: {e}")

            if 'search_results' in st.session_state:
                options_dict = {f"{p['name']} - {p['headline']}": p for p in st.session_state['search_results']}
                selected_label = st.selectbox("Select Target:", options_dict.keys())
                
                # Update global target from dropdown
                target_data = options_dict[selected_label]
                st.session_state['current_target_username'] = target_data['username']
                st.session_state['detected_company'] = target_data['company']

        with tab_direct:
            direct_input = st.text_input("LinkedIn URL or Username:", placeholder="e.g. sainathreddy19", key="direct_username_input")
            if direct_input:
                match = re.search(r'/in/([a-zA-Z0-9\-_]+)', direct_input)
                extracted = match.group(1) if match else direct_input.strip(' /').split('/')[-1]
                st.session_state['current_target_username'] = extracted
                st.success(f"🎯 Target Locked: `@{extracted}`")

    with col2:
        st.subheader("2. Action")
        st.markdown("<br>", unsafe_allow_html=True)
        
        target_to_scrape = st.session_state.get('current_target_username', "")
        is_disabled = target_to_scrape == ""
        
        if st.button("🚀 Run Extraction", type="primary", use_container_width=True, disabled=is_disabled):
            loading_placeholder = st.empty()
            loading_placeholder.markdown(f"""
            <div class="activity-card">
                <div class="stealth-spinner"></div>
                <h3 style="text-align:center; color:#0077B5;">Using {engine_choice}...</h3>
                <p style="text-align:center; color:#aaa;">Extracting activity for <b>@{target_to_scrape}</b></p>
            </div>
            """, unsafe_allow_html=True)
            
            try:
                if engine_choice == "Local Playwright (Free)":
                    data = asyncio.run(run_engine_a(target_to_scrape, ui_max_scrolls, ui_max_items))
                else:
                    data = asyncio.run(run_phantom_engine(target_to_scrape, days=ui_pb_days, manual_cookie=pb_cookie))
                
                loading_placeholder.empty()
                
                if "error" in data:
                    st.error(data["error"])
                else:
                    st.session_state['scraped_data'] = data
                    st.success("✅ Data Secured!")
                    
                    # Auto-detect company from profile info if using Playwright
                    if "profile_info" in data and data["profile_info"].get("current_company"):
                        st.session_state['detected_company'] = data["profile_info"]["current_company"]
                        st.toast(f"🏢 Company Detected: {st.session_state['detected_company']}")
            
            except Exception as e:
                loading_placeholder.empty()
                st.error(f"Engine Crash: {e}")

    # --- DISPLAY RESULTS ---
    if 'scraped_data' in st.session_state:
        st.divider()
        scraped_data = st.session_state['scraped_data']
        
        res_tabs = st.tabs(["📊 Activity Feed", "🧬 Persona DNA"])
        
        with res_tabs[0]:
            col_json, col_viz = st.columns([1, 2])
            with col_json:
                st.markdown("### 💾 Export")
                st.download_button("Download JSON", data=json.dumps(scraped_data, indent=4), file_name=f"{target_to_scrape}_data.json")
            
            with col_viz:
                for tab_name in ["shares", "comments", "reactions"]:
                    items = scraped_data.get(tab_name, [])
                    if items:
                        st.markdown(f"#### Recent {tab_name.capitalize()}")
                        for item in items:
                            p = item["parsed_data"]
                            st.markdown(f"""
                            <div class="activity-card">
                                <small>{p.get('action_context')}</small><br>
                                <b>{p.get('author')}</b><br>
                                <p style="color:#ccc;">{html.escape(p.get('original_post_text', ''))[:300]}...</p>
                            </div>
                            """, unsafe_allow_html=True)

        with res_tabs[1]:
            st.markdown("### Psychological DNA Brief")
            if st.button("🪄 Generate Persona Analysis"):
                with st.spinner("Processing activity signals..."):
                    st.write_stream(generate_persona_brief_stream(scraped_data, target_to_scrape))

# ==========================================
# TAB 2: COMPANY DEEP-DIVE
# ==========================================
with main_tab_company:
    st.title("🏢 Company Intelligence")
    st.markdown("Perform standalone research on any organization via Agentic Web Search.")
    
    # Pre-fill with detected company if available
    prefill = st.session_state.get('detected_company', "")
    
    c_col1, c_col2 = st.columns([2, 1])
    with c_col1:
        comp_query = st.text_input("Enter Company Name:", value=prefill, placeholder="e.g. Netflix or Forgent Power Solutions")
        if st.button("🔍 Run Web Intelligence", type="primary"):
            if not comp_query:
                st.warning("Please enter a company name.")
            else:
                with st.spinner(f"Agent is searching the web for {comp_query}..."):
                    try:
                        report = generate_company_brief(comp_query)
                        st.markdown(report)
                    except Exception as e:
                        st.error(f"Web Agent Error: {e}")
    
    with c_col2:
        st.info("""
        **What this search does:**
        *   Bypasses LinkedIn.
        *   Uses **Tavily AI** to browse news, finance, and product launches.
        *   Uses **Llama 3.3** to synthesize a B2B sales brief.
        """)