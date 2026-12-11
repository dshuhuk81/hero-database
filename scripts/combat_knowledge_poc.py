"""Read offline per-fight recordings and emit mechanic-specific combat observations."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

try:
    from .combat_knowledge.opportunities import classify, heal_opportunity  # noqa: F401
except ImportError:  # run as a script: scripts/ is on sys.path
    from combat_knowledge.opportunities import classify, heal_opportunity  # noqa: F401

CATALOG = json.loads((Path(__file__).resolve().parent / 'combat_knowledge' / 'rules.json').read_text())


NAMES = {
    'zeus': 'H_ZhouSi', 'chaos': 'H_KaESi', 'heket': 'H_HaiKuiTe',
    'venus': 'H_WeiNaSi', 'athena': 'H_YaDianNa', 'mazu': 'H_MaZu',
    'dionysus': 'H_DiAoNiSuoSi', 'caishen': 'H_CaiShen', 'hephaestus': 'H_HeHuaiSiTuoSi',
}
DEFINITIONS = {
    'venus': 'Self-applied data-hook buff matching the allied Venus passive instance’s recorded invincibleBuffId. Other sources, generic immunity and nearby hits alone do not identify Inviolable.',
    'zeus': 'Positive enemy DAMAGE calculator outputs with explicit Zeus skill 50051x within 0–10 s. Opening casts and matching outputs are recorded signals.',
    'chaos': 'Second and subsequent Universal Ruin cast starts by the same Chaos instance in this fight. The first start is a recorded signal. Growth is unmeasured.',
    'heket': 'Distinct frog instances created with Heqet explicitly recorded as master. A witnessed creation is a recorded signal; the zero-creation rate is unavailable.',
    'athena': 'Data-hook applications of Athena shield 20062401, counted by source, target and battle timestamp. Skill 200624 starts and matching applications are recorded signals. Absorption is unmeasured.',
    'dionysus': 'Context only: no signal is recorded here; her checks live in the opportunity rules.',
    'caishen': 'Context only: no signal is recorded here; his checks live in the opportunity rules.',
    'hephaestus': 'Context only: no signal is recorded here; his checks live in the opportunity rules.',
    'mazu': 'Mazu skill 20133x heal events with positive effective recovery on a confirmed ally, including herself. Measurable heals, including zero effective recovery, are recorded signals.',
}
UNKNOWN = {None, '', '?', 'nil', 'unknown'}


def known(value):
    return None if value in UNKNOWN else value


def integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


INT64_MAX = '9223372036854775807'  # unset level sentinel seen in snapshots


def development(first_snapshots, owners):
    """Level and raw evo per allied pilot hero from its first snapshot; None when unknown or ambiguous."""
    result = {}
    for slug, runtime in NAMES.items():
        states = {(snap['level'], snap['evo_raw']) for instance, snap in first_snapshots.items()
                  if owners.get(instance) == (runtime, '1')}
        if not states:
            continue
        level, evo = next(iter(states))
        usable = len(states) == 1 and level not in (None, INT64_MAX) and evo is not None
        result[slug] = {'level': level, 'evo_raw': evo} if usable else None
    return result


def relics(loadouts):
    """Relic (exclusive equipment) per allied pilot hero from the lineup probe; tier 0 = none equipped."""
    result = {}
    for slug, runtime in NAMES.items():
        states = {(row['relic_level'], row['relic_tier'], row['relic_skill']) for row in loadouts
                  if row['hero'] == runtime and str(row['camp']) == '1'}
        if not states:
            continue
        upgrade, tier, skill = next(iter(states))
        usable = len(states) == 1 and str(upgrade).isdigit() and str(tier).isdigit()
        result[slug] = {'upgrade': upgrade, 'tier': tier, 'skill': skill} if usable else None
    return result


def parse_dump(text):
    """Parse the probe's table dump ({key:value,...}, nested) into dicts; scalars stay strings."""
    def value(pos):
        if text[pos] != '{':
            end = pos
            while end < len(text) and text[end] not in ',}':
                end += 1
            return text[pos:end], end
        result, pos = {}, pos + 1
        while text[pos] != '}':
            colon = text.index(':', pos)
            key = text[pos:colon]
            result[key], pos = value(colon + 1)
            if text[pos] == ',':
                pos += 1
        return result, pos + 1
    try:
        parsed, end = value(0)
    except (ValueError, IndexError):
        return None
    return parsed if end == len(text) else None


