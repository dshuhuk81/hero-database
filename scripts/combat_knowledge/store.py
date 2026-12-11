"""Offline pilot. Import versioned sources once, then render attributed guide excerpts."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

OBSERVED = {
    "venus": "Selbstanwendungen der im Venus-Passivzustand gespeicherten Immunitäts-Buff-ID",
    "zeus": "positive gegnerbezogene Schadensberechnungen mit explizitem Skill 50051x im Zeitfenster 0–10 s",
    "chaos": "weitere Starts von Universal Ruin derselben Chaos-Instanz nach ihrem ersten Start",
    "heket": "unterschiedliche Froschinstanzen mit Heqet als aufgezeichnetem Besitzer",
    "athena": "Anwendungen des Schild-Buffs 20062401 mit Athena als Quelle",
    "mazu": "Heilungsereignisse 20133x von Mazu mit positiver effektiver Heilung an Verbündeten",
}


ROOT = Path(__file__).resolve().parents[2]
RULES = Path(__file__).with_name("rules.json")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS revision (
            claim TEXT, hash TEXT, body TEXT NOT NULL, PRIMARY KEY (claim, hash));
        CREATE TABLE IF NOT EXISTS current (
            claim TEXT PRIMARY KEY, hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS battle (
            capture_id TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS battle_source
            ON battle(json_extract(body, '$.source_sha256'));
    """)


def revision(db, claim, body):
    version = digest(body)
    db.execute("INSERT OR IGNORE INTO revision VALUES (?, ?, ?)", (claim, version, encode(body)))
    db.execute("INSERT OR REPLACE INTO current VALUES (?, ?)", (claim, version))
    return {"claim_id": claim, "revision": version}


DECIDED = ("confirmed", "failed")
ELIGIBLE = DECIDED + ("unobservable",)
CONTEXT_DIMENSIONS = ("mode", "client_build", "investment")


def independence_key(battle):
    """Fights sharing mode, stage and seed are treated as one independent observation."""
    context = battle["context"]
    if context.get("seed") in (None, ""):
        return ("source", battle["source_sha256"])
    return ("seed", context.get("mode"), context.get("stage"), str(context["seed"]))


def missing(value):
    return value in (None, "") or (isinstance(value, dict) and all(missing(item) for item in value.values()))


def dimension_value(context, rule, name):
    """Context value for a dimension; hero_* dimensions resolve for the rule's own hero."""
    if name == "hero_development":
        value = (context.get("development") or {}).get(rule["hero"])
    elif name == "hero_relic":
        # A relic measured by the lineup probe wins over the user's profile entry.
        value = (context.get("relic") or {}).get(rule["hero"])
        if missing(value):
            value = ((context.get("profile_heroes") or {}).get(rule["hero"]) or {}).get("relic")
    else:
        value = context.get(name)
    return encode(value) if isinstance(value, (dict, list)) and not missing(value) else value


def assess(rule, counts, confirming, decided_contexts, confirming_contexts):
    """Status from evidence structure, never from an event-count threshold.

    - unknown: no decided opportunity.
    - contradicted: at least one failure; confirmations and failures stay linked.
    - supported: no failure, confirmations in at least two independent battles, every scope
      dimension (validity scope such as client_build) known in all decided battles, and every
      coverage dimension showing at least two known values among confirming battles.
    - observed: confirmations that do not meet the supported conditions.
    validated needs a recorded controlled comparison and is never assigned here.
    """
    if not counts["confirmed"] and not counts["failed"]:
        return "unknown", ["no decided opportunity"], {}
    if counts["failed"]:
        return "contradicted", ["at least one eligible opportunity contradicts the expected outcome"], {}
    reasons, scope = [], {}
    if len(confirming) < 2:
        reasons.append("confirmations come from a single independent battle")
    for name in rule.get("scope_dimensions", []):
        values = [dimension_value(context, rule, name) for context in decided_contexts]
        unknown = sum(1 for value in values if missing(value))
        if unknown:
            reasons.append(f"{name} unknown in {unknown} of {len(values)} decided battles")
        else:
            scope[name] = sorted({str(value) for value in values})
    for name in rule.get("coverage_dimensions", []):
        values = {str(value) for value in (dimension_value(context, rule, name) for context in confirming_contexts)
                  if not missing(value)}
        if len(values) < 2:
            reasons.append(f"{name}: confirmations only in {sorted(values) or ['unknown']}")
    return ("observed" if reasons else "supported"), reasons, scope


