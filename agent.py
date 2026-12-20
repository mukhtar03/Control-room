import asyncio, json, os, sys, time, uuid
from contextlib import AsyncExitStack

from . import db, demo_tools, policy

MODEL = os.getenv("MODEL", "gpt-4o-mini")
MAX_STEPS = int(os.getenv("MAX_STEPS", "12"))
LIVE = bool(
    os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("GEMINI_API_KEY")
    or MODEL.startswith("ollama")
)
SYSTEM = (
    "You are an autonomous assistant. Use the available tools to complete the user's goal. "
    "Risky actions are approved by the user automatically through the platform, so just call the tool. "
    "Be concise. Finish with a short summary of what you did."
)
CONNECTORS = "data/connectors.json"
DEFAULT_SERVERS = [
    {"name": "fetch", "transport": "stdio", "command": sys.executable, "args": ["-m", "mcp_server_fetch"], "enabled": True}
]
RUNS: dict = {}


def load_servers():
    if not os.path.exists(CONNECTORS):
        save_servers(DEFAULT_SERVERS)
    with open(CONNECTORS) as f:
        return json.load(f)["servers"]


def save_servers(servers):
    os.makedirs("data", exist_ok=True)
    with open(CONNECTORS, "w") as f:
        json.dump({"servers": servers}, f, indent=2)


class Run:
    def __init__(self, goal):
        self.id = uuid.uuid4().hex[:10]
        self.goal = goal
        self.q: asyncio.Queue = asyncio.Queue()
        self.pending: dict = {}
        self.task = None

    async def emit(self, kind, **data):
        ev = {"kind": kind, "ts": time.time(), **data}
        db.add_event(self.id, ev)
        await self.q.put(ev)

    def kill(self):
        for fut in self.pending.values():
            if not fut.done():
                fut.set_result(False)
        if self.task:
            self.task.cancel()


async def gated(run: Run, name, args, execute):
    """Every tool call passes through policy. This is the harness."""
    decision = policy.decide(name)
    if decision == "block":
        await run.emit("blocked", tool=name, args=args)
        return "BLOCKED by policy. Do not retry."
    if decision == "ask":
        aid = uuid.uuid4().hex[:8]
        fut = asyncio.get_running_loop().create_future()
        run.pending[aid] = fut
        await run.emit("approval", id=aid, tool=name, args=args)
        try:
            ok = await asyncio.wait_for(fut, 600)
        except asyncio.TimeoutError:
            ok = False
        run.pending.pop(aid, None)
        await run.emit("approval_result", id=aid, approved=ok)
        if not ok:
            return "DENIED by the user. Do not retry."
    await run.emit("tool_call", tool=name, args=args)
    try:
        out = str(await execute(name, args))
    except Exception as e:  # tool errors go back to the model, not the crash log
        out = f"ERROR: {e}"
    await run.emit("tool_result", tool=name, result=out[:1500])
    return out


async def connect_mcp(run: Run, stack: AsyncExitStack):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.client.streamable_http import streamablehttp_client

    sessions, tools = {}, []
    for s in load_servers():
        if not s.get("enabled"):
            continue
        try:
            if s["transport"] == "stdio":
                params = StdioServerParameters(command=s["command"], args=s.get("args", []), env=s.get("env"))
                r, w = await stack.enter_async_context(stdio_client(params))
            else:
                r, w, _ = await stack.enter_async_context(
                    streamablehttp_client(s["url"], headers=s.get("headers"))
                )
            sess = await stack.enter_async_context(ClientSession(r, w))
            await sess.initialize()
            for t in (await sess.list_tools()).tools:
                sessions[t.name] = sess
                tools.append({"type": "function", "function": {
                    "name": t.name, "description": t.description or "",
                    "parameters": t.inputSchema or {"type": "object", "properties": {}}}})
        except Exception as e:
            await run.emit("connector_error", name=s.get("name", "?"), text=str(e)[:300])
    return sessions, tools


async def live_loop(run: Run, stack: AsyncExitStack):
    from litellm import acompletion

    sessions, tools = await connect_mcp(run, stack)

    async def execute(name, args):
        res = await sessions[name].call_tool(name, args)
        return "\n".join(getattr(c, "text", "") for c in res.content)

    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": run.goal}]
    for _ in range(MAX_STEPS):
        kw = {"model": MODEL, "messages": msgs}
        if tools:
            kw["tools"] = tools
        m = (await acompletion(**kw)).choices[0].message
        if m.content:
            await run.emit("thought", text=m.content)
        if not m.tool_calls:
            await run.emit("final", text=m.content or "Done.")
            return
        msgs.append({"role": "assistant", "content": m.content, "tool_calls": [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in m.tool_calls]})
        for tc in m.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            out = await gated(run, tc.function.name, args, execute)
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out})
    await run.emit("final", text="Stopped: reached the step limit.")


async def demo_loop(run: Run):
    for thought, tool, args in demo_tools.SCRIPT:
        await run.emit("thought", text=thought)
        await asyncio.sleep(0.8)
        await gated(run, tool, args, demo_tools.call)
    await run.emit("final", text=demo_tools.FINAL)


async def run_task(run: Run):
    db.add_run(run.id, run.goal)
    await run.emit("start", goal=run.goal)
    status = "done"
    try:
        async with AsyncExitStack() as stack:
            await (live_loop(run, stack) if LIVE else demo_loop(run))
    except asyncio.CancelledError:
        status = "killed"
        await run.emit("killed")
    except Exception as e:
        status = "error"
        await run.emit("error", text=str(e)[:400])
    finally:
        db.set_status(run.id, status)
        await run.q.put(None)
        RUNS.pop(run.id, None)
