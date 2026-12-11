# Vom Kampfmitschnitt zum Heldenwissen

Repository-Audit und Offline-Pilot, 11. Dezember 2026. Untersucht wurden der Global-Mitschnitt vom 1. Dezember (Chaos), die spätere Sitzung vom 9. Dezember (Hladgunnr), die vorhandenen Analyseberichte und die englischen Heldenquellen im Checkout. Die spätere Sitzung dient als zeitlich getrennter Kontrollbestand. Es wurden keine neuen Kämpfe gespielt.

## 1. Bestand und Verantwortung

| Bestand | Was heute funktioniert | Wo die Erweiterung ansetzt |
|---|---|---|
| [Capture](../../hero_combat_capture.py), [Betriebsanleitung](../../COMBAT_CAPTURE_GUIDE.md) | Heldenauflösung über Hero-ID, Skin-Template und Extraktion; Sitzung, Einzelkampf, feste Skala im Manifest; FightSplitter schreibt je Szene Rohdaten und Analyse. Fehler bei der Berichtserstellung lassen die Rohdaten nutzbar. | Diese Dateien bleiben die Eingangsschnittstelle. Sessionkopf und Einzelkämpfe gehören zu demselben Bestand. |
| [Analyse](../../combat_analysis.py) | Deskalierung, zeitliche Verläufe, zugerechnete Treffer, effektive Heilung, Buffs, Ressourcen, beschworene Einheiten, Levelunterdrückung mit Config; Spezialanalyse für Zaojun. Rebuild, Vergleich und hero_report sind vorhanden. | Typisierte Beobachtungen aus den Rohzeilen ableiten. Die bereits gerenderten Ergebnisse dienen als Regressionstest. |
| [Hero-JSON](../../src/data/heroes), [Laufzeit-Labels](../../tools/android/scripts/data/battle_skill_labels.json) | Fähigkeiten, Upgrades, Relikte und teilweise bestätigte Zuordnung von Runtime-Slots. | Jede Aussage referenziert den Feldpfad und dessen Revision. Die Reihenfolge der Website-Skills kann von den Client-Slots abweichen. |
| [Tags](../../src/data/tagRules.json), [Synergien](../../src/utils/synergyTags.js) | Vorhandenes Vokabular und redaktionelle Interaktionen für die Suche. | Kandidaten für Mechanikbindungen. Ein leeres Synergiefeld schließt eine Interaktion nicht aus, etwa bei Heqets Minion-Buffs. |
| HERO_ANALYSIS.json, HERO_GUIDE.md, übergreifende Mechanikberichte, [Ananke-Evidenz](../ananke-guide-evidence-2026-11-13.md), [veröffentlichte Guides](../../src/pages/guides) | Einzelkampfanalyse, Vergleich und redaktionell geprüfte Spielertexte existieren bereits. Die Ananke-Notizen halten korrigierte Teilnehmerzahlen und uneindeutige True-Damage-Zuordnung fest. | Historische Berichte sind Sekundärquellen. Ein Guide und seine zugrunde liegenden Kämpfe zählen zusammen nur einmal. Veröffentlichung bleibt redaktionell. |
| [Python-Tests](../../tests/test_combat_analysis.py) | 12 Basistests u. a. für feste Skala, zugehörige Formen, fehlendes Cast-Ende, Levelunterdrückung und Sitzungsgrenzen. | Ergänzung durch Rohdaten-Fixtures, Quellenrevisionen und reproduzierbare Pilotabfragen. |

## 2. Was die beiden Archive tatsächlich hergeben

