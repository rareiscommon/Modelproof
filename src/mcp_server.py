"""Minimal stdio JSON-RPC MCP server exposing Modelproof dataset & consensus tools."""
import json
import sys
from pathlib import Path
from src.consensus import aggregate_judge_scores

TOOLS = [
    {
        "name": "modelproof_dataset_stats",
        "description": "Return case counts and difficulty breakdown for a Modelproof golden dataset.",
        "inputSchema": {
            "type": "object",
            "properties": {"dataset_path": {"type": "string", "default": "data/golden_dataset_v2.json"}},
        },
    },
    {
        "name": "modelproof_consensus",
        "description": "Compute multi-judge consensus score and disagreement flag.",
        "inputSchema": {
            "type": "object",
            "properties": {"scores": {"type": "array", "items": {"type": "number"}}},
            "required": ["scores"],
        },
    },
]


def handle_request(req: dict) -> dict:
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "modelproof-mcp", "version": "0.6.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "modelproof_consensus":
            res = aggregate_judge_scores(args["scores"])
        elif name == "modelproof_dataset_stats":
            items = json.loads(Path(args.get("dataset_path", "data/golden_dataset_v2.json")).read_text(encoding="utf-8"))
            res = {"total_cases": len(items), "adversarial_cases": sum(1 for x in items if x.get("difficulty") == "adversarial")}
        else:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": json.dumps(res)}]}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}


if __name__ == "__main__":
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(handle_request(json.loads(line))), flush=True)