def contradiction_analysis(rule, confirmed_values, failed_values, counts):
    """Values that occur with failures but never with confirmations: candidate unknown conditions."""
    separating = {}
    for dimension in sorted(failed_values):
        only = sorted(failed_values[dimension] - confirmed_values.get(dimension, set()) - {"unknown"})
        if only:
            separating[dimension] = only
    return {
        "confirmations": counts["confirmed"], "failures": counts["failed"],
        "failure_only_values": separating,
        "candidate_explanations": rule.get("alternatives", []),
        "note": "Separating values are a hypothesis for an unknown condition, not an explanation.",
    }


def aggregate(rule_id, rule, battles):
    """Evidence for one rule over stored battles. Counts no thresholds and no confidence score."""
    counts = dict.fromkeys(("confirmed", "failed", "ineligible", "ambiguous", "unobservable"), 0)
    decided, confirming, reasons, counterexamples = set(), set(), {}, []
    coverage = {dimension: {} for dimension in CONTEXT_DIMENSIONS}
    contexts = set()
    decided_contexts, confirming_contexts = {}, {}
    analysed = (["stage"] + list(rule.get("scope_dimensions", [])) + list(rule.get("coverage_dimensions", []))
                + list(CONTEXT_DIMENSIONS))
    observed_values = {"confirmed": {}, "failed": {}}
    for battle in battles:
        trials = battle.get("opportunities", {}).get(rule_id, [])
        for trial in trials:
            counts[trial["outcome"]] += 1
            if trial.get("reason"):
                reasons[trial["reason"]] = reasons.get(trial["reason"], 0) + 1
            if trial["outcome"] == "failed":
                counterexamples.append({"ref": f"{trial['file']}:{trial['line']}", "details": trial["details"]})
            if trial["outcome"] in DECIDED:
                values = {name: dimension_value(battle["context"], rule, name) for name in analysed}
                values.update({name: trial["details"].get(name) for name in rule.get("detail_dimensions", [])})
                for name, value in values.items():
                    label = "unknown" if missing(value) else str(value)
                    observed_values[trial["outcome"]].setdefault(name, set()).add(label)
        if not any(trial["outcome"] in DECIDED for trial in trials):
            continue
        key = independence_key(battle)
        decided.add(key)
        decided_contexts[key] = battle["context"]
        if any(trial["outcome"] == "confirmed" for trial in trials):
            confirming.add(key)
            confirming_contexts[key] = battle["context"]
        values = tuple(battle["context"].get(dimension) for dimension in CONTEXT_DIMENSIONS)
        for dimension, value in zip(CONTEXT_DIMENSIONS, values):
            label = "unknown" if value in (None, "") else str(value)
            coverage[dimension][label] = coverage[dimension].get(label, 0) + 1
        if all(value not in (None, "") for value in values):
            contexts.add(values)
    status, status_reasons, scope = assess(rule, counts, confirming, list(decided_contexts.values()),
                                           list(confirming_contexts.values()))
    extra = {}
    spec = rule.get("observed_value")
    if spec:
        # What the decided cases actually measured, so a guide can state the value itself.
        tally = {}
        for battle in battles:
            for trial in battle.get("opportunities", {}).get(rule_id, []):
                value = trial["details"].get(spec["detail"]) if trial["outcome"] in DECIDED else None
                if isinstance(value, (int, float)):
                    key = round(value, spec.get("decimals", 1))
                    tally[key] = tally.get(key, 0) + 1
        extra["observed_value"] = {
            "name": spec["detail"], "unit": spec["unit"],
            "values": [{"value": v, "count": c} for v, c in sorted(tally.items(), key=lambda item: (-item[1], item[0]))][:4],
            "distinct": len(tally),
        }
    if status == "contradicted":
        extra["contradiction"] = contradiction_analysis(rule, observed_values["confirmed"],
                                                        observed_values["failed"], counts)
    return {
        "rule": rule_id, "hero": rule["hero"], "mechanic": rule["mechanic"], "level": 3,
        "claim_type": "mechanical_rule", "statement": rule["question"],
        "summary": rule.get("guide_summary"), "status": status,
        "status_reasons": status_reasons, "scope": scope, **extra,
        "eligibility": rule["eligibility"], "outcome": rule["outcome"],
        "evidence": dict(counts, eligible=sum(counts[name] for name in ELIGIBLE),
                         independent_battles=len(decided), battles_with_confirmation=len(confirming),
                         distinct_known_contexts=len(contexts)),
        "coverage": coverage, "counterexamples": counterexamples,
        "unresolved_reasons": dict(sorted(reasons.items())),
        "alternatives": rule.get("alternatives", []), "limitations": rule.get("limitations", []),
    }


