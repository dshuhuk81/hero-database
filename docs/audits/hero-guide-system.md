# Hero-Guide-System: Bestandsaufnahme und Architektur

Stand: 11. Dezember 2026. Phase 1 (Audit, Wissensverfügbarkeit) und Phase 2 (Architektur) des Guide-Briefings. Keine UI, keine Änderung am Kampfanalyse-System. Die Kampfwissensbasis ist in [combat-knowledge.md](combat-knowledge.md) beschrieben.

Entscheidungen des Users: Guides ab dem neuen Helden Venus entstehen mit diesem System, die bestehenden Guides bleiben unverändert und werden nicht migriert. Proof of Concept mit Zeus, Heqet, Dionysus, Caishen und Hephaestus.

## 1. Bestand

| Bereich | Stand |
|---|---|
| Guides | 20 handgebaute Guide-Seiten in `src/pages/guides/` (plus Index), Liste aus `src/data/guides.ts`. Nidhogg, Ananke und Chaos nutzen das V2-Layout (`gx-`-Klassen, `src/styles/guide-v2.css`). |
| Guide-Komponenten | `src/components/guides/`: `EvidenceBadge`, `MechanicFlow`, `FightRecord`, `ModeRow`, `UptimeBars`, `VerdictCard`, `HeroChips`, `GuideSectionNav`. |
| Evidenzmodell der Guides | `design-system/guide-redesign/EVIDENCE_MODEL.md`: vier Status Confirmed, Observed, Community, Untested; ein Badge je Aussage; Observed nennt Kontext und "nicht garantiert". |
| Heldendaten | `src/data/heroes/<id>.json`: Skills mit `level2` bis `level4`, Relikt, Stats, Evolution. Redaktionell und teils von Hand: `coreMechanic.summary`, `synergies` (Tag-Namen), `synergyLinks`, `strengths`/`weaknesses`. |
| Tags | `src/data/tags.json` (39 Tags: SELF 15, ENEMY 10, TEAM 9, PLAYSTYLE 2, DEATH, REVIVE, SUMMON je 1), `tagCategories.json`, `tagRules.json`, geprüft von `validate:tags`. |
| Wissensbasis | `scripts/combat_knowledge/`: `rules.json` (Bindungen, Vorlagen, Ontologiefelder, `declared_mechanics` für 6 Helden, 5 Prüfregeln), `store.py` (SQLite, versionierte Aussagen, Abhängigkeitskanten), `opportunities.py`. |
| Kampfdaten | 35 Kämpfe in `fights/` (gitignored), je Kampf Kontext aus Build, Entwicklungsstand, Relikt, Artefakten, Thron und Team-Totem. |

Nicht vorhanden: ein Provider-Consumer-Modell (nur als Konzept im Audit), Mechanikdaten außerhalb der sechs gebundenen Helden, eine Zuordnung von Kampf-Skill-IDs zu Website-Skill-Slots für die drei neuen Helden.

## 2. Verfügbarkeitsmatrix

Legende: B = belegt (Spieldaten oder gemessen), A = ableitbar (Regel oder Text), L = Lücke.

| Guide-Abschnitt | Benötigtes Wissen | Quelle heute | Zeus | Heqet | Dionysus | Caishen | Hephaestus |
|---|---|---|---|---|---|---|---|
| At a Glance | Rolle, Identität, Hauptmechanik, Tags | Hero-JSON (Klasse, Rolle, `synergies`) | A | A (keine Tags gesetzt) | A | A | A |
| Core Mechanics | Trigger, Bedingung, Wirkung, Ziel, Skalierung | `declared_mechanics` | B (Mehrfachtreffer) | B (Froschgrenze) | L | L | L |
| Ability Interactions | Beziehungen zwischen eigenen Skills | kein Datenmodell | L | L | L | L | L |
| Combat Behavior | Zielwahl, Aktivierung, Zustände | Kampfdaten, 5 Regeln | B teilweise | B teilweise | L | L | L |
| Combat Capabilities | beschreibende Funktionen | Tags und Skilltexte | A | A | A | A | A |
| Dependencies / Limitations | Pflicht-, Förder-, Grenzbedingungen | `limitations` und `alternatives` je Regel | B | B | L | L | L |
| Scaling & Progression | Skill-Upgrades, Relikt, Breakpoints | Hero-JSON `level2` bis `level4`, Relikt | A | A | A | A | A |
| Interaction Potential | Provider und Consumer | nicht vorhanden | L | L | L | L | L |
| Practical Takeaways | Zusammenfassung belegter Aussagen | folgt aus den Abschnitten oben | B | B | L | L | L |

