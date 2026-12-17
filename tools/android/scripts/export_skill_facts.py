#!/usr/bin/env python3
"""Per-skill effect facts (debuff, control) from the client config (Python standard library only).

How a client skill is tied to its effects (buff ids):
  1. skill_detail[skill].param lists buff ids the skill applies.
  2. skill_detail[skill].anim_name names an animation; the hero's animation event Lua file
     (Battle/SM/AnimData/H_<Hero>_ch_evt.lua) lists the buff ids that animation applies.
  3. buff[id].extra_buff lists child buffs, which are followed.
The buff id prefix is NOT a reliable skill slot (Venus's debuffs sit under her passive's number),
so this link is the only safe one.

A client skill is matched to the site's skill by its English name (apostrophes normalised, then a
close-match fallback). Only positives are exported: "debuff" and "control" come straight from the
buff's own tags, so a missing fact never means "not a debuff", only "not found".

Usage:
  export_skill_facts.py <plain_global_dir> <anim_data_dir> <heroes_dir> <game_id_mapping.json> \
                        <overrides.json> <out_facts.json> <out_review.md>
    plain_global_dir  unpacked config folder with buff/, skill_detail/ and EN_US/ (x_global)
    anim_data_dir     .../x_lua_scripts_battle/Battle/SM/AnimData
    heroes_dir        src/data/heroes
    overrides.json    hand-checked corrections: {hero: {skill_id: {"debuff": bool, "control": bool}}}
"""
import difflib
import json
import os
import re
import sys
import zlib

KINDS = ("debuff", "control")


def decompress(raw):
    for wbits in (15, -15, 31):
        try:
            return zlib.decompress(raw, wbits)
        except zlib.error:
            continue
    return None


def load_rows(directory):
    rows = {}
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if os.path.isdir(path):
            continue
        with open(path, "rb") as handle:
            data = decompress(handle.read())
        if data is None:
            continue
        try:
            parsed = json.loads(data)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            rows.update(parsed)
        else:
            for row in parsed:
                if isinstance(row, list) and len(row) == 2:
                    rows[row[0]] = row[1]
    return rows


def norm(text):
    text = (text or "").lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def numbers(value, known, out):
    if isinstance(value, list):
        for item in value:
            numbers(item, known, out)
    elif isinstance(value, int) and value in known:
        out.add(value)


def anim_blocks(path, known):
    blocks, current = {}, None
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            match = re.match(r'^\["([^"]+)"\]\s*=', line)
            if match:
                current = match.group(1)
                blocks[current] = set()
                continue
            if current:
                for token in re.findall(r"\b(\d{5,})\b", line):
                    if int(token) in known:
                        blocks[current].add(int(token))
    return blocks


def with_children(ids, buffs):
    seen, stack = set(), list(ids)
    while stack:
        current = stack.pop()
        if current in seen or current not in buffs:
            continue
        seen.add(current)
        for child in buffs[current].get("extra_buff") or []:
            if isinstance(child, int):
                stack.append(child)
    return seen


def kinds_of(ids, buffs):
    found = set()
    for buff_id in ids:
        tags = set(buffs[buff_id].get("tag") or [])
        for kind in KINDS:
            if kind in tags:
                found.add(kind)
    return found


def anim_file(info, files):
    assets = info.get("assets") or {}
    names = []
    for raw in (assets.get("internal_name"), assets.get("skill_icon_prefix")):
        if raw:
            low = raw.lower()
            names += [low, re.sub(r"zuo$", "", low)]
    for prefix in ("h_", "m_", "h_md"):
        for name in names:
            candidate = f"{prefix}{name}_ch_evt.lua"
            if candidate in files:
                return files[candidate]
    return None


def main(plain_dir, anim_dir, heroes_dir, mapping_path, overrides_path, out_path, review_path):
    buffs = {int(k): v for k, v in load_rows(os.path.join(plain_dir, "buff")).items() if str(k).isdigit()}
    skills = {int(k): v for k, v in load_rows(os.path.join(plain_dir, "skill_detail")).items() if str(k).isdigit()}
    lang = load_rows(os.path.join(plain_dir, "EN_US"))
    files = {name.lower(): name for name in os.listdir(anim_dir)}
    with open(mapping_path, encoding="utf-8") as handle:
        mapping = json.load(handle)
    overrides = {}
    if os.path.exists(overrides_path):
        with open(overrides_path, encoding="utf-8") as handle:
            overrides = json.load(handle)

    facts, review, unmatched = {}, [], []
    for hero_id, info in sorted(mapping.items()):
        game_id = info.get("game_hero_id")
        hero_path = os.path.join(heroes_dir, f"{hero_id}.json")
        if not game_id or not os.path.exists(hero_path):
            continue
        with open(hero_path, encoding="utf-8") as handle:
            hero = json.load(handle)

        prefix = str(game_id)
        client = {}
        for skill_id, skill in skills.items():
            text = str(skill_id)
            if text.startswith(prefix) and len(text) == len(prefix) + 2:
                name = norm(lang.get(skill["name"], ""))
                if name:
                    client.setdefault(name, []).append(skill)

        evt = anim_file(info, files)
        blocks = anim_blocks(os.path.join(anim_dir, evt), buffs) if evt else {}

        for site_skill in hero.get("skills", []):
            wanted = norm(site_skill["name"])
            names = client.get(wanted) and wanted
            if not names:
                close = difflib.get_close_matches(wanted, list(client), n=1, cutoff=0.88)
                names = close[0] if close else None
            if not names:
                unmatched.append(f"{hero_id}: {site_skill['name']}")
                continue

            ids = set()
            for skill in client[names]:
                numbers(skill.get("param"), buffs, ids)
                if skill.get("type") in (1, 3) and skill.get("anim_name"):
                    for anim, block in blocks.items():
                        if anim == skill["anim_name"] or anim.startswith(skill["anim_name"] + "_"):
                            ids |= block
            found = kinds_of(with_children(ids, buffs), buffs)

            override = (overrides.get(hero_id) or {}).get(site_skill["id"])
            if override is not None:
                found = {kind for kind in KINDS if override.get(kind)}
            if found:
                facts.setdefault(hero_id, {})[site_skill["id"]] = sorted(found)
                review.append((hero_id, site_skill["id"], site_skill["name"], sorted(found), override is not None, site_skill["description"]))

    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(facts, handle, indent=2, sort_keys=True)
        handle.write("\n")
    with open(review_path, "w", encoding="utf-8") as handle:
        handle.write("# Skill facts review\n\n")
        handle.write(f"{sum(len(v) for v in facts.values())} skills with facts, {len(unmatched)} site skills without a client match.\n\n")
        handle.write("| Hero | Skill id | Skill | Facts | Override | Text |\n|---|---|---|---|---|---|\n")
        for hero_id, skill_id, name, found, overridden, text in review:
            text = text.replace("|", "/").replace("\n", " ")[:170]
            handle.write(f"| {hero_id} | {skill_id} | {name} | {', '.join(found)} | {'yes' if overridden else ''} | {text} |\n")
        handle.write("\n## Unmatched site skills\n\n")
        for line in unmatched:
            handle.write(f"- {line}\n")
    print(f"{sum(len(v) for v in facts.values())} skills with facts, {len(unmatched)} unmatched")


if __name__ == "__main__":
    if len(sys.argv) != 8:
        sys.exit(__doc__)
    main(*sys.argv[1:])
