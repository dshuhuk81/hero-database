#!/usr/bin/env python3
"""Write out/site_data/events.global.json (data contract phase 1, see hero-database
docs/superpowers/specs/2026-10-28-phase1-data-contract-design.md) from the Global config.

Source: client/config/active/active.json (absolute start_time/end_time) plus
  new_card_push.json (banner and rerun banner -> new_hero_id), active_heroshop/active_hero_shop.json (shop -> hero),
  active_gacha_optional/active_gacha_optional_hero.json (Sea War -> hero).
Not exported: events with relative day offsets (newbie carnivals, start_time "1".."7"), events without
a time, and placeholder dates (start year outside 2026-2027, e.g. 2000/2001/2029/2040/2099).

The English UI titles (tid#ActiveName...) are not available offline, so labels are:
  1. the label from scripts/data/event_labels.json when the id is known there (stable), else
  2. a template per series ("Treasure Hunt · Phase {version}", "New Card Push · {hero}", ...).
Events with a derived label carry "derivedLabel": true; the list is also in events.global.report.json.
config times carry no time zone (00:00:00 / 23:59:59 / 22:59:59), so startAt/endAt are not emitted.

KR (--region kr): same filters and series table, Korean labels from the client itself: the event's
  title key resolved in KO_KR, else the KR_SERIES template (series name from KO_KR where the client has
  one; derivedLabel), hero names from hero_detail.json + KO_KR. Writes events.kr.json ("client": "KR").

Usage: python3 -I scripts/export_events.py --global X_GLOBAL --heroes out/site_data/hero_releases.json \\
         [--out out/site_data]   (writes only to out/site_data; hero-database imports it itself)
       python3 -I scripts/export_events.py --region kr --client X_KR [--out out/site_data]
"""
import argparse
import json
import re
import zlib
from datetime import datetime, timezone
from pathlib import Path

