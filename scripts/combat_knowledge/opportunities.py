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


def track_frog_hp(hp, maximum, row):
    """Apply one row to the per-instance frog HP map (last known current and maximum HP)."""
    kind = row.get('kind')
    if kind == 'COMBATANT_SNAPSHOT' and row.get('hero') == FROG:
        instance = known(row.get('instance'))
        if instance:
            hp[instance] = integer(row.get('CurHp'))
            if integer(row.get('Hp')):
                maximum[instance] = integer(row.get('Hp'))
    elif kind in ('HIT_APPLIED', 'HEAL') and known(row.get('dst_instance')):
        hp[row['dst_instance']] = integer(row.get('after'))


def frog_choice(candidates, removed, hp, maximum):
    """Which candidate frogs have the lowest value; returns (lowest set, per-frog values) or None."""
    values = {frog: hp.get(frog) for frog in candidates}
    if any(value is None for value in values.values()) or removed not in values:
        return None
    low = min(values.values())
    return {frog for frog, value in values.items() if value == low}, values


def frog_verdict(rows, line, ms, candidates, removed):
    """Judge one replacement at the limit: was the removed frog the one with the lowest HP?

    HP is replayed up to the start of the summon's tick and again through the end of that tick;
    when the unordered events inside the tick could change the answer the case stays ambiguous.
    """
    candidates = set(candidates)
    if len(removed) != 1:
        return 'ambiguous', 'removed frog not identified', {}
    removed = removed[0]
    start = line - 1
    while start > 0 and rows[start - 1].get('ms') == ms:
        start -= 1
    end = line
    while end < len(rows) and rows[end].get('ms') == ms:
        end += 1
    hp, maximum = {}, {}
    for row in rows[:start]:
        track_frog_hp(hp, maximum, row)
    for row in rows[start:end]:
        # A frog created in this tick has no earlier HP: its spawn snapshot is its starting value.
        if row.get('kind') == 'COMBATANT_SNAPSHOT' and row.get('instance') not in hp:
            track_frog_hp(hp, maximum, row)
    tick_hp, tick_max = dict(hp), dict(maximum)
    for row in rows[start:end]:
        track_frog_hp(tick_hp, tick_max, row)
        if (row.get('kind') == 'HIT_APPLIED' and row.get('dst_instance') == removed
                and integer(row.get('after')) == 0):
            return 'ambiguous', 'removed frog took lethal damage in the same tick', {}
    before = frog_choice(candidates, removed, hp, maximum)
    after = frog_choice(candidates, removed, tick_hp, tick_max)
    if before is None or after is None:
        return 'ambiguous', 'frog HP not known for every living frog', {}
    details = {'frog_hp': before[1], 'lowest': sorted(before[0])}
    if after[0] != before[0]:
        return 'ambiguous', 'HP changed in the same tick: order of events not recorded', details
    ratios = {frog: hp[frog] / maximum[frog] for frog in candidates if maximum.get(frog)}
    if len(ratios) == len(candidates):
        low = min(ratios.values())
        by_ratio = {frog for frog, value in ratios.items() if value == low}
        if by_ratio != before[0]:
            return 'ambiguous', 'lowest absolute HP and lowest HP ratio disagree', details
    if removed not in before[0]:
        return 'failed', 'a frog with lower HP stayed alive', details
    if len(before[0]) > 1:
        return 'ambiguous', 'tie at the lowest HP: tie-break not known', details
    return 'confirmed', None, details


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
            extra = {}
            if limit is not None:
                candidates = set(frogs) | {item[2] for item in earlier}
                outcome, reason, extra = frog_verdict(rec.rows, line, ms, candidates, removed)
            else:
                outcome = 'ambiguous'
                reason = ('active frog limit unknown: relic-to-limit mapping not reviewed' if relic_declared
                          else 'active frog limit unknown: relic state not captured')
            trials.append(rec.record(line, outcome, reason, master=master, living_before=living,
                                     removed_same_tick=removed, new_frog=row.get('summon_instance'),
                                     relic=measured, active_limit=limit, **extra))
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


