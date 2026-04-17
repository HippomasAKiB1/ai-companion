import httpx
import re
import json
from app.core.config import settings
from app.core.logger import logger
from fastapi import HTTPException

async def get_ai_reply(system_prompt: str, history: list, message: str) -> str:
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY is not set")
        
    messages = [{"role": "system", "content": system_prompt}] + history
    messages.append({"role": "user", "content": message})

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type":  "application/json",
        "HTTP-Referer":  "http://localhost:8000",
        "X-Title":       "Utopia AI Companion",
    }
    
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                settings.openrouter_url,
                json={"model": settings.openrouter_model, "messages": messages, "max_tokens": 1024},
                headers=headers,
            )
            r.raise_for_status()
            data = r.json()
            return data["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as e:
        detail = e.response.text
        logger.error(f"[OpenRouter HTTP] {detail}")
        raise HTTPException(status_code=502, detail=f"OpenRouter error: {detail}")
    except KeyError as e:
        logger.error(f"[OpenRouter parse error] {e}")
        raise HTTPException(status_code=502, detail=f"Unexpected response from AI: {str(e)}")
    except Exception as e:
        logger.error(f"AI error: {str(e)}")
        raise HTTPException(status_code=502, detail=f"AI error: {str(e)}")

async def get_ai_json_schedule(ai_prompt: str) -> list:
    """Returns a list of parsed schedule blocks from AI, or empty list on failure."""
    if not settings.openrouter_api_key:
        logger.warning("OPENROUTER_API_KEY not set. Cannot build schedule with AI.")
        return []
        
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                settings.openrouter_url,
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "http://localhost:8000",
                    "X-Title": "Utopia Planner",
                },
                json={
                    "model": settings.openrouter_model,
                    "messages": [
                        {"role": "system", "content": "You are a scheduling assistant. You output only raw JSON. Never use markdown or backticks. Return JSON format: {\"schedule\":[{\"time\":\"HH:MM\",\"end\":\"HH:MM\",\"title\":\"Task\",\"type\":\"work\"}]}"},
                        {"role": "user",   "content": ai_prompt},
                    ],
                    "max_tokens": 800,
                    "temperature": 0.3,
                    "response_format": {"type": "json_object"}
                },
            )
            r.raise_for_status()
            raw = r.json()["choices"][0]["message"]["content"].strip()

            raw = re.sub(r"```json", "", raw, flags=re.IGNORECASE)
            raw = re.sub(r"```", "", raw)
            raw = raw.strip()

            match = re.search(r'\{.*"schedule"\s*:\s*\[.*\]\s*\}', raw, re.DOTALL)
            if match:
                data = json.loads(match.group())
                return data.get("schedule", [])
            else:
                data = json.loads(raw)
                return data.get("schedule", [])
                
    except Exception as e:
        logger.error(f"[get_ai_json_schedule] AI failed: {e}")
        return []
