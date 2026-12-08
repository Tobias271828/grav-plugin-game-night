"""Wechseltraining: den Bot abwechselnd mit frischen Angreifern trainieren.

Ein Angreifer ist ein Netz, das nur gegen einen eingefrorenen Stand des Bots trainiert (frozen_opponent) und
dessen Schwächen sucht. Jeder Durchgang:

  1. Angreifer gegen den aktuellen Bot trainieren (nebeneinander): der „Maßstab“ – nur Dreiertisch, immer
     dieselben Einstellungen, damit die Durchgänge vergleichbar sind – und die weiteren aus --extra.
  2. Messen: wie weit kommt der Maßstab-Angreifer, wer zahlt dafür (Karten je Platz), und ist der Bot sonst
     gleich stark geblieben (allein unter Start-Bots, unter dem Vergleichsnetz, Rechner-Bots als Anfänger)?
  3. Den Bot nachtrainieren; alle bisherigen Angreifer spielen dabei im Gegner-Pool mit (exploiters).

  python liga.py runs/liga1 --start runs/t0/training/net_28670.pt --blend runs/t1/training/net_05087.pt 0.7 \\
                 --compare runs/t0/training/net_28670.pt@T0.5 --set catch_bonus=0.7 \\
                 --extra bot:alle --extra runs/t0/training/net_28670.pt@T0.5:alle 2>&1 | tee -a runs/liga1.out

Derselbe Befehl setzt nach einem Abbruch fort (auch mitten in einem Lauf). Mehr Durchgänge: --rounds erhöhen.
Der Ordner enthält liga.json (Stand und Messwerte), protokoll.txt (die Tabelle), start.pt und je Durchgang
gNN/massstab, gNN/extra1 …, gNN/bot. Zeile g der Tabelle beschreibt den Bot nach g Nachtrainings (0 = Start).

Zu lesen ist vor allem die Spalte „Angreifer“: Steigt sie über die Durchgänge Richtung 1, wird der Bot
schwerer auszunutzen. Die Karten zeigen, ob dabei der Bot direkt nach dem Angreifer (+1) mehr verliert als
der vor ihm – das Muster, das ein Mensch sieht, der die Bots schlägt.
"""

import argparse
import csv
import glob
import json
import os
import subprocess
import sys

import torch

from tz import evaluate as ev

HERE = os.path.dirname(os.path.abspath(__file__))
YARD_WORKERS = 4            # fest: mit den Prozessen ändert sich die Zahl der Züge je Lernschritt
BOT_GAMES = 1280            # Spiele je Iteration beim Nachtraining (auf --bot-workers verteilt)


def last_net(run_dir):
    nets = sorted(glob.glob(os.path.join(run_dir, "net_*.pt")))
    return nets[-1] if nets else None


def finished(run_dir):
    cfg, log = os.path.join(run_dir, "config.json"), os.path.join(run_dir, "log.csv")
    if not (os.path.exists(cfg) and os.path.exists(log)):
        return False
    rows = list(csv.DictReader(open(log)))
    return bool(rows) and int(rows[-1]["steps"]) >= json.load(open(cfg))["total_steps"] and last_net(run_dir) is not None


def start_run(run_dir, settings, config=None):
    """train.py als eigenen Prozess starten (oder fortsetzen). Rückgabe: Popen oder None, wenn schon fertig."""
    if finished(run_dir):
        return None
    cmd = [sys.executable, os.path.join(HERE, "train.py"), run_dir]
    if os.path.exists(os.path.join(run_dir, "latest.pt")):
        cmd.append("--resume")
    else:
        if config:
            cmd += ["--config", config]
        for k, v in settings.items():
            cmd += ["--set", f"{k}={json.dumps(v)}"]
    os.makedirs(run_dir, exist_ok=True)
    return subprocess.Popen(cmd, stdout=open(os.path.join(run_dir, "train.out"), "a"), stderr=subprocess.STDOUT)


def wait_all(procs):
    codes = [p.wait() for p in procs if p is not None]
    if any(codes):
        raise SystemExit("Ein Trainingslauf ist abgebrochen – siehe train.out im Ordner des Laufs.")


def train_ratio(run_dir, last_steps=10_000_000):
    """Mittleres Verhältnis des Angreifers über die letzten Züge seines Trainings."""
    rows = list(csv.DictReader(open(os.path.join(run_dir, "log.csv"))))
    end = int(rows[-1]["steps"])
    vals = [float(r["ratio"]) for r in rows if int(r["steps"]) > end - last_steps]
    return sum(vals) / len(vals)


