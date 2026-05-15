import os, time, json
import winpty

def run_claude_mcp(query, timeout=60):
    # remove stale output
    if os.path.exists("contacts.json"):
        os.remove("contacts.json")

    # start a real terminal session
    proc = winpty.PTYProcess.spawn("claude")

    # give CLI time to render
    time.sleep(2)

    # send your prompt (like typing + Enter)
    proc.write(query + "\r")

    print("\n===== CLAUDE LIVE OUTPUT =====\n")

    start = time.time()
    while True:
        # read incremental output
        try:
            chunk = proc.read(1024)
            if chunk:
                print(chunk, end="")
        except Exception:
            pass

        # success condition
        if os.path.exists("contacts.json"):
            print("\n\n✅ contacts.json created")
            break

        # timeout
        if time.time() - start > timeout:
            proc.close()
            raise Exception("Timeout waiting for MCP / contacts.json")

        time.sleep(0.2)

    proc.close()

    with open("contacts.json", "r") as f:
        return json.load(f)