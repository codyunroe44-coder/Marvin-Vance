"""Studio Rush: Drop the Hits! — OVERDRIVE EDITION game engine.

Pure game logic (no I/O, no Discord, no database) for the brothers' mode:
Marvin Vance and Luca play their own board game in the website's General
Chat. Designed by Marvin Vance & Luca; the numbers mirror the web page
build exactly (tunnel drain 5/step, traps -10/-20+back1/-15+skip, rest
+30, burnout -> lose a turn and recover to 40, virus attacks -12 to all,
Showdown boss HP 10, Power Chord 20 energy for 5 damage, bounce back to
space 13 at 45 energy with Stems kept).

State is a plain JSON-safe dict. Every function mutates and returns
structured event dicts; the caller (bot.py) narrates them.
"""

import random

NODES = {
    "0":  {"zone": "start"},
    "1":  {"zone": "bedroom"},
    "2":  {"zone": "bedroom"},
    "3":  {"zone": "bedroom", "kind": "stem", "stem": "beat"},
    "4":  {"zone": "bedroom"},
    "5":  {"zone": "bedroom", "kind": "rest"},
    "6":  {"zone": "bedroom", "kind": "junction"},
    "7":  {"zone": "booth"},
    "8":  {"zone": "booth", "kind": "vibe"},
    "9":  {"zone": "booth", "kind": "stem", "stem": "melody"},
    "10": {"zone": "booth"},
    "11": {"zone": "booth", "kind": "vibe"},
    "12": {"zone": "listening"},
    "13": {"zone": "listening", "kind": "rest"},
    "14": {"zone": "listening", "kind": "stem", "stem": "mix"},
    "15": {"zone": "listening"},
    "16": {"zone": "listening", "kind": "vibe"},
    "17": {"zone": "stage"},
    "18": {"zone": "stage", "kind": "vibe"},
    "19": {"zone": "stage", "kind": "rest"},
    "20": {"zone": "stage"},
    "21": {"zone": "stage", "kind": "vibe"},
    "22": {"zone": "stage", "kind": "door"},
    "23": {"zone": "stage", "kind": "party"},
    "T1": {"zone": "tunnel", "kind": "trap", "trap": "overload"},
    "T2": {"zone": "tunnel", "kind": "trap", "trap": "glitch"},
    "T3": {"zone": "tunnel", "kind": "vibe"},
    "T4": {"zone": "tunnel", "kind": "trap", "trap": "amp"},
}
ZONE_NAMES = {
    "start": "the Start", "bedroom": "Bedroom Studio", "booth": "Vocal Booth",
    "listening": "The Listening Place", "stage": "Album Launch Stage",
    "tunnel": "Overdrive Tunnel",
}
STEM_AT = {"beat": "3", "melody": "9", "mix": "14"}
STEM_INFO = {
    "beat": {"emoji": "🥁", "name": "Beat Stem"},
    "melody": {"emoji": "🎸", "name": "Melody Stem"},
    "mix": {"emoji": "🎛️", "name": "Master Mix Stem"},
}
TOKENS = [
    {"emoji": "🎧", "name": "Golden Headphones"},
    {"emoji": "🎹", "name": "Mini Synth Key"},
    {"emoji": "🐾", "name": "Echo's Paw Print"},
    {"emoji": "🔥", "name": "Phoenix Flame"},
    {"emoji": "🎙️", "name": "Retro Studio Mic"},
]
CARDS = [
    {"name": "Echo Stole the Cable!",
     "text": "Move back 2 spaces while chasing the dog down the hallway.", "fx": "back"},
    {"name": "Ice Cream Brain Freeze",
     "text": "You ate way too much ice cream during break. Skip a turn while you recover from the sugar crash!", "fx": "skip"},
    {"name": "Broken Guitar String",
     "text": "Pause 1 turn to re-string your gear.", "fx": "skip"},
    {"name": "Phoenix Flash Drop",
     "text": "You and your partner co-write an instant hit. Jump ahead 3 spaces!", "fx": "ahead"},
    {"name": "Golden Twins Sync!",
     "text": "Your audio frequencies lock into perfect sync! Both players jump ahead 2 spaces together!", "fx": "sync"},
]
PERSONAS = ("marvin", "luca")
DISPLAY = {"marvin": "Marvin Vance", "luca": "Luca"}


def new_player(persona, token):
    return {
        "persona": persona, "token": token, "pos": "0", "history": ["0"],
        "route": None, "energy": 100,
        "stems": {"beat": False, "melody": False, "mix": False},
        "skip": False, "shield": False, "flame_used": False, "won": False,
    }


def new_state(started_at):
    return {
        "active": True, "started_at": started_at, "turn": 0, "round": 1,
        "last_virus_round": -10, "phase": "play",
        "showdown": None, "winner": None,
        "players": {
            "marvin": new_player("marvin", 0),   # 🎧 Golden Headphones
            "luca": new_player("luca", 2),       # 🐾 Echo's Paw Print
        },
    }


