"""Opportunity classifiers for the rules in rules.json["opportunity_rules"].

Each classifier decides eligibility before it reads the outcome and returns one
record per opportunity. Outcome classes:

- ineligible: provably outside the rule's preconditions
- ambiguous: preconditions cannot be decided from the recording
- unobservable: eligible, but the outcome window is incomplete
- confirmed / failed: eligible, outcome observed and matching / contradicting
"""

UNKNOWN = {None, '', '?', 'nil', 'unknown'}
OUTCOMES = ('confirmed', 'failed', 'ineligible', 'ambiguous', 'unobservable')

MAZU, ZEUS, HEKET, ATHENA, CHAOS = 'H_MaZu', 'H_ZhouSi', 'H_HaiKuiTe', 'H_YaDianNa', 'H_KaESi'
FROG = 'H_HaiKuiTe_Frog'
MAIN_PLAYER = 'H_MainPlayer'  # player avatar (attacker/defender_main_player), not a battlefield unit


def known(value):
    return None if value in UNKNOWN else value


def integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def skill_of(row, prefix):
    skill = str(row.get('skill', ''))
    return len(skill) == 6 and skill.isdigit() and skill.startswith(prefix)


class Recording:
    """One fight's rows with camp lookup and evidence references."""

    def __init__(self, rows, events_file):
        self.rows = rows
        self.file = str(events_file)
        self.camps = {}
        for row in rows:
            for prefix in ('', 'src_', 'dst_'):
                instance = known(row.get(prefix + 'instance'))
                camp = known(row.get(prefix + 'camp'))
                if instance and camp is not None:
                    self.camps.setdefault(instance, set()).add(str(camp))
        # Combatants have a lineup, snapshot, skill, death or applied-hit row. The player avatar
        # (attacker/defender_main_player) is excluded; it is not a battlefield unit.
        self.combatants, self.summoned = set(), set()
        for row in self.rows:
            kind = row.get('kind')
            if kind in ('PLAYER_LINEUP', 'COMBATANT_SNAPSHOT', 'PLAYER_SKILL', 'PLAYER_DEAD'):
                if row.get('hero') != MAIN_PLAYER:
                    self.combatants.add(known(row.get('instance')))
                if known(row.get('master')):
                    self.summoned.add(row.get('instance'))
            elif kind == 'HIT_APPLIED':
                self.combatants.add(known(row.get('dst_instance')))
            elif kind == 'SUMMON_CREATE':
                self.summoned.add(row.get('summon_instance'))

    def camp_set(self, row, prefix):
        direct = known(row.get(prefix + 'camp'))
        return {str(direct)} if direct is not None else self.camps.get(row.get(prefix + 'instance'), set())

    def allied(self, row, prefix):
        return self.camp_set(row, prefix) == {'1'}

    def record(self, line, outcome, reason=None, **details):
        row = self.rows[line - 1]
        return {'file': self.file, 'line': line, 'seq': row.get('seq'), 'ms': integer(row.get('ms')),
                'outcome': outcome, 'reason': reason, 'details': details}

    def battle_end(self):
        return next((line for line, row in enumerate(self.rows, 1) if row.get('kind') == 'BATTLE_END'), None)

    def living_before(self, line, camp):
        """Combatants of a camp that appeared before `line` and have no recorded death before it.

        See __init__ for what counts as a combatant. A unit stays dead once a death is recorded;
        revives are not modelled yet.
        """
        alive, dead = {}, set()
        for row in self.rows[:line - 1]:
            if row.get('kind') == 'PLAYER_DEAD':
                dead.add(row.get('instance'))
                alive.pop(row.get('instance'), None)
                continue
            for prefix in ('', 'src_', 'dst_'):
                instance = known(row.get(prefix + 'instance'))
                if (instance and instance not in alive and instance not in dead
                        and instance in self.combatants and self.camps.get(instance) == {camp}):
                    alive[instance] = row.get('hero') if prefix == '' else row.get(prefix.rstrip('_'))
        return alive


def heal_opportunity(row, source_camps, target_camps):
    """Classify a Mazu 20133x callback, independent of the subsequent HP change."""
    if row.get('kind') != 'HEAL' or row.get('src') != MAZU or not skill_of(row, '20133'):
        return None
    if source_camps == {'-1'} or target_camps == {'-1'}:
        return 'ineligible'
    if (source_camps != {'1'} or target_camps != {'1'}
            or not known(row.get('src_instance')) or not known(row.get('dst_instance'))):
        return 'ambiguous'
    before, maximum = integer(row.get('before')), integer(row.get('max_hp'))
    if before is None or maximum is None or maximum <= 0 or not 0 <= before <= maximum:
        return 'ambiguous'
    if before == 0 or before == maximum:
        return 'ineligible'
    after = integer(row.get('after'))
    if after is None or not 0 <= after <= maximum:
        return 'unobservable'
    return 'confirmed' if after > before else 'failed'