| Prüfung | Ergebnis | Bedeutung für den Import |
|---|---|---|
| Kampfgrenzen | 26 + 3 abgeschlossene Szenen. 17 Kampagne, 6 Turm, 4 Freundeskämpfe, 2 Allianzbosse. 24 Siege und 5 Niederlagen laut Engine. Alle vier Freundeskämpfe tragen das Replay-Flag. | Eine beobachtete Szene ist eine Auswertungseinheit. Ein erneut abgespielter Kampf ist keine zusätzliche unabhängige Bestätigung. Siegesflagge und Erreichen eines Prüfereignisses getrennt führen. |
| Mehrfachablage | 250.456 verschiedene Paare aus Sitzung und Sequenznummer. Die Einzeldateien enthalten 250.510 Zeilen einschließlich 54 erneut mitgeschriebener Header. | Einzeldateien wählen. Session-Datei, Header, neu gerenderte Guides und kopierte Dateien dürfen die Evidenz nicht erhöhen. |
| Schaden | 5.180 DAMAGE und 5.180 HIT_APPLIED. Für sämtliche angewandten Treffer finden sich beide Akteure im selben Kampf per Template, Instanz und Camp in COMBATANT_SNAPSHOT. 722 angewandte Treffer haben ein fehlendes bzw. unspezifisches active_skill. | DAMAGE.out ist Rechenausgabe. HIT_APPLIED.hp_lost misst HP-Verlust am Treffer. Gleiche Anzahl allein begründet weder paarweise Identität noch Skillursache. |
| Entwicklung | 521 Lineup-Zeilen, keine mit nutzbarer Instanz-ID, keine mit lesbarem Relikt-, Thron- oder Divinationswert. 58 Levelwerte entsprechen einem Integer-Sentinel. 213 Zeilen enthalten ATK 0 und denselben auffälligen Max-HP-Wert. | Snapshots nachschlagen; Identität nur bei eindeutiger Zuordnung übernehmen. Level, Relikt und Gültigkeit je Entität ausweisen. Keine Übernahme der Referenzentwicklung vom Heldenprofil. |
| Kontext | Alle Kampfmanifeste mit Global-Paket, Schema 3 und Skala 1024. Client-Build, Gegnerbeschreibung, Investment, Formation und manuelle Lineup leer; Automation unbekannt. Das Chaos-Begleitdokument nennt Global 2.3.8. | Quellen getrennt führen. Die Build-Angabe aus dem Begleittext darf nicht stillschweigend für eine andere Sitzung gelten. Weltkoordinaten belegen keine Formationsslotnummer. |
| Lebenszyklus | HP-, Energie-, Schild-, Buff-, Todes- und einzelne Revive-Ereignisse sind vorhanden. Der Recorder enthält einen Handler für Summon-Zerstörung, die Methodenliste in lua_probe registriert diesen Callback aber nicht. | Positive Lebenszeichen sind verwertbar. Die lückenlose Zahl lebender Summons und der Zeitpunkt ihres Verschwindens bleiben ohne weitere Quellen offen. |

**Ein nachprüfbarer Fehler im bisherigen Auswertungsweg:** In analyze() werden Zeilen nach Kampfzeit sortiert, bevor auf rückwärts springende Zeit geprüft wird. Diese Warnung kann einen Reset im ursprünglichen Strom übersehen. _fight_mechanics() überspringt Helden ohne eigenen Skill-Callback. hero_report() schreibt bei fehlendem Tod „survived“ und bei fehlendem Energienachweis „never“. Solche Formulierungen brauchen ein belegtes Beobachtungsende und vollständige Abdeckung. Der Splitter ordnet unbekannte Modi standardmäßig PvE zu. Für neue Wissensaussagen muss der numerische Modus erhalten bleiben.

*Behoben am 11. Dezember 2026, jeweils mit Test:* Die Prüfung auf Uhr-Resets läuft jetzt auf der aufgezeichneten Reihenfolge vor dem Sortieren; in den 29 vorhandenen Kämpfen schlägt sie nicht an. `_fight_mechanics()` erkennt Teilnahme an Lineup-, Snapshot-, Skill- oder Todeszeilen, ein Held ohne eigenen Cast fällt nicht mehr aus dem Bericht. `hero_report()` schreibt „survived“ nur bei aufgezeichnetem Kampfende und „never“ nur bei Kampfende und beobachteten Energiewerten, sonst „no death recorded (no battle end)“ bzw. „?“. Der Splitter setzt `experiment.mode` nur für Codes aus `BATTLE_MODES` auf PvE, unbekannte Codes erhalten `unspecified`. Auf den vorhandenen Archiven ändern sich dadurch keine Berichtszahlen, weil alle Kämpfe ein Kampfende haben und die geprüften Helden in jedem ihrer Kämpfe casten.

## 3. Lücken und Architektur

| Lücke | Inkrementelle Umsetzung |
|---|---|
| Fehlende Daten | Build, Region, Modus, Replay, Kampfeintritt, Loadout und beobachtete Hook-Fähigkeiten mit Herkunft speichern. Ein unbekannter Wert bleibt null mit Grund, etwa fehlender Hook oder mehrdeutige Entität. |
| Normalisierung | Originaldatei unverändert lassen. Der neue Adapter liest nur Einzelkämpfe, kennt Rohformat und Regelversion, bindet Zeilen an Kampf, Camp, Instanz und Quelle. |
| Analyseverfahren | Kandidaten aus Mechanikvorlagen erzeugen und pro Gelegenheit prüfen. Der Pilot bindet fünf geprüfte Kit-Stellen an wiederverwendbare Vorlagen. Eine Textsuche allein kann einen beschworenen Flächeneffekt mit einem Minion verwechseln. |
| Evidenzbewertung | Gelegenheit, beobachtete Folge, Zuordnungsqualität und Unabhängigkeit getrennt erfassen. Identische Kontexte und widersprüchliche Beobachtungen bleiben sichtbar. |
| Persistenz | Lokale SQLite-Datei für Aussagenrevisionen und Kampfbeobachtungen. Rohdaten verbleiben in fights/. Für den produktiven Ausbau einzelne Evidenzkanten und Regelrevisionen indexieren. |
| Interpretation | Guide liest konsolidierte Aussagen mit Quellen. Formulierung richtet sich nach Wissensebene, Version und Gültigkeitsbereich. Kontextmetriken bleiben im Research-Bericht. |