def track_hp(hp, maximum, row):
    """Apply one row to the per-instance HP map: spawn snapshots, applied hits and heals."""
    kind = row.get('kind')
    if kind == 'COMBATANT_SNAPSHOT' and row.get('hero') != MAIN_PLAYER:
        instance = known(row.get('instance'))
        if instance:
            hp[instance] = integer(row.get('CurHp'))
            if integer(row.get('Hp')):
                maximum[instance] = integer(row.get('Hp'))
    elif kind in ('HIT_APPLIED', 'HEAL') and known(row.get('dst_instance')):
        hp[row['dst_instance']] = integer(row.get('after'))
        if kind == 'HEAL' and integer(row.get('max_hp')):
            maximum[row['dst_instance']] = integer(row.get('max_hp'))


def lowest_reading(candidates, target, hp, maximum):
    """Verdict of one candidate set: did `target` have the lowest HP share (HP / max HP)?

    Returns (outcome, reason, lowest set by share, (share values, lowest absolute HP set)).
    The share reading was fixed after the first recordings were read, see the rule's limitations.
    """
    values = {unit: hp.get(unit) for unit in candidates}
    if any(value is None or not maximum.get(unit) for unit, value in values.items()):
        return 'ambiguous', 'HP not known for every living ally', set(), ({}, set())
    shares = {unit: values[unit] / maximum[unit] for unit in candidates}
    low = min(shares.values())
    by_share = {unit for unit, share in shares.items() if share == low}
    lowest_hp = min(values.values())
    by_hp = {unit for unit, value in values.items() if value == lowest_hp}
    extra = (values, by_hp)
    if target not in by_share:
        return 'failed', 'an ally with a lower HP share stayed alive', by_share, extra
    if len(by_share) > 1:
        return 'ambiguous', 'tie at the lowest HP share: tie-break not known', by_share, extra
    return 'confirmed', None, by_share, extra


def heal_target_verdict(rec, line, row, rule):
    """Was the healed unit the living ally with the lowest HP, judged from replayed HP?"""
    params = rule['params']
    camps = rec.camp_set(row, 'src_')
    target = known(row.get('dst_instance'))
    if len(camps) != 1 or not target:
        return 'ambiguous', 'source camp or target not known', {}
    camp = next(iter(camps))
    if rec.camp_set(row, 'dst_') != {camp}:
        return 'ineligible', 'target is not in the healer\'s camp', {}

    def own_heal(other):
        return (other.get('kind') == 'HEAL' and other.get('src') == params['src_hero']
                and skill_of(other, params['skill_prefix']))

    rows, ms = rec.rows, row.get('ms')
    start = line - 1
    while start > 0 and rows[start - 1].get('ms') == ms:
        start -= 1
    end = line
    while end < len(rows) and rows[end].get('ms') == ms:
        end += 1
    hp, maximum = {}, {}
    for earlier in rows[:start]:
        track_hp(hp, maximum, earlier)
    for same_tick in rows[start:end]:
        # A unit created in this tick has no earlier HP: its spawn snapshot is its starting value.
        if same_tick.get('kind') == 'COMBATANT_SNAPSHOT' and same_tick.get('instance') not in hp:
            track_hp(hp, maximum, same_tick)
    tick_hp, tick_max = dict(hp), dict(maximum)
    for same_tick in rows[start:end]:
        if not own_heal(same_tick):
            track_hp(tick_hp, tick_max, same_tick)

    living = set(rec.living_before(line, camp))
    if target not in living:
        return 'ambiguous', 'target is not among the living allies', {}
    caster = known(row.get('src_instance'))

    def read(candidates):
        before = lowest_reading(candidates, target, hp, maximum)
        after = lowest_reading(candidates, target, tick_hp, tick_max)
        if before[1] == 'HP not known for every living ally':
            return before
        if (after[2], after[0]) != (before[2], before[0]):
            return ('ambiguous', 'HP changed in the same tick: order of events not recorded', before[2], before[3])
        return before

    everyone = read(living)
    values, by_hp = everyone[3]
    details = {'hp': values, 'lowest': sorted(everyone[2]), 'lowest_absolute_hp': target in by_hp}
    # The skill text does not say whether summoned units or the caster are candidates: when either
    # reading would change the outcome, the case stays open.
    if living & rec.summoned and read(living - rec.summoned)[0] != everyone[0]:
        return 'ambiguous', 'summoned allies: whether they count as allies is open', details
    if caster in living and caster != target and read(living - {caster})[0] != everyone[0]:
        return 'ambiguous', 'the caster counting as a candidate is not stated', details
    return everyone[0], everyone[1], details