# open_id prefix -> (family, series, category, label template)
SERIES = {
    "20038": ("Spending Rebate", "rebate", "offers", "Spending Rebate Claim"),
    "20039": ("Hero Banner", "new_card_push", "banners", "New Card Push · {hero}"),
    "20056": ("Treasure Hunt", "treasure_hunt", "recurring", "Treasure Hunt · Phase {v}"),
    "20089": ("Recharge", "charge_activity", "offers", "Recharge Event · Phase {v}"),
    "20082": ("Red Packet", "give_red_packet", "offers", "Red Packet Handout · Phase {v}"),
    "20090": ("Hero Direct Purchase", "hero_shop", "offers", "God Direct Purchase · {hero}"),
    "20104": ("Hero Direct Purchase", "hero_shop", "offers", "God Direct Purchase · {hero}"),
    "20116": ("Featured Event", "seawar", "events", "Sea War · {hero}"),
    "20081": ("Mystery Shop", "mystery_shop", "offers", "Mystery Shop · Phase {v}"),
    "20079": ("Featured Event", "black_friday", "events", "Obsidian Festival"),
    "20154": ("Gift", "black_friday_chain_gift", "offers", "Covenant Chronicles"),
    "20125": ("Gift", "choose_gift", "offers", "Choice Gift Pack"),
    "20111": ("Leaderboard", "active_rank3", "leaderboards", "Totem Rank · Phase {v}"),
    "20112": ("Leaderboard", "active_rank4", "leaderboards", "Virtue Collection Rank · Phase {v}"),
    "20113": ("Leaderboard", "active_rank5", "leaderboards", "Relic Awakening Rank · Phase {v}"),
    "20140": ("Featured Event", "active_gem_creation", "events", "Golden Eye"),
    # families not in the old curated file: names derived from the client's logic tags
    "20054": ("Card Replacement", "card_replacement", "events", "Card Replacement"),
    "20055": ("Splendor", "splendor", "events", "Splendor"),
    "20076": ("Skin Discount", "skin_discount", "offers", "Hero Skin Discount"),
    "20109": ("Featured Event", "active_20109", "events", "Event · {id}"),
    "20130": ("Team Boss", "team_boss", "events", "Team Boss · Phase {v}"),
    "20131": ("Lucky Pin", "lucky_pin", "offers", "Lucky Pin"),
    "20139": ("Hero Banner", "rerun_card_push", "banners", "Rerun Card Push"),
    "20150": ("Login", "carnival_sign", "events", "Login Carnival"),
    "20157": ("Treasure Hunt", "monthly_treasure_hunt", "recurring", "Monthly Treasure Hunt"),
    "20123": ("Hero Banner", "double_gacha", "banners", "Double Up Gacha"),
}
# open_ids that are another series under a different number (KR: new card push runs as 20128)
SERIES_ALIASES = {"20128": "20039"}
# KR (--region kr): open_id prefix -> (Korean family, KO_KR key of the series name or None, Korean name / template).
# The name key is the client's own title for that feature; the text after it is used when the key is missing.
# "{name}" is the resolved series name, "{hero}" the Korean hero name, "{v}" the version, "{id}" the event id.
KR_SERIES = {
    "20038": ("페이백", None, "페이백 보상"),
    "20039": ("영웅 배너", None, "신규 영웅 · {hero}"),
    "20056": ("사방 유람", "TreasureHunt_Title", "{name} · {v}단계"),
    "20089": ("충전", "CHARGE_ACTIVITY_LOBBY_TITLE", "{name} · {v}단계"),
    "20082": ("기프트", "HundredRedPacket_Title", "{name} · {v}단계"),
    "20090": ("영웅 직접 구매", None, "영웅 직접 구매 · {hero}"),
    "20104": ("영웅 직접 구매", None, "영웅 직접 구매 · {hero}"),
    "20116": ("특별 이벤트", "SEA_WAR_TITLE", "{name} · {hero}"),
    "20081": ("한정 할인", "HundredMysteryShop_Title", "{name}"),
    "20079": ("특별 이벤트", "BLACK_FRIDAY_TITLE", "{name}"),
    "20154": ("선물", "BLACK_FRIDAY_CHAIN_GIFT_TITLE", "{name}"),
    "20125": ("선물", "ACTIVE_CHOOSE_GIFT_TITLE", "{name}"),
    "20111": ("랭킹", None, "토템 랭킹 · {v}단계"),
    "20112": ("랭킹", None, "미덕 수집 랭킹 · {v}단계"),
    "20113": ("랭킹", None, "유물 각성 랭킹 · {v}단계"),
    "20140": ("특별 이벤트", "GEM_CREATION_TITLE", "{name}"),
    "20054": ("신 교체", "CARD_REPLACEMENT_CHANGE_TITLE", "{name}"),
    "20055": ("번영", None, "번영"),
    "20076": ("스킨 할인", "HERO_SKIN_DISCOUNT_TITLE", "{name}"),
    "20109": ("특별 이벤트", None, "이벤트 · {id}"),
    "20130": ("신들의 합동 전투", "TEAM_BOSS_TITLE", "{name} · {v}단계"),
    "20131": ("행운의 룰렛", "LUCKYPIN_ACTIVE_TITLE", "{name}"),
    "20139": ("영웅 배너", "ACTIVITY_RERUN_CARD_PUSH_TITLE", "{name}"),
    "20150": ("출석", "normal_active_sign", "{name}"),
    "20157": ("사방 유람", "gacha_monthlyhunt_title", "{name}"),
    "20123": ("영웅 배너", "DOUBLE_GACHA_MAIN_UI_TITLE", "{name}"),
}
# Banner title keys that have no KO_KR text and no hero id yet: hero name set by hand (our translation
# of the internal asset name), used only while the client itself names nobody.
KR_HERO_FALLBACK = {
    "ACTIVITY_NEW_CARD_TITLE_ABOLUO": "아폴로",
    "ACTIVITY_NEW_CARD_TITLE_SUOBEIKE": "소베크",
}