Datenfluss: Manifest und JSONL → Kampfidentität und Qualitätsprüfung → Beobachtung mit Zeilenreferenz → Hypothese und vorab festgelegte Auswahlregel → Bewertung je Gelegenheit → versionierte Aussage → Guide. Skilldaten gelangen als deklarierte Aussagen direkt in den Store. Der Capture-Prozess benötigt für die Pilotanalyse weder neue Abhängigkeiten noch eine Datenbankverbindung.

### Schnittstellen und Datenmodell

| Objekt | Schlüssel und Inhalt |
|---|---|
| Kampf | capture_id, Sitzungsbezug, Digest der Quelldatei, Engine-Szenendaten, Zeitfenster, Paket/Build, Replay-Identität falls belegt, Modus, Stage, Resultat und context. Bei abweichendem Inhalt zur gleichen Identität Revision prüfen. Unterschiedliche Seeds belegen allein keine Unabhängigkeit. |
| Entität | battle_id, camp, instance, template, ggf. master; subject hero_id aus nachgewiesener Zuordnung. Wiederverwendete Instanzen gelten nur innerhalb ihres Lebenszyklus. Summon und Besitzer bleiben getrennt adressierbar. |
| Ereignis | battle_id, event_id aus Sitzungssequenz oder Dateidigest+Zeile, Typ, Rohzeit, Quelle/Ziel, Skill-/Feature-ID, Hook, Vor-/Nachzustand, Betrag und Einheit. Fehlender Wert, gemessene Null und ungültiger Sentinel bleiben unterscheidbar. |
| Attribution | Art (direkt, indirekt, ausgelöst, sekundär, periodisch, Summon oder unbekannt), Mechanikreferenz, expliziter Beleg. Feature call_id/parent_call_id belegen Verschachtelung, wenn beide vorliegen. Synchroner active_skill, zeitliche Nähe und Besitzeridentität sind getrennte Hinweise. |
| Mechanik | source, trigger, conditions, target, target_selection, effect, value/unit, scaling, duration, cooldown, internal_cooldown, stack_rules, limitations, dependencies, interactions, reset_conditions, unlock_requirements, provenance. Jedes Feld kann unbekannt sein. Eine Fähigkeit kann mehrere Mechaniken auslösen. |
| Hypothese | Stabile ID aus Held und Mechanik, revidierte Vorlage, erwarteter Auslöser und Effekt, Voraussetzungen, Alternativerklärungen, Vergleichsfälle, benötigte Observablen, Validierungsregel und Status. Die ausführbaren Pilotvorlagen stehen in [rules.json](../../scripts/combat_knowledge/rules.json). |
| Wissensaussage | claim_id, content_hash, Held, Mechanik, Ebene, Status, Aussage, Bedingungen, betroffene Builds, Referenzen, Gegenbeispiele, Analyseversion und Abhängigkeiten mit Revisionshash. Die primäre Herkunft kann Skillfeld, Einzelereignis, Experiment oder logische Ableitung sein. |

**Beispiel für die Ontologie.** Heqets *Ruins of Myriad Plagues* deklariert bei voller Kapazität das Ersetzen des Froschs mit den niedrigsten HP. Quelle ist Heqet, Kandidaten sind ihre eigenen lebenden Frösche, Vergleichsgröße sind die HP unmittelbar vor der Neubeschwörung. Basislimit laut Skilltext drei, Relikt kann das Limit verändern. Gleichstand, interne Abklingzeit und Reihenfolge bei gleichzeitigem Tod bleiben offen. Eine direkt beobachtete Zuordnung „Heqet → Frosch“ klärt einen Teil dieser Regel. Die Prüfung der Auswahl verlangt die vollständige Kandidatenmenge und den entfernten Frosch.

### Evidenzregeln

