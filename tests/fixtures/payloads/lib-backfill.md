## HEADER
{
    "module":  "lib",
    "kind":  "library",
    "trigger":  "hourly",
    "date":  "<DATE>",
    "currentBranch":  "feature/lib-local",
    "workInProgress":  "unchanged",
    "fetchFailed":  false,
    "notionParentPage":  "00000000-0000-0000-0000-000000000000",
    "knownFlows":  [

                   ],
    "branchExists":  {
                         "dev":  false,
                         "preprod":  false,
                         "release":  false
                     },
    "contextChanged":  [

                       ],
    "pages":  {

              },
    "fluxcd":  null
}
## TEMPLATE
<!--
Struttura della pagina di un flusso. I commenti sono istruzioni per Sonnet e non finiscono su Notion.
modo: aggiorna          = correggi solo le parti cambiate
modo: aggiungi in alto  = aggiungi una voce sopra le precedenti, senza toccarle
modo: sostituisci       = riscrivi la sezione
modo: copia             = valori già calcolati in HEADER, da riportare identici

COLORI (copia i tag del template così come sono; non usarne altri)
Ambienti: sfondo solo nelle intestazioni di colonna (Dev = blue_bg, Preprod = orange_bg, Prod = purple_bg).
Celle con "No" = red_bg, in tutte le tabelle. Celle vuote o con "-" = nessun colore.
Celle con un endpoint = nessuno sfondo; il codice va dentro <span color="...">`...`</span> con il colore dell'ambiente (blue, orange, purple). Versione = nessuno sfondo, testo nello stesso modo.
Celle di "Flusso portato": inizia con "Sì" = green_bg, "Parziale" = yellow_bg, "No" = red_bg, "Da verificare" = gray_bg.
Prima colonna di ogni tabella = gray_bg, tranne le celle vuote e quelle con un endpoint (nessuno sfondo, <span color="gray">`...`</span>).
ENDPOINT: ogni endpoint, URL, path o indirizzo, in tabella e nel testo, va sempre in formato codice (`...`), mai come link.
Ticket: link = green_bg, UNKNOWN = red_bg.
Quando un valore cambia, aggiorna anche il colore della cella.
-->

<h2 color="blue_bg">Informazioni</h2>
<!-- modo: aggiorna.
Ticket Jira = HEADER.pages[flusso].ticket (modo: copia). Modulo = nome e piattaforma (AKS o Azure Functions). Avvio = HTTP, scheduler, coda... -->

<table fit-page-width="true" header-column="true">
<tr><td color="gray_bg">Ticket Jira</td><td color="red_bg">UNKNOWN</td></tr>
<tr><td color="gray_bg">Modulo</td><td></td></tr>
<tr><td color="gray_bg">Avvio</td><td></td></tr>
</table>

<h3 color="blue">Endpoint esposto</h3>
<!-- modo: aggiorna. Una riga per endpoint, una colonna per ambiente. Prima colonna = metodo e path del controller. Colonne ambiente = URL completo, "No" se il modulo non c'è. Se il flusso non espone endpoint: scrivi "Nessuno" al posto della tabella. -->

<table fit-page-width="true" header-row="true" header-column="true">
<tr><td color="gray_bg">Endpoint</td><td color="blue_bg">🔵 Dev</td><td color="orange_bg">🟠 Preprod</td><td color="purple_bg">🟣 Prod</td></tr>
</table>

<h2 color="green_bg">Stato</h2>
<!-- modo: copia, da HEADER.pages[flusso].status e HEADER.fluxcd.<ambiente>.tag ("-" se manca). Solo la tabella, senza altro testo. -->

<table fit-page-width="true" header-row="true" header-column="true">
<tr><td></td><td color="blue_bg">🔵 Dev</td><td color="orange_bg">🟠 Preprod</td><td color="purple_bg">🟣 Prod</td></tr>
<tr><td color="gray_bg">Flusso portato</td><td></td><td></td><td></td></tr>
<tr><td color="gray_bg">Versione</td><td></td><td></td><td></td></tr>
</table>

<h2 color="purple_bg">Cosa vuole il flusso</h2>
<!-- modo: aggiorna. Scopo in parole semplici: a cosa serve, chi lo usa, dati in ingresso e in uscita. Massimo 10 righe. -->

<h2 color="purple_bg">Come funziona</h2>
<!-- modo: aggiorna. Comportamento attuale: passi, sistemi coinvolti, regole, gestione degli errori. Sottotitoli: <h3 color="purple">; per "Errori" <h3 color="red">. -->

<h2 color="orange_bg">Endpoint chiamati</h2>
<!-- modo: aggiorna. Una riga per ogni sistema esterno chiamato dal flusso: REST, SOAP, share SMB, Azure File Share. Non i database né Redis.
Solo l'indirizzo nelle celle, una colonna per ambiente. -->