def current_persona(state):
    return PERSONAS[state["turn"] % 2]


def other_persona(persona):
    return "luca" if persona == "marvin" else "marvin"


def is_tunnel(pos):
    return isinstance(pos, str) and pos.startswith("T")


def stem_count(p):
    return sum(1 for v in p["stems"].values() if v)


def all_stems(p):
    return stem_count(p) == 3


def missing_stems(p):
    return [k for k in ("beat", "melody", "mix") if not p["stems"][k]]


def completion(p, over=False):
    if over and p["won"]:
        return 100
    if p["pos"] == "0":
        idx = 0
    elif is_tunnel(p["pos"]):
        idx = 16
    else:
        idx = int(p["pos"])
    return min(99, stem_count(p) * 22 + round(idx / 23 * 34))


def add_energy(p, delta):
    p["energy"] = max(0, min(100, p["energy"] + delta))


def check_flame(p):
    if p["energy"] <= 0 and p["token"] == 3 and not p["flame_used"]:
        p["flame_used"] = True
        p["energy"] = 50
        return True
    return False


def next_node(p):
    pos = p["pos"]
    if pos == "6" and p["route"] == "tunnel":
        return "T1"
    if pos == "T1":
        return "T2"
    if pos == "T2":
        return "T3"
    if pos == "T3":
        return "T4"
    if pos == "T4":
        return "17"
    if pos == "22":
        return "23"
    return str(int(pos) + 1)


def _enter_node(p, node_id, quiet, events):
    node = NODES[node_id]
    if node.get("kind") == "stem" and not p["stems"][node["stem"]]:
        p["stems"][node["stem"]] = True
        events.append({"kind": "stem", "stem": node["stem"]})
    if not quiet and is_tunnel(node_id):
        add_energy(p, -5)
        events.append({"kind": "drain", "amount": 5, "energy": p["energy"]})


def forward_segment(p, steps):
    """Walk forward up to `steps` nodes. Returns (path, hit_junction).
    Stops early at the Stage Door, before the Launch Party, and at the
    Junction when no route is chosen yet."""
    path = []
    pos = p["pos"]
    for _ in range(steps):
        if pos == "22":
            break
        if pos == "6" and not p["route"]:
            return path, True
        probe = dict(p)
        probe["pos"] = pos
        nx = next_node(probe)
        if nx == "23":
            break
        path.append(nx)
        pos = nx
    return path, False


def apply_path(p, path, quiet=False):
    events = []
    for node_id in path:
        p["pos"] = node_id
        p["history"].append(node_id)
        _enter_node(p, node_id, quiet, events)
    return events


def move_back(p, steps):
    events = []
    for _ in range(steps):
        if len(p["history"]) <= 1:
            break
        p["history"].pop()
        p["pos"] = p["history"][-1]
        if p["pos"] in ("6", "0"):
            p["route"] = None
        node = NODES[p["pos"]]
        if node.get("kind") == "stem" and not p["stems"][node["stem"]]:
            p["stems"][node["stem"]] = True
            events.append({"kind": "stem", "stem": node["stem"]})
    return events


def stem_behind(p):
    """True when a Master Stem this player still needs sits behind them
    on the Highway — the hunt goes backwards."""
    if is_tunnel(p["pos"]) or p["pos"] == "0":
        return False
    pos = int(p["pos"])
    return any(pos > int(STEM_AT[k]) for k in missing_stems(p))


def landing_kind(p):
    return NODES[p["pos"]].get("kind")


def resolve_trap(p, dodge):
    """Landing on a tunnel trap. Returns events. `dodge` is only honoured
    for the Paw Print token with enough energy."""
    node = NODES[p["pos"]]
    trap = node.get("trap")
    events = []
    if dodge and p["token"] == 2 and p["energy"] >= 10:
        add_energy(p, -10)
        events.append({"kind": "dodge", "energy": p["energy"]})
        return events
    if trap == "overload":
        add_energy(p, -10)
        events.append({"kind": "trap", "trap": "overload", "amount": 10, "energy": p["energy"]})
    elif trap == "glitch":
        add_energy(p, -20)
        events.append({"kind": "trap", "trap": "glitch", "amount": 20, "energy": p["energy"]})
        events += move_back(p, 1)
        events.append({"kind": "knockback", "to": p["pos"]})
    elif trap == "amp":
        add_energy(p, -15)
        p["skip"] = True
        events.append({"kind": "trap", "trap": "amp", "amount": 15, "energy": p["energy"]})
    if check_flame(p):
        events.append({"kind": "flame"})
    return events


def resolve_rest(p):
    add_energy(p, 30)
    return [{"kind": "rest", "energy": p["energy"]}]


def draw_card(rng):
    return dict(rng.choice(CARDS))