1. **Deklaration** trägt Skillstufe, mögliche Upgrades und Originalquelle. **Beobachtung** beschreibt ein referenziertes Ereignis in einem Kampf. **Mechanische Regel** benötigt prüfbare Auslöser, Bedingungen, Ergebnis und Gegenprobe. **Abgeleitete Eigenschaft** referenziert gültige Regeln. **Strategische Interpretation** kennzeichnet theoretisches Potenzial und die benötigten Bedingungen.
2. Vor dem Auslesen des Outcomes den Auslöser und die Voraussetzungen versionieren. Nachweislich unberechtigte Fälle sind *ineligible*. Unbekannte Voraussetzungen sind *ambiguous*. Ein berechtigter Fall zählt als *eligible*; seine Folge ist *confirmed*, *failed*, *ambiguous* oder *unobservable*. *Failed* verlangt ein vollständig beobachtbares, vorab definiertes Ergebnisfenster und einen tatsächlichen Widerspruch. „Keine Zeile“ reicht bei lückenhaftem Hook nicht aus. Nenner und unaufgeklärte Fälle zusammen ausgeben.
3. Pro Hypothese relevante Dimensionen wählen: für Heqet aktuelles Limit, Relikt und Lebenszyklus, für Mazu Verwundungsgrad und Zielauswahl, für Chaos Zahl voriger Casts und Feldzustand. Zielzahl, Spieldauer, Modus, Fortschritt, Team, Gegner und Build getrennt ausweisen. Unbekannte Dimensionen tragen keine bestätigte Vielfalt bei. Viele Events im selben Kampf erhöhen die Fallzahl, aber nicht die Zahl unabhängiger Kämpfe.
4. **Declared** für belegten Regeltext, **observed** für direkt beschriebene Ereignisse, **derived** für explizite logische Abhängigkeit. **Supported** verlangt wiederholbare, eindeutig zugeordnete Beobachtung in den relevanten Bedingungen. **Validated** setzt einen geeigneten kontrollierten Vergleich mit Gegenprobe und überprüften Störgrößen voraus. **Contradicted** verlinkt positive und negative Evidenz. **Unknown** gilt für offene Mechanikfragen, **outdated** für überprüfungsbedürftige frühere Revisionen. Keine automatische Aufwertung anhand der Eventzahl.
5. Als Provider kann Heqet eine Minion-Instanz erzeugen. Ihre minionspezifische Unterstützung konsumiert eine lebende verbündete Minion-Instanz. Erst Typ, Besitzer, Camp und konkrete Wirkung verknüpfen die beiden Regeln. Provider/Consumer-Kanten besitzen eigene Statuswerte theoretisch, mechanisch abgeleitet, beobachtet, validiert oder widersprochen. Die Teamwirksamkeit benötigt eine weitere Untersuchung.
6. Bei Änderungsmeldung zuerst betroffene Skill-, Relikt- oder Regelrevision bestimmen. Abhängige Aussagen und Guide-Sätze entlang der gespeicherten Kanten zur Prüfung markieren. Alte Evidenz bleibt an die alte Revision gebunden. Ohne Änderungsdetails ist Übertragbarkeit auf den neuen Build offen. Ein neuer Quellenhash beweist eine Änderung der Quelle; er datiert kein Spielupdate.

## 4. Fünf Helden im ausführbaren Pilot

Die Abfragen lesen Camp 1. „Signal“ bezeichnet einen beobachteten Einstieg, etwa einen Cast-Start oder einen passenden Eintrag. Ein Signal ist kein Nenner für die Erfolgsquote der Spielmechanik. Die Zahlen in beiden Sitzungsspalten bedeuten **Kämpfe mit Signal / Kämpfe mit positivem Befund / Ereignisse**. Die Regelauswahl nutzte eine Sichtung beider Archive. Der Dezembervergleich prüft Übertragbarkeit auf eine andere Sitzung, ohne verblindeten Versuchsaufbau.