HERO_SERIES = ("new_card_push", "rerun_card_push", "hero_shop", "seawar")


def jload(path):
    return json.loads(Path(path).read_text())


def language_pairs(folder):
    """Key -> text from a client language folder (KO_KR, EN_US): numbered chunks of raw-DEFLATE JSON pairs."""
    pairs = {}
    for path in sorted((p for p in Path(folder).iterdir() if p.name.isdigit()), key=lambda p: int(p.name)):
        raw = path.read_bytes()
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = json.loads(zlib.decompress(raw, -15).decode("utf-8-sig"))
        pairs.update(data.items() if isinstance(data, dict) else data)
    return pairs


def featured_heroes(cfg):
    """event id -> featured hero game id (banner, hero shop, Sea War)."""
    banner = {int(k): v.get("new_hero_id") for k, v in jload(cfg / "new_card_push/new_card_push.json").items() if isinstance(v, dict)}
    shop = {int(k): (v.get("heroes_library") or [None])[0] for k, v in jload(cfg / "active_heroshop/active_hero_shop.json").items() if isinstance(v, dict)}
    seawar = {}
    for k, v in jload(cfg / "active_gacha_optional/active_gacha_optional_hero.json").items():
        first = next((x for x in v.values() if isinstance(x, dict)), None) if isinstance(v, dict) else None
        if first and (first.get("reward") or {}).get("type") == 101:
            seawar[int(k)] = first["reward"]["id"]
    return lambda eid: banner.get(eid) or shop.get(eid) or seawar.get(eid)


def build_events(cfg, describe):
    """Filtered, dated events from client/config/active. describe(eid, v, prefix, hero_id) returns
    (label, family, series, category, derived, hero_name), or None to leave the event out (counted in
    report["excluded_unnamed"]); the filters are shared by all regions."""
    active = {k: v for k, v in jload(cfg / "active.json").items() if isinstance(v, dict)}
    hero_of = featured_heroes(cfg)
    events, report = [], {"excluded_relative": 0, "excluded_no_time": 0, "excluded_placeholder": [],
                          "derived_label": [], "unknown_series": [], "corrected_end_year": []}
    for k, v in sorted(active.items(), key=lambda kv: (kv[1].get("start_time") or "", kv[0])):
        st, et = str(v.get("start_time") or ""), str(v.get("end_time") or "")
        if not st:
            report["excluded_no_time"] += 1
            continue
        if len(st) < 19:
            report["excluded_relative"] += 1
            continue
        if not ("2026" <= st[:4] <= "2027"):
            report["excluded_placeholder"].append(f"{k} ({st[:10]})")
            continue
        if et[:10] and et[:10] < st[:10]:
            # client config typo: end date in the year before the start (e.g. 2026-12-25 .. 2026-01-02)
            fixed_et = f"{int(et[:4]) + 1}{et[4:]}"
            if fixed_et[:10] >= st[:10]:
                report["corrected_end_year"].append(f"{k}: {et[:10]} -> {fixed_et[:10]}")
                et = fixed_et
        eid = int(k)
        prefix = str(v.get("open_id") or k[:5])
        prefix = SERIES_ALIASES.get(prefix, prefix)
        if prefix not in SERIES:
            report["unknown_series"].append(f"{k} ({v.get('logic_system_tag')})")
        hero_id = hero_of(eid)
        described = describe(eid, v, prefix, hero_id)
        if described is None:
            report.setdefault("excluded_unnamed", []).append(f"{k} ({v.get('logic_system_tag')})")
            continue
        label, family, series, category, derived, hero = described
        ev = {"id": eid, "label": label, "family": family, "series": series,
              "start": st[:10], "end": et[:10], "category": category}
        if derived:
            ev["derivedLabel"] = True
            report["derived_label"].append(f"{eid}: {label}")
        if hero_id and series in HERO_SERIES:
            ev["heroGameId"] = hero_id
            if hero is not None:
                ev["hero"] = hero
        events.append(ev)
    return events, report


