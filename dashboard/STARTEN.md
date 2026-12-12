# Starten

Het dashboard zit nu in de repo zelf, naast de meetcode:

```
corda-wedstrijd\
  tools\        de meetcode (sonar, ogen, energiecurve, agenda)
  dashboard\    deze map
  .venv\        de Python met numpy, scipy, sounddevice, opencv, mediapipe
```

**Terminal 1, server** (in `dashboard`):

```
..\.venv\Scripts\python.exe server.py
```

**Het paneel**: een klein venster rechtsonder, naast je werk. In een tweede terminal:

```
..\.venv\Scripts\python.exe panel.py
```

Twee tabbladen: **Adem** (energieniveau, ademhaling, ogen) en **Agenda** (voorgestelde oefening en je
taken van vandaag). Tab wisselt, M meet nu, A start de ademoefening. De oefening heeft ruimte nodig
en opent daarom het volledige scherm; het paneel blijft gewoon staan.

| | |
|---|---|
| Ander hoekje | `panel.py --corner top-right` |
| Groter | `panel.py --width 420 --height 620` |
| Geen Edge of Chrome | Het paneel opent dan als gewone tab op http://localhost:8000/panel |

Het **volledige scherm** (het oude dashboard) staat er nog, voor de demo en de oefening:
open http://localhost:8000 en druk op F11.

**Terminal 2, camera en sonar** (in `dashboard`):

```
..\.venv\Scripts\python.exe sensors.py
```

Dit zet de camera, de microfoon en de sonar aan, en het volume op 75%. Start het pas als de persoon
klaar zit. Ga dicht bij het scherm zitten en zit stil. De eerste waarden komen na ongeveer een minuut.

| Probleem | Oplossing |
|---|---|
| Verkeerde camera | `--camera 1` toevoegen |
| Alleen ademhaling of alleen ogen | `--only breath` of `--only eyes` |
| Testen zonder camera en geluid | `--dry-run` (het scherm toont dan "Demodata") |
| Sonar blijft "te zwak" | Koptelefoon of bluetooth-speaker uit: de toon moet uit de laptopspeakers komen |

## Coere staat standaard uit

De app draait volledig zonder Coere. Het profiel (piek, dip, pauze) wordt op deze laptop berekend uit
de eigen metingen van de persoon, in `tools/energy_curve.py`. Zonder metingen is dat de gepubliceerde
standaardvorm, en dan toont het scherm geen persoonlijk patroon.

Coere aanzetten:

```
..\.venv\Scripts\python.exe server.py --coere          # of COERE_ENABLED=1 in .env
```

- Uit: er vertrekt **niets** van deze laptop. Er wordt zelfs geen verbinding gelegd.
- Aan: Coere vult alleen aan wat de eigen metingen nog niet weten. Waar beide iets weten, wint de
  eigen meting.
- Wegschrijven gebeurt alleen met `--clock --learn` én Coere aan, en elke zin die vertrekt wordt eerst
  in de terminal getoond (`-> Coere: ...`). `coere.outbox()` houdt bij wat er deze run vertrokken is.

De `.env` met de Coere-sleutel hoort in deze map. Geef hem door via usb, nooit via de publieke
GitHub-repo; `.gitignore` sluit `.env` uit.

## Toetsen

| Toets | Wat |
|---|---|
| A | ademoefening (de eerste keer is dit de startmeting) |
| M | nu meten |
| D | gesimuleerde dag in 10 seconden (toont "Demodata") |
| R | opnieuw beginnen |
| Esc | oefening sluiten |

Standaard loopt de klok 60 keer sneller: een half uur duurt 30 seconden. Met `--clock` loopt ze echt.

De naam van de app staat in `index.html` bij `APP_NAME`.

## Wie meet onder welke naam

`server.py` zoekt de eigen metingen onder een lege naam. Een andere naam:

```
set PERSON=A
```

Dat is dezelfde naam als bij `guided_breathing.py --person A` en `agenda.py --person A`.