| Held und Mechanik | Chaos-Sitzung, 26 Kämpfe | Hladgunnr-Sitzung, 3 Kämpfe | Durch Quellen gedeckte Aussage und offene Hypothese |
|---|---:|---:|---|
| Zeus · Burst | 16 / 16 / 125 | 0 / 0 / 0 | In 16 Kämpfen gab es in den ersten zehn Sekunden positive gegnerbezogene DAMAGE-Berechnungen mit expliziter Zeus-Skill-ID 50051x. Der Kittext beschreibt drei Treffer. Für die tatsächliche Trefferzahl je berechtigtem Ziel fehlen Cast-zu-Treffer-Kanten und ein vollständiger Zielbestand bei Einschlag. Erstbeleg 01_stage_5228, Zeile 1243. |
| Chaos · Skalierung | 10 / 1 / 8 | 0 / 0 / 0 | Nur der Allianzboss-Kampf enthält weitere Starts von Universal Ruin derselben Instanz, dort acht. Damit war wiederholtes Wirken in diesem Kampf möglich. Ob Feldradius und Schaden nach den deklarierten Grenzen wachsen, verlangt die Feldinstanz und Vorher-/Nachherwerte. 23_alliance_boss_1, Zeile 7595. |
| Heqet · Beschwörung | 1 / 1 / 35 | 0 / 0 / 0 | Im Bosskampf entstanden 35 verschiedene Froschinstanzen mit Heqet als aufgezeichnetem Besitzer. Gleichzeitige Zahl, Auswahl bei Ersetzung und Höchstgrenze erfordern Todes-/Despawn-Belege, HP und aktives Relikt. 23_alliance_boss_1, Zeile 286. |
| Athena · Verteidigung | 9 / 8 / 8 | 1 / 1 / 1 | Schild-Buff 20062401 wurde mit Athena als Quelle aufgezeichnet. Eine Anwendung belegt weder Absorption noch die Auswahl aller Verbündeten innerhalb einer Aura. Dafür fehlen die vollständigen Positionen zum Auswahlzeitpunkt, Radius, Quellenskill-Zuordnung und Schildverbrauch. 01_stage_5228, Zeile 838; spätere Sitzung 03_friend_battle_0, Zeile 555. |
| Mazu · Unterstützung | 3 / 3 / 12 | 1 / 1 / 2 | Direkte HEAL-Zeilen mit Skill 20133x zeigen effektive Heilung an Verbündeten. Ob der deklarierte Skill jeweils den schwächsten Verbündeten auswählte, erfordert bestätigtes Slotmapping und den Zustand aller Kandidaten vor Auswahl. 03_stage_5230, Zeile 2561; spätere Sitzung 02_alliance_boss_1, Zeile 1016. |

Die Belegpfade beziehen sich auf events.jsonl im jeweiligen Kampfunterordner. Der JSON-Export nennt zu **jeder** gezählten Beobachtung Datei, physische Zeile, Zeit und Sequenz. Unknowns werden mitgeführt. Die SQLite-Guideausgabe enthält Quellenreferenzen auf die deklarierte Basisbeschreibung und auf die begrenzten Kampfbeobachtungen. Die offenen Kausalhypothesen sind separat abrufbar.

### Mazu mit ergebnisunabhängigem Nenner

Die Regel `mazu.injured_callback_hp_rise.v1` prüft die enge Frage, ob die Empfänger-HP innerhalb eines bereits beobachteten Heilungs-Callbacks steigen. Vorausgesetzt sind eine explizite Skill-ID 20133x, eindeutige eigene und verbündete Instanzen und vor dem Callback gemessene HP zwischen null und Maximum. Erst dann entscheidet der Nachherwert. Ein fehlender Nachherwert ist *unobservable*, ein fehlender Vorherwert *ambiguous*. Ein belegter ausbleibender HP-Anstieg bleibt als *failed* bei den Quellen erhalten.

| Bestand | Berechtigte Callbacks | HP stiegen | Berechtigt, HP stiegen nicht | Nicht berechtigt | Unklar / unbeobachtbar |
|---|---:|---:|---:|---:|---:|
| 1. Dezember, Kampagne 5230, 5233 und 5236 | 12 | 12 | 0 | 0 | 0 / 0 |
| 9. Dezember, Allianzboss | 2 | 2 | 0 | 44 | 0 / 0 |

Diese Messung ist auf bereits ausgelöste Callbacks konditioniert. Ein fehlender Cast oder ein verwundeter Verbündeter, für den kein Callback auftrat, geht nicht in diesen Nenner ein. Eine exemplarische Guide-Aussage lautet „Im aufgezeichneten Allianzboss-Kampf stiegen bei beiden erfassten Heilungen an einem zuvor verletzten verbündeten Ziel dessen HP.“ Für einen allgemeinen Mechanikstatus fehlen Build, Investitionsvarianten und die Auswahlgegenprobe.

### Prüfregeln für alle fünf Pilothelden (Stand 11. Dezember 2026, nach dem ersten Bericht)

Jede Regel steht mit Frage, Regel für berechtigte Fälle, Ergebnis, Alternativerklärungen und Grenzen in [rules.json](../../scripts/combat_knowledge/rules.json) unter `opportunity_rules`; der Klassifizierer liegt in [opportunities.py](../../scripts/combat_knowledge/opportunities.py). Der Store bildet je Regel eine versionierte Aussage der Ebene 3 mit Evidenzblock. `eligible` umfasst bestätigt, fehlgeschlagen und unbeobachtbar. `independent_battles` zählt Kämpfe mit mindestens einem entschiedenen Fall; Kämpfe mit gleichem Modus, gleicher Stage und gleichem Seed zählen einmal. Kontextdimensionen ohne Wert erscheinen als `unknown` und tragen nicht zu `distinct_known_contexts` bei. Der Status folgt der Struktur der Evidenz, nicht einer Fallzahl. Jede Regel nennt in `rules.json` ihre Gültigkeitsdimensionen (`scope_dimensions`, derzeit der Client-Build), ihre Abdeckungsdimensionen (`coverage_dimensions`, derzeit der Modus) und Detaildimensionen für die Widerspruchsanalyse, etwa den Zielhelden. Jede Statusentscheidung speichert ihre Begründung in `status_reasons`.