<table fit-page-width="true" header-row="true" header-column="true">
<tr><td color="gray_bg">Sistema</td><td color="blue_bg">🔵 Dev</td><td color="orange_bg">🟠 Preprod</td><td color="purple_bg">🟣 Prod</td></tr>
</table>

<h3 color="orange">Come li chiama</h3>
<!-- modo: aggiorna. Elenco, una voce per sistema con il nome in grassetto: verbo o operazione, autenticazione (solo il tipo), paginazione, ritentativi. -->

<h2 color="yellow_bg">In corso</h2>
<!-- modo: sostituisci. Solo lavoro non committato; altrimenti "Niente in corso". -->

<h2 color="pink_bg">Modifiche fatte da me</h2>
<!-- modo: aggiungi in alto, ma la voce di un giorno già presente va aggiornata. Solo modifiche dell'utente, mai dei colleghi. Voci per data (<h3 color="pink">AAAA-MM-GG</h3>, data del commit): cosa è cambiato nel comportamento e perché.
TABELLE DI MERGE (modo: copia, da HEADER.pages[flusso].mergeTables): per ogni elemento, alla fine della voce del giorno `date` metti la tabella qui sotto; se quel giorno non ha una voce, usa la voce più recente con data precedente. Una tabella vale anche per tutte le voci più vecchie, quindi non ripeterla. Celle: "Sì" = green_bg, "No" = red_bg, "-" = nessun colore. Quando mergeTables cambia, sposta o togli le tabelle di merge che non corrispondono più. Nessun altro testo intorno.
<table fit-page-width="true" header-row="true" header-column="true">
<tr><td color="gray_bg">Portato fino a qui</td><td color="blue_bg">🔵 Dev</td><td color="orange_bg">🟠 Preprod</td><td color="purple_bg">🟣 Prod</td></tr>
<tr><td color="gray_bg">Merge</td><td></td><td></td><td></td></tr>
</table>
Una sola voce per giorno, con l'effetto netto: il risultato a fine giornata rispetto all'inizio. Se lo stesso punto cambia più volte nello stesso giorno, riporta solo il valore finale (foo a 2, poi 5, poi 4 = "foo cambiato a 4"), senza i passaggi intermedi. Se la voce del giorno esiste già, riscrivi il punto interessato invece di aggiungerne un altro. Ciò che a fine giornata è tornato come all'inizio va tolto. Giorni diversi restano voci separate. -->

<h2 color="red_bg">Punti di attenzione</h2>
<!-- modo: aggiorna. Rischi o comportamenti da ricordare, ricavati dal codice. Massimo 5. Togli quelli risolti. -->
## COMMITS (context only, never list them in the notes)
{"date":"2026-01-01T09:00:00+01:00","author":"me","subject":"Library base","body":"","branches":["feature/lib-local","main","feature/lib-x"],"presentIn":[],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["src/main/java/lib/Log.java"]}
{"date":"2026-01-03T10:00:00+01:00","author":"me","subject":"Library: add tracing","body":"","branches":["feature/lib-local","feature/lib-x"],"presentIn":[],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["src/main/java/lib/Trace.java"]}
{"date":"2026-01-04T10:00:00+01:00","author":"me","subject":"Library: local only","body":"","branches":["feature/lib-local"],"presentIn":[],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["src/main/java/lib/Trace.java"]}
## DIFFS
### 2026-01-01T09:00:00+01:00 Library base
diff --git a/src/main/java/lib/Log.java b/src/main/java/lib/Log.java
new file mode 100644
index 0000000..d3c75d2
--- /dev/null
+++ b/src/main/java/lib/Log.java
@@ -0,0 +1,4 @@
+package lib;
+
+public class Log {
+}

### 2026-01-03T10:00:00+01:00 Library: add tracing
diff --git a/src/main/java/lib/Trace.java b/src/main/java/lib/Trace.java
new file mode 100644
index 0000000..ab2bef0
--- /dev/null
+++ b/src/main/java/lib/Trace.java
@@ -0,0 +1,4 @@
+package lib;
+
+public class Trace {
+}

### 2026-01-04T10:00:00+01:00 Library: local only
diff --git a/src/main/java/lib/Trace.java b/src/main/java/lib/Trace.java
index ab2bef0..e890713 100644
--- a/src/main/java/lib/Trace.java
+++ b/src/main/java/lib/Trace.java
@@ -1,4 +1,5 @@
 package lib;
 
 public class Trace {
+    String id;
 }


## SESSIONS (only to understand the reasons, never copy into the notes)
[0 characters, not saved]