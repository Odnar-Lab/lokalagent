# Zeigt, dass Python fehlt, und oeffnet auf Wunsch die Download-Seite. Aufgerufen von _python.cmd. Aendert nichts am Rechner.
Add-Type -AssemblyName System.Windows.Forms
$de = (Get-UICulture).TwoLetterISOLanguageName -eq 'de'
if ($de) {
  $title = 'LokalAgent: Python fehlt'
  $text = "LokalAgent braucht Python (Version 3.10 oder neuer). Es wurde keins gefunden.`n`n" +
          "So geht es weiter:`n" +
          "1. Klicke auf Ja. Die Seite python.org/downloads öffnet sich.`n" +
          "2. Klicke unter dem gelben Knopf auf den Link `"Python 3.x.x`" (nicht auf den gelben Knopf selbst) und starte die geladene Datei.`n" +
          "3. Setze im ersten Fenster unten den Haken bei `"Add python.exe to PATH`". Das ist wichtig.`n" +
          "4. Klicke auf `"Install Now`" und warte, bis es fertig ist.`n" +
          "5. Starte danach diese Datei noch einmal.`n`n" +
          "Die Download-Seite jetzt öffnen?"
} else {
  $title = 'LokalAgent: Python is missing'
  $text = "LokalAgent needs Python (version 3.10 or newer). None was found.`n`n" +
          "What to do:`n" +
          "1. Click Yes. The page python.org/downloads opens.`n" +
          "2. Below the yellow button, click the link `"Python 3.x.x`" (not the yellow button itself) and run the downloaded file.`n" +
          "3. In the first window, tick `"Add python.exe to PATH`" at the bottom. This is important.`n" +
          "4. Click `"Install Now`" and wait until it is done.`n" +
          "5. Then start this file again.`n`n" +
          "Open the download page now?"
}
$r = [System.Windows.Forms.MessageBox]::Show($text, $title, [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Information)
if ($r -eq [System.Windows.Forms.DialogResult]::Yes) { Start-Process 'https://www.python.org/downloads/' }