def consolidate(db, report, root=ROOT, catalog=None):
    if report.get("schema_version") != 2 or not isinstance(report.get("battles"), list):
        raise ValueError("Expected battle observation report schema 2, rerun combat_knowledge_poc.py")
    catalog = catalog or json.loads(RULES.read_text())
    sources, review = {}, {}
    with db:
        for hero, (skill_id, mechanic) in catalog["bindings"].items():
            file = Path("src/data/heroes") / (hero + ".json")
            data = json.loads((root / file).read_text())
            skill = next(s for s in data["skills"] if s["id"] == skill_id)
            source = revision(db, hero + "." + skill_id, {
                "hero": hero, "level": 1, "status": "declared", "game_version": None,
                "source": f"{file}#skills[id={skill_id}]", "name": skill["name"],
                "statement": skill["description"], "upgrades": skill.get("upgrades"),
            })
            ontology = dict.fromkeys(catalog.get("ontology_fields", ()))
            binding = catalog.get("declared_mechanics", {}).get(hero, {})
            reviewed = binding.get("source_digest") == digest([skill["description"], skill.get("upgrades")])
            review[hero] = "reviewed" if reviewed else ("changed" if binding else "unreviewed")
            if reviewed:
                ontology.update(binding["properties"])
            ontology.update(source=source["claim_id"], provenance=[source])
            sources[hero] = [source]
            sources[hero].append(revision(db, hero + "." + mechanic, {
                "hero": hero, "mechanic": mechanic, "ontology": ontology, "status": "unknown", "depends_on": [source],
                "analysis_version": catalog["version"], "binding_reviewed": reviewed,
                **catalog["templates"][mechanic],
                "validation": "Check the predicted outcome in eligible opportunities with complete observables; retain counterexamples and compare matched conditions.",
            }))
        for battle in report["battles"]:
            key = battle["capture_id"]
            content = encode(battle)
            if not key:
                raise ValueError("Missing capture ID")
            fingerprint = battle["source_sha256"]
            previous = db.execute("SELECT body FROM battle WHERE capture_id=?", (key,)).fetchone()
            if previous and json.loads(previous[0]).get("source_sha256") != fingerprint:
                raise ValueError(f"Conflicting capture revision {key}, review both input reports")
            if previous:
                # Same source file, newer analysis: replace it. Claims keep their revision history.
                db.execute("UPDATE battle SET body=? WHERE capture_id=?", (content, key))
            else:
                duplicate = db.execute("SELECT capture_id FROM battle WHERE json_extract(body, '$.source_sha256')=?",
                                       (fingerprint,)).fetchone()
                if duplicate:
                    raise ValueError(f"Source already imported as {duplicate[0]}, review alias {key}")
                db.execute("INSERT INTO battle VALUES (?, ?)", (key, content))
            for hero, obs in battle["observations"].items():
                if not obs["count"]:
                    continue
                context = battle["context"]
                revision(db, f"{hero}.observed.{key}", {
                    "level": 2, "status": "observed", "hero": hero, "capture_id": key,
                    "statement": f"{obs['count']} {OBSERVED[hero]}.",
                    "source": obs["evidence"][0], "source_sha256": fingerprint,
                    "mode": context["mode"], "stage": context["stage"], "game_version": context["client_build"],
                    "analysis_version": report["schema_version"],
                })
        battles = [json.loads(body) for (body,) in db.execute("SELECT body FROM battle ORDER BY capture_id")]
        for rule_id, rule in catalog.get("opportunity_rules", {}).items():
            body = aggregate(rule_id, rule, battles)
            body.update(depends_on=sources.get(rule["hero"], []), analysis_version=catalog["version"])
            state = review.get(rule["hero"], "unreviewed")
            if state == "changed":
                # Skill text no longer matches the reviewed binding: keep the evidence, flag the claim.
                body.update(status_before_review=body["status"], status="outdated")
                body["status_reasons"] = body["status_reasons"] + [
                    "skill text changed since the mechanic binding was reviewed; evidence kept for review"]
            elif state == "unreviewed":
                body["status_reasons"] = body["status_reasons"] + ["mechanic binding not reviewed"]
            revision(db, rule_id, body)


def rule_evidence(db, rule_id):
    row = db.execute("SELECT r.body FROM revision r JOIN current c ON c.claim=r.claim AND c.hash=r.hash "
                     "WHERE r.claim=?", (rule_id,)).fetchone()
    return json.loads(row[0]) if row else None


