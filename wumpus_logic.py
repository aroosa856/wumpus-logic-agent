"""
wumpus_logic.py
===============
Knowledge-Based Agent for Wumpus World
Core Logic Engine: Propositional KB + Resolution Refutation

All reasoning is done in Python — Flask serves the web UI.
"""

import random
from typing import List, Set, Tuple, Optional, Dict, Any


# ─────────────────────────────────────────────────────────────
# PROPOSITIONAL LOGIC ENGINE
# ─────────────────────────────────────────────────────────────

class PropositionalKB:
    """
    Propositional Logic Knowledge Base using CNF clauses.

    A clause is a list of string literals:
        Positive literal : "P_2_1"   → cell (2,1) has a Pit
        Negative literal : "~P_2_1"  → cell (2,1) has NO Pit

    The KB stores a list of clauses (each clause = disjunction of literals).
    Sentences are added via TELL; queries are answered via ASK (Resolution Refutation).
    """

    def __init__(self):
        self.clauses: List[List[str]] = []      # CNF clause pool
        self.facts: Set[str] = set()            # Known unit facts
        self.inference_count: int = 0           # Total ASK calls
        self.resolution_log: List[Dict] = []    # Steps from last ASK
        self.cnf_log: List[List[str]] = []      # CNF pool used in last ASK

    # ── Helpers ──────────────────────────────────────────────

    @staticmethod
    def negate(literal: str) -> str:
        """Negate a literal: P → ~P, ~P → P."""
        return literal[1:] if literal.startswith("~") else f"~{literal}"

    def _is_tautology(self, clause: List[str]) -> bool:
        """A clause is a tautology if it contains both P and ~P."""
        for lit in clause:
            if self.negate(lit) in clause:
                return True
        return False

    def _already_have(self, new_clause: List[str]) -> bool:
        """Return True if the KB already contains a clause that subsumes new_clause."""
        ns = set(new_clause)
        for c in self.clauses:
            if set(c).issubset(ns):   # existing clause subsumes new one
                return True
        return False

    # ── TELL ─────────────────────────────────────────────────

    def tell_fact(self, literal: str):
        """Assert a unit fact (adds as unit clause)."""
        self.facts.add(literal)
        if not self._already_have([literal]):
            self.clauses.append([literal])

    def tell_clauses(self, clauses: List[List[str]]):
        """Add a list of CNF clauses to the KB."""
        for clause in clauses:
            if not self._is_tautology(clause) and not self._already_have(clause):
                self.clauses.append(list(clause))

    # ── Resolution Core ──────────────────────────────────────

    @staticmethod
    def resolve(c1: List[str], c2: List[str]) -> Optional[List[str]]:
        """
        Resolve two clauses.
        Returns the resolvent if exactly one complementary pair exists,
        None if no resolution is possible or result is a tautology.
        """
        resolvent = None
        resolved_lit = None

        for lit in c1:
            neg = PropositionalKB.negate(lit)
            if neg in c2:
                # Found a complementary pair
                if resolved_lit is not None:
                    # More than one complementary pair → not a valid resolution
                    return None
                resolved_lit = lit
                resolvent = list(dict.fromkeys(          # preserve order, remove dups
                    [l for l in c1 if l != lit] +
                    [l for l in c2 if l != neg]
                ))

        if resolvent is None:
            return None

        # Check for tautology in resolvent
        for lit in resolvent:
            if PropositionalKB.negate(lit) in resolvent:
                return None

        return resolvent

    def _unit_propagate(
        self, clauses: List[List[str]], steps: List[Dict]
    ) -> List[List[str]]:
        """
        Unit Propagation (UP): repeatedly apply unit clauses to simplify the set.
        Modifies and returns the simplified clause list.
        """
        working = [list(c) for c in clauses]
        changed = True

        while changed:
            changed = False
            units = [c[0] for c in working if len(c) == 1]

            for unit in units:
                neg_unit = self.negate(unit)
                before = len(working)

                # Remove clauses satisfied by unit
                working = [c for c in working if unit not in c]
                # Remove negation of unit from remaining clauses
                working = [
                    [l for l in c if l != neg_unit]
                    for c in working
                ]

                if len(working) != before or any(len(c) == 0 for c in working):
                    steps.append({
                        "type": "step",
                        "text": f"UP: unit ({unit}) applied → simplified clause pool."
                    })
                    changed = True
                    break   # restart after each unit application

        return working

    # ── ASK (Resolution Refutation) ──────────────────────────

    def ask(self, query: str) -> Dict[str, Any]:
        """
        Resolution Refutation to prove `query`.

        Strategy:
          1. Add ¬query as an assumption to a working copy of the KB.
          2. Apply Unit Propagation to simplify.
          3. Run the resolution loop until:
             a. Empty clause (⊥) is derived  → contradiction → query is TRUE (SAFE)
             b. No new resolvents possible    → query is UNKNOWN
          4. Log every step for the UI.

        Returns dict with keys: result ('SAFE'|'UNKNOWN'), steps, cnf_clauses
        """
        self.inference_count += 1
        neg_query = self.negate(query)
        steps: List[Dict] = []
        result = "UNKNOWN"

        # Build working clause pool: KB + negated query
        working = [list(c) for c in self.clauses]
        working.append([neg_query])
        cnf_snapshot = [list(c) for c in working]
        self.cnf_log = cnf_snapshot

        steps.append({
            "type": "assumption",
            "text": f"Assume ¬({query}) = {neg_query}  [Proof by Refutation]"
        })
        steps.append({
            "type": "info",
            "text": f"Working clause pool size: {len(working)} clauses."
        })

        # Step 1: Unit Propagation
        working = self._unit_propagate(working, steps)

        # Check if UP already derived ⊥
        if any(len(c) == 0 for c in working):
            steps.append({
                "type": "contradiction",
                "text": f"⊥  Empty clause via Unit Propagation!  {query} is PROVABLY TRUE."
            })
            self.resolution_log = steps
            self.cnf_log = cnf_snapshot
            return {"result": "SAFE", "steps": steps, "cnf_clauses": cnf_snapshot}

        # Step 2: Resolution loop
        MAX_ITER = 400
        seen_resolvents: Set[str] = {
            ",".join(sorted(c)) for c in working
        }

        for iteration in range(1, MAX_ITER + 1):
            new_clauses: List[List[str]] = []
            found_contradiction = False

            for i in range(len(working)):
                for j in range(i + 1, len(working)):
                    resolvent = self.resolve(working[i], working[j])
                    if resolvent is None:
                        continue

                    if len(resolvent) == 0:
                        # Empty clause → contradiction!
                        steps.append({
                            "type": "step",
                            "text": (
                                f"[{iteration}] ({' ∨ '.join(working[i]) or '⊥'}) ⊕ "
                                f"({' ∨ '.join(working[j]) or '⊥'}) → ⊥"
                            )
                        })
                        steps.append({
                            "type": "contradiction",
                            "text": (
                                f"⊥  Empty clause derived in iteration {iteration}!  "
                                f"{query} is PROVABLY TRUE (SAFE)."
                            )
                        })
                        found_contradiction = True
                        result = "SAFE"
                        break

                    # Avoid duplicate resolvents
                    key = ",".join(sorted(resolvent))
                    if key not in seen_resolvents:
                        seen_resolvents.add(key)
                        new_clauses.append(resolvent)
                        if len(steps) < 40:
                            steps.append({
                                "type": "step",
                                "text": (
                                    f"[{iteration}] ({' ∨ '.join(working[i])}) + "
                                    f"({' ∨ '.join(working[j])}) → "
                                    f"({' ∨ '.join(resolvent) or '⊥'})"
                                )
                            })

                if found_contradiction:
                    break

            if found_contradiction:
                break

            if not new_clauses:
                steps.append({
                    "type": "unknown",
                    "text": (
                        f"No new resolvents after {iteration} iterations. "
                        f"Cannot prove {query}. Treating as UNKNOWN."
                    )
                })
                break

            working.extend(new_clauses)

        self.resolution_log = steps
        return {"result": result, "steps": steps, "cnf_clauses": cnf_snapshot}