def mazu_heal(rec, rule):
    trials = []
    for line, row in enumerate(rec.rows, 1):
        outcome = heal_opportunity(row, rec.camp_set(row, 'src_'), rec.camp_set(row, 'dst_'))
        if outcome:
            trials.append(rec.record(line, outcome, before=row.get('before'), after=row.get('after'),
                                     max_hp=row.get('max_hp'), target=row.get('dst_instance'),
                                     target_hero=row.get('dst')))
    return trials


def zeus_hits(rec, rule):
    declared = rule['params']['declared_hits']
    starts = [(line, row) for line, row in enumerate(rec.rows, 1)
              if row.get('kind') == 'PLAYER_SKILL' and row.get('hero') == ZEUS and row.get('phase') == 'start'
              and skill_of(row, '50051') and rec.allied(row, '') and known(row.get('instance'))]
    end = rec.battle_end()
    trials = []
    for index, (line, cast) in enumerate(starts):
        zeus = cast['instance']
        later = [start for start, row in starts[index + 1:] if row['instance'] == zeus]
        stop = later[0] if later else end
        enemies = rec.living_before(line, '-1')
        if stop is None:
            trials += [rec.record(line, 'unobservable', 'no BATTLE_END or later cast closes the window',
                                  target=enemy, target_hero=name, hits=None) for enemy, name in enemies.items()]
            continue
        window = rec.rows[line:stop - 1]
        for enemy, name in enemies.items():
            hits = sum(1 for row in window if row.get('kind') == 'DAMAGE' and row.get('src_instance') == zeus
                       and row.get('dst_instance') == enemy and skill_of(row, '50051'))
            died = any(row.get('kind') == 'PLAYER_DEAD' and row.get('instance') == enemy for row in window)
            if enemy in rec.summoned:
                trials.append(rec.record(line, 'ambiguous', 'summoned unit: whether "all units" includes it is open',
                                         target=enemy, target_hero=name, hits=hits))
            elif died:
                trials.append(rec.record(line, 'ineligible', 'enemy died inside the window',
                                         target=enemy, target_hero=name, hits=hits))
            else:
                trials.append(rec.record(line, 'confirmed' if hits == declared else 'failed',
                                         target=enemy, target_hero=name, hits=hits, window_end_line=stop))
    return trials


def heket_replacement(rec, rule):
    params = rule['params']
    base = params['base_frog_limit']
    bonuses = params.get('relic_limit_bonus_by_tier', {})
    # The relic is measured by the lineup probe (new captures) or declared in the user's profile.
    measured = getattr(rec, 'relic', {}).get(rule['hero'])
    tier = str((measured or {}).get('tier')) if isinstance(measured, dict) else None
    # A measured tier gives the active limit; a profile text alone does not.
    limit = base + bonuses[tier] if tier in bonuses else None
    relic_declared = measured is not None or (
        (getattr(rec, 'profile_heroes', {}).get(rule['hero']) or {}).get('relic') not in (None, '', {}))
    # A replaced frog's death can be logged before or after the creation in the same tick.
    # Each same-tick death of an owned frog is paired with at most one creation.
    owned, unpaired, paired, trials = {}, [], set(), []
    for line, row in enumerate(rec.rows, 1):
        kind = row.get('kind')
        if kind == 'PLAYER_DEAD' and row.get('hero') == FROG:
            frog = row.get('instance')
            for master, frogs in owned.items():
                if frog in frogs:
                    frogs.discard(frog)
                    if frog not in paired:
                        unpaired.append((row.get('ms'), master, frog))
        if (kind != 'SUMMON_CREATE' or row.get('master') != HEKET or row.get('summon') != FROG
                or not rec.allied(row, '')):
            continue
        master, ms = known(row.get('master_instance')), row.get('ms')
        frogs = owned.setdefault(master, set())
        earlier = [item for item in unpaired if item[0] == ms and item[1] == master]
        living = len(frogs) + len(earlier)
        if limit is not None and base <= living < limit:
            trials.append(rec.record(line, 'ineligible', 'below the active frog limit from the measured relic',
                                     master=master, living_before=living, active_limit=limit, relic=measured))
        elif living >= base:
            removed = earlier[:1]
            if removed:
                unpaired.remove(removed[0])
                removed = [removed[0][2]]
            else:
                removed = next(([dead.get('instance')] for dead in rec.rows[line:]
                                if dead.get('ms') == ms and dead.get('kind') == 'PLAYER_DEAD'
                                and dead.get('instance') in frogs and dead.get('instance') not in paired), [])
                paired.update(removed)
            if limit is not None:
                reason = 'at the active frog limit: frog HP at replacement not tracked'
            elif relic_declared:
                reason = 'active frog limit unknown: relic-to-limit mapping not reviewed'
            else:
                reason = 'active frog limit unknown: relic state not captured'
            trials.append(rec.record(line, 'ambiguous', reason, master=master, living_before=living,
                                     removed_same_tick=removed, new_frog=row.get('summon_instance'), relic=measured,
                                     active_limit=limit))
        unpaired = [item for item in unpaired if item[0] == ms]
        frogs.add(known(row.get('summon_instance')))
        frogs.discard(None)
    return trials