def lowest_hp_heal(rec, rule):
    params = rule['params']
    trials = []
    for line, row in enumerate(rec.rows, 1):
        if not (row.get('kind') == 'HEAL' and row.get('src') == params['src_hero']
                and skill_of(row, params['skill_prefix'])):
            continue
        outcome, reason, details = heal_target_verdict(rec, line, row, rule)
        trials.append(rec.record(line, outcome, reason, target=row.get('dst_instance'),
                                 target_hero=row.get('dst'), **details))
    return trials


def ingot_heal(rec, rule):
    params = rule['params']
    trials = []
    for line, row in enumerate(rec.rows, 1):
        if not (row.get('kind') == 'HEAL' and row.get('src') == params['src_hero']
                and str(row.get('skill')) == params['skill'] and row.get('heal_type') == 'hp'):
            continue
        source, target = rec.camp_set(row, 'src_'), rec.camp_set(row, 'dst_')
        before, maximum = integer(row.get('before')), integer(row.get('max_hp'))
        details = dict(before=row.get('before'), max_hp=row.get('max_hp'), target=row.get('dst_instance'),
                       target_hero=row.get('dst'))
        if len(source) != 1 or len(target) != 1:
            trials.append(rec.record(line, 'ambiguous', 'camp of healer or target not known', **details))
        elif source != target:
            trials.append(rec.record(line, 'ineligible', 'target is not in the healer\'s camp', **details))
        elif before is None or maximum is None or maximum <= 0:
            trials.append(rec.record(line, 'unobservable', 'HP before the heal not recorded', **details))
        else:
            trials.append(rec.record(line, 'confirmed' if before * 2 < maximum else 'failed', **details))
    return trials


def inviolable_state(rec, rule):
    params = rule['params']
    seen, trials = set(), []
    for line, row in enumerate(rec.rows, 1):
        if not (row.get('kind') == 'FEATURE_ENTER' and row.get('hero') == params['hero']
                and row.get('feature') == params['feature']):
            continue
        instance = known(row.get('instance'))
        state = dict(item.split(':', 1) for item in str(row.get('self_state', '')).split(',') if ':' in item)
        if not instance or instance in seen or 'cdTimeLength' not in state or 'hpRate' not in state:
            continue
        seen.add(instance)
        if rec.camp_set(row, '') != {'1'}:
            trials.append(rec.record(line, 'ineligible', 'not an allied Venus', actor=instance))
            continue
        cd, rate = integer(state['cdTimeLength']), integer(state['hpRate'])
        ok = cd == params['cd_length'] and rate in params['hp_rates']
        trials.append(rec.record(line, 'confirmed' if ok else 'failed', cd_length=state['cdTimeLength'],
                                 hp_rate=state['hpRate'], actor=instance))
    return trials


