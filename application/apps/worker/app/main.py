from __future__ import annotations
import asyncio
import os
import json
from typing import Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import httpx
from playwright.async_api import async_playwright

app = FastAPI(title="Basic Instinct Worker")

API_BASE_URL = os.getenv("API_BASE_URL", "http://api:8080").rstrip("/")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "deepseek/deepseek-chat")
SCREENSHOT_DIR = "/app/screenshots"
PROMPT_CANDIDATES = ["/app/prompts/WORKER.md", "/app/../prompts/WORKER.md"]

os.makedirs(SCREENSHOT_DIR, exist_ok=True)


class RunBody(BaseModel):
    job_id: str


def load_worker_prompt() -> str:
    for p in PROMPT_CANDIDATES:
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return "You are the Basic Instinct browser worker. Never expose secrets."


async def api_get_job(job_id: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        # internal access: jobs endpoint requires auth in normal API; for worker we can hit internal update/get style? easier: add internal read not present
        # fallback: query internal update endpoint behavior not available; instead worker will receive goal via callback is not possible.
        # We need internal job fetch endpoint. Implement by calling a dedicated internal path we add? Or read from /worker/jobs with no auth is not allowed.
        # Alternative: encode info in run request not specified; better to add internal endpoint in API.
        r = await client.get(f"{API_BASE_URL}/worker/jobs/internal/{job_id}")
        if r.status_code >= 300:
            raise RuntimeError(f"get_job failed: {r.status_code} {r.text[:200]}")
        return r.json()


async def api_update_job(job_id: str, status: str, result: dict):
    async with httpx.AsyncClient(timeout=20) as client:
        await client.post(f"{API_BASE_URL}/worker/jobs/{job_id}/internal-update", json={"status": status, "result": result})


async def fill_from_vault(job_id: str, handle: str):
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(f"{API_BASE_URL}/worker/fill_from_vault", json={"job_id": job_id, "handle": handle})
        if r.status_code >= 300:
            raise RuntimeError(f"fill_from_vault failed: {r.status_code} {r.text[:200]}")
        return r.json()


SPEND_WORDS = ("checkout", "purchase", "buy", "pay", "payment", "order", "submit payment", "place order")


def looks_spendy(goal: str, page_text: str = "") -> bool:
    g = (goal or "").lower()
    p = (page_text or "").lower()
    return any(w in g or w in p for w in SPEND_WORDS)


async def simple_llm_plan(goal: str, page_title: str, page_url: str, visible_text: str) -> dict:
    # Ask model for a bounded plan; if no key, return naive navigate/search plan
    prompt = load_worker_prompt()
    if not OPENAI_API_KEY:
        return {"action": "observe", "note": "No LLM key; manual/limited mode"}
    user = f"Goal: {goal}\nURL: {page_url}\nTitle: {page_title}\nVisible text (truncated):\n{visible_text[:4000]}\nReturn JSON with one of: {{\"action\":\"goto\",\"url\":\"...\"}} {{\"action\":\"click_text\",\"text\":\"...\"}} {{\"action\":\"type\",\"selector\":\"css\",\"text\":\"...\"}} {{\"action\":\"done\",\"summary\":\"...\"}} {{\"action\":\"stop\",\"reason\":\"...\"}}"
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            r = await client.post(
                f"{OPENAI_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={"model": OPENAI_MODEL, "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": user}], "temperature": 0.1},
            )
            r.raise_for_status()
            data = r.json()
            content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
            content = content.strip()
            if content.startswith("{") and content.endswith("}"):
                return json.loads(content)
            return {"action": "observe", "note": content[:500]}
    except Exception as e:
        return {"action": "observe", "note": f"planner_error: {e}"}


async def run_browser_job(job: dict):
    job_id = job["id"]
    goal = job.get("goal", "")
    vault_handles = job.get("vault_handles") or []
    await api_update_job(job_id, "running", {"step": "starting"})

    result = {"status": "error", "summary": "", "final_url": "", "screenshot": None}
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = await browser.new_context()
        page = await context.new_page()
        try:
            # naive starting point: if goal contains a URL, goto it; else google? keep safe and simple: example.com
            start_url = "https://example.com"
            for token in goal.split():
                if token.startswith("http://") or token.startswith("https://"):
                    start_url = token.strip().strip(".,)")
                    break
            await page.goto(start_url, wait_until="domcontentloaded", timeout=30000)
            steps = []
            for i in range(6):
                title = await page.title()
                url = page.url
                try:
                    visible = await page.inner_text("body")
                except Exception:
                    visible = ""
                # check spend/confirmation gating
                if looks_spendy(goal, visible):
                    shot = os.path.join(SCREENSHOT_DIR, f"{job_id}_{i}.png")
                    await page.screenshot(path=shot, full_page=True)
                    result.update({"status": "needs_confirmation", "summary": "Detected possible checkout/payment flow; stopped pending confirmation.", "final_url": url, "screenshot": shot, "steps": steps})
                    await api_update_job(job_id, "needs_confirmation", result)
                    await browser.close()
                    return

                plan = await simple_llm_plan(goal, title, url, visible)
                steps.append({"i": i, "url": url, "title": title, "plan": plan})
                action = plan.get("action")
                if action == "goto" and plan.get("url"):
                    await page.goto(plan["url"], wait_until="domcontentloaded", timeout=30000)
                elif action == "click_text" and plan.get("text"):
                    try:
                        await page.get_by_text(plan["text"], exact=False).first.click(timeout=5000)
                    except Exception:
                        pass
                elif action == "type" and plan.get("selector"):
                    try:
                        text_to_type = plan.get("text", "")
                        # never allow raw secrets in plan text except placeholders; vault fill must be server-side
                        if plan.get("use_vault_handle") and vault_handles:
                            vh = plan.get("use_vault_handle")
                            if vh in vault_handles:
                                sec = await fill_from_vault(job_id, vh)
                                text_to_type = sec.get("value", "")
                        await page.fill(plan["selector"], str(text_to_type), timeout=5000)
                    except Exception:
                        pass
                elif action == "done":
                    summary = plan.get("summary") or "Task completed (worker)."
                    shot = os.path.join(SCREENSHOT_DIR, f"{job_id}_done.png")
                    await page.screenshot(path=shot, full_page=True)
                    result.update({"status": "done", "summary": summary, "final_url": page.url, "screenshot": shot, "steps": steps})
                    await api_update_job(job_id, "done", result)
                    await browser.close()
                    return
                elif action == "stop":
                    shot = os.path.join(SCREENSHOT_DIR, f"{job_id}_stop.png")
                    await page.screenshot(path=shot, full_page=True)
                    result.update({"status": "done", "summary": f"Stopped: {plan.get('reason','')}", "final_url": page.url, "screenshot": shot, "steps": steps})
                    await api_update_job(job_id, "done", result)
                    await browser.close()
                    return
                else:
                    await asyncio.sleep(0.5)
            shot = os.path.join(SCREENSHOT_DIR, f"{job_id}_final.png")
            await page.screenshot(path=shot, full_page=True)
            result.update({"status": "done", "summary": "Reached step limit; returning observation.", "final_url": page.url, "screenshot": shot, "steps": steps})
            await api_update_job(job_id, "done", result)
        except Exception as e:
            try:
                shot = os.path.join(SCREENSHOT_DIR, f"{job_id}_error.png")
                await page.screenshot(path=shot, full_page=True)
            except Exception:
                shot = None
            result.update({"status": "error", "summary": str(e), "final_url": getattr(page, 'url', ''), "screenshot": shot})
            await api_update_job(job_id, "error", result)
        finally:
            try:
                await browser.close()
            except Exception:
                pass


@app.get("/health")
def health():
    return {"ok": True, "service": "worker"}


@app.post("/run")
async def run(body: RunBody):
    job_id = body.job_id
    # fetch job details via internal endpoint (added in API)
    try:
        job = await api_get_job(job_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    asyncio.create_task(run_browser_job(job))
    return {"ok": True, "job_id": job_id, "accepted": True}
