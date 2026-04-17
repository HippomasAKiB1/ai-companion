import httpx
import re
import urllib.parse
from app.core.logger import logger

async def do_web_search(query: str) -> str:
    """Use DuckDuckGo instant answer API (free, no key needed)."""
    clean = re.sub(r"(search|look up|find me|tell me about)", "", query, flags=re.IGNORECASE).strip()
    if not clean:
        return ""
        
    params = urllib.parse.urlencode({"q": clean, "format": "json", "no_html": "1", "skip_disambig": "1"})
    url = f"https://api.duckduckgo.com/?{params}"
    
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(url, headers={"User-Agent": "Utopia-AI/1.0"})
            data = r.json()

        parts = []
        if data.get("AbstractText"):
            parts.append(data["AbstractText"])
        if data.get("Answer"):
            parts.append(data["Answer"])
        for topic in data.get("RelatedTopics", [])[:3]:
            if isinstance(topic, dict) and topic.get("Text"):
                parts.append(topic["Text"])

        if parts:
            joined = "\\n".join(parts[:4])
            return f"[WEB SEARCH RESULTS for: {clean}]\\n{joined}\\n[END WEB RESULTS]\\n\\n"
    except Exception as e:
        logger.error(f"[WebSearch DDG] Error: {e}")
    return ""