def investments(rows, snapshot_owner):
    """Investment per allied pilot hero and the team totem from the probe's HERO_INPUT rows.

    The server input keys heroes by battle instance id, which later rows carry as `instance`.
    `equips` are the equipment slots (the client config calls the ids equip_detail; the site shows them
    as artifacts), `race` is kept raw. Awakened effects have no field in this input and are not read.
    """
    members = {}
    totem = None
    for row in rows:
        if row.get('kind') != 'HERO_INPUT' or str(row.get('camp')) != '1':
            continue
        data = parse_dump(row.get('data') or '')
        if row.get('hero') == 'H_MainPlayer' and data:
            totem = {'level': data.get('level'), 'totem_id': data.get('totem_id')}
        elif row.get('status') == 'found' and data and known(row.get('instance')):
            members[row['instance']] = data
    result = {}
    for slug, runtime in NAMES.items():
        found = [data for instance, data in members.items() if snapshot_owner.get(instance) == (runtime, '1')]
        if len(found) != 1:
            if found:
                result[slug] = None
            continue
        data = found[0]
        equips = data.get('equips') if isinstance(data.get('equips'), dict) else {}
        artifacts = [{'pos': pos, 'id': item.get('id'), 'level': item.get('lv'), 'suit': item.get('race')}
                     for pos, item in sorted(equips.items()) if isinstance(item, dict)]
        result[slug] = {'artifacts': artifacts, 'throne_level': data.get('throne_equip_level'),
                        'relic_level': data.get('exclusive_equip_level'), 'hero_id': data.get('id')}
    return result, totem


