# Drittsoftware / Third-party software

LokalAgent selbst steht unter der MIT-Lizenz (siehe `LICENSE`).

- **llama.cpp** (MIT, https://github.com/ggml-org/llama.cpp): LokalAgent lädt auf Wunsch das passende Paket von GitHub und startet `llama-server` als eigenen Prozess. Es wird nichts davon mitgeliefert.
- **Sprachmodelle:** LokalAgent liefert keine Modelle mit. Jedes Modell hat eine eigene Lizenz, die du vor der Nutzung selbst prüfen musst.
- **Optional:** `pypdf` (BSD) und `playwright` (Apache-2.0) werden nur genutzt, wenn du sie selbst installierst.
