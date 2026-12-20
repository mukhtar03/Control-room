"""Decides what an agent may do. allow = run now, ask = needs your approval, block = never."""
import os, re

ALLOW = re.compile(r"(^|_)(get|list|read|fetch|search|find|view|summari[sz]e|draft|scan)(_|$)", re.I)
RISKY = re.compile(r"(send|delete|remove|pay|purchase|buy|cancel|write|create|update|post|submit|transfer|execute|run|drop)", re.I)
BLOCK = {t.strip() for t in os.getenv("BLOCK_TOOLS", "").split(",") if t.strip()}


def decide(tool: str) -> str:
    if tool in BLOCK:
        return "block"
    if RISKY.search(tool):
        return "ask"
    if ALLOW.search(tool):
        return "allow"
    return "ask"  # unknown tools always need approval