def build_global_events(root, heroes_file, labels_file):
    hero_name = {h["gameId"]: h["name"] for h in jload(heroes_file)["heroes"]}
    fixed = {int(k): v for k, v in json.loads(labels_file.read_text()).items()} if labels_file.exists() else {}

    def describe(eid, v, prefix, hero_id):
        family, series, category, template = SERIES.get(prefix) or (
            v.get("logic_system_tag") or "Event", f"active_{prefix}", "events", "Event · {id}")
        hero = hero_name.get(hero_id) if hero_id else None
        if eid in fixed:
            return fixed[eid], family, series, category, False, None
        label = template.format(hero=hero or f"Hero {hero_id}" if hero_id else "?", v=v.get("version"), id=eid)
        return label, family, series, category, True, None

    return build_events(root / "client/config/active", describe)


def build_kr_events(root):
    text = language_pairs(root / "KO_KR")
    detail = jload(root / "client/config/hero_detail.json")
    hero_key = {int(k): d.get("name") for k, d in detail.items() if isinstance(d, dict) and k.isdigit()}

    def kr(key):
        return (text.get(key) or "").strip() if key else ""

    def describe(eid, v, prefix, hero_id):
        _, series, category, _ = SERIES.get(prefix) or (None, f"active_{prefix}", "events", None)
        family, name_key, template = KR_SERIES.get(prefix) or ("이벤트", None, "이벤트 · {id}")
        hero = (kr(hero_key.get(hero_id)) or f"영웅 {hero_id}") if hero_id else None
        title = kr(v.get("title"))
        hero = hero or KR_HERO_FALLBACK.get(v.get("title"))
        if not title and prefix not in KR_SERIES:
            return None  # no Korean name at all (feature not localized in KR, e.g. GetPriceCut): nothing to show
        if title:
            label = f"{title} · {hero}" if hero and series in HERO_SERIES and hero not in title else title
            return label, family, series, category, False, hero
        label = template.format(name=kr(name_key) or family, hero=hero or "?", v=v.get("version"), id=eid)
        return label, family, series, category, True, hero

    return build_events(root / "client/config/active", describe)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", choices=("global", "kr"), default="global")
    ap.add_argument("--global", dest="glob", type=Path, help="unpacked Global config (x_global), --region global")
    ap.add_argument("--client", type=Path, help="unpacked KR config (x_kr, with KO_KR/), --region kr")
    ap.add_argument("--heroes", type=Path, help="hero_releases.json, --region global")
    ap.add_argument("--labels", type=Path, default=Path(__file__).parent / "data/event_labels.json",
                    help="id -> label for events whose label was taken from the Global UI (stable); all others get derivedLabel")
    ap.add_argument("--out", type=Path, default=Path("out/site_data"))
    a = ap.parse_args()
    if a.region == "global":
        if not (a.glob and a.heroes):
            ap.error("--region global needs --global and --heroes")
        events, report = build_global_events(a.glob, a.heroes, a.labels)
        client, name = "GLOBAL", "events.global"
    else:
        if not a.client:
            ap.error("--region kr needs --client")
        events, report = build_kr_events(a.client)
        client, name = "KR", "events.kr"

    out = {"generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "client": client, "events": events}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{name}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    (a.out / f"{name}.report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(events)} Events -> {a.out / (name + '.json')}")
    print(f"  relativ (Newbie-Tage): {report['excluded_relative']}, ohne Zeit: {report['excluded_no_time']}, Platzhalter-Datum: {len(report['excluded_placeholder'])}")
    print(f"  abgeleitete Labels: {len(report['derived_label'])}, unbekannte Serien: {len(report['unknown_series'])}")


if __name__ == "__main__":
    main()
