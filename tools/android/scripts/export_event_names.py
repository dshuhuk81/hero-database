#!/usr/bin/env python3
"""Write out/site_data/event_names.global.json: the in-game English event names per series.

Source: Global config (unpacked x_global): client/config/active/active.json and EN_US language chunks.
Per event the name is, in this order:
  1. the event's own title key (active.json "title"), when EN_US has a non-empty text for it,
  2. for the leaderboards (active-rank/active_rank.json): the event's rank_name, since OpenConditionName is only the
     menu name (e.g. 20111 "The Virtue's Progress" while the event is the "Totem Leaderboard"),
  3. tid#OpenConditionName_<open_id> (the feature name the client shows for the unlock),
  4. SERIES_KEY below for features whose name only lives in a feature text (team_boss).
Nothing is guessed: no text found -> "name": null. Hero and phase suffixes are never added.
For new_card_push the per-banner titles are subtitles ("White Vigil"), so only OpenConditionName is used.
byEventId lists events whose name differs from the series name.

Usage: python3 -I scripts/export_event_names.py --global X_GLOBAL --events out/site_data/events.global.json [--out out/site_data]
"""
import argparse
import importlib.util
import json
from collections import Counter
from pathlib import Path

# series -> text key, only where neither the event title nor OpenConditionName has a text
SERIES_KEY = {"team_boss": "TEAM_BOSS_TITLE"}
NO_PER_EVENT = {"new_card_push"}
# event id -> text key, for events without a title that the client names elsewhere. The three Black Friday
# ids are the button_acitve_id entries of active_modular_detail.json (200790001); the key is the button text
# or, for the secret shop, the BLACK_FRIDAY_* key that exists next to the generic ACTIVITY_SECRETSHOP_NAME.
EVENT_KEYS = {
    201501001: "BLACK_FRIDAY_SIGN_IN_TITLE",
    200811001: "BLACK_FRIDAY_SECRETSHOP_NAME",
    200891002: "BLACK_FRIDAY_RECHARGE_TITLE",
}


def load_language_pairs():
    spec = importlib.util.spec_from_file_location("export_events", Path(__file__).parent / "export_events.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.language_pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--global", dest="glob", type=Path, required=True)
    ap.add_argument("--events", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("out/site_data"))
    a = ap.parse_args()
    text = load_language_pairs()(a.glob / "EN_US")
    active = json.loads((a.glob / "client/config/active/active.json").read_text())
    events = json.loads(a.events.read_text())["events"]
    rank_file = a.glob / "client/config/active/active-rank/active_rank.json"
    ranks = json.loads(rank_file.read_text()) if rank_file.exists() else {}

    def txt(key):
        v = text.get(key) if key else None
        return v.strip() if isinstance(v, str) and v.strip() else None

    per_series = {}
    for e in events:
        cfg = active.get(str(e["id"]), {})
        title = EVENT_KEYS.get(e["id"]) or (None if e["series"] in NO_PER_EVENT else cfg.get("title"))
        rank_name = (ranks.get(str(e["id"])) or ranks.get(f'{cfg.get("open_id")}0001') or {}).get("rank_name")  # later phases share the first phase's entry
        key = next((k for k in (title, rank_name, f"tid#OpenConditionName_{cfg.get('open_id')}", SERIES_KEY.get(e["series"]))
                    if txt(k)), None)
        per_series.setdefault(e["series"], []).append((e["id"], key, txt(key)))

    result, missing = {}, []
    for series in sorted(per_series):
        rows = per_series[series]
        counts = Counter((k, n) for _, k, n in rows if n)
        if not counts:
            result[series] = {"name": None, "textKey": None}
            missing.append(series)
            continue
        (key, name), _ = counts.most_common(1)[0]
        entry = {"name": name, "textKey": key}
        diff = {str(i): n for i, _, n in rows if n and n != name}
        if diff:
            entry["byEventId"] = diff
        result[series] = entry

    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "event_names.global.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(result)} series -> {path}; without text: {missing or 'none'}")


if __name__ == "__main__":
    main()