def examine(path, manifest, rows):
    session = path.parent.name
    events = Path(session) / path.name / 'events.jsonl'
    conditions = manifest.get('experiment', {})
    battle = manifest.get('battle') or {}
    observations = {slug: {'signal_observed': False, 'mechanism_eligibility': 'unknown', 'unobserved_outcomes': 'unknown', 'count': 0, 'evidence': []} for slug in NAMES}
    camps = {}
    exposed = set()
    loadouts = []
    seen_loadouts = set()
    actors = {}
    first_snapshots = {}
    snapshot_owner = {}
    end_ms = None
    for number, row in enumerate(rows, 1):
        for prefix in ('', 'src_', 'dst_'):
            instance = known(row.get(prefix + 'instance'))
            camp = known(row.get(prefix + 'camp'))
            if instance and camp is not None:
                camps.setdefault(instance, set()).add(str(camp))
        kind = row.get('kind')
        instance = known(row.get('instance'))
        if kind == 'BATTLE_END':
            end_ms = integer(row.get('ms'))
        if kind == 'PLAYER_SKILL' and row.get('phase') == 'start' and instance:
            actors.setdefault(instance, {key: known(row.get(key)) for key in ('hero', 'camp', 'master')})
        if kind == 'COMBATANT_SNAPSHOT' and instance and instance not in first_snapshots:
            snapshot_owner[instance] = (row.get('hero'), str(known(row.get('camp'))))
            raw_fields = dict(part.split(':', 1) for part in row.get('player_fields', '').split(',') if ':' in part)
            first_snapshots[instance] = {
                'level': known(raw_fields.get('level')), 'evo_raw': known(raw_fields.get('evo')),
                'atk_raw': known(row.get('Atk')), 'hp_raw': known(row.get('Hp')), 'snapshot_line': number,
            }
        if row.get('kind') == 'PLAYER_LINEUP' and row.get('hero') in NAMES.values():
            item = {key: known(row.get(key)) for key in ('hero', 'camp', 'level', 'relic_level', 'relic_tier', 'relic_skill', 'max_hp', 'atk')}
            key = tuple(item.values())
            if key not in seen_loadouts:
                seen_loadouts.add(key)
                loadouts.append(dict(item, line=number))

    def allied(row, prefix):
        direct = known(row.get(prefix + 'camp'))
        if direct is not None:
            return str(direct) == '1'
        return camps.get(row.get(prefix + 'instance')) == {'1'}

    first_cast = {}
    seen_frogs = set()
    immunity_ids = {}
    venus_present = False
    seen_shields = set()
    for line, row in enumerate(rows, 1):
        kind = row.get('kind')
        ms = integer(row.get('ms'))
        skill = str(row.get('skill', ''))
        actor = row.get('src')
        fields = {}
        if any(row.get(field) == NAMES['venus'] and allied(row, prefix)
               for field, prefix in (('hero', ''), ('src', 'src_'), ('dst', 'dst_'))):
            venus_present = True
        if (row.get('hero') == NAMES['venus'] and allied(row, '')
                and row.get('feature') == 'H_WeiNaSi_skill0_Model'
                and kind in ('FEATURE_INIT', 'FEATURE_ENTER', 'FEATURE_EXIT')):
            instance = known(row.get('instance'))
            params = dict(item.split(':', 1) for item in str(row.get('self_state', '')).split(',') if ':' in item)
            buff_id = integer(params.get('invincibleBuffId'))
            if instance and buff_id and buff_id > 0:
                immunity_ids[instance] = (str(buff_id), line)
        if kind == 'BUFF_ADD' and actor == NAMES['venus'] and allied(row, 'src_'):
            instance = known(row.get('src_instance'))
            binding = immunity_ids.get(instance)
            if (not binding or row.get('via') != 'data' or row.get('dst') != actor
                    or row.get('dst_instance') != instance or str(row.get('id')) != binding[0]):
                continue
            slug = 'venus'
            fields = {'actor': instance, 'buff_id': binding[0], 'feature_line': binding[1]}
            obs = observations[slug]
            obs['count'] += 1
            obs['evidence'].append(dict(fields, file=str(events), line=line, ms=ms, seq=row.get('seq')))
            continue
        if kind == 'PLAYER_SKILL' and row.get('phase') == 'start' and allied(row, ''):
            if row.get('hero') == NAMES['zeus'] and skill.startswith('50051') and len(skill) == 6 and ms is not None and 0 <= ms <= 10000:
                exposed.add('zeus')
            if row.get('hero') == NAMES['athena'] and skill == '200624':
                exposed.add('athena')
        if kind == 'DAMAGE' and actor == NAMES['zeus'] and allied(row, 'src_'):
            if ms is None or not 0 <= ms <= 10000 or len(skill) != 6 or not skill.startswith('50051'):
                continue
            if str(row.get('dst_camp')) != '-1' or (integer(row.get('out')) or 0) <= 0:
                continue
            slug = 'zeus'
            fields = {'skill': skill, 'out_raw': row['out'], 'target': row.get('dst_instance')}
        elif kind == 'PLAYER_SKILL' and row.get('hero') == NAMES['chaos'] and allied(row, ''):
            if row.get('phase') != 'start' or len(skill) != 6 or not skill.startswith('50121'):
                continue
            instance = known(row.get('instance'))
            if not instance:
                continue
            exposed.add('chaos')
            if instance not in first_cast:
                first_cast[instance] = line
                continue
            slug = 'chaos'
            fields = {'skill': skill, 'first_cast_line': first_cast[instance], 'actor': instance}
        elif kind == 'SUMMON_CREATE' and row.get('master') == NAMES['heket'] and str(row.get('camp')) == '1':
            frog = known(row.get('summon_instance'))
            if row.get('summon') != 'H_HaiKuiTe_Frog' or not frog or frog in seen_frogs:
                continue
            seen_frogs.add(frog)
            slug = 'heket'
            fields = {'master': row.get('master_instance'), 'summon': frog}
        elif kind == 'BUFF_ADD' and actor == NAMES['athena'] and allied(row, 'src_'):
            if str(row.get('id')) != '20062401' or row.get('via') != 'data' or 'type:Shield' not in row.get('buff_state', '').split(','):
                continue
            key = (row.get('src_instance'), row.get('dst_instance'), ms)
            if key in seen_shields:
                continue
            seen_shields.add(key)
            slug = 'athena'
            fields = {'id': row['id'], 'target': row.get('dst_instance'), 'value_raw': row.get('value')}
        elif kind == 'HEAL' and actor == NAMES['mazu'] and allied(row, 'src_') and allied(row, 'dst_'):
            if len(skill) != 6 or not skill.startswith('20133') or integer(row.get('effective')) is None:
                continue
            exposed.add('mazu')
            if int(row['effective']) <= 0:
                continue
            slug = 'mazu'
            fields = {'skill': skill, 'effective_raw': row['effective'], 'target': row.get('dst_instance')}
        else:
            continue
        obs = observations[slug]
        obs['count'] += 1
        obs['evidence'].append(dict(fields, file=str(events), line=line, ms=ms, seq=row.get('seq')))
    for slug, obs in observations.items():
        obs['signal_observed'] = bool(obs['count'] or slug in exposed)
    # Keep historical exports identical when this hero has no recorded participation.
    if not venus_present:
        observations.pop('venus')
    else:
        observations['venus']['actor_observed'] = True
    hero_input, totem = investments(rows, snapshot_owner)
    profile = conditions.get('profile') or {}
    profile_heroes = (profile.get('body') or {}).get('heroes') or {}
    return {
        'capture_id': manifest['capture_id'], 'fight': path.name, 'session': session,
        'context': {
            'manifest': str(events.with_name('capture_manifest.json')), 'started_at': manifest.get('started_at'),
            'package': manifest.get('package'), 'client_build': known(conditions.get('client_build')),
            'client_build_source': known(conditions.get('client_build_source')),
            'development': development(first_snapshots, snapshot_owner),
            'relic': relics(loadouts),
            'hero_input': hero_input, 'totem': totem,
            'profile_sha256': profile.get('sha256'), 'profile_heroes': profile_heroes,
            'capture_context_gaps': manifest.get('context_gaps'),
            'schema_version': manifest.get('schema_version'), 'fixed_point_one': manifest.get('fixed_point_one'),
            'mode': battle.get('mode_name'), 'mode_code': integer(battle.get('mode')), 'replay': battle.get('replay'), 'stage': battle.get('param'), 'seed': battle.get('seed'),
            'sub_stage': battle.get('sub_param'), 'result': battle.get('result'),
            'automation': known(conditions.get('automation')), 'investment': known(conditions.get('investment')),
            'formation': known(conditions.get('formation')), 'opponent': known(conditions.get('opponent')),
            'lineup': known(conditions.get('lineup')), 'recorded_lineup_rows': loadouts,
            'end_ms': end_ms, 'actors_with_cast_starts': [
                dict(details, instance=instance, **first_snapshots.get(instance, {}))
                for instance, details in actors.items()
            ],
        },
        'observations': observations,
        'opportunities': classify(rows, events, CATALOG, profile_heroes, relics(loadouts)),
    }


