# TromboneZero – Training

Hier entsteht das Netz des Trombone-Bots „TromboneZero“ (T0). Trainiert wird lokal in Python auf der CPU,
ausschließlich durch Spiele des Netzes gegen sich selbst, gegen ältere und leicht veränderte Fassungen von
sich und gegen mathematische Rechner-Bots – ohne menschliche Spiele. Der Server bekommt nur die fertigen
Gewichtsdateien `core/trombone-net.bin` und `core/trombone-net-human.bin` (siehe „Varianten“). Dieser Ordner gehört
nicht in die Release-Pakete.

## Bauplan

| | |
| --- | --- |
| Netz | 579 Eingaben → 256 → 256 (ReLU) → 313 Aktionen (0 = Anzweifeln, 1–312 = Gebote); etwa 295 000 Gewichte, Datei 1,1 MB |
| Eingaben | Merkmalsversion 2: Tisch, eigene Hand, Gebote, Rechner ohne und mit den Ansagen der anderen, je Mitspieler Ansagen und sechs Glaubwürdigkeitswerte |
| Harte Regeln | Maske aus dem Rechner: nie ein unmögliches Gebot, nie ein sicher wahres Gebot anzweifeln |
| Training | PPO im Self-Play auf der CPU, ganze Spiele, Personenzahlen 2 bis 8 gemischt |
| Gegner | je Platz das lernende Netz (50 %), ältere oder leicht verrauschte Fassungen (25 %), Rechner-Bots in acht Stilen (25 %); dazu 20 % Rechner-Tische |
| Lernsignal | −1 je verlorener Runde, zusätzlich −2 für den Spielverlust |
| Start | kurzes Nachahmen der Rechner-Bots, keine menschlichen Spiele |
| Auswahl | Liga: jedes Netz gegen alle Stile und gegen jedes andere Netz |
| Auf dem Server | Temperatur (Empfehlung 0,5) beim Export in die letzte Schicht eingerechnet; Auswertung in reinem PHP |

## Einrichten

```sh
cd training
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
python gen_refs.py               # erzeugt ../tests/ref/ (liegt nicht im Repository; die Tests brauchen es)
python -m tests.test_core        # etwa 2 Minuten; der Teil „php“ braucht php im Pfad
```

## Die Skripte

| Skript | Zweck |
| --- | --- |
| `pipeline.py` | **Alles in einem Durchlauf:** prüfen, Referenzdateien erzeugen, Einstellungen suchen, langer Lauf, Auswahl (Liga, gemittelte Gewichte, Temperatur), Bericht, Angreifer-Test, Export. Derselbe Befehl setzt nach einem Abbruch fort; `--quick` ist ein Probedurchlauf in wenigen Minuten. |
| `train.py` | Self-Play-Training (PPO). Schreibt `config.json`, `log.csv`, `latest.pt` und Zwischenstände `net_*.pt` in den Laufordner; mit `--resume` fortsetzbar. |
| `tune.py` | Sucht gute Einstellungen: Zufallssuche mit schrittweiser Auslese, Ergebnis `best.json`. |
| `evaluate.py` | Misst Netze: gegen Rechner-Bots aller Stile, Netz gegen Netz, Liga mehrerer Netze (`league`), Nutzen der Zähler, Self-Play-Statistik, Platz-Messung an gemischten Tischen (`seats`), ein Außenseiter unter lauter gleichen Bots (`platz`). |
| `liga.py` | Wechseltraining: trainiert abwechselnd frische Angreifer gegen den Bot und den Bot mit allen bisherigen Angreifern im Gegner-Pool; führt je Durchgang eine Messtabelle. Fortsetzbar. Siehe „Wechseltraining“. |
| `export.py` | Schreibt `core/trombone-net.bin` (wahlweise gemittelte Gewichte, Temperatur, Mischung oder Verschiebung der Gewichte) und prüft die Datei gegen PyTorch und gegen PHP. |
| `gen_refs.py` | Erzeugt die Referenzdateien `tests/ref/` für `tests/bot-test.php` (Testnetz mit Zufallsgewichten und Referenzspiele; braucht nur numpy). Sie liegen nicht im Repository; das Ergebnis ist bei jedem Aufruf dasselbe. |