def athena_shield(rec, rule):
    trials, seen = [], set()
    for line, row in enumerate(rec.rows, 1):
        if not (row.get('kind') == 'PLAYER_SKILL' and row.get('hero') == ATHENA and row.get('phase') == 'start'
                and str(row.get('skill')) == '200624' and rec.allied(row, '')):
            continue
        athena = known(row.get('instance'))
        if not athena or athena in seen:
            continue
        seen.add(athena)
        stop = next((number for number, other in enumerate(rec.rows[line:], line + 1)
                     if other.get('kind') == 'PLAYER_SKILL' and other.get('instance') == athena
                     and other.get('phase') == 'end'), None)
        window = rec.rows[line - 1:stop] if stop else rec.rows[line - 1:]
        shielded = {other.get('dst_instance') for other in window
                    if other.get('kind') == 'BUFF_ADD' and str(other.get('id')) == '20062401'
                    and other.get('src_instance') == athena}
        for ally, name in rec.living_before(line, '1').items():
            trials.append(rec.record(line, 'ambiguous', 'aura radius and positions at cast time not captured',
                                     candidate=ally, hero=name, received_shield=ally in shielded,
                                     window_closed=stop is not None))
    return trials


def chaos_multiplier(rec, rule):
    expansions = rule['params']['expansion_casts']
    ordinals, previous, snapshots, trials = {}, {}, {}, []
    starts = []
    for line, row in enumerate(rec.rows, 1):
        kind = row.get('kind')
        if kind == 'COMBATANT_SNAPSHOT' and row.get('hero') == CHAOS:
            snapshots[row.get('instance')] = (row.get('ms'), integer(row.get('CurAtk')))
        if (kind == 'PLAYER_SKILL' and row.get('hero') == CHAOS and row.get('phase') == 'start'
                and skill_of(row, '50121') and rec.allied(row, '') and known(row.get('instance'))):
            snapshot = snapshots.get(row['instance'])
            atk = snapshot[1] if snapshot and snapshot[0] == row.get('ms') else None
            starts.append((line, row, atk))
    for index, (line, cast, atk) in enumerate(starts):
        chaos = cast['instance']
        ordinal = ordinals[chaos] = ordinals.get(chaos, 0) + 1
        later = [start for start, row, _ in starts[index + 1:] if row['instance'] == chaos]
        window = rec.rows[line:later[0] - 1] if later else rec.rows[line:]
        hit = next((row for row in window if row.get('kind') == 'DAMAGE' and row.get('src_instance') == chaos
                    and row.get('skill') == cast.get('skill')), None)
        power = integer(hit.get('power')) if hit else None
        multiplier = round(power / atk, 3) if power and atk else None
        before = previous.get(chaos)
        previous[chaos] = multiplier
        details = dict(ordinal=ordinal, multiplier=multiplier, previous_multiplier=before)
        if ordinal <= expansions:
            trials.append(rec.record(line, 'ineligible', 'creating or expansion cast', **details))
        elif multiplier is None or before is None:
            trials.append(rec.record(line, 'unobservable', 'no same-tick CurAtk snapshot or matching hit', **details))
        else:
            trials.append(rec.record(line, 'confirmed' if multiplier > before else 'failed', **details))
    return trials


CLASSIFIERS = {
    'mazu.injured_callback_hp_rise.v1': mazu_heal,
    'zeus.hits_per_living_enemy.v1': zeus_hits,
    'heket.replacement_at_base_limit.v1': heket_replacement,
    'athena.first_cast_shield_targets.v1': athena_shield,
    'chaos.post_expansion_multiplier_rise.v1': chaos_multiplier,
}


def classify(rows, events_file, catalog, profile_heroes=None, relic=None):
    rec = Recording(rows, events_file)
    rec.profile_heroes = profile_heroes or {}
    rec.relic = relic or {}
    return {rule_id: CLASSIFIERS[rule_id](rec, rule) for rule_id, rule in catalog['opportunity_rules'].items()}