Kampfwissen je Held (Stand dieser Auswertung):

| Held | Prüfregel | Kampfdaten | Besonderheit |
|---|---|---|---|
| Zeus | `zeus.hits_per_living_enemy.v1`: *contradicted*, 68 bestätigt, 22 Gegenbeispiele, 14 Kämpfe | 26 Kämpfe | Skilltext sagt alle Einheiten, Beobachtung weicht in 22 Fällen ab. Der Guide muss die Abweichung zeigen. Relikt 41, Thron 30 gemessen. |
| Heqet | `heket.replacement_at_base_limit.v1`: *observed*, 6 von 6, 2 Kämpfe | 7 Kämpfe | Grenze 3, mit Relikt bis 5 (Stufe 4). Vielfalt bei den Modi fehlt, bisher nur Gildenboss. 55 Fälle sind Gleichstände bei vollen HP und sagen nichts aus. |
| Dionysus | keine | 4 Kämpfe als Mitspieler | Casts und Snapshots vorhanden, Skill-Slots nicht zugeordnet. |
| Caishen | keine | 15 Kämpfe als Mitspieler | wie Dionysus |
| Hephaestus | keine | 11 Kämpfe als Mitspieler | wie Dionysus |

Redaktionelle Altbestände in den Hero-JSONs sind keine Wissensquelle für den Generator. Beispiel: Zeus' `coreMechanic.summary` ("Most versatile unit ...") ist eine unbelegte Wertung und darf nicht in einen generierten Guide gelangen. Sie bleibt im Hero-JSON für die Detailseite und kommt in den redaktionellen Layer (Abschnitt 6).

## 3. Wissenslücken nach Art

Rohdaten:
- Aura-Radius und Positionen (Athena), Frosch-HP bei gleichzeitigen Ereignissen (nur Gleichstand erkennbar).
- Awakened Effects der Artefakte: in der Kampfeingabe nicht lesbar (`affix` leer). Bleiben eine Profilangabe oder fehlen.
- Provider-Consumer-Daten: nirgends erfasst.

Mechanisches Wissen:
- Dionysus, Caishen, Hephaestus: keine deklarierten Mechaniken in `rules.json`.
- Zeus: Ursache der 22 Gegenbeispiele offen (Modus, Zielheld, Echo-Schaden).
- Bedeutung von `race` (Suit) und der Frage Totem gegen Thron pro Held: Lesart, nicht bestätigt.

Transformationsregeln:
- Zuordnung Kampf-Skill-ID zu Website-Skill-Slot für die drei neuen Helden (nur mit dem User zu klären, siehe Notiz zur Skill-Icon-Zuordnung).
- Abbildung der Wissensstatus auf die Guide-Evidenzstufen (Abschnitt 5).
- Mechanik-Tags: Verhältnis von `tags.json` und den Mechanik-Kennungen der Ontologie (Abschnitt 4).

## 4. Content-Modell

Eine Datei je Held und Guide-Version, vorgeschlagen unter `src/data/guides/<heroId>.guide.json`. Die Datei ist ein committetes, generiertes Artefakt, kein Laufzeitergebnis: Der Build liest sie nur. Texte werden außerhalb des Builds erzeugt und geprüft, damit der Build deterministisch bleibt.

```json
{
  "heroId": "heket",
  "guideVersion": 1,
  "knowledge": { "store": "scripts/combat_knowledge/rules.json@<digest>", "analysisVersion": 1 },
  "maturity": "mechanical",
  "overview": { "mechanicTags": [], "statements": [] },
  "mechanics": [],
  "abilityLinks": [],
  "behavior": [],
  "dependencies": { "mandatory": [], "enabling": [], "amplifying": [], "limiting": [] },
  "progression": [],
  "gaps": [],
  "takeaways": [],
  "meta": { "generatedAt": "", "sectionHashes": {} }
}
```