**Erzeugte Dateien:** Im Repository liegt nichts Erzeugtes außer den fertigen Netzen `core/trombone-net*.bin`.
`tests/ref/`, `runs/` und `cache/` sind in `.gitignore` eingetragen und entstehen aus dem Code; GitHub Actions
erzeugt `tests/ref/` vor den PHP-Tests selbst. Die Rechner-Bots, gegen die trainiert und gemessen wird, sind
Formeln (`tz/bots.py`) und brauchen kein Training.

Alle Einstellungen stehen mit Erklärung in `tz/config.py`; jede lässt sich mit `--set name=wert` überschreiben.

## Aufbau

| Datei | Inhalt | Gegenstück in PHP |
| --- | --- | --- |
| `tz/actions.py` | Aktionsraum: 0 = Anzweifeln, 1–312 = Gebote | `tbot_bids()` |
| `tz/calc.py` | Wahrscheinlichkeitsrechner, exakt und als Tabelle | `tbot_prob()` |
| `tz/rules.py` | Regeln und Glaubwürdigkeitszähler, Zug für Zug (Referenz) | `tb_act()`, `tb_cred_update()` |
| `tz/features.py` | 579 Netzeingaben und Aktionsmaske (Referenz) | `tbot_features()`, `tbot_mask()` |
| `tz/sim.py` | dasselbe für viele Spiele gleichzeitig (numpy) | – |
| `tz/bots.py` | Rechner-Bots mit Stilen | – |
| `tz/arena.py` | Besetzung der Plätze, Rollouts, Vorteile (GAE) | – |
| `tz/trainer.py` | PPO, Pool älterer und verrauschter Netze, Vortraining | – |
| `tz/evaluate.py` | Messungen | – |
| `tz/netfile.py` | Format der Gewichtsdatei | `tbot_net_info()`, `tbot_net()` |
| `tz/refgames.py` | Referenzspiele erzeugen und nachspielen | `tests/bot-test.php` |

**Wichtig:** `rules.py`, `calc.py` und `features.py` müssen zum PHP-Code passen. Wer dort etwas ändert, ändert
beide Seiten, erhöht bei geänderten Merkmalen `FEATURE_VERSION` (Python) und `TBOT_FEATURE_VERSION` (PHP),
lässt `python gen_refs.py` laufen und danach `python -m tests.test_core` und `php tests/bot-test.php`.
Ein Netz, das auf anderen Regeln oder Merkmalen trainiert wurde, spielt auf dem Server unbemerkt schlechter.

## Wie trainiert wird

- **Spiele:** ganze Spiele bis zum Spielverlust, damit Kartenzahlen und Glaubwürdigkeitszähler so entstehen
  wie am Tisch. Kleine Tische kommen häufiger vor (`n_probs`): der Dreiertisch mit 32 Karten, der Dreiertisch
  mit 52 Karten, der Vierer- und der Fünfertisch je 16,7 %; zu zweit und zu sechst bis acht je 8,3 %.
- **Lernsignal:** −1 für die Person, die eine Runde verliert, zusätzlich −`game_penalty` (Vorgabe 2) für den
  Spielverlust. Innerhalb einer Runde wird nicht abgezinst, über eine Rundengrenze mit `gamma_round`.
- **Gegner pro Platz**, über ein ganzes Spiel fest: das lernende Netz (`p_self`), ein Netz aus dem Pool
  (`p_pool`: ältere Zwischenstände oder das aktuelle Netz mit leicht verrauschten Gewichten) oder ein
  Rechner-Bot mit zufälligem Stil. Gelernt wird nur aus den Zügen der lernenden Plätze.
