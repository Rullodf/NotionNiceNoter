# Piano: riscrittura di annota in Python

Documento da leggere all'inizio di una nuova chat, insieme a `CLAUDE.md`. Descrive cosa riscrivere, in che ordine e cosa non deve cambiare. Prima di scrivere codice, proponi all'utente il piano della fase e aspetta l'ok.

## Perché

PowerShell 5.1 è stato scelto per non avere dipendenze. Oggi pesa più di quanto aiuti:

- **Fragilità:** BOM, file solo ASCII, ambiguità della sintassi (per esempio `$a[$i + 1..$n]`), conversioni JSON con oggetti al posto di dizionari.
- **Lentezza:** rieseguire `APP_CONFIGURATION` richiede circa 3 minuti, e il grafo delle dipendenze con molti branch fino a 5.
- **Test:** sono solo end-to-end, lunghi (circa 6 minuti) e con controlli che dipendono l'uno dall'altro.

Python 3.9 o successivo è già richiesto da `install.py` e `uninstall.py`.

## Vincoli che non cambiano

- **Solo libreria standard**, niente `pip install`: i colleghi devono poterlo usare subito.
- **Solo Windows.** `git` e `claude.exe` vengono chiamati come processi esterni.
- **Comportamento identico:**
  - stessi file `config.json`, `flows.json`, `tickets.json` e stato in `state\`;
  - stesso payload per la skill, cioè le sezioni HEADER, TEMPLATE, COMMITS, DIFFS, WORK IN PROGRESS, SOURCE e SESSIONS con le stesse chiavi;
  - stessi `template.md` e `skill\SKILL.md`.

  Le pagine Notion non devono accorgersi del cambio.
- **Regole di sicurezza** in `CLAUDE.md`, sezione Constraints:
  - `fluxcd`, `integration-common-data` e i moduli si leggono soltanto (unica scrittura git ammessa: `fetch`);
  - le sessioni non vengono mai salvate, nemmeno nelle anteprime;
  - lo stato avanza solo se l'ultima riga della risposta è `ANNOTA_OK`;
  - l'input di Claude va senza BOM, altrimenti `/annota` non viene riconosciuto.
- **Mutex per repository**: due esecuzioni sullo stesso repository non devono mai sovrapporsi.

## Struttura proposta

```
annota/
  annota/                 pacchetto
    config.py             lettura di config.json, valori predefiniti (oggi in install.py)
    gitio.py              git come processo, lettura in blocco (cat-file --batch), fetch con timeout
    flows.py              nomi dei flussi, grafo delle dipendenze, chiavi di configurazione, branch
    status.py             stato per ambiente, tabelle di merge, cherry-pick e squash
    fluxcd.py             overlay Kustomize (oggi Annota.Flux.ps1)
    appconfig.py          rilettura di APP_CONFIGURATION (oggi Annota.AppConfig.ps1)
    azure.py              URL esposto e configurazione dei flussi Azure
    sessions.py           sessioni di Claude Code (solo per il "perché")
    payload.py            costruzione del payload
    runner.py             esecuzione di un repository: stato, mutex, chiamata a Claude
    watcher.py            finestre di IntelliJ (EnumWindows con ctypes)
    tasks.py              attività pianificate (schtasks)
  annota_run.py           punto di ingresso, sostituisce Invoke-Annota.ps1
  annota_all.py           giro orario
  set_ticket.py
  install.py, uninstall.py
  tests/                  unittest: test unitari e end-to-end
```

Corrispondenza con oggi: `Invoke-Annota.ps1` va diviso tra `runner`, `flows`, `status`, `payload` e `sessions`; `Watch-IntelliJ.ps1` diventa `watcher.py`; `Install-Annota.ps1` diventa `tasks.py`.

**Da decidere con l'utente:** watcher e attività pianificate in Python (con `ctypes` e `schtasks`), oppure in PowerShell perché più semplici su Windows. Raccomandazione: tutto in Python, per avere una sola lingua e un solo modo di testare.

## Fasi

Ogni fase si chiude con i test verdi e un commit. Annota resta attiva durante tutta la migrazione.

1. **Rete di sicurezza.** Aggiungere a `Invoke-Annota.ps1` un'opzione che salva il payload completo, senza sessioni, per alcuni repository e commit fissati (repository di test dentro `tests\fixtures`, non quelli di Prada). Questi payload sono il riferimento: la versione Python deve produrre gli stessi.
2. **Base:** `config`, `gitio`, `fluxcd`, `appconfig`, con test unitari: overlay di esempio, SQL Liquibase con tutte le forme supportate, cache.
3. **Flussi e stato:** `flows` e `status`, con test unitari sul grafo (interfacce, file usati da più flussi, chiavi), sulle tabelle di merge (squash, cherry-pick) e sullo stato.
4. **Esecuzione:** `payload`, `sessions`, `runner`, `annota_run.py`. Confronto con i payload della fase 1, poi porting dei test end-to-end di `tests\Run-Tests.ps1`, che oggi sono 87 controlli.
5. **Watcher e attività pianificate**, poi `install.py` registra le attività con i nuovi file. Provare su un'installazione vera e poi in modalità anteprima per un giorno.
6. **Pulizia:** rimuovere gli script PowerShell e aggiornare README e `CLAUDE.md`. Per i colleghi bastano `git pull` e `python install.py`, che ricrea le attività.

## Miglioramenti da fare durante la riscrittura

Proporli all'utente, non farli d'iniziativa:

- `APP_CONFIGURATION`: oggi 35 istruzioni su circa 4.000 non sono capite (sotto-query `SELECT`, `REPLACE(...)`, `LIKE`, `IF ... ELSE`). In Python si possono supportare `LIKE` e `REPLACE` senza complicare il codice.
- Classi swagger che citano tutti i flussi: oggi un commit che le modifica finisce a più flussi a caso. Valutare di escludere le classi di sola documentazione dal grafo.
- Tempi: misurare e ottimizzare il giro orario su `api-invoice`, che ha molti branch.

## Come lavorare nella nuova chat

- Lavorare in `C:\Users\lorenzo defrancesco\.claude\annota`, il repository `Rullodf/NotionNiceNoter`. Annota usa questi file in tempo reale: sviluppare su un **branch**, non su `main`, così le attività pianificate continuano a usare la versione stabile. Attenzione: cambiare branch in questa cartella cambia anche ciò che eseguono le attività. Valutare un `git worktree` in un'altra cartella per lo sviluppo.
- Commit e push solo con il permesso dell'utente.
- Prima di dire che una fase è finita, eseguire tutti i test.

- Il 01/12 alle 17:42 una chiamata su `api-di-servicenow-asset` è partita senza gli strumenti di Notion (log: "in questa sessione non ho strumenti per Notion"). Non si è ripetuta: capire se serve un nuovo tentativo automatico.