Jede Aussage (`statement`) hat dieselbe Form:

```json
{
  "id": "heket.limit.relic",
  "section": "dependencies.amplifying",
  "text": "Das Relikt erhöht die Froschgrenze; bei Relikt Stufe 4 liegt sie bei 5.",
  "kind": "declared | derived | observed | conditional",
  "evidence": "confirmed | observed | untested",
  "scope": { "mode": ["alliance_boss"], "client_build": ["1.3.25 (1102719)"] },
  "claims": ["heket.skill_1@<digest>", "heket.replacement_at_base_limit.v1"],
  "dependsOn": ["src/data/heroes/heket.json#relic"],
  "hash": "<Hash aus Text, Quellen und Scope>"
}
```

Regeln:
1. Jede mechanische Aussage nennt mindestens einen `claim` oder einen Feldpfad im Hero-JSON. Ohne Quelle wird sie nicht veröffentlicht.
2. `kind` bestimmt die Erzeugung. `declared` (Zahlen, Tags, Upgrade-Stufen, Quellenstatus) wird deterministisch aus Spieldaten und Wissensbasis übernommen. Sprachlich zusammengefasst werden nur Überblick, Mechanik- und Abhängigkeitserklärungen und Takeaways, mit den Quellaussagen als einziger Fakten-Eingabe.
3. Diagramme (Mechanic Flow, Fortschritts-Zeitleiste, Skalierung) bestehen aus Knoten und Kanten, die auf Aussagen verweisen. Eine Kante ohne belegte Aussage wird nicht gerendert.
4. Mechanik-Tags kommen aus der bestehenden `tags.json` (`synergies` im Hero-JSON). Die Mechanik-Kennungen der Ontologie (zum Beispiel `summon_limit`, `multi_hit`) sind interne Kennungen für Regeln und keine zweite Tag-Taxonomie; ein Mapping von Kennung zu Tag wird dort gepflegt, wo beide existieren. Tags, die das Briefing wünscht und `tags.json` nicht kennt (On Death, On Hit, Execute, Reflect), werden nicht angelegt, bis ein Held sie braucht.
5. `maturity` (`static`, `mechanical`, `combat`) folgt aus vorhandenen Aussagen: `static` nur Spieldaten, `mechanical` zusätzlich deklarierte Mechaniken, `combat` zusätzlich mindestens eine Aussage mit Kampfbeleg. Es gibt keine Prozentwerte und keine Gesamtnote.

## 5. Abbildung der Wissensstatus

| Wissensstand | Guide-Darstellung |
|---|---|
| deklarierter Skilltext, Digest passt | Confirmed |
| aus Regeln ableitbar, ohne Kampfbeleg | Untested, Label "Interpretation" |
| Prüfregel *observed* oder *supported* | Observed, mit Kontext (Modus, Build) und Fallzahl; *supported* ändert nur die Beschreibung, nicht das Badge |
| Prüfregel *contradicted* | Confirmed für den Text plus Hinweis "Beobachtung weicht ab" mit Zähler; **Entscheidung offen, ob ein eigenes Badge nötig ist** |
| *unknown* | wird nicht veröffentlicht, höchstens als Lücke genannt, wenn sie das Verständnis betrifft |
| *outdated* (Digest passt nicht) | wird nicht veröffentlicht, Abschnitt als betroffen markiert |
| *validated* | wird vom System nie vergeben, also nie im Guide |
| Community | wird vom Generator nicht erzeugt, nur im redaktionellen Layer |

## 6. Pipeline, Prüfung, Aktualisierung

Pipeline: Wissensbasis und Hero-JSON laden, Aussagen und Status je Held auflösen, Aussagen gruppieren, Abschnitte ableiten, Texte erzeugen, prüfen, als `<heroId>.guide.json` schreiben.