- **Rechner-Tische** (`p_calc_table`, Vorgabe 20 % der Spiele): ein lernender Platz, sonst nur Rechner-Bots –
  meist alle im selben Stil (`calc_table_same`), sonst jeder Platz in einem anderen. Die übrigen Spiele sind
  ohnehin gemischt (Netze und Rechner-Bots verschiedener Stile an einem Tisch). Erst an Tischen eines Stils
  lernt das Netz, die Glaubwürdigkeitszähler zu nutzen.
- **Nur fürs Training, ohne Kosten auf dem Server** (`tz/model.py`, beide in der Vorgabe aus, weil sie in
  Testläufen nichts brachten): ein Wertkopf, der die verdeckten Karten sieht (`priv_critic`), und ein Nebenkopf,
  der vorhersagt, ob das aktuelle Gebot wahr ist und welche Karten die anderen halten (`aux_coef`).
- **Netzeingaben** (Merkmalsversion 2, Aufbau in `tz/features.py`): eigene Hand, Gebote, der Rechner – einmal
  ohne und einmal mit den Ansagen der anderen als Karten –, je Mitspieler die Ansagen der Runde (höchste, erstes
  und letztes Gebot) und sechs Glaubwürdigkeitswerte aus den aufgedeckten Runden des Spiels: Deckung des ersten,
  zweiten und späterer Gebote, Zweifelquote, Trefferquote, Anteil wahrer angezweifelter Gebote.
- **Rechner-Bots** (`tz/bots.py`): acht Stile, darunter „glaeubig“ (rechnet Ansagen als Karten) sowie „erstbluff“
  und „spaetbluff“ (bluffen nur beim ersten bzw. nur bei späteren Geboten einer Runde) – damit die Zähler im
  Training etwas zu unterscheiden haben.
- **Harte Regeln** gelten im Training wie auf dem Server: nie ein unmögliches Gebot, nie ein sicher wahres
  Gebot anzweifeln (`features.mask`).
- **Vortraining** (`bc_iters`, etwa eine Minute): Das frische Netz ahmt zuerst die Rechner-Bots nach, damit
  es nicht mit völlig zufälligen Geboten beginnt. Mit `--set bc_iters=0` beginnt es wirklich bei null; das
  funktioniert auch, braucht aber am Anfang deutlich mehr Züge.

## Varianten: „stark“, „mittel“ und „einfach“

Was auf dem Server liegt, steht am Ende dieses Abschnitts („Auf dem Server“). Davor der Weg dorthin; das Netz
mit `catch_bonus` und später die Mischung daraus hießen bis Version 1.3.1 „menschlicher“.

Das ausgelieferte Netz zweifelt Menschen selten an, dafür fast immer zu Recht. Wer direkt vor einem Bot sitzt,
verliert deshalb seltener als jemand, der vor einem Menschen sitzt. Das Spiel gleicht das über die Sitzordnung
aus (`tb_seat_order` in `core/Trombone.php`). Am Bot selbst lässt es sich nur mit einem anderen Lernsignal ändern:

- **`catch_bonus`** (Vorgabe 0): Belohnung für die Person, die zu Recht anzweifelt – zusätzlich zu den Strafen
  für verlorene Runden. Das Netz zweifelt dann öfter an, auch dort, wo es sich nach Verlusten nicht ganz lohnt.
- **Messung:** `python evaluate.py seats NETZ [NETZ2 …]` setzt das Netz mit Rechner-Bots als Ersatz für Menschen an
  einen Tisch und vergleicht deren Plätze. „Lücke“ = Verhältnis „Mensch vor Mensch“ − „Mensch vor Bot“; 0 heißt,
  der Platz ist egal.
- **Testläufe** (Nachtraining des ausgelieferten Netzes über 50 Mio. Züge; 4 Personen, davon 1 Bot):

  | `catch_bonus` | Lücke | Bot am gemischten Tisch | allein unter ausgelieferten Netzen | schlechtester Stil |
  | --- | --- | --- | --- | --- |
  | 0 (ausgeliefert) | 0,47 | 0,52 | 1,00 | 0,80 |
  | 0,5 | 0,32 | 0,49 | 1,10 | 1,09 |
  | 1 | 0,19 | 0,53 | 1,34 | 1,23 |
  | 2 | −0,04 | 0,72 | 1,64 | 1,62 |

  Mit 1 halbiert sich die Lücke, ohne dass der Bot am gemischten Tisch öfter verliert; gegen starke Gegner wird
  er aber ausnutzbar. Die Rechner-Bots sind nur eine Annahme darüber, wie Menschen spielen.
