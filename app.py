"""Runs the Maths Tutor model. The website sends a question and gets back the equation, or the full working."""
import asyncio
import json
import math
import os
import re
import subprocess
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

ENGINE = os.environ.get("ENGINE", "/engine/llama-server")
MODEL = Path(os.environ.get("MODEL_DIR", "/model"))
ENGINE_URL = f"http://127.0.0.1:{os.environ.get('ENGINE_PORT', '8099')}"
THREADS = os.environ.get("THREADS", "1")
# "equation" stops after the equation, and the website writes the steps. "full" lets the model write everything.
REPLY = os.environ.get("REPLY", "equation")
SITES = [s.strip().rstrip("/") for s in os.environ.get("WEBSITE", "*").split(",") if s.strip()]
MOST_WAITING = 3

SYSTEM = "You are a maths tutor for Nigerian pupils. You only teach word problems with one unknown and simple interest. Reply with JSON only."
CLASS = {"primary": "Primary 4 to 6", "jss": "JSS1 to JSS3", "ss": "SS1"}
START = f"<|im_start|>system\n{SYSTEM}<|im_end|>\n<|im_start|>user\nClass: "

state = {"ready": False, "engine": None, "waiting": 0}
one_at_a_time = asyncio.Lock()


def read_json(name, empty):
    try:
        return json.loads((MODEL / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty


def key(question, level, simpler):
    """The same question typed a little differently still counts as the same: capitals, commas, full stops, N for ₦."""
    q = re.sub(r"(?<=\d),(?=\d{3})", "", question.lower())
    q = re.sub(r"\bn(?=\d)|₦\s*", "₦", q)
    q = re.sub(r"(?<![₦\d.])(\d+(?:\.\d+)?) naira\b", r"₦\1", q)
    q = re.sub(r"\.(?!\d)|[’']", "", re.sub(r"\s*per\s?cent\b", "%", q))
    return f"{level}|{int(simpler)}|{re.sub(r'[^a-z0-9₦%.+=×÷*/−-]+', ' ', q).strip()}"


# Answers this same model wrote earlier, so the questions planned for a lesson come back at once
answers = {key(a["question"], a["level"], a["simpler"]): a["reply"] | {"saved": True} for a in read_json("answers.json", [])}
SURE_ABOVE = float(read_json("settings.json", {}).get("sure_above", 0))


def ask_engine(path, body=None, timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(ENGINE_URL + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as r:
        return json.loads(r.read())


def prompt_for(question, level, simpler):
    return f"{START}{CLASS[level]}\nSimpler: {'yes' if simpler else 'no'}\nQuestion: {question}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def run_model(question, level, simpler, reply=REPLY):
    short = reply == "equation"
    out = ask_engine("/completion", {
        "prompt": prompt_for(question, level, simpler), "temperature": 0, "n_probs": 1, "cache_prompt": True,
        "n_predict": 100 if short else 450, "stop": ["<|im_end|>"] + ([',"steps"', ', "steps"'] if short else []),
    })
    text = out["content"].strip()
    sure, seen = 0.0, ""
    for t in out.get("completion_probabilities", []):
        seen += t["token"]
        sure += t["logprob"]
        if '"steps"' in seen:
            break
    if short and not text.endswith("}"):
        text += "}"
    try:
        result = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return {"status": "ok", "sure": False}
    if not isinstance(result, dict):
        return {"status": "ok", "sure": False}
    chance = math.exp(sure)
    return result | {"sure": chance >= SURE_ABOVE, "chance": round(chance, 4)}


async def start_engine():
    state["engine"] = subprocess.Popen([
        ENGINE, "-m", str(MODEL / "model.gguf"), "-c", "512" if REPLY == "equation" else "1024", "-b", "128", "-ub", "128", "-np", "1", "-t", THREADS,
        "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--cache-ram", "0", "--ctx-checkpoints", "0", "--no-repack", "--no-warmup", "--host", "127.0.0.1", "--port", ENGINE_URL.rsplit(":", 1)[1],
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while state["engine"].poll() is None:
        try:
            if (await asyncio.to_thread(ask_engine, "/health", None, 5)).get("status") == "ok":
                break
        except OSError:
            await asyncio.sleep(0.5)
    if state["engine"].poll() is not None:
        print("The engine stopped with code", state["engine"].returncode)
        return
    # read the part that never changes once, so every question starts faster
    await asyncio.to_thread(ask_engine, "/completion", {"prompt": START, "n_predict": 1, "cache_prompt": True})
    state["ready"] = True
    print("Ready.", len(answers), "saved answers")


async def look_after_engine():
    while True:
        await start_engine()
        while state["engine"].poll() is None:
            await asyncio.sleep(2)
        state["ready"] = False
        await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(look_after_engine())
    yield
    task.cancel()
    if state["engine"]:
        state["engine"].terminate()


app = FastAPI(title="Maths Tutor", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=SITES, allow_methods=["GET", "POST"], allow_headers=["*"])


@app.get("/")
@app.get("/health")
async def health():
    return {"ready": state["ready"], "saved_answers": len(answers)}


@app.post("/explain")
async def explain(request: Request):
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > 8000:
            return JSONResponse({"error": "too long"}, 413)
    try:
        asked = json.loads(body)
        question, level, simpler = asked["question"], asked["level"], asked.get("simpler") is True
        question = re.sub(r"<\|.*?\|>", " ", question)
        question = re.sub(r"\s+", " ", question).strip()[:500]
        assert question and level in CLASS
    except (ValueError, KeyError, TypeError, AssertionError):
        return JSONResponse({"error": "send question and level"}, 400)

    k = key(question, level, simpler)
    if k not in answers and REPLY == "equation":
        k = key(question, "any", False)  # the equation is the same for every class
    if k in answers:
        return answers[k]
    if not state["ready"]:
        return JSONResponse({"error": "waking"}, 503, {"Retry-After": "3"})
    if state["waiting"] >= MOST_WAITING:
        return JSONResponse({"error": "busy"}, 429)
    state["waiting"] += 1
    try:
        async with one_at_a_time:
            if k in answers:
                return answers[k]
            if await request.is_disconnected():
                return JSONResponse({"error": "gone"}, 499)
            reply = await asyncio.to_thread(run_model, question, level, simpler)
            if len(answers) < 2000:
                answers[k] = reply
            return reply
    except OSError:
        return JSONResponse({"error": "failed"}, 502)
    finally:
        state["waiting"] -= 1
