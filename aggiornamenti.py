#!/usr/bin/env python3
"""Avvisi sul telefono (app ntfy) quando esce un aggiornamento dei progetti di Simone.

Le app installate con SideStore e le pagine web non possono mandare notifiche da sole: questo
script guarda le fonti pubbliche ogni pochi minuti e manda un avviso per ogni novita'.

Fonti (tutte pubbliche, nessuna credenziale):
  - RetroInTasca: il feed RSS del sito, un avviso per ogni articolo nuovo;
  - Copilota Dolphin: la pagina del sito, un avviso quando cambia;
  - Eventi Pokemon Sleep: l'ultimo commit del repository pubblico sleep-events.
Le build di Duo GBA le annuncia il suo workflow, dal Mac mini.

Lo stato (cosa e' gia' stato annunciato) sta in stato.json, tenuto dal workflow nel branch "stato".
La prima volta che una fonte viene vista si prende nota senza mandare avvisi.
"""
import hashlib
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

TOPIC = os.environ.get("NTFY_TOPIC") or "duo-alert-7q4k9x2mzt"
STATO = "stato.json"
UA = {"User-Agent": "duo-alert-aggiornamenti/1.0"}
# toccando una notifica si apre Regia, l'app dei progetti (richiesta di Simone, 13/12 e 22/12/2026)
DASHBOARD = "https://copilota-dolphin.semonio95.workers.dev/regia/"


def scarica(url, extra=None):
    req = urllib.request.Request(url, headers={**UA, **(extra or {})})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def regia_attiva():
    """Vero se Simone ha attivato gli avvisi in Regia: in quel caso ntfy tace, per non scrivergli due volte."""
    try:
        return json.loads(scarica(DASHBOARD.replace("/regia/", "/api/regia/avvisi-attivi")))["attivi"] is True
    except Exception as e:
        print("Regia non risponde, uso ntfy: %r" % e)
        return False


def avvisa(titolo, testo, link, tag):
    if regia_attiva() and "--prova" not in sys.argv:
        print("  avviso lasciato a Regia:", titolo)
        return
    # i titoli passano in un header HTTP: solo ASCII, il testo completo sta nel corpo
    titolo = titolo.encode("ascii", "ignore").decode()
    req = urllib.request.Request(
        "https://ntfy.sh/" + TOPIC,
        data=testo.encode("utf-8"),
        headers={"Title": titolo, "Click": link, "Tags": tag, **UA},
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        print("  avviso inviato:", titolo, "| HTTP", r.status)


def retrointasca(stato):
    radice = ET.fromstring(scarica("https://retrointasca.it/index.xml"))
    articoli = []
    for it in radice.iter("item"):
        link = (it.findtext("link") or "").strip()
        titolo = (it.findtext("title") or "").strip()
        if any(p in link for p in ("/guide/", "/confronti/", "/recensioni/")) and titolo:
            articoli.append((link, titolo))
    print("RetroInTasca: %d articoli nel feed" % len(articoli))
    if not articoli:
        return
    visti = stato.get("retrointasca")
    if visti is None:
        stato["retrointasca"] = sorted(l for l, _ in articoli)
        print("  prima lettura: nessun avviso")
        return
    nuovi = [(l, t) for l, t in articoli if l not in visti]
    for link, titolo in nuovi[:3]:
        avvisa("RetroInTasca: nuovo articolo", titolo, DASHBOARD, "newspaper")
    stato["retrointasca"] = sorted(set(visti) | {l for l, _ in articoli})


def copilota(stato):
    url = "https://copilota-dolphin.semonio95.workers.dev/"
    impronta = hashlib.sha256(scarica(url)).hexdigest()
    print("Copilota Dolphin: impronta", impronta[:12])
    prima = stato.get("copilota")
    if prima and prima != impronta:
        avvisa("Copilota Dolphin aggiornato", "Il sito ha una versione nuova.", DASHBOARD, "car")
    stato["copilota"] = impronta


def sleep_eventi(stato):
    extra = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        extra["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    dati = json.loads(scarica("https://api.github.com/repos/semonio95/sleep-events/commits?per_page=1", extra))
    sha = dati[0]["sha"]
    riga = dati[0]["commit"]["message"].split("\n")[0][:160]
    print("Eventi Pokemon Sleep: commit", sha[:7])
    prima = stato.get("sleep_eventi")
    if prima and prima != sha:
        avvisa("Pokemon Sleep: eventi aggiornati", riga, DASHBOARD, "crescent_moon")
    stato["sleep_eventi"] = sha


def main():
    if "--prova-build" in sys.argv:
        # la stessa notifica che manda la build di Duo GBA, per provare l'automazione sul telefono
        n = sys.argv[sys.argv.index("--prova-build") + 1]
        avvisa("Duo GBA build %s pronta" % n, "Prova dell'aggiornamento automatico.", DASHBOARD, "video_game")
        return 0
    if "--prova" in sys.argv:
        avvisa("Avvisi dei progetti: attivi", "Da ora ricevi qui gli aggiornamenti di RetroInTasca, Copilota Dolphin, Pokémon Sleep e Duo GBA.", DASHBOARD, "white_check_mark")
        return 0
    try:
        stato = json.load(open(STATO))
    except Exception:
        stato = {}
    errori = 0
    for fonte in (retrointasca, copilota, sleep_eventi):
        try:
            fonte(stato)
        except Exception as e:  # una fonte che non risponde non ferma le altre
            errori += 1
            print("ERRORE in %s: %r" % (fonte.__name__, e))
    json.dump(stato, open(STATO, "w"), indent=1, sort_keys=True)
    return 1 if errori == 3 else 0


if __name__ == "__main__":
    sys.exit(main())