| Status | Bedingung |
|---|---|
| unknown | kein entschiedener Fall |
| contradicted | mindestens ein Gegenbeispiel; Bestätigungen und Gegenbeispiele bleiben verknüpft |
| observed | Bestätigungen, aber eine der Bedingungen für supported fehlt |
| supported | kein Gegenbeispiel, Bestätigungen in mindestens zwei unabhängigen Kämpfen, Gültigkeitsdimensionen in allen entschiedenen Kämpfen bekannt (sie bilden dann `scope`), jede Abdeckungsdimension mit mindestens zwei bekannten Werten unter den bestätigenden Kämpfen |
| outdated | Skilltext passt nicht mehr zum geprüften `source_digest`; Evidenz und `status_before_review` bleiben erhalten |
| validated | wird nie automatisch vergeben; setzt einen kontrollierten Vergleich voraus, der noch nicht erfasst wird |

Bei `contradicted` listet `contradiction.failure_only_values` Werte, die nur bei Gegenbeispielen und nie bei Bestätigungen auftreten. Das sind Kandidaten für eine unbekannte Bedingung, keine Erklärung.

| Regel | Berechtigt / bestätigt / Gegenbeispiel | Unklar / nicht berechtigt | Unabhängige Kämpfe | Status und Begründung |
|---|---:|---:|---:|---|
| `mazu.injured_callback_hp_rise.v1` | 14 / 14 / 0 | 0 / 44 | 4 | observed: Client-Build in allen 4 Kämpfen unbekannt |
| `zeus.hits_per_living_enemy.v1` | 28 / 21 / 7 | 6 / 45 | 8 | contradicted |
| `heket.replacement_at_base_limit.v1` | 0 / 0 / 0 | 28 / 0 | 0 | unknown |
| `athena.first_cast_shield_targets.v1` | 0 / 0 / 0 | 68 / 0 | 0 | unknown |
| `chaos.post_expansion_multiplier_rise.v1` | 5 / 5 / 0 | 0 / 13 | 1 | observed: ein Kampf, nur Allianzboss, Build unbekannt |

- **Zeus.** Ein Gegner zählt, wenn er vor dem Cast als Kampfeinheit aufgezeichnet ist und bis zum nächsten 50051x-Start oder Kampfende lebt. In der Kampagne sterben die meisten Ziele vorher und sind nicht berechtigt. Beschworene Gegner sind *ambiguous*, weil offen ist, ob „all units“ sie einschließt. Der Spieler-Avatar `H_MainPlayer` ist keine Kampfeinheit. Die sieben Gegenbeispiele bleiben mit Ziel und Trefferzahl erhalten: Anubis (Turm 727) erhielt in drei Kämpfen keinen Treffer, der Allianzboss in einem Fenster keinen, ein Freundeskampf-Ziel fünf. Nur bei Gegenbeispielen und nie bei Bestätigungen treten die Ziele Anubis, Herakles und Mengpo sowie der Modus Freundeskampf auf; der Allianzboss trennt nicht, weil er in anderen Fenstern drei Treffer erhielt. Mögliche Ursachen (Unverwundbarkeit, Unsichtbarkeit, Echos, verzögerte Blitze) sind nicht geprüft.
- **Chaos.** Multiplikator = `power` der ersten passenden DAMAGE-Zeile geteilt durch `CurAtk` aus einem Snapshot im selben Tick. Im Allianzbosskampf lag er bei 7,0 / 7,0 / 7,45 / 10,0 / 13,0 / 16,97 / 19,0 / 22,0 / 26,78 über neun Casts. Die Regel nimmt vier Casts für Erschaffung und Ausdehnung an. Bereits der vierte Cast steigt, und die Schritte von rund 3,0 weichen von den deklarierten 200 % ab. Beides ist beobachtet, nicht erklärt: ATK-Änderung zwischen Snapshot und Treffer, weitere Modifikatoren oder eine andere Zählung der Ausdehnungen sind offen. Es bleibt ein einzelner Kampf.
- **Heqet.** In 28 Beschwörungen lebten bereits mindestens drei eigene Frösche; in 26 davon starb im selben Tick genau ein eigener Frosch. Weil Relikt und aktuelle Frosch-HP fehlen, ist die aktive Grenze unbekannt und jeder Fall *ambiguous*. Seit 11. Dezember folgt die Grenze aus der gemessenen Relikt-Stufe: Basis 3, Stufe 1 bis 3 gleich 4, Stufe 4 gleich 5. Quelle ist der deklarierte Relikttext (Frog Limit +1, ab Level 4 +2); die Gleichsetzung von Stufe N mit dem Text von Level N ist nicht im Client geprüft. Fälle unterhalb der Grenze sind *ineligible*, Fälle an der Grenze bleiben *ambiguous*, weil die Frosch-HP beim Ersetzen nicht verfolgt wird. Die Heqet-Aufnahme vom 11. Dezember (Relikt 20, dann 30 im selben Lauf, daher nicht als Einzelwert lesbar) zeigt bis zu 5 lebende Frösche vor einer Beschwörung und nie mehr, was zur Grenze 5 bei Stufe 4 passt.
- **Athena.** Schild 20062401 wurde nur bei Athena selbst aufgezeichnet (9 der 10 Athena-Kandidaten), bei keinem der 58 anderen Kandidaten. Ohne Aura-Radius und Positionen zum Cast-Zeitpunkt ist keiner davon entscheidbar.