Prüfungen als Test (node:test, wie bei den Ratings): Quelle je Aussage vorhanden; Zahlen im Text gleich den Quelldaten; Bedingungen und Grenzen der Quellaussage bleiben erhalten; keine *unknown*- oder *outdated*-Aussage veröffentlicht; keine Aussage mit stärkerem Status als die Quelle; Diagrammkanten nur mit Quelle; keine Wertungswörter ohne Beleg (Tier, "best", "must-have"); leere Abschnitte nicht gerendert; redaktionelle Inhalte werden nicht überschrieben.

Umgesetzt (11. Dezember 2026): `scripts/hero-guide/validateGuide.mjs` mit `tests/hero-guide.test.mjs` (`npm run test:hero-guide`). Der Validator prüft Quelle, Evidenzobergrenze, Zahlen, Stichprobe, Grenzen, Abweichungsangabe, Wertungswörter, Takeaways und Diagrammkanten. Bekannte Grenze: Die Zahlenprüfung vergleicht Zahlen gegen die zitierten Quellen, nicht ihren Zusammenhang; eine Zahl, die irgendwo im zitierten Skilltext steht, wird akzeptiert, auch wenn sie dort etwas anderes bedeutet. Der Inhalt der Aussagen bleibt deshalb Teil der Prüfung durch den Generator und die Durchsicht.

Wissensauszug (11. Dezember 2026): `python3 scripts/combat_knowledge/store.py <datenbank> --export-snapshot` gibt als JSON die Claims aus, die ein Guide zitieren darf: Regeln mit Status, Zählwerten, Grenzen und Scope, deklarierte Skill-Claims unter `<claim>@<Revisions-Präfix>` (ein geänderter Skilltext löst die alte Kennung nicht mehr auf) und Hypothesen mit Status. Einzelkampf-Beobachtungen, Quellverweise und Gegenbeispiel-Details bleiben im Speicher. Der Validator liest diesen Auszug als `snapshot`.

Generator (11. Dezember 2026): `scripts/hero-guide/generateGuide.mjs` (rein, deterministisch, ohne Sprachmodell) und `scripts/hero-guide/generate.mjs` (`npm run guide:generate -- <heroId>... [--check]`, schreibt erst nach bestandener Prüfung). Er arbeitet für jeden Helden gleich und braucht nur Hero-JSON und Wissensauszug. Je Held wird nichts Eigenes gebaut; ein neuer Held erscheint, sobald seine Datei existiert. Aus den Spieldaten kommen Überblick (Faction, Role, Class), Skilltexte unverändert (Confirmed), Upgrades je Stufe (Progression) und Relikt (Abhängigkeiten, amplifying). Aus dem Wissensauszug kommen Prüfregeln mit Status observed, supported oder contradicted als feste Sätze über die Zähler des Stores (Verhalten) und alles Unklare als Lücke: Fälle ohne Ergebnis, Regeln mit Status unknown, Hypothesen ohne Regel. Der Auszug trägt dafür `summary` (Klartext, was geprüft wurde, `guide_summary` in `rules.json`), `mechanic` und die Modus-Abdeckung. Der Reifegrad ergibt sich aus dem Vorhandenen (static, mechanical, combat). Nicht erzeugt werden Takeaways, Diagrammkanten und Abhängigkeiten außer dem Relikt; sie brauchen eine sprachliche oder redaktionelle Stufe.

Aktualisierung: Jeder Aussage ist ein Hash aus Text, Quellaussagen und Scope zugeordnet. Der Store kennt bereits Abhängigkeitskanten (Aussage zu Skillquelle und Hypothese) und markiert Aussagen als *outdated*, wenn der Skilltext-Digest nicht mehr passt. Der Generator erzeugt nur die Abschnitte neu, deren Quell-Hashes sich geändert haben. Ein neuer Kampf ändert nur die Zähler und Statuswerte der betroffenen Regel.

Redaktioneller Layer: getrennte Datei `<heroId>.notes.json` mit eigenen Aussagen (Community, Testnotizen). Der Generator schreibt sie nie; ändert sich eine Quelle, auf die eine Notiz verweist, wird sie zur Prüfung markiert.

## 7. Wiederverwendung und neue Teile

