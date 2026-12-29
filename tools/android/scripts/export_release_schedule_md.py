#!/usr/bin/env python3
"""Generate out/site_data/RELEASE_SCHEDULE.md from hero_releases.json (replaces the hand-written overview).

Faction = first digit of the game id (hero_detail `race` matches it for all heroes):
1 Spades, 2 Diamonds, 3 Clubs, 4 Hearts, 5 Starglint (Celestials).

Usage: python3 -I scripts/export_release_schedule_md.py [--in out/site_data/hero_releases.json] [--today YYYY-MM-DD]
"""
import argparse
import json
from datetime import date
from pathlib import Path

FACTION = {1: "Spades ♠", 2: "Diamonds ♦", 3: "Clubs ♣", 4: "Hearts ♥", 5: "Starglint ★"}


def status(h, today):
    g, c = h["globalRelease"], h["cnRelease"]
    if g:
        return "released" if g <= today else "upcoming (Global)"
    if c:
        return "nur CN" if c <= today else "CN geplant"
    return "Starthelden/ohne Datum" if h["gameId"] < 5006 else "ohne Datum"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path, default=Path("out/site_data/hero_releases.json"))
    ap.add_argument("--out", type=Path, default=Path("out/site_data/RELEASE_SCHEDULE.md"))
    ap.add_argument("--today", default=date.today().isoformat())
    a = ap.parse_args()
    d = json.loads(a.src.read_text())
    heroes = d["heroes"]

    def key(h):
        return (h["globalRelease"] or h["cnRelease"] or "9999", h["gameId"])

    dated = sorted((h for h in heroes if h["globalRelease"] or h["cnRelease"]), key=key)
    start = [h for h in heroes if not h["globalRelease"] and not h["cnRelease"]]
    row = lambda h: (f"| {h['globalRelease'] or '–'} | {h['cnRelease'] or '–'} | {h['gameId']} | {FACTION[h['gameId'] // 1000]} | "
                     f"{h['name'] or '?'} | {h['internalName'] or '?'} | {status(h, a.today)} |")
    head = "| Global | CN | ID | Fraktion | Name | intern (CN) | Status |\n|---|---|---|---|---|---|---|"

    L = [f"# Held-Releases (automatisch erzeugt)", "",
         f"Stand {a.today}, Clients: Global {d['client']['global']}, CN {d['client']['cn']}. Quelle: `enable_time` in `hero_detail.json`.",
         "Fraktion = erste Ziffer der ID: 1 Spades, 2 Diamonds, 3 Clubs, 4 Hearts, 5 Starglint (Celestials).",
         "Sortiert nach Global-Datum, sonst CN-Datum. Platzhalter (2099) sind als `–` geführt.", "",
         "## Zeitleiste", "", head, *[row(h) for h in dated], "", "## Nach Fraktion", ""]
    for n in range(1, 6):
        hs = sorted((h for h in heroes if h["gameId"] // 1000 == n), key=key)
        rel = sum(1 for h in hs if h["globalRelease"] and h["globalRelease"] <= a.today)
        L += [f"### {FACTION[n]} ({n}XXX) – {len(hs)} Helden, {rel} mit Global-Release", "", head, *[row(h) for h in hs], ""]
    L += ["## Starthelden ohne `enable_time`", "", ", ".join(f"{h['name'] or h['internalName']} ({h['gameId']})" for h in start), ""]
    a.out.write_text("\n".join(L))
    print(f"{a.out} ({len(dated)} datiert, {len(start)} ohne Datum)")


if __name__ == "__main__":
    main()