def inviolable_trigger(rec, rule):
    """Each application of Venus's immunity buff: was the passive ready and the damage counter over the threshold?"""
    params = rule['params']
    hp, maximum, state, trials, seen = {}, {}, {}, [], set()
    by_ms = {}
    for row in rec.rows:
        by_ms.setdefault(row.get('ms'), []).append(row)
    for line, row in enumerate(rec.rows, 1):
        track_hp(hp, maximum, row)
        kind, instance = row.get('kind'), known(row.get('instance'))
        if (kind == 'FEATURE_ENTER' and row.get('hero') == params['hero'] and row.get('feature') == params['feature']
                and instance):
            fields = dict(item.split(':', 1) for item in str(row.get('self_state', '')).split(',') if ':' in item)
            if 'lostMaxHp' in fields and 'cdTime' in fields:
                state[instance] = fields
            continue
        if not (kind == 'BUFF_ADD' and row.get('src') == params['hero'] and row.get('dst') == params['hero']
                and row.get('via') == 'data'):
            continue
        target = known(row.get('dst_instance'))
        fields = state.get(target)
        if not target or not fields or str(row.get('id')) != str(fields.get('invincibleBuffId')):
            continue
        if (target, row.get('ms')) in seen:
            continue
        seen.add((target, row.get('ms')))
        if rec.camp_set(row, 'dst_') != {'1'}:
            trials.append(rec.record(line, 'ineligible', 'not an allied Venus', actor=target))
            continue
        lost, threshold, cooldown = integer(fields.get('lostHp')), integer(fields['lostMaxHp']), integer(fields['cdTime'])
        hit = sum(integer(r.get('out')) or 0 for r in by_ms.get(row.get('ms'), [])
                  if r.get('kind') == 'DAMAGE' and r.get('dst_instance') == target)
        after = next((integer(r.get('after')) for r in by_ms.get(row.get('ms'), [])
                      if r.get('kind') == 'HIT_APPLIED' and r.get('dst_instance') == target), None)
        details = dict(actor=target, damage_before=fields.get('lostHp'), threshold=fields['lostMaxHp'],
                       hit=hit, cooldown_left=fields['cdTime'])
        if None in (lost, threshold, cooldown) or threshold <= 0:
            trials.append(rec.record(line, 'unobservable', 'passive counter not recorded', **details))
            continue
        ready, over = cooldown <= 0, lost + hit >= threshold
        if ready and over:
            trials.append(rec.record(line, 'confirmed', **details))
            continue
        # The relic adds a trigger the first time HP falls below 40 percent. When HP after the hit is
        # unknown or below that line, it could explain a trigger the base rule does not.
        top = maximum.get(target)
        if after is None or not top or after * 100 < top * params['relic_hp_percent']:
            trials.append(rec.record(line, 'ambiguous', 'the relic trigger below 40 percent HP could explain it',
                                     **details))
        else:
            trials.append(rec.record(line, 'failed', 'cooldown still running' if not ready else 'counter below threshold',
                                     hp_after=after, max_hp=top, **details))
    return trials


def share_of_max_hp(rec, rule):
    """A buff value or an effective heal of Venus, as a share of her max HP, against the share the skill text states."""
    params = rule['params']
    hp, maximum, trials, seen = {}, {}, [], set()
    by_ms = {}
    for row in rec.rows:
        by_ms.setdefault(row.get('ms'), []).append(row)
    expected = params['expected_percent']
    for line, row in enumerate(rec.rows, 1):
        track_hp(hp, maximum, row)
        kind, target = row.get('kind'), known(row.get('dst_instance'))
        if params['kind'] == 'buff':
            hit = (kind == 'BUFF_ADD' and str(row.get('id')) == params['buff_id'] and row.get('src') == params['hero']
                   and row.get('dst') == params['hero'])
        else:
            hit = (kind == 'HEAL' and str(row.get('skill')) == params['skill'] and row.get('src') == params['hero']
                   and row.get('dst') == params['hero'] and row.get('heal_type') == params['heal_type'])
        if not hit or not target or (target, row.get('ms'), kind, row.get('id')) in seen:
            continue
        seen.add((target, row.get('ms'), kind, row.get('id')))
        if rec.camp_set(row, 'dst_') != {'1'} and rec.camp_set(row, 'src_') != {'1'}:
            trials.append(rec.record(line, 'ineligible', 'not an allied Venus', actor=target))
            continue
        top = next((integer(r.get('max_hp')) for r in by_ms.get(row.get('ms'), [])
                    if r.get('kind') == 'HEAL' and r.get('dst_instance') == target and integer(r.get('max_hp'))),
                   None) or integer(row.get('max_hp')) or maximum.get(target)
        value = integer(row.get('value')) if params['kind'] == 'buff' else integer(row.get('effective'))
        details = dict(actor=target, value=value, max_hp=top)
        if value is None or not top:
            trials.append(rec.record(line, 'unobservable', 'value or max HP not recorded', **details))
            continue
        if params['kind'] == 'heal':
            before = integer(row.get('before'))
            if before is None or before + value >= top:
                trials.append(rec.record(line, 'ineligible', 'the heal reached max HP, so its size is capped', **details))
                continue
        share = value * 100 / top
        within = abs(share - expected) <= expected * params['tolerance_percent'] / 100
        trials.append(rec.record(line, 'confirmed' if within else 'failed', share_percent=round(share, 2), **details))
    return trials


