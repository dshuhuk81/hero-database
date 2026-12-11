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


def consolidate(db, report, root=ROOT, catalog=None):
    if report.get("schema_version") != 1 or not isinstance(report.get("battles"), list):
        raise ValueError("Expected battle observation report schema 1")
    catalog = catalog or json.loads(RULES.read_text())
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
            if reviewed:
                ontology.update(binding["properties"])
            ontology.update(source=source["claim_id"], provenance=[source])
            revision(db, hero + "." + mechanic, {
                "hero": hero, "mechanic": mechanic, "ontology": ontology, "status": "unknown", "depends_on": [source],
                "analysis_version": catalog["version"], "binding_reviewed": reviewed,
                **catalog["templates"][mechanic],
                "validation": "Check the predicted outcome in eligible opportunities with complete observables; retain counterexamples and compare matched conditions.",
            })
        for battle in report["battles"]:
            key = battle["capture_id"]
            content = encode(battle)
            if not key:
                raise ValueError("Missing capture ID")
            previous = db.execute("SELECT body FROM battle WHERE capture_id=?", (key,)).fetchone()
            if previous and previous[0] != content:
                raise ValueError(f"Conflicting capture revision {key}, review both input reports")
            if previous:
                continue
            fingerprint = battle["source_sha256"]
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


def guide(db, hero):
    result = []
    for claim, version, raw in db.execute("""
        SELECT r.claim, r.hash, r.body FROM revision r JOIN current c
        ON c.claim=r.claim AND c.hash=r.hash ORDER BY r.claim
    """):
        row = json.loads(raw)
        if row["hero"] != hero:
            continue
        if row.get("status") == "observed":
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
            else:
                for (raw,) in db.execute("SELECT body FROM revision JOIN current USING(claim, hash) ORDER BY claim"):
                    if json.loads(raw).get("mechanic"):
                        print(raw)
        finally:
            db.close()


if __name__ == "__main__":
    main()