- **Der Lauf für „menschlicher“** ist ein Nachtraining des fertigen Netzes, kein neuer Lauf von vorn – der Effekt
  war im Test nach 10 Mio. Zügen fast ganz da. `menschlich.json` enthält die Einstellungen des langen Laufs von
  `runs/t0` (Ergebnis der Suche), dazu `init_from`, `catch_bonus=1`, eine Lernrate, die beim Endwert jenes
  Laufs beginnt, und dessen letztes Entropie-Gewicht:

  ```sh
  python pipeline.py runs/t1 --config menschlich.json --compare runs/t0/training/net_28670.pt@T0.5 \
                     --final-steps 5e8 --out runs/t1/trombone-net.bin 2>&1 | tee -a runs/t1.out
  ```

  `--out` hält das Ergebnis zunächst aus `core/` heraus. Der Bericht und die Zusammenfassung enthalten die
  Platz-Messung beider Netze und das Duell mit dem Vergleichsnetz.
- **Ergebnis** (`runs/t1`, 500 Mio. Züge): Lücke 0,20 / 0,28 / 0,21 statt 0,48 / 0,62 / 0,66 (4 Personen mit 1 Bot,
  6 mit 1, 5 mit 2); am gemischten Tisch verliert der Bot so selten wie zuvor (0,53). Allein unter ausgelieferten
  Netzen 1,24, Angreifer 0,81 statt 0,86; gegen die Stile „glaeubig“ und „erstbluff“ etwa 1,0 statt 0,78 und 0,65.
- **Stufenlos dazwischen, ohne Training:** `export.py A.pt --blend B.pt ANTEIL` mischt die Gewichte zweier Netze.
  Das geht, weil „menschlicher“ ein Nachtraining von „stark“ ist. Gemessen (4 Personen, davon 1 Bot; Anteil =
  Gewicht von „menschlicher“):

  | Anteil | Lücke | Bot am gemischten Tisch | allein unter „stark“ | Bot zweifelt „Menschen“ an (trifft) |
  | --- | --- | --- | --- | --- |
  | 0 („stark“) | 0,48 | 0,53 | 1,00 | 7 % (73 %) |
  | 0,4 | 0,40 | 0,48 | 1,05 | 10 % (69 %) |
  | 0,6 | 0,33 | 0,48 | 1,09 | 11 % (66 %) |
  | 0,8 | 0,28 | 0,49 | 1,15 | 13 % (63 %) |
  | 1 („menschlicher“) | 0,20 | 0,53 | 1,24 | 15 % (60 %) |

  Bis Version 1.3.1 war „menschlicher“ die Mischung mit Anteil 0,7; sie ist der Start des Wechseltrainings für
  „mittel“ (unten).
- **Die Richtung lässt sich übertragen:** `export.py N.pt --shift A.pt B.pt FAKTOR` schreibt N + FAKTOR · (B − A).
  Mit A = `runs/t0` („stark“) und B = `runs/t1` (`catch_bonus=1`) wird ein Netz N, das von beiden abstammt,
  stufenlos anzweifelfreudiger und schwächer. Gemessen am Netz für „mittel“ (allein unter unveränderten Bots,
  3 / 6 Personen): Faktor 0,6 → 1,06 / 1,19; 1 → 1,12 / 1,38; 1,5 → 1,26 / 1,86.