Ein erneuter Import desselben Berichts ändert keine Aussage. Eine neue Analyse derselben Quelldatei ersetzt den gespeicherten Kampf, die Regelaussage erhält eine neue Revision. Eine abweichende Quelldatei unter derselben Kampf-ID wird abgelehnt.

## 5. Ausführung, Aufwand und nächste Ausbaustufen

Vom Repository-Stamm aus, mit Python-Standardbibliothek und getrenntem Ausgabeordner:

```bash
mkdir -p fights/knowledge
python3 scripts/combat_knowledge_poc.py fights/session_chaos_20261201_154758/events.jsonl fights/session_hladgunnr_20261209_123900 > fights/knowledge/pilot.json
python3 scripts/combat_knowledge/store.py fights/knowledge/pilot.sqlite --import-report fights/knowledge/pilot.json
python3 scripts/combat_knowledge/store.py fights/knowledge/pilot.sqlite --hypotheses
python3 scripts/combat_knowledge/store.py fights/knowledge/pilot.sqlite --guide chaos
python3 -m unittest discover -s tests -p 'test_combat*.py'
```

Der [Adapter](../../scripts/combat_knowledge_poc.py) liest jeden Einzelkampf einmal von der Platte und wertet ihn für alle fünf Helden aus. Die physische Zeile bleibt auch nach einer fehlerhaften JSON-Zeile referenzierbar. Der [Store](../../scripts/combat_knowledge/store.py) speichert die verdichteten Beobachtungen und versionierten Aussagen transaktional. Erneuter Import desselben Berichts verändert den Evidenzbestand nicht. Claim-Revisionen schließen die verwendete Quellrevision ein. Ein Quellenwechsel erzeugt eine neue Hypothesenrevision. Die Guide-Abfrage benötigt die Rohaufzeichnungen nicht mehr. Die Datenbank ist ein lokales Forschungsartefakt.

| Evaluationsfrage | Ergebnis und Grenze |
|---|---|
| Reproduzierbarkeit | Der bestehende Analyzer reproduzierte in allen 29 Kämpfen Metrik-Dictionaries und Coverage-Warnungen der archivierten HERO_ANALYSIS.json ohne externes Config-Verzeichnis. Das prüft Konsistenz des Rebuilds. Es validiert keine mechanische Deutung. |
| Stabilität | Für Athena und Mazu finden sich dieselben engen Signale in der zweiten Sitzung. Für die anderen drei Helden fehlt dort ein entsprechendes Signal. Ein Kampf mit acht weiteren Casts bleibt ein Kampf. |
| Aufwand | Ein Lauf des bisherigen analyze() über vorgeladene Rohzeilen dauerte hier rund 2,54 s, der teuerste Einzelkampf rund 0,61 s. Der Pilot benötigt auf diesem Rechner rund 2 s einschließlich JSONL-Lesen. Beide Messungen haben unterschiedliche Grenzen und begründen keinen Geschwindigkeitsfaktor. Die bestehenden Cast-/Buff-Suchen durchsuchen Listen wiederholt. Beim Ausbau pro Instanz, Typ und Skill indexieren und nur geänderte Quellen und Regelversionen nachverarbeiten. Der Pilot liest aktuell einen ganzen Kampf in den Speicher. |
| Pflege | Fünf geprüfte Bindungen, fünf prüfbare Vorlagen und fünf Rohdatenabfragen. Neue Helden mit derselben Mechanik können Vorlagen nutzen. Änderungen an Sprache, Runtime-ID oder Semantik benötigen eine geprüfte neue Bindung. |
| Wissensumfang | Deklarierte Fähigkeiten und kontextgebundene L2-Beobachtungen sind textfähig. Eine universelle Aussage über Radiuswachstum, Schaden pro Ziel, Froschcap oder optimale Partner wäre mit diesen Daten zu stark. |