def attackers(args, g, bot, state):
    """Stufe 1: die Angreifer gegen den Bot dieses Durchgangs. Rückgabe: ihre Ordner (Maßstab zuerst)."""
    base = {"init_from": state["start"], "threads": 1, "eval_every": 10 ** 9, "checkpoint_every": 100}
    target = f"{bot}@T{args.temp}"
    runs = [(os.path.join(args.run_dir, f"g{g:02d}", "massstab"),
             {**base, "frozen_opponent": target, "n_probs": [0, 1, 0, 0, 0, 0, 0], "workers": YARD_WORKERS,
              "total_steps": int(args.attack_steps), "seed": 100 + g})]
    for i, extra in enumerate(args.extra, start=1):
        who, _, tables = extra.rpartition(":")
        s = {**base, "frozen_opponent": target if who == "bot" else who, "workers": args.extra_workers,
             "total_steps": int(args.extra_steps), "seed": 100 * (i + 1) + g}
        if tables == "3":
            s["n_probs"] = [0, 1, 0, 0, 0, 0, 0]
        elif tables != "alle":
            raise SystemExit(f"--extra {extra}: nach dem Doppelpunkt steht „3“ oder „alle“.")
        runs.append((os.path.join(args.run_dir, f"g{g:02d}", f"extra{i}"), s))
    wait_all([start_run(d, s) for d, s in runs])
    return [d for d, _ in runs]


def measure(args, g, bot, yard, state):
    """Stufe 2: Messwerte für den Bot dieses Durchgangs (Zeile g der Tabelle)."""
    net = ev.load_spec(f"{bot}@T{args.temp}")
    cfg, r = net.cfg, int(args.eval_rounds)
    atk = ev.platz(ev.load_spec(last_net(yard)), net, cfg, 3, r, seed=g)
    row = {"g": g, "train": train_ratio(yard), "atk": atk["ratio"][0], "atk_game": atk["game_ratio"][0],
           "cards": atk["cards"], "doubt_next": atk["doubt"][1], "atk_false": atk["false_bids"][0]}
    start = ev.load_spec(f"{state['start']}@T{args.temp}")
    row["vs_start"] = [ev.platz(net, start, cfg, n, r, seed=g)["ratio"][0] for n in (3, 4, 6)]
    if args.compare:
        row["vs_compare"] = ev.platz(net, ev.load_spec(args.compare), cfg, 3, r, seed=g)["ratio"][0]
    mix = {n: ev.platz("mix", net, cfg, n, r, seed=g) for n in (3, 6)}
    row["mix"] = [mix[3]["ratio"][0], mix[6]["ratio"][0]]
    row["mix6_cards"] = mix[6]["cards"]
    if state["yards"]:                       # der Maßstab-Angreifer des vorigen Durchgangs gegen den neuen Bot
        row["prev_atk"] = ev.platz(ev.load_spec(state["yards"][-1]), net, cfg, 3, r, seed=g)["ratio"][0]
    return row