- **„einfach“ ist ein eigenes Netz**, vom Netz für „mittel“ aus nachtrainiert mit drei Schaltern, die das Spiel
  von Anfängern nachbilden (Abzüge und Gutschriften je Zug, in Rundenverlusten; `tz/arena.py`). Verschobene Netze
  waren zwar schwächer, zweifelten aber vor allem leichtsinnig an – so spielt niemand.
  - **`bluff_cost`** (Vorgabe 0): Abzug je Ansage, mal dem Anteil der angesagten Karten, die die eigene Hand nicht
    deckt. Macht die Ansagen ehrlich und das Netz zuverlässig schwächer; allein zweifelt es dann aber zu oft an.
  - **`doubt_cost`** (Vorgabe 0): fester Abzug je Anzweifeln. Allein bringt er die Bluffs zurück, deshalb nur
    zusammen mit `bluff_cost`.
  - **`show_bonus`** (Vorgabe 0): Gutschrift für das erste eigene Gebot der Runde, mal dem Anteil der stärksten
    eigenen Kartengruppe, den es gedeckt zeigt. Anfänger sagen zwei Asse gleich als zwei Asse an.

  ```sh
  python train.py runs/einfach --config runs/liga1/g19/bot/config.json \
                  --set init_from='"runs/liga1/g19/bot/net_00733.pt"' \
                  --set bluff_cost=1.5 --set doubt_cost=0.3 --set show_bonus=0.6
  ```

  Gemessen am Dreiertisch (ein Stellvertreter allein gegen zwei Bots, je 50 000 Runden; Bot-Kennzahlen gegen eine
  Mischung aus Rechner-Bots):

  | | „mittel“ | „einfach“ |
  |---|---|---|
  | falsche Ansagen | 26 % | 12 % |
  | Mehrling in der ersten Ansage voll angesagt | 40 % | 92 % |
  | zweifelt an (davon zu Recht) | 22 % (53 %) | 32 % (39 %) |
  | Stellvertreter verliert das Spiel: Netz „stark“ / Mischung / Stil „standard“ | 34 / 80 / 87 % | 21 / 78 / 92 % |

  Schwächer ist „einfach“ also für alle, die selbst gut zweifeln und bluffen; wer alles glaubt und nie blufft,
  verliert gegen beide. Höhere Abzüge (`bluff_cost=2`) machen es noch schwächer, das Zweifeln aber aufdringlich.
- **Auf dem Server** liegen drei Dateien, die Runde wählt vor dem Start ohne Vorauswahl (`TBOT_STYLES` in
  `core/TromboneBot.php`). „mittel“ und „stark“ kommen aus dem Wechseltraining (nächster Abschnitt):

  ```sh
  # „einfach“
  python export.py runs/einfach/net_01221.pt --temperature 0.5 --out ../core/trombone-net-easy.bin
  # „mittel“
  python export.py runs/liga1/g19/bot/net_00733.pt --temperature 0.5 --out ../core/trombone-net-medium.bin
  # „stark“
  python export.py runs/liga_stark/g26/bot/net_00733.pt --temperature 0.5
  ```

## Wechseltraining

Ein Angreifer, der nur gegen einen eingefrorenen Bot trainiert (`frozen_opponent`), schlägt ihn am Dreiertisch
nach 50 Mio. Zügen deutlich (Verhältnis um 0,84 – gegen „stark“ wie gegen „menschlicher“). Wer den Bot so
schlägt, hinterlässt ein Muster: Gegen „menschlicher“ verliert vor allem der Bot direkt nach ihm.
`python evaluate.py platz AUSSEN BOT` zeigt das je Platz.

`liga.py` versucht, diese Lücke zu schließen: Die Angreifer kommen als Gegner in den Pool des Nachtrainings
(`exploiters`, Anteil `p_exploiter`), danach tritt ein frischer Angreifer gegen den neuen Bot an – und so
weiter. Ob das die Lücke wirklich verkleinert oder nur verschiebt, zeigt die Spalte „Angreifer“ in
`protokoll.txt` über die Durchgänge. Aufruf und Spalten stehen im Kopf von `liga.py`.

Ergebnis (Dezember 2026; Verhältnis des frischen Angreifers am Dreiertisch, 1 = der Bot ist nicht zu schlagen):