# ─────────────────────────────────────────────────────────────
# WUMPUS WORLD ENVIRONMENT
# ─────────────────────────────────────────────────────────────

class WumpusWorld:
    """
    Grid-based Wumpus World environment.

    Coordinate system: (row, col) where (0,0) = top-left.
    Agent starts at bottom-left corner: (rows-1, 0).

    Hazards placed randomly at episode start.
    """

    def __init__(self, rows: int, cols: int, pit_chance: float, num_gold: int):
        self.rows = rows
        self.cols = cols
        self.pit_chance = pit_chance          # 0.0–1.0
        self.num_gold = num_gold
        self.wumpus_alive = True
        self.wumpus_pos: Optional[Tuple[int, int]] = None

        # grid[r][c] = dict of booleans
        self.grid: List[List[Dict[str, bool]]] = []
        self._generate()

    def _generate(self):
        """Randomly place pits, one Wumpus, and gold."""
        start = (self.rows - 1, 0)

        # Initialise empty grid
        self.grid = [
            [
                {"pit": False, "wumpus": False, "gold": False,
                 "breeze": False, "stench": False}
                for _ in range(self.cols)
            ]
            for _ in range(self.rows)
        ]

        # Place Wumpus (not at start)
        candidates = [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if (r, c) != start
        ]
        wr, wc = random.choice(candidates)
        self.grid[wr][wc]["wumpus"] = True
        self.wumpus_pos = (wr, wc)

        # Place pits
        for r in range(self.rows):
            for c in range(self.cols):
                if (r, c) == start or (r, c) == (wr, wc):
                    continue
                if random.random() < self.pit_chance:
                    self.grid[r][c]["pit"] = True

        # Place gold
        placed = 0
        attempts = 0
        while placed < self.num_gold and attempts < 1000:
            attempts += 1
            gr = random.randint(0, self.rows - 1)
            gc = random.randint(0, self.cols - 1)
            if (gr, gc) != start and not self.grid[gr][gc]["gold"]:
                self.grid[gr][gc]["gold"] = True
                placed += 1

        # Compute breezes and stenches
        for r in range(self.rows):
            for c in range(self.cols):
                for nr, nc in self.neighbors(r, c):
                    if self.grid[nr][nc]["pit"]:
                        self.grid[r][c]["breeze"] = True
                    if self.grid[nr][nc]["wumpus"]:
                        self.grid[r][c]["stench"] = True

    def neighbors(self, r: int, c: int) -> List[Tuple[int, int]]:
        """Return valid adjacent cells (up/down/left/right)."""
        result = []
        if r > 0:            result.append((r - 1, c))
        if r < self.rows-1:  result.append((r + 1, c))
        if c > 0:            result.append((r, c - 1))
        if c < self.cols-1:  result.append((r, c + 1))
        return result

    def get_percepts(self, r: int, c: int) -> List[str]:
        """Return percepts at cell (r,c)."""
        cell = self.grid[r][c]
        percepts = []
        if cell["breeze"]:
            percepts.append("breeze")
        if cell["stench"] and self.wumpus_alive:
            percepts.append("stench")
        if cell["gold"]:
            percepts.append("glitter")
        return percepts

    def is_dangerous(self, r: int, c: int) -> bool:
        cell = self.grid[r][c]
        return cell["pit"] or (cell["wumpus"] and self.wumpus_alive)

    def to_dict(self) -> Dict:
        """Serialise world for JSON API (reveals all for debug/admin)."""
        return {
            "rows": self.rows,
            "cols": self.cols,
            "wumpus_alive": self.wumpus_alive,
            "wumpus_pos": list(self.wumpus_pos) if self.wumpus_pos else None,
            "grid": self.grid,
        }


