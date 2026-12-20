"""Sample data + scripted steps used when no LLM key is set (Demo mode). Nothing real is sent."""
import asyncio, json

SAMPLE = [
    {"merchant": "StreamMax", "amount": 15.99, "note": "charged twice in November"},
    {"merchant": "FitBox Gym", "amount": 39.00, "note": "cancelled in September, still billing"},
    {"merchant": "CloudNotes Pro", "amount": 8.00, "note": "unused for 90 days"},
]

SCRIPT = [
    ("I'll scan the sample billing data for charges worth disputing.", "scan_subscriptions", {}),
    ("FitBox is still billing after cancellation. Drafting a refund request.", "draft_refund_email",
     {"merchant": "FitBox Gym", "amount": 39.0, "note": "cancelled in September, still billing"}),
    ("The draft is ready. Sending it needs your approval.", "send_email",
     {"to": "billing@fitbox.example", "subject": "Refund request", "body": "Please refund the $39.00 charged after cancellation."}),
]

FINAL = "Found 3 questionable charges worth $62.99 and sent 1 refund request for $39.00 after your approval. (Demo data. Add an API key to run real goals.)"


async def call(name, args):
    await asyncio.sleep(1.0)
    if name == "scan_subscriptions":
        return json.dumps(SAMPLE)
    if name == "draft_refund_email":
        return f"Hello, I was charged ${args.get('amount')} in error ({args.get('note', '')}). Please refund me. Thank you."
    if name == "send_email":
        return "Email sent (demo: nothing was actually sent)."
    return "Unknown tool."