def table(state, compare):
    head = ("  g  Angreifer: Training  gemessen  Spiele   Karten Angr. : +1 : +2   voriger   Bot unter Start-Bots 3/4/6"
            + ("   unter Vergleich" if compare else "") + "   Rechner-Mix unter Bots 3/6")
    lines = [head]
    for r in state["rows"]:
        c = r["cards"]
        prev = f"{r['prev_atk']:7.3f}" if "prev_atk" in r else "      –"
        lines.append(f" {r['g']:2d}  {r['train']:19.3f} {r['atk']:9.3f} {r['atk_game']:7.3f}   {c[0]:11.2f} : {c[1]:.2f} : {c[2]:.2f}   {prev}"
                     f"   {' / '.join(f'{v:.3f}' for v in r['vs_start']):>26}"
                     + (f"   {r['vs_compare']:15.3f}" if compare else "")
                     + f"   {r['mix'][0]:17.3f} / {r['mix'][1]:.3f}")
    lines.append("  Verhältnisse: Verluste geteilt durch den fairen Anteil (1 = fair, kleiner = besser für den Genannten).")
    lines.append("  Angreifer: Dreiertisch, allein gegen zwei Bots. „voriger“: der Angreifer des Durchgangs davor gegen diesen Bot.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--start", help="Netz, mit dem der Bot beginnt (beim ersten Aufruf nötig)")
    ap.add_argument("--blend", nargs=2, metavar=("NETZ2", "ANTEIL"), help="Start = Mischung wie bei export.py --blend")
    ap.add_argument("--temp", type=float, default=0.5, help="Temperatur, mit der der Bot spielt")
    ap.add_argument("--rounds", type=int, default=8, help="Zahl der Durchgänge (Nachtrainings)")
    ap.add_argument("--config", default=os.path.join(HERE, "menschlich.json"), help="Einstellungen des Nachtrainings")
    ap.add_argument("--set", action="append", default=[], metavar="name=wert", help="… und einzelne Werte dazu")
    ap.add_argument("--bot-steps", type=float, default=6e7, help="Züge je Nachtraining")
    ap.add_argument("--bot-workers", type=int, default=5)
    ap.add_argument("--attack-steps", type=float, default=5e7, help="Züge des Maßstab-Angreifers")
    ap.add_argument("--extra", action="append", default=[], metavar="ZIEL:TISCH",
                    help="weiterer Angreifer je Durchgang: ZIEL = „bot“ oder ein festes Netz (…pt@T0.5), "
                         "TISCH = „3“ oder „alle“ (Personenzahlen wie im Training). Mehrfach möglich.")
    ap.add_argument("--extra-steps", type=float, default=4e7)
    ap.add_argument("--extra-workers", type=int, default=3)
    ap.add_argument("--exploiter", action="append", default=[], help="schon vorhandener Angreifer für den Pool")
    ap.add_argument("--p-exploiter", type=float, default=0.5)
    ap.add_argument("--compare", help="Vergleichsnetz für die Messung, z. B. das starke Netz mit @T0.5")
    ap.add_argument("--eval-rounds", type=float, default=2e5)
    args = ap.parse_args()
    torch.set_num_threads(2)
    os.makedirs(args.run_dir, exist_ok=True)
    state_path = os.path.join(args.run_dir, "liga.json")
    if os.path.exists(state_path):
        state = json.load(open(state_path))
    else:
        if not args.start:
            ap.error("--start fehlt")
        net = ev.load_net(args.start)
        if args.blend:
            other, share = ev.load_net(args.blend[0]), float(args.blend[1])
            with torch.no_grad():
                for p, q in zip(net.parameters(), other.parameters()):
                    p.mul_(1 - share).add_(q, alpha=share)
        start = os.path.join(args.run_dir, "start.pt")
        torch.save({"net": net.state_dict(), "cfg": net.cfg, "steps": 0}, start)
        state = {"start": start, "bots": [start], "exploiters": list(args.exploiter), "yards": [], "rows": []}

    def save():
        with open(state_path + ".tmp", "w") as fh:
            json.dump(state, fh, indent=1)
        os.replace(state_path + ".tmp", state_path)
        with open(os.path.join(args.run_dir, "protokoll.txt"), "w") as fh:
            fh.write(table(state, args.compare) + "\n")

    save()
    for g in range(args.rounds + 1):
        bot = state["bots"][g]
        if len(state["rows"]) <= g:
            print(f"Durchgang {g}: Angreifer gegen {bot}", flush=True)
            runs = attackers(args, g, bot, state)
            state["rows"].append(measure(args, g, bot, runs[0], state))
            state["yards"].append(last_net(runs[0]))
            state["exploiters"] += [last_net(d) for d in runs]
            save()
            print(table(state, args.compare), flush=True)
        if g == args.rounds or len(state["bots"]) > g + 1:
            continue
        run_dir = os.path.join(args.run_dir, f"g{g + 1:02d}", "bot")
        print(f"Durchgang {g + 1}: Nachtraining mit {len(state['exploiters'])} Angreifern im Pool", flush=True)
        settings = {"init_from": bot, "exploiters": state["exploiters"], "p_exploiter": args.p_exploiter,
                    "total_steps": int(args.bot_steps), "workers": args.bot_workers,
                    "games_per_worker": BOT_GAMES // args.bot_workers,
                    "eval_every": 10 ** 9, "checkpoint_every": 100, "seed": g + 1}
        for pair in args.set:
            name, _, value = pair.partition("=")
            try:
                settings[name] = json.loads(value)
            except json.JSONDecodeError:
                settings[name] = value
        wait_all([start_run(run_dir, settings, args.config)])
        state["bots"].append(last_net(run_dir))
        save()
    print("Fertig. Letzter Bot: " + state["bots"][-1])


if __name__ == "__main__":
    main()