# ─────────────────────────────────────────────────────────────
# KNOWLEDGE-BASED AGENT
# ─────────────────────────────────────────────────────────────

class KBAgent:
    """
    Wumpus World agent that uses Propositional Logic for navigation.

    Lifecycle per turn:
      1. Receive percepts at current cell.
      2. TELL KB new clauses derived from percepts (biconditional encoding).
      3. For each unvisited neighbour, ASK KB if it is safe (Resolution Refutation).
      4. Move to a safe unvisited cell, or backtrack.
    """

    MOVE_COST   = -1
    DEATH_COST  = -1000
    GOLD_REWARD = +1000
    ARROW_COST  = -10
    KILL_REWARD = +500

    def __init__(self, world: WumpusWorld):
        self.world = world
        self.kb = PropositionalKB()

        # Agent state
        self.row = world.rows - 1
        self.col = 0
        self.has_gold = False
        self.has_arrow = True
        self.score = 0
        self.steps = 0
        self.dead = False
        self.won = False

        # Cell knowledge sets
        self.visited: Set[str]          = set()
        self.confirmed_safe: Set[str]   = set()
        self.confirmed_pit: Set[str]    = set()
        self.confirmed_wumpus: Set[str] = set()

        # Logging
        self.game_log: List[Dict] = []
        self.last_percepts: List[str]   = []
        self.last_assertion: str        = ""
        self.last_query: str            = ""

        # Mark start cell itself as safe (known by spec)
        sk = self._key(self.row, self.col)
        self.confirmed_safe.add(sk)
        self.kb.tell_fact(f"~P_{self.row}_{self.col}")
        self.kb.tell_fact(f"~W_{self.row}_{self.col}")
        # Track pit-free and wumpus-free sets globally
        self._known_no_pit:  set = {sk}
        self._known_no_wump: set = {sk}
        self._log("info", f"Agent starts at ({self.row+1},{self.col+1}). Start cell marked safe.")

        self._visit()

    # ── Utilities ────────────────────────────────────────────

    @staticmethod
    def _key(r: int, c: int) -> str:
        return f"{r},{c}"

    @staticmethod
    def _from_key(k: str) -> Tuple[int, int]:
        r, c = k.split(",")
        return int(r), int(c)

    def _log(self, log_type: str, text: str):
        self.game_log.append({"type": log_type, "text": text})

    # ── Visit current cell ───────────────────────────────────

    def _visit(self):
        r, c = self.row, self.col
        k = self._key(r, c)

        self.visited.add(k)
        self.confirmed_safe.add(k)
        self.steps += 1
        self.score += self.MOVE_COST

        percepts = self.world.get_percepts(r, c)
        self.last_percepts = percepts

        # Death check
        if self.world.is_dangerous(r, c):
            self.dead = True
            self.score += self.DEATH_COST
            self._log("danger", f"💀 Agent walked into danger at ({r+1},{c+1})! Score: {self.score}")
            return

        # Gold collection
        if "glitter" in percepts and not self.has_gold:
            self.has_gold = True
            self.score += self.GOLD_REWARD
            self.kb.tell_fact(f"G_{r}_{c}")
            self._log("win", f"🥇 GOLD collected at ({r+1},{c+1})! +{self.GOLD_REWARD} pts")

        # ── TELL the KB ──────────────────────────────────────
        neighbors = self.world.neighbors(r, c)
        assertions = []

        # Track which neighbours are proven pit-free and wumpus-free separately
        proven_no_pit: set = set()
        proven_no_wump: set = set()

        # Breeze ↔ ∨{P_n | n ∈ neighbors}
        if "breeze" not in percepts:
            for nr, nc in neighbors:
                self.kb.tell_fact(f"~P_{nr}_{nc}")
                proven_no_pit.add(self._key(nr, nc))
            neg_lits = " ∧ ".join(f"¬P_{nr+1}_{nc+1}" for nr, nc in neighbors)
            assertions.append(f"¬Breeze@({r+1},{c+1}) ⊢ {neg_lits}")
            self._log("info", f"No breeze at ({r+1},{c+1}): all neighbours pit-free.")
        else:
            pit_disj = [f"P_{nr}_{nc}" for nr, nc in neighbors]
            self.kb.tell_clauses([pit_disj])
            # Biconditional reverse: each neighbour pit → at least one other
            for i, (nr, nc) in enumerate(neighbors):
                others = [f"P_{r2}_{c2}" for j, (r2, c2) in enumerate(neighbors) if j != i]
                self.kb.tell_clauses([[f"~P_{nr}_{nc}"] + others])
            pit_str = " ∨ ".join(f"P_{nr+1}_{nc+1}" for nr, nc in neighbors)
            assertions.append(f"Breeze@({r+1},{c+1}) ⊢ ({pit_str})")
            self._log("inference", f"Breeze at ({r+1},{c+1}): ≥1 neighbour is a pit.")

        # Stench ↔ ∨{W_n | n ∈ neighbors}
        if "stench" not in percepts:
            for nr, nc in neighbors:
                self.kb.tell_fact(f"~W_{nr}_{nc}")
                proven_no_wump.add(self._key(nr, nc))
            neg_lits = " ∧ ".join(f"¬W_{nr+1}_{nc+1}" for nr, nc in neighbors)
            assertions.append(f"¬Stench@({r+1},{c+1}) ⊢ {neg_lits}")
        else:
            if self.has_arrow:
                wump_disj = [f"W_{nr}_{nc}" for nr, nc in neighbors]
                self.kb.tell_clauses([wump_disj])
            assertions.append(f"Stench@({r+1},{c+1}): Wumpus nearby!")
            self._log("danger", f"Stench at ({r+1},{c+1}): Wumpus nearby!")

        # A cell is confirmed safe ONLY when BOTH pit-free AND wumpus-free are known
        self._known_no_pit.update(proven_no_pit)
        self._known_no_wump.update(proven_no_wump)
        for nk in self._known_no_pit & self._known_no_wump:
            self.confirmed_safe.add(nk)

        self.last_assertion = "  |  ".join(assertions)

    # ── Inference ────────────────────────────────────────────

    def infer_safe(self, r: int, c: int) -> bool:
        """
        Query KB: is cell (r,c) safe?
        Proves ¬P_r_c ∧ ¬W_r_c using Resolution Refutation.
        """
        q_pit  = f"~P_{r}_{c}"
        q_wump = f"~W_{r}_{c}"
        self.last_query = f"ASK(¬P_{r+1}_{c+1} ∧ ¬W_{r+1}_{c+1})"

        res_pit = self.kb.ask(q_pit)
        if res_pit["result"] != "SAFE":
            self._log("inference", f"❓ Cannot prove ({r+1},{c+1}) pit-free. Skipping.")
            return False

        res_wump = self.kb.ask(q_wump)
        safe = res_wump["result"] == "SAFE"

        if safe:
            k = self._key(r, c)
            self.confirmed_safe.add(k)
            self.kb.tell_fact(q_pit)
            self.kb.tell_fact(q_wump)
            self._log("safe",
                f"✅ Proved ({r+1},{c+1}) SAFE via Resolution "
                f"(total inferences: {self.kb.inference_count})."
            )
        else:
            self._log("inference", f"❓ Cannot prove ({r+1},{c+1}) safe. Treating as UNKNOWN.")

        return safe

    # ── Pathfinding ──────────────────────────────────────────

    def _bfs_step_toward(self, tr: int, tc: int) -> Optional[Tuple[int, int]]:
        """BFS through visited/confirmed-safe cells toward (tr,tc). Returns first step."""
        from collections import deque
        start = (self.row, self.col)
        goal  = (tr, tc)
        queue = deque([(start, [])])
        seen  = {start}

        while queue:
            (r, c), path = queue.popleft()
            if (r, c) == goal:
                return path[0] if path else goal

            for nr, nc in self.world.neighbors(r, c):
                nk = self._key(nr, nc)
                if (nr, nc) not in seen and (
                    self.visited.issuperset({nk}) or self.confirmed_safe.issuperset({nk})
                ):
                    seen.add((nr, nc))
                    queue.append(((nr, nc), path or [(nr, nc)]))

        return None

    def choose_next_move(self) -> Optional[Tuple[int, int]]:
        """
        Decision procedure:
          1. Prefer unvisited neighbours already confirmed safe.
          2. Try to prove safety of unknown neighbours via Resolution Refutation.
          3. BFS backtrack through visited/safe cells toward any unvisited safe cell.
          4. If gold collected and no safe path, declare mission complete.
        """
        neighbors = self.world.neighbors(self.row, self.col)
        unvisited_neighbors = [
            (nr, nc) for nr, nc in neighbors
            if self._key(nr, nc) not in self.visited
        ]

        # Priority 1: unvisited neighbours already confirmed safe
        safe_unvisited_nbrs = [
            (nr, nc) for nr, nc in unvisited_neighbors
            if self._key(nr, nc) in self.confirmed_safe
        ]
        if safe_unvisited_nbrs:
            return safe_unvisited_nbrs[0]

        # Priority 2: try to prove unknown neighbours safe via Resolution Refutation
        unknown_nbrs = [
            (nr, nc) for nr, nc in unvisited_neighbors
            if self._key(nr, nc) not in self.confirmed_safe
        ]
        for nr, nc in unknown_nbrs:
            if self.infer_safe(nr, nc):
                return (nr, nc)

        # Priority 3: BFS backtrack to any confirmed-safe unvisited cell
        # (it may not be adjacent but reachable through safe visited cells)
        unvisited_safe_anywhere = [
            k for k in self.confirmed_safe
            if k not in self.visited
        ]
        for k in unvisited_safe_anywhere:
            tr, tc = self._from_key(k)
            step = self._bfs_step_toward(tr, tc)
            if step:
                self._log("info", f"Backtracking toward unvisited safe cell ({tr+1},{tc+1}).")
                return step

        # Priority 4: no moves left
        if self.has_gold:
            # Navigate back to start (0,0 indexed = bottom-left)
            start_r, start_c = self.world.rows - 1, 0
            if self.row == start_r and self.col == start_c:
                self.won = True
                self._log("win", f"🎉 Mission complete! Gold retrieved. Final score: {self.score}")
                return None
            step = self._bfs_step_toward(start_r, start_c)
            if step:
                self._log("info", "Returning to start with gold.")
                return step

        self._log("info", "⚠ No safe moves available. Agent halted.")
        return None

    # ── Actions ──────────────────────────────────────────────

    def shoot_arrow(self) -> bool:
        """Shoot arrow in line-of-sight toward Wumpus."""
        if not self.has_arrow:
            self._log("info", "No arrow remaining.")
            return False

        self.has_arrow = False
        self.score += self.ARROW_COST

        if not self.world.wumpus_pos:
            self._log("info", "🏹 Arrow fired but Wumpus already dead.")
            return False

        wr, wc = self.world.wumpus_pos
        if wr == self.row or wc == self.col:
            self.world.wumpus_alive = False
            self.world.wumpus_pos   = None
            self.confirmed_wumpus.add(self._key(wr, wc))
            self.kb.tell_fact(f"~W_{wr}_{wc}")
            self.score += self.KILL_REWARD
            self._log("win", f"🏹 Arrow hit! Wumpus at ({wr+1},{wc+1}) is dead! +{self.KILL_REWARD} pts")
            return True

        self._log("info", "🏹 Arrow missed.")
        return False

    def step(self):
        """Execute one agent step."""
        if self.dead or self.won:
            return

        nxt = self.choose_next_move()
        if nxt is None:
            if self.has_gold:
                self.won = True
                self.score += self.KILL_REWARD
                self._log("win", f"🎉 Mission complete! Final score: {self.score}")
            else:
                self._log("info", "⚠ No safe moves found. Agent halted.")
            return

        self.row, self.col = nxt
        self._log("move", f"➡ Agent moves to ({self.row+1},{self.col+1})")
        self._visit()

    # ── Serialisation ────────────────────────────────────────

    def to_dict(self) -> Dict:
        """Full state snapshot for JSON API."""
        return {
            "row": self.row,
            "col": self.col,
            "has_gold": self.has_gold,
            "has_arrow": self.has_arrow,
            "score": self.score,
            "steps": self.steps,
            "dead": self.dead,
            "won": self.won,
            "visited": list(self.visited),
            "confirmed_safe": list(self.confirmed_safe),
            "confirmed_pit": list(self.confirmed_pit),
            "confirmed_wumpus": list(self.confirmed_wumpus),
            "last_percepts": self.last_percepts,
            "last_assertion": self.last_assertion,
            "last_query": self.last_query,
            "kb": {
                "inference_count": self.kb.inference_count,
                "clause_count": len(self.kb.clauses),
                "resolution_log": self.kb.resolution_log[-30:],
                "cnf_log": self.kb.cnf_log[:25],
            },
            "game_log": self.game_log[-60:],
            "world": {
                "rows": self.world.rows,
                "cols": self.world.cols,
                "wumpus_alive": self.world.wumpus_alive,
                "grid": [
                    [
                        {
                            "pit": self.world.grid[r][c]["pit"],
                            "wumpus": self.world.grid[r][c]["wumpus"],
                            "gold": self.world.grid[r][c]["gold"],
                            "breeze": self.world.grid[r][c]["breeze"],
                            "stench": self.world.grid[r][c]["stench"],
                        }
                        for c in range(self.world.cols)
                    ]
                    for r in range(self.world.rows)
                ],
            },
        }