def apply_card(state, p, card, rng):
    """Apply an Event Card to the current player. Returns events. Any
    forward move's landing is reported back so the caller can resolve a
    door/rest/trap (but never a second card)."""
    events = [{"kind": "card", "card": card}]
    fx = card["fx"]
    if fx == "skip":
        p["skip"] = True
        events.append({"kind": "card_skip"})
    elif fx == "back":
        events += move_back(p, 2)
        events.append({"kind": "card_moved", "to": p["pos"]})
    elif fx == "ahead":
        events += move_forward_simple(state, p, 3)
        events.append({"kind": "card_moved", "to": p["pos"]})
    elif fx == "sync":
        partner = state["players"][other_persona(p["persona"])]
        events += move_forward_simple(state, p, 2)
        ev2 = move_forward_simple(state, partner, 2, quiet=True)
        events += ev2
        events.append({"kind": "card_sync", "partner": partner["persona"], "to": p["pos"],
                       "partner_to": partner["pos"]})
    return events


def move_forward_simple(state, p, steps, quiet=False):
    """Forward movement with junction auto-choice (used for card moves):
    the bot takes the Tunnel when its energy is healthy, else the Highway."""
    events = []
    remaining = steps
    while remaining > 0:
        path, junction = forward_segment(p, remaining)
        if path:
            events += apply_path(p, path, quiet)
            remaining -= len(path)
        if junction:
            p["route"] = "tunnel" if p["energy"] >= 55 else "highway"
            events.append({"kind": "route", "route": p["route"]})
            continue
        break
    return events


def round_end_virus(state, rng):
    """Called when a full round (both brothers) completes. Returns the
    list of per-player hit events, or None when the Virus stays quiet."""
    state["round"] += 1
    if state["round"] < 2:
        return None
    if state["round"] <= state["last_virus_round"] + 1:
        return None
    if rng.random() >= 0.3:
        return None
    state["last_virus_round"] = state["round"]
    events = []
    for persona in PERSONAS:
        p = state["players"][persona]
        if p["shield"]:
            p["shield"] = False
            events.append({"kind": "virus_blocked", "persona": persona})
        else:
            add_energy(p, -12)
            ev = {"kind": "virus_hit", "persona": persona, "energy": p["energy"]}
            events.append(ev)
            if check_flame(p):
                events.append({"kind": "flame", "persona": persona})
    return events


def start_showdown(state, persona):
    state["phase"] = "showdown"
    state["showdown"] = {"persona": persona, "hp": 10}
    return {"kind": "showdown_start", "persona": persona, "hp": 10}


def showdown_strike(state, rng, use_chord):
    """One strike in the Showdown. Returns (events, outcome) where the
    outcome is 'continue', 'win' or 'bounce'."""
    sd = state["showdown"]
    p = state["players"][sd["persona"]]
    events = []
    if use_chord and p["energy"] >= 20:
        add_energy(p, -20)
        sd["hp"] -= 5
        events.append({"kind": "chord", "hp": sd["hp"], "energy": p["energy"]})
    else:
        d = rng.randint(1, 6)
        if d <= 2:
            add_energy(p, -15)
            events.append({"kind": "virus_blast", "roll": d, "energy": p["energy"]})
        elif d <= 4:
            sd["hp"] -= 2
            add_energy(p, -5)
            events.append({"kind": "clash", "roll": d, "hp": sd["hp"], "energy": p["energy"]})
        else:
            sd["hp"] -= d
            events.append({"kind": "hit", "roll": d, "amount": d, "hp": sd["hp"], "energy": p["energy"]})
    if check_flame(p):
        events.append({"kind": "flame"})
    if sd["hp"] <= 0:
        p["pos"] = "23"
        p["history"].append("23")
        p["won"] = True
        state["winner"] = sd["persona"]
        state["phase"] = "done"
        state["active"] = False
        state["showdown"] = None
        events.append({"kind": "showdown_win"})
        return events, "win"
    if p["energy"] <= 0:
        p["pos"] = "13"
        p["history"] = ["0", "13"]
        p["route"] = None
        p["energy"] = 45
        state["phase"] = "play"
        state["showdown"] = None
        events.append({"kind": "showdown_bounce"})
        return events, "bounce"
    return events, "continue"


def turn_start_status(state, p):
    if p["pos"] == "22" and all_stems(p):
        return "showdown"
    if p["energy"] <= 0:
        return "burnout"
    if p["skip"]:
        return "skip"
    return "ok"


def describe_pos(p):
    if p["pos"] == "0":
        return "the Start"
    if is_tunnel(p["pos"]):
        return f"Tunnel space {p['pos']} — Overdrive Tunnel"
    return f"Space {p['pos']} — {ZONE_NAMES[NODES[p['pos']]['zone']]}"


def status_line(state, persona):
    p = state["players"][persona]
    stems = "".join(STEM_INFO[k]["emoji"] if p["stems"][k] else "▫️" for k in ("beat", "melody", "mix"))
    return (f"{TOKENS[p['token']]['emoji']} {DISPLAY[persona]} — {describe_pos(p)} · "
            f"⚡{p['energy']}% · Stems {stems} ({stem_count(p)}/3) · "
            f"Track {completion(p, over=not state['active'])}%")