def export_snapshot(db):
    """Claims the hero guide may cite, reduced to ids, status, counts and limitations.

    Declared skill claims are keyed `claim@<revision prefix>` so a guide citing an old skill
    text stops resolving once the text changes. Rule claims keep their rule id; their counts
    are what a guide statement has to match. Per-fight observations, source references and
    counterexample details stay in the store.
    """
    claims = {}
    for claim, version, raw in db.execute("""
        SELECT r.claim, r.hash, r.body FROM revision r JOIN current c
        ON c.claim=r.claim AND c.hash=r.hash ORDER BY r.claim
    """):
        body = json.loads(raw)
        if body.get("claim_type") == "mechanical_rule":
            evidence = body.get("evidence", {})
            claims[claim] = {
                "type": "rule", "status": body["status"], "hero": body.get("hero"),
                "mechanic": body.get("mechanic"), "summary": body.get("summary"),
                "coverage": {"mode": body.get("coverage", {}).get("mode", {})},
                "evidence": {key: evidence.get(key, 0) for key in
                             ("eligible", "confirmed", "failed", "ambiguous", "independent_battles")},
                "limitations": body.get("limitations", []), "scope": body.get("scope", {}),
                "statusReasons": body.get("status_reasons", []),
                **({"observedValue": body["observed_value"]} if body.get("observed_value") else {}),
            }
        elif body.get("status") == "declared":
            claims[f"{claim}@{version[:12]}"] = {"type": "declared", "status": "declared", "hero": body.get("hero")}
        elif body.get("mechanic") and not body.get("capture_id"):
            claims[claim] = {"type": "hypothesis", "status": body["status"], "hero": body.get("hero"),
                             "mechanic": body["mechanic"]}
    return {"version": 1, "claims": claims}


def guide(db, hero):
    result = []
    for claim, version, raw in db.execute("""
        SELECT r.claim, r.hash, r.body FROM revision r JOIN current c
        ON c.claim=r.claim AND c.hash=r.hash ORDER BY r.claim
    """):
        row = json.loads(raw)
        if row["hero"] != hero:
            continue
        if row.get("rule"):
            ev = row["evidence"]
            result.append(
                f"Prüfregel {row['rule']} ({row['status']}): {row['statement']} "
                f"{ev['eligible']} berechtigte Fälle in {ev['independent_battles']} unabhängigen Kämpfen: "
                f"{ev['confirmed']} bestätigt, {ev['failed']} Gegenbeispiele, {ev['unobservable']} ohne "
                f"beobachtbares Ergebnis; {ev['ambiguous']} unklar, {ev['ineligible']} nicht berechtigt. "
                f"Begründung: {'; '.join(row.get('status_reasons', [])) or 'keine'}. "
                f"Grenzen: {' '.join(row['limitations']) or 'keine dokumentiert'} · Claim {claim}@{version[:12]}")
        elif row.get("status") == "observed":
            source = row["source"]
            result.append(f"Aufzeichnung {row['capture_id']} ({row['mode']}, {row['stage']})"
                          f" · {row['statement']} Quelle: {source['file']}:{source['line']}"
                          f" · Claim {claim}@{version[:12]}")
        if row.get("status") == "declared":
            result.append(f"**{row['name']}** (laut Skilltext, Basisbeschreibung). {row['statement']}\n\n"
                          f"Quelle: {row['source']} · Claim {claim}@{version[:12]}")
    if not result:
        raise ValueError(f"Keine deklarierte Aussage für {hero}")
    return "\n\n".join(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--import-report", type=Path)
    actions.add_argument("--guide", metavar="HERO")
    actions.add_argument("--hypotheses", action="store_true")
    actions.add_argument("--export-snapshot", action="store_true",
                         help="print the claims a hero guide may cite as JSON")
    args = parser.parse_args()
    if args.import_report:
        db = sqlite3.connect(args.database)
        try:
            initialize(db)
            consolidate(db, json.loads(args.import_report.read_text()))
        finally:
            db.close()
    else:
        db = sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if args.guide:
                print(guide(db, args.guide))
            elif args.export_snapshot:
                print(json.dumps(export_snapshot(db), indent=2, sort_keys=True))
            else:
                for (raw,) in db.execute("SELECT body FROM revision JOIN current USING(claim, hash) ORDER BY claim"):
                    if json.loads(raw).get("mechanic"):
                        print(raw)
        finally:
            db.close()


if __name__ == "__main__":
    main()