def adoration_target(rec, rule):
    """At battle start Venus marks the enemy with the highest ATK; compare the marked unit with the enemy snapshots."""
    params = rule['params']
    atk, trials, seen = {}, [], set()
    # Spawn snapshots can be written after the marker row within the same millisecond, so read them first.
    for row in rec.rows:
        instance = known(row.get('instance'))
        if (row.get('kind') == 'COMBATANT_SNAPSHOT' and instance and str(row.get('camp')) == '-1'
                and row.get('hero') != MAIN_PLAYER and instance not in rec.summoned
                and (integer(row.get('ms')) or 0) <= params['start_window_ms'] and integer(row.get('Atk')) is not None):
            atk.setdefault(instance, integer(row.get('Atk')))
    for line, row in enumerate(rec.rows, 1):
        kind = row.get('kind')
        if not (kind == 'BUFF_ADD' and str(row.get('id')) == params['buff_id'] and row.get('src') == params['hero']):
            continue
        target, source = known(row.get('dst_instance')), known(row.get('src_instance'))
        if not target or (source, target) in seen:
            continue
        seen.add((source, target))
        details = dict(target=target, target_hero=row.get('dst'), ms=row.get('ms'))
        if rec.camp_set(row, 'src_') != {'1'}:
            trials.append(rec.record(line, 'ineligible', 'not an allied Venus', **details))
        elif integer(row.get('ms')) is None or integer(row.get('ms')) > params['start_window_ms']:
            trials.append(rec.record(line, 'ineligible', 'not applied at battle start', **details))
        elif target not in atk or len(atk) < 1:
            trials.append(rec.record(line, 'unobservable', 'ATK of the marked enemy not recorded', **details))
        else:
            best = max(atk.values())
            leaders = [i for i, v in atk.items() if v == best]
            if atk[target] == best and len(leaders) > 1:
                trials.append(rec.record(line, 'ambiguous', 'equal highest ATK: the choice among them is not stated',
                                         target_atk=atk[target], highest=best, **details))
            else:
                trials.append(rec.record(line, 'confirmed' if atk[target] == best else 'failed',
                                         target_atk=atk[target], highest=best, enemies=len(atk), **details))
    return trials


CLASSIFIERS = {
    'mazu.injured_callback_hp_rise.v1': mazu_heal,
    'zeus.hits_per_living_enemy.v1': zeus_hits,
    'heket.replacement_at_base_limit.v1': heket_replacement,
    'athena.first_cast_shield_targets.v1': athena_shield,
    'chaos.post_expansion_multiplier_rise.v1': chaos_multiplier,
    'dionysus.heal_target_lowest_hp_ratio.v1': lowest_hp_heal,
    'hephaestus.heal_target_lowest_hp_ratio.v1': lowest_hp_heal,
    'caishen.ingot_heal_below_half_hp.v1': ingot_heal,
    'venus.inviolable_state_level4.v1': inviolable_state,
    'venus.inviolable_trigger_conditions.v1': inviolable_trigger,
    'venus.sanctuary_shield_share.v1': share_of_max_hp,
    'venus.adoration_target_highest_atk.v1': adoration_target,
    'venus.morning_star_shield_share.v1': share_of_max_hp,
    'venus.morning_star_regen_share.v1': share_of_max_hp,
}


def classify(rows, events_file, catalog, profile_heroes=None, relic=None):
    rec = Recording(rows, events_file)
    rec.profile_heroes = profile_heroes or {}
    rec.relic = relic or {}
    return {rule_id: CLASSIFIERS[rule_id](rec, rule) for rule_id, rule in catalog['opportunity_rules'].items()}