def iter_battles(paths):
    """Accept archives, session directories or individual fight directories."""
    seen_ids = {}
    seen_hashes = set()
    candidates = set()
    for item in paths:
        path = Path(item)
        if path.is_file() and path.name == 'events.jsonl':
            path = path.parent
        if not path.is_dir():
            raise ValueError(f'Expected an existing capture directory: {path}')
        candidates.update(path.rglob('capture_manifest.json'))
    for manifest_path in sorted(candidates):
        manifest = json.loads(manifest_path.read_text())
        if 'fights' in manifest or any(manifest_path.parent.glob('*/capture_manifest.json')):
            continue
        events = manifest_path.with_name('events.jsonl')
        raw = events.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        capture_id = manifest.get('capture_id') or f'legacy-{digest}'
        manifest['capture_id'] = capture_id
        if capture_id in seen_ids and seen_ids[capture_id] != digest:
            raise ValueError(f'Conflicting event files for capture {capture_id}: {events}')
        seen_ids[capture_id] = digest
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        rows = []
        warnings = []
        for number, line in enumerate(raw.splitlines(), 1):
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or not row.get('kind'):
                    raise ValueError('expected an event object with kind')
            except (ValueError, UnicodeDecodeError) as error:
                warnings.append(f'Line {number}: {error}')
                row = {}  # Preserve original physical line numbers for later evidence.
            rows.append(row)
        if not manifest.get('battle'):
            warnings.append('Missing per-fight battle metadata; context is unknown.')
        if not any(row.get('kind') == 'BATTLE_STATE' and str(row.get('state')) == '6' for row in rows):
            warnings.append('Battle start boundary missing.')
        if not any(row.get('kind') == 'BATTLE_END' for row in rows):
            warnings.append('Battle end boundary missing.')
        record = examine(events.parent, manifest, rows)
        record['context']['warnings'] = warnings
        record['source_sha256'] = digest
        yield record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='*', default=['fights'], help='archive, session or fight directories')
    args = parser.parse_args()
    battles = list(iter_battles(args.paths))
    for battle in battles:
        for warning in battle['context']['warnings']:
            print(f"{battle['capture_id']}: {warning}", file=sys.stderr)
    print(json.dumps({'schema_version': 2, 'definitions': DEFINITIONS, 'battles': battles}, indent=2))
