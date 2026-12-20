import asyncio, json, os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import agent, db

TOKEN = os.getenv("APP_TOKEN", "")
MAX_ACTIVE = 3


def auth(request: Request):
    given = request.headers.get("x-token") or request.query_params.get("token")
    if TOKEN and given != TOKEN:
        raise HTTPException(401, "Invalid access token")


app = FastAPI(title="Control Room")
guard = [Depends(auth)]


class GoalIn(BaseModel):
    goal: str


class ApproveIn(BaseModel):
    approval_id: str
    approved: bool


class ServersIn(BaseModel):
    servers: list[dict]


class KeyIn(BaseModel):
    key: str


@app.get("/api/ping")
def ping():
    return {"auth": bool(TOKEN)}


@app.get("/api/state", dependencies=guard)
def state():
    return {"plan": db.plan(), "live": agent.LIVE, "model": agent.MODEL,
            "servers": agent.load_servers(), "history": db.list_runs()}


@app.post("/api/runs", dependencies=guard)
async def start(body: GoalIn):
    p = db.plan()
    if p["status"] == "expired":
        raise HTTPException(402, p)
    if len(agent.RUNS) >= MAX_ACTIVE:
        raise HTTPException(429, "Too many runs at once. Wait for one to finish.")
    goal = body.goal.strip()[:2000]
    if not goal:
        raise HTTPException(400, "Goal is empty")
    run = agent.Run(goal)
    agent.RUNS[run.id] = run
    run.task = asyncio.create_task(agent.run_task(run))
    return {"id": run.id}


@app.get("/api/runs/{run_id}/stream", dependencies=guard)
async def stream(run_id: str):
    run = agent.RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "Run not found or already finished")

    async def gen():
        while True:
            ev = await run.q.get()
            if ev is None:
                yield "event: end\ndata: {}\n\n"
                return
            yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/runs/{run_id}/approve", dependencies=guard)
def approve(run_id: str, body: ApproveIn):
    run = agent.RUNS.get(run_id)
    fut = run.pending.get(body.approval_id) if run else None
    if not fut or fut.done():
        raise HTTPException(404, "Nothing to approve")
    fut.set_result(body.approved)
    return {"ok": True}


@app.post("/api/runs/{run_id}/kill", dependencies=guard)
def kill(run_id: str):
    run = agent.RUNS.get(run_id)
    if run:
        run.kill()
    return {"ok": True}


@app.get("/api/runs/{run_id}/events", dependencies=guard)
def replay(run_id: str):
    return db.events(run_id)


@app.post("/api/connectors", dependencies=guard)
def set_connectors(body: ServersIn):
    agent.save_servers(body.servers)
    return {"ok": True}


@app.post("/api/activate", dependencies=guard)
def activate(body: KeyIn):
    if not db.activate(body.key):
        raise HTTPException(400, "That key isn't valid")
    return db.plan()


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
