# Fremdbestandteile von Protokoll KI

Der eigene Code von Protokoll KI steht unter der MIT-Lizenz (`LICENSE`).
Die mitgelieferten Bibliotheken behalten ihre eigenen Lizenzen. Die Lizenztexte liegen im Ordner `LIZENZEN/`
und in der fertigen App unter `Protokoll KI.app/Contents/Resources/LIZENZEN/`.

| Bestandteil | Fassung | Lizenz |
|---|---|---|
| PySide6 / Qt for Python (mit den Qt-Bibliotheken) | 6.8.1 | LGPL 3.0 (`LIZENZEN/LGPL-3.0.txt`, ergänzt `GPL-3.0.txt`) |
| num2words | 0.5.14 | LGPL 2.1 (`LIZENZEN/LGPL-2.1.txt`) |
| requests | 2.32.3 | Apache 2.0 (`LIZENZEN/Apache-2.0.txt`) |
| watchdog | 6.0.0 | Apache 2.0 |
| pypdfium2 (mit PDFium) | 4.30.0 | Apache 2.0 bzw. BSD-3-Clause |
| OpenCV.js (Handy-Scan-Seite) | 4.9.0 | Apache 2.0 |
| Pillow | 11.0.0 | MIT-CMU (HPND) |
| reportlab | 4.2.5 | BSD |
| python-docx | 1.1.2 | MIT |
| cryptography | 44.0.0 | Apache-2.0 oder BSD-3-Clause (wahlweise) |
| openpyxl | 3.1.5 | MIT |
| xlrd (altes Excel .xls) | 2.0.1 | BSD-3-Clause |
| olefile (Outlook .msg, PowerPoint .ppt) | 0.47 | BSD-2-Clause |
| PyObjC (Cocoa, Vision, Quartz, ScreenCaptureKit, CoreMedia, libdispatch) | 10.3.1 | MIT |
| PyInstaller (nur Bauwerkzeug, Startprogramm in der App) | 6.11.1 | GPL 2.0 mit Ausnahme für das Startprogramm |

## LGPL-Bestandteile austauschen

PySide6/Qt und num2words liegen in der App als eigene Dateien und werden nicht fest eingebunden:

- Qt und PySide6: `Protokoll KI.app/Contents/Frameworks/PySide6/` (bzw. `Contents/Resources/PySide6/`) –
  die dortigen `.dylib`/`.so`-Dateien lassen sich durch eine eigene, gleich aufgebaute Fassung ersetzen.
- Der Quelltext dieser Bestandteile: https://code.qt.io/cgit/pyside/pyside-setup.git (Tag `v6.8.1`)
  und https://github.com/savoirfairelinux/num2words (Fassung 0.5.14).
- Der Quelltext von Protokoll KI selbst ist öffentlich: https://github.com/surfer2005/protokoll-ki –
  damit lässt sich die App mit geänderten Bibliotheken neu bauen (`.github/workflows/build.yml`).

## Was die App nachlädt

Das Rechenprogramm llama.cpp (MIT), die Sprachmodelle, die Spracherkennung und die Stimme werden **nicht** mit der App
verteilt. Die App lädt sie erst auf Wunsch von ihrer Quelle (GitHub bzw. Hugging Face) und prüft sie per Prüfsumme.
Für sie gilt die Lizenz, die auf ihrer jeweiligen Seite steht.
