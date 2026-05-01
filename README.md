# Wumpus World — Knowledge-Based Pathfinding Agent

A Python/Flask web application implementing a **Knowledge-Based Agent** that navigates a Wumpus World grid using **Propositional Logic** and **Resolution Refutation** as the core inference engine.

---

## Live Demo
> Deploy to Vercel / Render and paste your URL here.

## Features

| Feature | Details |
|---|---|
| Dynamic Grid | User-configurable rows × columns (3×3 → 8×8) |
| Random Hazards | Pits (adjustable probability) + 1 Wumpus placed at episode start |
| Percept Engine | Breeze (adjacent pit), Stench (adjacent Wumpus), Glitter (gold) |
| Propositional KB | CNF clause pool with unit-fact assertions and biconditional encoding |
| Resolution Refutation | Full proof-by-contradiction loop with Unit Propagation pre-pass |
| Real-Time Dashboard | Inference count, clause count, step trace, CNF pool, KB log |
| Arrow Action | Agent can shoot arrow in line-of-sight to kill Wumpus |

---

## Architecture

```
wumpus_logic.py   ← Core AI: PropositionalKB, WumpusWorld, KBAgent
app.py            ← Flask REST API (5 endpoints)
templates/
  index.html      ← Single-page UI (Canvas grid + live metrics)
requirements.txt
```

### Inference Pipeline

```
Agent visits cell (r,c)
        │
        ▼
Receive percepts {Breeze, Stench, Glitter}
        │
        ▼
TELL KB ─── No Breeze → tell_fact(~P_n for each neighbour n)
        │── Breeze    → tell_clauses([P_n1 ∨ P_n2 ∨ ...])
        │── No Stench → tell_fact(~W_n for each neighbour n)
        │── Stench    → tell_clauses([W_n1 ∨ W_n2 ∨ ...])
        │
        ▼
For each unvisited neighbour n:
  ASK KB: is ~P_n ∧ ~W_n provable?
        │
        ▼
  Resolution Refutation
    1. Add ¬query to working clause pool
    2. Unit Propagation (simplify)
    3. Resolve pairs until ⊥ (SAFE) or saturation (UNKNOWN)
        │
        ▼
Move to proven-safe cell  ──→  repeat
```

---

## Running Locally

```bash
git clone <your-repo-url>
cd wumpus_world
pip install -r requirements.txt
python app.py
# Open http://localhost:5000
```

## Deploying to Vercel

1. Add a `vercel.json`:
```json
{
  "builds": [{"src": "app.py", "use": "@vercel/python"}],
  "routes": [{"src": "/(.*)", "dest": "app.py"}]
}
```
2. `vercel --prod`

---

## Scoring

| Event | Score |
|---|---|
| Each move | −1 |
| Death (pit/Wumpus) | −1000 |
| Collect gold | +1000 |
| Fire arrow | −10 |
| Kill Wumpus | +500 |

---

## Author
**[Your Name]** — AI Assignment 6
