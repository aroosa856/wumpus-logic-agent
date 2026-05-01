"""
app.py  —  Vercel-compatible stateless Flask server
============================================================
Because Vercel uses serverless functions that reset between
requests, we make the API fully stateless:
  • /api/new   → creates a world + agent, returns full serialised state
  • /api/step  → receives current state, runs one step, returns new state
  • /api/shoot → receives current state, shoots arrow, returns new state

The browser stores the state in a JS variable between calls.
No sessions or files needed.
"""

import json, random
from flask import Flask, render_template, request, jsonify
from wumpus_logic import WumpusWorld, KBAgent

app = Flask(__name__)


# ─── Serialise / Restore ────────────────────────────────────

def agent_to_dict(agent: KBAgent) -> dict:
    """Full snapshot of agent + world for JSON round-trip."""
    return {
        "row": agent.row,
        "col": agent.col,
        "has_gold": agent.has_gold,
        "has_arrow": agent.has_arrow,
        "score": agent.score,
        "steps": agent.steps,
        "dead": agent.dead,
        "won": agent.won,
        "visited": list(agent.visited),
        "confirmed_safe": list(agent.confirmed_safe),
        "confirmed_pit": list(agent.confirmed_pit),
        "confirmed_wumpus": list(agent.confirmed_wumpus),
        "_known_no_pit": list(agent._known_no_pit),
        "_known_no_wump": list(agent._known_no_wump),
        "last_percepts": agent.last_percepts,
        "last_assertion": agent.last_assertion,
        "last_query": agent.last_query,
        "has_arrow_flag": agent.has_arrow,
        "kb": {
            "inference_count": agent.kb.inference_count,
            "clause_count": len(agent.kb.clauses),
            "clauses": agent.kb.clauses,
            "facts": list(agent.kb.facts),
            "resolution_log": agent.kb.resolution_log[-30:],
            "cnf_log": agent.kb.cnf_log[:25],
        },
        "game_log": agent.game_log[-60:],
        "world": {
            "rows": agent.world.rows,
            "cols": agent.world.cols,
            "wumpus_alive": agent.world.wumpus_alive,
            "wumpus_pos": list(agent.world.wumpus_pos) if agent.world.wumpus_pos else None,
            "grid": [
                [
                    {
                        "pit":    agent.world.grid[r][c]["pit"],
                        "wumpus": agent.world.grid[r][c]["wumpus"],
                        "gold":   agent.world.grid[r][c]["gold"],
                        "breeze": agent.world.grid[r][c]["breeze"],
                        "stench": agent.world.grid[r][c]["stench"],
                    }
                    for c in range(agent.world.cols)
                ]
                for r in range(agent.world.rows)
            ],
        },
    }


def restore_agent(state: dict) -> KBAgent:
    """
    Reconstruct a KBAgent from a JSON state snapshot.
    Bypasses __init__ by building world + agent manually,
    then restoring all fields from the snapshot.
    """
    from wumpus_logic import PropositionalKB

    wd = state["world"]

    # Rebuild world skeleton (no random generation)
    world = WumpusWorld.__new__(WumpusWorld)
    world.rows        = wd["rows"]
    world.cols        = wd["cols"]
    world.pit_chance  = 0.0          # not needed after restore
    world.num_gold    = 1
    world.wumpus_alive = wd["wumpus_alive"]
    world.wumpus_pos  = tuple(wd["wumpus_pos"]) if wd["wumpus_pos"] else None
    world.grid        = wd["grid"]

    # Rebuild KB
    kb = PropositionalKB()
    kb.clauses         = [list(c) for c in state["kb"]["clauses"]]
    kb.facts           = set(state["kb"]["facts"])
    kb.inference_count = state["kb"]["inference_count"]
    kb.resolution_log  = state["kb"].get("resolution_log", [])
    kb.cnf_log         = state["kb"].get("cnf_log", [])

    # Rebuild agent
    agent = KBAgent.__new__(KBAgent)
    agent.world             = world
    agent.kb                = kb
    agent.row               = state["row"]
    agent.col               = state["col"]
    agent.has_gold          = state["has_gold"]
    agent.has_arrow         = state["has_arrow"]
    agent.score             = state["score"]
    agent.steps             = state["steps"]
    agent.dead              = state["dead"]
    agent.won               = state["won"]
    agent.visited           = set(state["visited"])
    agent.confirmed_safe    = set(state["confirmed_safe"])
    agent.confirmed_pit     = set(state["confirmed_pit"])
    agent.confirmed_wumpus  = set(state["confirmed_wumpus"])
    agent._known_no_pit     = set(state.get("_known_no_pit", state["confirmed_safe"]))
    agent._known_no_wump    = set(state.get("_known_no_wump", state["confirmed_safe"]))
    agent.game_log          = state["game_log"]
    agent.last_percepts     = state["last_percepts"]
    agent.last_assertion    = state["last_assertion"]
    agent.last_query        = state["last_query"]

    return agent


# ─── Routes ─────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/new", methods=["POST"])
def api_new():
    data       = request.get_json(force=True)
    rows       = max(3, min(8, int(data.get("rows", 4))))
    cols       = max(3, min(8, int(data.get("cols", 4))))
    pit_chance = max(0.05, min(0.50, float(data.get("pit_chance", 0.20))))
    num_gold   = max(1, min(3, int(data.get("num_gold", 1))))

    world = WumpusWorld(rows, cols, pit_chance, num_gold)
    agent = KBAgent(world)
    return jsonify({"ok": True, "state": agent_to_dict(agent)})


@app.route("/api/step", methods=["POST"])
def api_step():
    data = request.get_json(force=True)
    state = data.get("state")
    if not state:
        return jsonify({"error": "No state provided."}), 400
    agent = restore_agent(state)
    agent.step()
    return jsonify({"ok": True, "state": agent_to_dict(agent)})


@app.route("/api/shoot", methods=["POST"])
def api_shoot():
    data = request.get_json(force=True)
    state = data.get("state")
    if not state:
        return jsonify({"error": "No state provided."}), 400
    agent = restore_agent(state)
    hit = agent.shoot_arrow()
    return jsonify({"ok": True, "hit": hit, "state": agent_to_dict(agent)})


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, port=port)