### Roadmap und Abnahme

0. **Kontext bei der Aufnahme (umgesetzt 11. Dezember 2026).** Die Aufnahme liest den Client-Build per `adb dumpsys package`, kopiert die lokale Profildatei `fights/profile.json` (Relikt, Investment, Automation) mit Hash ins Manifest und listet fehlende Angaben als `context_gaps`. Der Pilot übernimmt Level und `evo` je eigenem Pilothelden aus dem ersten Snapshot als `development`. Das ist in allen 29 vorhandenen Kämpfen lesbar, mit Level 452 bzw. 457 und `evo` 14 bis 16. Die Gültigkeitsdimensionen jeder Regel sind jetzt `client_build` und `hero_development`, bei Heqet zusätzlich `hero_relic`. Bei den vorhandenen Kämpfen bleiben Build und Relikt unbekannt und werden nicht nachträglich geschätzt. Die Probe liest seit 11. Dezember das Relikt aus `heroData.exclusive_equip_level` und bestimmt die Stufe 1 bis 4 über dieselbe Config-Abfrage wie `ExEquipModifier_Model:spawn`; eine gemessene Stufe hat Vorrang vor dem Profil. Live bestätigt am 11. Dezember 2026 mit Heqet: Upgrade 20 wurde als Stufe 3 (Skill 301263), nach dem Upgrade auf 30 als Stufe 4 (Skill 301264) gelesen, beides passend zur Angabe des Spielers. Beschwörungen tragen kein eigenes Relikt (Frösche 0), Klone können das Relikt des Meisters kopieren. Thron und Divination haben in den Kampfdaten kein eigenes Feld; `server_skills` und `talent_ids` werden roh aufgezeichnet, ihre Bedeutung ist offen.
1. **Archivimport härten.** Kontextschema und Messkanäle versionieren, Alias- und Replaykonflikte mit beiden Provenienzen aufbewahren. Rohdatenhash, Manifesthash und Analyseversion als Cache-Schlüssel einsetzen. Legacy-Captures ohne eindeutige Kampfgrenzen zur Einzelprüfung kennzeichnen.
2. **Mechanikvorlagen ausbauen.** Nach der HP-Prüfung zunächst die Skill-ID-Zuordnungen und bei Summons den Lebenszyklus schließen. Für jede Hypothese die vollständige Menge der Gelegenheiten, Gegenbeispiele und fehlenden Bedingungen indexieren. Kausalbeziehungen werden nur aus expliziten Referenzen oder kontrollierten Vergleichen aufgewertet.
3. **Gezielt Daten erheben.** Zuerst Archive mit passenden Rohereignissen und bisher ungeprüften Kontexten abfragen. Für Mazu bei gleichem Gegner zwei verletzte Verbündete mit gegensätzlicher Reihenfolge nach absoluten und relativen HP vergleichen. Für Heqet vor und nach Erreichen des belegten Caps prüfen. Für Chaos einen langen Kampf mit dokumentiertem Feldzustand wählen. Replay- und Seedwerte dokumentieren; Steuerbarkeit des Seeds ist offen. Pro Paar Modus, Investment und veränderte Variable dokumentieren. Unkontrollierbare Bedingungen als Beobachtungsstudie führen.
4. **Wissensvalidierung und Veröffentlichung.** Review für Statuswechsel, Regeln für gegensätzliche Beobachtungen und transitive Abhängigkeiten ergänzen. Provider/Consumer-Kanten erst bei passender Entitätsklasse und Zielbedingung materialisieren. Der Pilot enthält keinen automatischen experimentellen Validator und keine Veröffentlichung. Ein neuer Build löst gezielte Revalidierung aus.
5. **Tests als Abnahme.** Identischer Reimport und kopierte Dateien dürfen das Gewicht nicht erhöhen. Verschiedene Modi, Entwicklungsstände und unbekannte Builds bleiben getrennt. Zeitnachbarschaft darf keine Skillbeziehung erzeugen. Synthetische Fälle simulieren belegten Widerspruch, unberechtigte Ziele und fehlende Messung. Echter Archivtest prüft Zeilennummern und Eventidentität. Vor einer produktiven Freigabe zusätzlich unabhängige Kämpfe mit bekannten Reliktstufen, Gegentests und neuen Builds auswerten. Bis dahin bleibt die Übertragbarkeit über die dokumentierten Bedingungen hinaus offen.
