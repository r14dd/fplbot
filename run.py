#!/usr/bin/env python3
"""CLI for the FPL assistant.

    python3 run.py squad              build an optimal 15 from scratch
    python3 run.py week               full weekly report for your squad
    python3 run.py transfers          just the transfer table
    python3 run.py sync --entry 1234  pull your real squad from the FPL site
    python3 run.py freehit --gw 12    one-week Free Hit squad on your selling value
    python3 run.py chips              when to play Bench Boost and Free Hit
    python3 run.py refresh            force re-download of all data
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fplbot import api
from fplbot.model import Model, Player
from fplbot.optimize import BUDGET, best_xi, pick_squad, suggest_pairs, suggest_transfers, week_score
from fplbot.report import build as build_report
from fplbot.card import card, render
from fplbot import rank as rk

ROOT = Path(__file__).resolve().parent
SQUAD_FILE = ROOT / "my_squad.json"
REPORTS = ROOT / "reports"


def load_model(force: bool = False) -> Model:
    model = Model(api.bootstrap(force), api.fixtures(force))
    if model.data_wiped:
        raise SystemExit(
            "the FPL API currently reports zero minutes for every player.\n"
            "  This happens in the short window where last season's totals have been\n"
            "  cleared but no match of the new season has finished yet. There is no\n"
            "  data to project from, so any squad produced now would be meaningless.\n"
            "  Re-run once the first fixtures have been played."
        )
    return model


def resolve(model: Model, token: str) -> Player:
    """Find a player by 'Name' or the unambiguous 'Name@CLUB' form."""
    token = str(token).strip()
    if token.isdigit():
        hit = [p for p in model.players if p.id == int(token)]
        if hit:
            return hit[0]
        raise SystemExit(f"no player with id {token}")

    club = None
    if "@" in token:
        token, club = (x.strip() for x in token.split("@", 1))

    hits = [p for p in model.players if p.name.lower() == token.lower()]
    if club:
        hits = [p for p in hits if p.team_short.lower() == club.lower()]
    if not hits:
        near = [p for p in model.players if token.lower() in p.name.lower()][:6]
        hint = ", ".join(f"{p.name}@{p.team_short}" for p in near)
        raise SystemExit(f"no player matched {token!r}." + (f" Did you mean: {hint}" if hint else ""))
    if len(hits) > 1:
        opts = ", ".join(f"{p.name}@{p.team_short} ({p.pos_name} £{p.price})" for p in hits)
        raise SystemExit(f"{token!r} is ambiguous — use one of: {opts}")
    return hits[0]


def horizon_gws(model: Model, n: int, start: int | None = None) -> list[int]:
    start = start or model.next_gw
    if start is None:
        raise SystemExit("season is over — no upcoming gameweek")
    return [g for g in range(start, min(start + n, 39))]


def load_squad(model: Model) -> tuple[list[Player], float, int, dict]:
    if not SQUAD_FILE.exists():
        raise SystemExit(
            f"no squad saved yet. Run 'python3 run.py squad --save' to create one, "
            f"or 'python3 run.py sync --entry <id>' once you have a team."
        )
    d = json.loads(SQUAD_FILE.read_text())
    players = []
    for tok in d["players"]:
        try:
            players.append(resolve(model, tok))
        except SystemExit as exc:
            # 'players' is hand-editable, so player_ids can drift out of step
            # with it — falling back to an id by position could silently load
            # somebody else's squad. Fail loudly and name the bad entry.
            raise SystemExit(
                f"{exc}\n  ^ this came from the 'players' list in my_squad.json. "
                f"If they changed club, fix that entry (use Name@CLUB)."
            )
    return players, float(d.get("bank", 0)), int(d.get("free_transfers", 1)), d.get("sell_prices", {})


def save_squad(squad: list[Player], bank: float, ft: int, sell: dict | None = None,
               entry: int | None = None) -> None:
    SQUAD_FILE.write_text(
        json.dumps(
            {
                "_comment": "Edit 'players' freely — it is the source of truth. "
                            "Use Name@CLUB if a name is ambiguous. 'player_ids' is "
                            "informational only and is not read back.",
                "entry": entry,
                "bank": round(bank, 1),
                "free_transfers": ft,
                "players": [f"{p.name}@{p.team_short}" for p in squad],
                "player_ids": [p.id for p in squad],
                "sell_prices": sell or {},
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print(f"  saved -> {SQUAD_FILE}")


def free_transfers(history: dict) -> int:
    """Free transfers for the next deadline, walked from the entry's history.

    One is added per gameweek up to 5; a Wildcard or Free Hit week neither
    spends nor adds any.
    """
    chips = {c["event"]: c["name"] for c in history["chips"]}
    ft = 1
    for r in history["current"][1:]:
        if chips.get(r["event"]) not in ("wildcard", "freehit"):
            ft = min(5, max(ft - r["event_transfers"], 0) + 1)
    return ft


def selling_prices(model: Model, entry: int, history: dict, ids: list[int]) -> dict[str, float]:
    """Purchase price plus half of any rise (in 0.1 steps, rounded down); a fall is
    passed on in full. Purchase price is the latest buy outside a Free Hit week,
    whose moves revert, or the GW1 price for a player held since the start."""
    fh = {c["event"] for c in history["chips"] if c["name"] == "freehit"}
    bought = {}
    for t in sorted(api.get(f"entry/{entry}/transfers/", force=True), key=lambda t: t["time"]):
        if t["event"] not in fh:
            bought[t["element_in"]] = t["element_in_cost"]
    by_id = model.by_id()
    out = {}
    for pid in ids:
        now = round(by_id[pid].price * 10)
        hist = api.element_summary(pid)["history"] if pid not in bought else []
        buy = bought[pid] if pid in bought else hist[0]["value"] if hist else now
        out[str(pid)] = (now if now <= buy else buy + (now - buy) // 2) / 10
    return out


def show_squad(model: Model, squad: list[Player], gws: list[int], bank: float | None = None) -> None:
    nxt = week_score(model, gws)
    lu = best_xi(squad, nxt)
    cost = sum(p.price for p in squad)
    print(f"\n  GW{gws[0]} XI ({lu.formation}) — {lu.points:.1f} xP "
          f"(run GW{gws[0]}-{gws[-1]} in last column)")
    order = {1: 0, 2: 1, 3: 2, 4: 3}
    for p in sorted(lu.xi, key=lambda x: (order[x.pos], -nxt(x))):
        star = " (C)" if p.id == lu.captain.id else " (V)" if p.id == lu.vice.id else ""
        print(f"    {p.pos_name}  {p.name+star:<20} {p.team_short:<4} "
              f"£{p.price:<5.1f} {nxt(p):5.1f} xP  {model.horizon(p, gws):5.1f} run")
    print("  Bench:", ", ".join(f"{p.name} (£{p.price:.1f})" for p in lu.bench))
    print(f"  Cost £{cost:.1f}m | ITB £{BUDGET - cost if bank is None else bank:.1f}m")


def cmd_squad(args) -> None:
    if args.save and args.start:
        raise SystemExit("--save with --start would replace your real squad with a future plan; drop one")
    model = load_model(args.refresh)
    gws = horizon_gws(model, args.horizon, args.start)
    model.project(gws)
    locked = [resolve(model, t) for t in (args.lock or [])]
    excluded = {resolve(model, t).id for t in (args.exclude or [])}
    print(f"  optimising over GW{gws[0]}-{gws[-1]}, budget £{args.budget:.1f}m ...")
    squad = pick_squad(model, gws, budget=args.budget, exclude=excluded, locked=locked)
    show_squad(model, squad, gws)
    if args.save:
        save_squad(squad, args.budget - sum(p.price for p in squad), 1)


def cmd_week(args) -> None:
    model = load_model(args.refresh)
    gws = horizon_gws(model, args.horizon)
    model.project(gws)
    squad = bank = ft = sell = None
    if SQUAD_FILE.exists():
        squad, bank, ft, sell = load_squad(model)
        sell = {int(k): float(v) for k, v in (sell or {}).items()}
    md = build_report(model, gws, squad, bank or 0.0, 1 if ft is None else ft, sell, args.tc)
    if model.finished_gws >= 5:
        import backtest
        body, sep, foot = md.rpartition("\n---\n")
        md = body + "\n" + "\n".join(backtest.track_record(model.finished_gws)) + sep + foot
    if args.stdout:
        print(md)
        return
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / f"GW{gws[0]:02d}.md"
    out.write_text(md)
    print(f"  report written -> {out}")


def cmd_transfers(args) -> None:
    model = load_model(args.refresh)
    gws = horizon_gws(model, args.horizon)
    model.project(gws)
    squad, bank, ft, sell = load_squad(model)
    sell = {int(k): float(v) for k, v in (sell or {}).items()}
    moves = suggest_transfers(model, squad, gws, bank, ft, sell, top_n=args.top)
    print(f"\n  bank £{bank:.1f}m, {ft} free transfer(s), GW{gws[0]}-{gws[-1]}\n")
    for m in moves:
        print(f"    OUT {m['out'].name:<18} -> IN {m['in'].name:<18} "
              f"({m['in'].team_short}, £{m['in'].price:.1f})  "
              f"{m['gain']:+.2f} xP  net {m['net']:+.2f}   ITB £{m['bank_after']:.1f}m")
    pairs = suggest_pairs(model, squad, gws, bank, ft, sell)
    if pairs:
        hits = max(0, 2 - ft) * 4
        print(f"\n  Paired moves (one sale funds the other buy; net includes a -{hits} hit):\n")
        for m in pairs:
            (o1, o2), (a, b) = m["out"], m["in"]
            print(f"    SELL {o1.name} + {o2.name}  BUY {a.name} ({a.team_short}, £{a.price:.1f})"
                  f" + {b.name} ({b.team_short}, £{b.price:.1f})  {m['gain']:+.2f} xP"
                  f"  net {m['net']:+.2f}   ITB £{m['bank_after']:.1f}m")
    best = max((m["net"] for m in moves + pairs), default=None)
    if best is not None and best < 1.0:
        print("\n  Best move nets < 1 xP after the 4-point hit — don't transfer." if ft == 0 else
              "\n  Best move gains < 1 xP, but you are at the 5-transfer cap: rolling wastes one." if ft >= 5 else
              "\n  Best move gains < 1 xP — rolling the transfer is likely better.")


def cmd_sync(args) -> None:
    model = load_model(args.refresh)
    if model.started_gw is None:
        raise SystemExit(
            "sync needs a gameweek that has already started.\n"
            "  The public API only exposes your picks once a gameweek is under way;\n"
            "  before the GW1 deadline that data sits behind a login, so there is\n"
            "  genuinely nothing to pull yet — this is not a bad entry id.\n\n"
            "  Until GW1 kicks off, put your team in by hand: edit the 'players'\n"
            "  list in my_squad.json (use Name@CLUB if a name is ambiguous), then\n"
            "  run 'python3 run.py week'. Come back to sync once GW1 has started."
        )
    gw = model.started_gw
    history = api.entry_history(args.entry, force=True)
    # A live Free Hit squad reverts after the week: save the squad it reverts to.
    fh_live = any(c["event"] == gw and c["name"] == "freehit" for c in history["chips"])
    src = gw - 1 if fh_live else gw
    try:
        picks = api.entry_picks(args.entry, src, force=True)
    except Exception as exc:
        raise SystemExit(f"could not read entry {args.entry} for GW{src}: {exc}")
    if fh_live:
        print(f"  Free Hit is live in GW{gw}; saving the GW{src} squad it reverts to")
    ids = [p["element"] for p in picks["picks"]]
    squad = [resolve(model, str(i)) for i in ids]
    bank = picks.get("entry_history", {}).get("bank", 0) / 10
    # the public picks carry no selling_price, so rebuild it from the transfer record
    sell = selling_prices(model, args.entry, history, ids)
    # transfers already made for the coming deadline are not in the history yet
    pending = sum(t["event"] > gw for t in api.get(f"entry/{args.entry}/transfers/"))
    ft = max(free_transfers(history) - pending, 0)
    # the public API hides moves made for the coming deadline; --made applies them
    for move in args.made or []:
        out_tok, _, in_tok = move.partition("=")
        out_p, in_p = resolve(model, out_tok), resolve(model, in_tok)
        if out_p not in squad or in_p in squad:
            raise SystemExit(f"--made {move!r}: {out_p.name} must be in the squad and {in_p.name} not")
        squad[squad.index(out_p)] = in_p
        bank += sell.pop(str(out_p.id)) - in_p.price
        sell[str(in_p.id)] = in_p.price
        ft = max(ft - 1, 0)
        print(f"  applied {out_p.name} -> {in_p.name}")
    save_squad(squad, bank, ft, sell, args.entry)
    gws = horizon_gws(model, args.horizon)
    model.project(gws)
    show_squad(model, squad, gws, bank)
    print(f"  Free transfers: {ft} | selling value £{sum(sell.values()) + bank:.1f}m incl. bank")


def cmd_compare(args) -> None:
    model = load_model(args.refresh)
    start = args.start or model.next_gw
    near = (start, start + args.horizon - 1)
    far = (start, args.until)
    model.project(list(range(start, args.until + 1)))
    cards = [card(model, resolve(model, t), near, far) for t in args.players]
    print()
    print(render(cards, near, far))


def cmd_rank(args) -> None:
    model = load_model(args.refresh)
    gw = args.gw or model.next_gw
    gws = list(range(gw, min(gw + args.horizon, 39)))  # the run only breaks lineup ties
    model.project(gws)
    cur = model.started_gw
    k = rk.dispersion(list(range(1, model.finished_gws + 1)))
    mgrs = []
    for r in rk.standings(args.league):
        picks = rk.rival_picks(r["entry"], cur)
        mgrs.append({**r, "picks": picks})
    me = next(m for m in mgrs if m["entry"] == args.entry)
    by_id = model.by_id()
    # The saved squad belongs to the entry that synced it; never graft it onto a rival.
    # A file with no entry (hand-made, or 'squad --save') is taken to be yours.
    mine = SQUAD_FILE.exists() and json.loads(SQUAD_FILE.read_text()).get("entry") in (None, args.entry)
    if mine:
        # Rivals stay frozen on last week's XI; you are simulated on the best XI
        # from the saved squad, keeping last week's captain if he still starts.
        lu = best_xi(load_squad(model)[0], week_score(model, gws))
        old_cap = next((p for p, mu in me["picks"] if mu > 1), None)
        cap = old_cap if any(p.id == old_cap for p in lu.xi) else lu.captain.id
        me["picks"] = [(p.id, 2 if p.id == cap else 1) for p in lu.xi]
    ranks, means = rk.simulate(model, gw, mgrs, args.sims, k)
    if args.tc:
        base = ranks[mgrs.index(me)][1] / args.sims
        me["picks"] = [(p, 3 if mu == 2 else mu) for p, mu in me["picks"]]
        ranks, means = rk.simulate(model, gw, mgrs, args.sims, k)
        print(f"  Triple Captain on: P(1st) {base:.1%} -> {ranks[mgrs.index(me)][1]/args.sims:.1%}")
    print(f"  GW{gw}, {args.sims} sims, dispersion {k:.2f}; rivals frozen on GW{cur} squads"
          + (f", {me['name']} on the saved squad's best XI" if mine else ""))
    print("  not modelled: team correlation, rival chips/transfers, autosubs")
    print(f"  {'manager':<22}{'total':>6}{'xGW':>7}{'P(1st)':>8}{'P(top2)':>9}")
    for i, m in sorted(enumerate(mgrs), key=lambda t: -ranks[t[0]][1]):
        n = args.sims
        print(f"  {m['name']:<22}{m['total']:>6}{means[i]:>7.1f}"
              f"{ranks[i][1]/n:>8.1%}{(ranks[i][1]+ranks[i][2])/n:>9.1%}")
    xi = sorted(me["picks"], key=lambda t: -by_id[t[0]].xpts_by_gw.get(gw, 0))[:5]
    print(f"\n  {me['name']} captain readout (P(1st)):")
    mi = mgrs.index(me)
    for pid, _ in xi:
        alt = [{**m, "picks": [(p, (2 if p == pid else 1) if m is me else mu) for p, mu in m["picks"]]}
               if m is me else m for m in mgrs]
        rr, _m = rk.simulate(model, gw, alt, args.sims, k)
        print(f"    {by_id[pid].name:<14}{by_id[pid].xpts_by_gw.get(gw,0):>5.1f} xP  {rr[mi][1]/args.sims:>6.1%}")


def cmd_freehit(args) -> None:
    model = load_model(args.refresh)
    gw = args.gw or horizon_gws(model, 1)[0]
    model.project([gw])
    squad, bank, _, sell = load_squad(model)
    budget = round(bank + sum(float(sell.get(str(p.id), p.price)) for p in squad), 1)
    priced = "selling value" if sell else "CURRENT prices (no sell_prices saved — sync first)"
    print(f"  Free Hit GW{gw}: budget £{budget:.1f}m = {priced} + bank")
    fh = pick_squad(model, [gw], budget=budget)
    show_squad(model, fh, [gw], budget - sum(p.price for p in fh))
    keep = {p.id for p in squad} & {p.id for p in fh}
    print(f"  Kept from your squad: {len(keep)}/15. The squad reverts after GW{gw}.")


def cmd_chips(args) -> None:
    """Which gameweek to play Bench Boost and Free Hit, on the squad in my_squad.json."""
    model = load_model(args.refresh)
    gws = list(range(horizon_gws(model, 1)[0], args.until + 1))
    if not gws:
        raise SystemExit(f"no gameweeks left up to GW{args.until}")
    model.project(gws)
    squad, bank, ft, sell = load_squad(model)
    entry = json.loads(SQUAD_FILE.read_text()).get("entry")
    used = {c["name"] for c in api.entry_history(entry)["chips"] if c["event"] <= args.until} if entry else set()
    budget = round(bank + sum(float(sell.get(str(p.id), p.price)) for p in squad), 1)

    def total(xi, sc):  # XI points plus the captain's second share
        pts = [sc(p) for p in xi]
        return sum(pts) + max(pts)

    rows = {}
    for gw in gws:
        sc = lambda p, g=gw: p.xpts_by_gw.get(g, 0.0)
        lu = best_xi(squad, sc)
        keep = {p.id for p in lu.xi}
        cur = total(lu.xi, sc)
        fh = total(best_xi(pick_squad(model, [gw], budget=budget), sc).xi, sc)
        rows[gw] = (cur, sum(sc(p) for p in squad if p.id not in keep), fh - cur)
    # The coming gameweek can also be fixed with the free transfer, so the chip
    # only earns what it adds beyond the best one.
    moves = suggest_transfers(model, squad, gws[:1], bank, ft, {int(k): float(v) for k, v in sell.items()}, top_n=1)
    free = max((m["net"] for m in moves), default=0.0) if ft else 0.0
    cur, bench, gain = rows[gws[0]]
    rows[gws[0]] = (cur, bench, gain - max(free, 0.0))
    special = model.blanks_and_doubles(gws)

    print(f"  Chip plan GW{gws[0]}-GW{gws[-1]} on your saved squad (sync --made first if a transfer is pending)")
    print(f"  {'GW':<4}{'XI+C xP':>8}{'bench xP':>10}{'FH gain':>9}  blank/double"
          f"   (GW{gws[0]} FH gain is net of your best free transfer, {free:+.1f})")
    for gw, (cur, bench, gain) in rows.items():
        sp = special.get(gw)
        note = f"blank {sp['blank']} double {sp['double']}" if sp else ""
        print(f"  {gw:<4}{cur:>8.1f}{bench:>10.1f}{gain:>+9.1f}  {note}")

    bb = None if "bboost" in used else max(rows, key=lambda g: rows[g][1])
    print("  Bench Boost: " + (f"GW{bb} ({rows[bb][1]:.1f} bench xP)" if bb else "already used"))
    # A Free Hit is held for a blank or double; without one it waits for the last week.
    held = args.until if args.until != bb else args.until - 1
    spots = [g for g in rows if g != bb and g in special]
    if "freehit" in used:
        print("  Free Hit:    already used")
    elif spots:
        fh = max(spots, key=lambda g: rows[g][2])
        print(f"  Free Hit:    GW{fh} ({rows[fh][2]:+.1f} xP over your squad, blank/double week)")
    else:
        print(f"  Free Hit:    hold for a blank or double; if none appears, play it in GW{held}")
    print("  Plans use today's fixtures and flags; rerun after each gameweek and when doubles are announced.")


def cmd_refresh(args) -> None:
    api.bootstrap(force=True)
    api.fixtures(force=True)
    print("  refreshed bootstrap + fixtures")


def main() -> None:
    # Shared flags, attached to every subcommand so they can appear either
    # before or after the command name.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--horizon", type=int, default=5,
                        help="gameweeks to plan over (default 5)")
    common.add_argument("--refresh", action="store_true", help="force re-download")

    ap = argparse.ArgumentParser(description="Personal FPL assistant", parents=[common])
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("squad", parents=[common],
                       help="build an optimal squad from scratch")
    s.add_argument("--budget", type=float, default=BUDGET)
    s.add_argument("--start", type=int, help="first GW to plan from (default: next), e.g. 20 for the wildcard")
    s.add_argument("--save", action="store_true")
    s.add_argument("--lock", nargs="*", help="players that must be included")
    s.add_argument("--exclude", nargs="*", help="players to avoid")
    s.set_defaults(func=cmd_squad)

    s = sub.add_parser("week", parents=[common], help="write the weekly report")
    s.add_argument("--stdout", action="store_true")
    s.add_argument("--tc", action="store_true", help="triple your captain")
    s.set_defaults(func=cmd_week)

    s = sub.add_parser("transfers", parents=[common], help="rank transfer options")
    s.add_argument("--top", type=int, default=10)
    s.set_defaults(func=cmd_transfers)

    s = sub.add_parser("sync", parents=[common], help="pull your squad from the FPL site")
    s.add_argument("--entry", type=int, required=True)
    s.add_argument("--made", nargs="+", metavar="OUT=IN",
                   help="transfers already made for the coming deadline, e.g. Tarkowski='Van Hecke'")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("compare", parents=[common],
                       help="side-by-side factor cards for players (Name or Name@CLUB)")
    s.add_argument("players", nargs="+")
    s.add_argument("--start", type=int, help="first GW to evaluate from (default: next)")
    s.add_argument("--until", type=int, default=19,
                   help="last GW of the long horizon (default 19, chip reset)")
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("rank", parents=[common], help="mini-league rank simulation")
    s.add_argument("--gw", type=int)
    s.add_argument("--sims", type=int, default=10000)
    s.add_argument("--league", type=int, default=1116741)
    s.add_argument("--entry", type=int, default=6412208)
    s.add_argument("--tc", action="store_true", help="triple your captain")
    s.set_defaults(func=cmd_rank)

    s = sub.add_parser("freehit", parents=[common],
                       help="best one-week squad for a Free Hit, on your selling value")
    s.add_argument("--gw", type=int, help="gameweek to play it in (default: next)")
    s.set_defaults(func=cmd_freehit)

    s = sub.add_parser("chips", parents=[common], help="when to play Bench Boost and Free Hit")
    s.add_argument("--until", type=int, default=19, help="last GW before the chips expire (default 19)")
    s.set_defaults(func=cmd_chips)

    s = sub.add_parser("refresh", parents=[common], help="force re-download of all data")
    s.set_defaults(func=cmd_refresh)

    args = ap.parse_args()
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