Wiederverwendbar: `EvidenceBadge`, `MechanicFlow`, `FightRecord`, `ModeRow`, `GuideSectionNav`, `guide-v2.css`, Evidenzmodell, `tags.json`, Hero-Daten der Detailseite.

Neu: Guide-Daten (Abschnitt 4), Generator und Prüfungen, ein Renderer, der aus Aussagen und Kanten Abschnitte baut.

Abweichung vom V2-Layout: Die V2-Guides enthalten eine Wertung ("Is he worth building?", Verdict & Investment). Das Briefing schließt Wertungen und Investment-Empfehlungen aus. Der neue Guide hat deshalb andere Abschnitte (Überblick, Mechanik, Abhängigkeiten, Progression, Lücken) und verwendet die Komponenten ohne `VerdictCard`.

## 8. Entscheidungen

Entschieden am 11. Dezember 2026:
1. *contradicted*: Die Ursache einer Abweichung ist meist unbekannt, deshalb bekommt sie keine Wertung und kein eigenes Badge. Der Skilltext bleibt Confirmed, daneben steht eine neutrale Zeile mit Zähler ("Observed: deviates in 22 of 90 eligible cases, cause not established"). Ein Label wie "falsch" oder "Skilltext stimmt nicht" ist ausgeschlossen, solange die Alternativen der Regel nicht ausgeschlossen sind.
2. Sprache: zunächst nur Englisch.
3. Ablageort: `src/data/guides/<heroId>.guide.json`.

4. Skill-Slot-Zuordnung der drei neuen Helden: bestätigt, siehe Abschnitt 10.

## 9. Vorgeschlagene Reihenfolge

1. (erledigt) Skill-Slot-Zuordnung bestätigt.
2. Schema und Prüfungen schreiben, zuerst mit Tests gegen Zeus und Heqet.
3. Deklarierte Mechaniken für die drei neuen Helden ergänzen, nach bestätigter Slot-Zuordnung.
4. Generator für die Abschnitte mit deterministischer Grundlage (Überblick, Progression, Abhängigkeiten, Lücken).
5. Renderer und erste Seite mit Zeus oder Heqet.
6. Venus als erster produktiver Guide, sobald Kampfdaten vorliegen.

## 10. Skill-Slot-Zuordnung für die drei neuen Helden

Client-IDs sind `<Held-ID><Slot><Stufe>`; die Slots sind die Schlüssel von `hero_detail.skill`, 5 ist der Basisangriff, 6 das Relikt. Die Ziffernfolge innerhalb der ID ist je Held verschieden (bei Dionysus, Caishen und Hephaestus: Schlüssel 3 gleich Ziffer 4, Schlüssel 4 gleich Ziffer 3). Bestätigt vom User am 11. Dezember 2026 anhand der Skill-Reihenfolge im Spiel:

| Held | Client-Schlüssel 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Dionysus (5003) | Toast of the Gods, 500314 | Vintage Vivace, 500324 | Bacchic Blessing, 500344 | Drunken Phantasm, 500334 |
| Caishen (4002) | Rollin' in Riches, 400214 | Endless Fortune, 400224 | Lucky Star Alight, 400244 | Golden Rejuvenation, 400234 |
| Hephaestus (4011) | Mech Domain, 401114 | Artisan's Insight, 401124 | Primal Resonance, 401144 | Molten Aegis, 401134 |

Dionysus und Hephaestus entsprechen der Reihenfolge in `src/data/heroes/*.json`. Bei Caishen weicht die Reihenfolge im Spiel von der im Hero-JSON ab (Hero-JSON: Golden Rejuvenation, Rollin' in Riches, Lucky Star Alight, Endless Fortune). Die Zuordnung zu den Client-IDs folgt der Spielreihenfolge. Das passt zum Verhalten in den Aufnahmen: Endless Fortune (Goldbarren beim Kampfbeginn) wird 67 ms nach Kampfbeginn gecastet, Lucky Star Alight (Passiv) hat keine Casts.

Der Schlüssel 5 ist bei allen drei Helden der Basisangriff (Dionysus greift laut Text nicht an und hat keine Casts dafür).