| Lauf | Start | Angreifer am Anfang | nach dem Wechseltraining |
| --- | --- | --- | --- |
| `runs/liga1` („mittel“) | Mischung 0,7 aus `runs/t0` und `runs/t1`, mit `catch_bonus=0.7` | 0,80 (Durchgänge 0–5) | 0,86–0,88 (ab Durchgang 16) |
| `runs/liga_stark` („stark“) | `runs/t0`, mit `catch_bonus=0` | 0,77 | 0,79–0,89 (ab Durchgang 11, im Mittel 0,84); ausgeliefert ist Durchgang 26 mit 0,89 |

Die Lücke schrumpft also, schließt sich aber nicht; das Muster je Platz bleibt. Gegen ihr jeweiliges Startnetz sind
die Bots dabei gleich stark geblieben. Ein bloßes Nachtraining ohne Angreifer im Pool machte den Bot dagegen
ausnutzbarer (0,75), ein größeres Netz (512/512 oder drei Schichten) änderte nichts. Die Werte einzelner Durchgänge
schwanken um einige Hundertstel; für die Auswahl von „stark“ hat ein zweiter Angreifer mit anderem Startwert die
besten Durchgänge bestätigt (17 und 26: 0,88–0,89; 6: 0,84).

```sh
python liga.py runs/liga1 --start runs/t0/training/net_28670.pt --blend runs/t1/training/net_05087.pt 0.7 \
               --compare runs/t0/training/net_28670.pt@T0.5 --set catch_bonus=0.7 \
               --extra bot:alle --extra runs/t0/training/net_28670.pt@T0.5:alle --rounds 22
python liga.py runs/liga_stark --start runs/t0/training/net_28670.pt --compare runs/t0/training/net_28670.pt@T0.5 \
               --set catch_bonus=0.0 --extra bot:alle --extra bot:alle --rounds 30
```

## Messgrößen

Überall steht das **Verhältnis** = Verlustquote geteilt durch den fairen Anteil (1/n bei einem Platz).
1 heißt: verliert so oft wie alle anderen; kleiner ist besser.

- `ratio` in `log.csv`: lernende Plätze im Trainingsmix (Gegner werden mit der Zeit stärker – die Zahl sagt
  wenig über den Fortschritt).
- `ratio_calc`: ein Platz des Netzes gegen n − 1 Rechner-Bots im Stil „standard“, Mittel über n = 3..8.
  Das ist die Messlatte der Abnahme: **≤ 0,8 für jedes n von 3 bis 8** (`python evaluate.py report`).
- `evaluate.py duel A B`: zwei Netze am selben Tisch – der eigentliche Vergleich zweier Stände.
- `evaluate.py league A B C …`: mehrere Netze auf einmal – jedes gegen alle Stile und gegen jedes andere;
  die Wertung (Mittel aus beidem) benutzt auch `tune.py`. Ein Netz ist eine Datei `net_xxxxx.pt`, wahlweise
  mit `@ema` (gleitendes Mittel der Gewichte) und `@T0.5` (Temperatur: unter 1 spielt das Netz seine
  bevorzugten Züge häufiger).
- **Durchschaubarkeit:** ein frisches Netz nur gegen die eingefrorene Endfassung trainieren
  (`--set frozen_opponent=…/net_xxxxx.pt`); je näher dessen `ratio` an 1 bleibt, desto schwerer ist der Bot
  auszunutzen.
- `evaluate.py seats`: die Platz-Lücke an gemischten Tischen, siehe „Varianten“.
- **Nutzen der Zähler:** `evaluate.py counters` vergleicht echte Zähler mit Zählern auf dem Vorwert.

Der Rechner-Bot „standard“ ist eine schwache Messlatte, und ein Tisch nur aus „glaeubig“-Bots (rechnen die
Ansagen der anderen als Karten und zweifeln kaum) ist ein Sonderfall: Dort verliert jeder Außenseiter, auch das
Netz – umgekehrt verliert „glaeubig“ am Tisch der Netze. Der Bericht misst deshalb gegen alle Stile; was zählt,
ist der Vergleich der Netze untereinander.
