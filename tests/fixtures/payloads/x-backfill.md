## HEADER
{
    "module":  "api-x",
    "kind":  "module",
    "trigger":  "hourly",
    "date":  "<DATE>",
    "currentBranch":  "feature/c",
    "workInProgress":  "unchanged",
    "fetchFailed":  false,
    "notionParentPage":  "00000000-0000-0000-0000-000000000000",
    "knownFlows":  [
                       "F1",
                       "F2",
                       "F3",
                       "F4"
                   ],
    "branchExists":  {
                         "dev":  true,
                         "preprod":  true,
                         "release":  false
                     },
    "contextChanged":  [

                       ],
    "pages":  {
                  "F1":  {
                             "platform":  "AKS",
                             "ticket":  "[ABC-1](https://jira.example.com/browse/ABC-1)",
                             "status":  {
                                            "dev":  "Parziale",
                                            "preprod":  "Parziale",
                                            "release":  "Sì (overlay)"
                                        },
                             "mergeTables":  [
                                                 {
                                                     "date":  "2026-01-02",
                                                     "dev":  "Sì",
                                                     "preprod":  "Sì",
                                                     "release":  "-"
                                                 }
                                             ],
                             "appConfig":  {
                                               "dev":  {
                                                           "key.soap.client.url":  "https://soap-dev/v1"
                                                       },
                                               "preprod":  {

                                                           },
                                               "release":  {
                                                               "key.soap.client.url":  "https://soap-common/v1"
                                                           }
                                           }
                         },
                  "F2":  {
                             "platform":  "AKS",
                             "ticket":  "UNKNOWN",
                             "status":  {
                                            "dev":  "Sì",
                                            "preprod":  "Parziale",
                                            "release":  "Sì (overlay)"
                                        },
                             "mergeTables":  [
                                                 {
                                                     "date":  "2026-01-08",
                                                     "dev":  "Sì",
                                                     "preprod":  "No",
                                                     "release":  "-"
                                                 },
                                                 {
                                                     "date":  "2026-01-01",
                                                     "dev":  "Sì",
                                                     "preprod":  "Sì",
                                                     "release":  "-"
                                                 }
                                             ],
                             "appConfig":  {
                                               "dev":  {
                                                           "key.soap.client.url":  "https://soap-dev/v1"
                                                       },
                                               "preprod":  {

                                                           },
                                               "release":  {
                                                               "key.soap.client.url":  "https://soap-common/v1"
                                                           }
                                           }
                         },
                  "F3":  {
                             "platform":  "AKS",
                             "ticket":  "UNKNOWN",
                             "status":  {
                                            "dev":  "Parziale",
                                            "preprod":  "Parziale",
                                            "release":  "Sì (overlay)"
                                        },
                             "mergeTables":  [
                                                 {
                                                     "date":  "2026-01-01",
                                                     "dev":  "Sì",
                                                     "preprod":  "Sì",
                                                     "release":  "-"
                                                 }
                                             ],
                             "appConfig":  {
                                               "dev":  {

                                                       },
                                               "preprod":  {

                                                           },
                                               "release":  {

                                                           }
                                           }
                         },
                  "F4":  {
                             "platform":  "AKS",
                             "ticket":  "UNKNOWN",
                             "status":  {
                                            "dev":  "Sì",
                                            "preprod":  "Sì",
                                            "release":  "Sì (overlay)"
                                        },
                             "mergeTables":  [
                                                 {
                                                     "date":  "2026-01-01",
                                                     "dev":  "Sì",
                                                     "preprod":  "Sì",
                                                     "release":  "-"
                                                 }
                                             ],
                             "appConfig":  {
                                               "dev":  {

                                                       },
                                               "preprod":  {

                                                           },
                                               "release":  {

                                                           }
                                           }
                         }
              },
    "fluxcd":  {
                   "dev":  {
                               "present":  true,
                               "tag":  "1.0.0",
                               "values":  {
                                              "BASE_URL":  "https://base",
                                              "CRON_F2":  "0 0 * * * *",
                                              "SERVLET_CONTEXT_PATH":  "/n-dev/x/api",
                                              "SOAP_URL":  "https://soap-1.0.0"
                                          }
                           },
                   "preprod":  {
                                   "present":  true,
                                   "tag":  "1.1.0",
                                   "values":  {
                                                  "BASE_URL":  "https://base",
                                                  "CRON_F2":  "0 0 * * * *",
                                                  "SERVLET_CONTEXT_PATH":  "/n-pre/x/api",
                                                  "SOAP_URL":  "https://soap-1.1.0"
                                              }
                               },
                   "release":  {
                                   "present":  true,
                                   "tag":  "1.2.0",
                                   "values":  {
                                                  "BASE_URL":  "https://base",
                                                  "CRON_F2":  "0 0 * * * *",
                                                  "SERVLET_CONTEXT_PATH":  "/n/x/api",
                                                  "SOAP_URL":  "https://soap-1.2.0"
                                              }
                               }
               }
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
{"date":"2026-01-01T09:00:00+01:00","author":"me","subject":"Initial flows","body":"","branches":["dev","preprod"],"presentIn":["dev","preprod"],"flows":["F1","F2","F3","F4"],"alreadyAnnotated":false,"files":["README.txt","src/main/java/flow/f1/F1Controller.java","src/main/java/flow/f1/F1Service.java","src/main/java/flow/f2/F2Job.java","src/main/java/flow/f3/F3Listener.java","src/main/java/flow/f4/F4Batch.java","src/main/java/service/impl/F1ServiceImpl.java","src/main/java/shared/CommonUtil.java","src/main/java/shared/SoapClient.java","src/main/java/shared/package-info.java","src/main/resources/application.yml"]}
{"date":"2026-01-02T10:00:00+01:00","author":"me","subject":"F1: retry on SOAP fault","body":"","branches":["dev"],"presentIn":["dev"],"flows":["F1"],"alreadyAnnotated":false,"files":["src/main/java/service/impl/F1ServiceImpl.java"]}
{"date":"2026-01-02T10:00:00+01:00","author":"me","subject":"F1: retry on SOAP fault","body":"","branches":["preprod"],"presentIn":["preprod"],"flows":["F1"],"alreadyAnnotated":false,"files":["src/main/java/service/impl/F1ServiceImpl.java"]}
{"date":"2026-01-06T10:00:00+01:00","author":"me","subject":"F2: new cron","body":"","branches":["feature/b"],"presentIn":[],"flows":["F2"],"alreadyAnnotated":false,"files":["src/main/resources/application.yml"]}
{"date":"2026-01-07T10:00:00+01:00","author":"me","subject":"SOAP endpoint v2","body":"","branches":["feature/b"],"presentIn":[],"flows":["F1","F2"],"alreadyAnnotated":false,"files":["src/main/resources/application.yml"]}
{"date":"2026-01-07T11:00:00+01:00","author":"me","subject":"F2: skip holidays","body":"","branches":["feature/b"],"presentIn":[],"flows":["F2"],"alreadyAnnotated":false,"files":["src/main/java/flow/f2/F2Job.java"]}
{"date":"2026-01-08T10:00:00+01:00","author":"me","subject":"Feature b (squash)","body":"","branches":["dev"],"presentIn":["dev"],"flows":["F2","F1"],"alreadyAnnotated":false,"files":["src/main/java/flow/f2/F2Job.java","src/main/resources/application.yml"]}
{"date":"2026-01-09T10:00:00+01:00","author":"me","subject":"Docs","body":"","branches":["dev"],"presentIn":["dev"],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["README.txt"]}
{"date":"2026-01-13T10:00:00+01:00","author":"me","subject":"F3: new mapping","body":"","branches":["feature/c"],"presentIn":[],"flows":["F3"],"alreadyAnnotated":false,"files":["src/main/java/flow/f3/F3Listener.java","src/main/java/flow/f3/F3Mapper.java"]}
{"date":"2026-01-14T10:00:00+01:00","author":"me","subject":"F3 notes","body":"","branches":["feature/c"],"presentIn":[],"flows":["F3"],"alreadyAnnotated":false,"files":["docs/f3.md"]}
{"date":"2026-01-15T10:00:00+01:00","author":"me","subject":"Legacy export notes","body":"","branches":["feature/legacy"],"presentIn":[],"flows":["F4"],"alreadyAnnotated":false,"files":["docs/legacy.txt"]}
{"date":"2026-01-16T10:00:00+01:00","author":"me","subject":"Shared helper","body":"","branches":["feature/hub"],"presentIn":[],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["src/main/java/shared/CommonUtil.java"]}
{"date":"2026-01-17T10:00:00+01:00","author":"me","subject":"F1: local tweak","body":"","branches":["feature/a"],"presentIn":[],"flows":["F1"],"alreadyAnnotated":false,"files":["src/main/java/flow/f1/F1Controller.java"]}
## DIFFS
### 2026-01-01T09:00:00+01:00 Initial flows
diff --git a/README.txt b/README.txt
new file mode 100644
index 0000000..6e06f5c
--- /dev/null
+++ b/README.txt
@@ -0,0 +1 @@
+api-x
diff --git a/src/main/java/flow/f1/F1Controller.java b/src/main/java/flow/f1/F1Controller.java
new file mode 100644
index 0000000..2443a11
--- /dev/null
+++ b/src/main/java/flow/f1/F1Controller.java
@@ -0,0 +1,9 @@
+package flow.f1;
+
+@LogFlow(flowId = "F1_Manually")
+public class F1Controller {
+    private F1Service service;
+
+    @PostMapping("/f1/send")
+    public void send() { service.run(); }
+}
diff --git a/src/main/java/flow/f1/F1Service.java b/src/main/java/flow/f1/F1Service.java
new file mode 100644
index 0000000..c249369
--- /dev/null
+++ b/src/main/java/flow/f1/F1Service.java
@@ -0,0 +1,5 @@
+package flow.f1;
+
+public interface F1Service {
+    void run();
+}
diff --git a/src/main/java/flow/f2/F2Job.java b/src/main/java/flow/f2/F2Job.java
new file mode 100644
index 0000000..932cc3f
--- /dev/null
+++ b/src/main/java/flow/f2/F2Job.java
@@ -0,0 +1,9 @@
+package flow.f2;
+
+@LogFlow(triggerType = TriggerType.SCHEDULER, flowId = "F2_Scheduler")
+public class F2Job {
+    private SoapClient client;
+    private CommonUtil util;
+    @Value("${f2.job.cron}")
+    private String cron;
+}
diff --git a/src/main/java/flow/f3/F3Listener.java b/src/main/java/flow/f3/F3Listener.java
new file mode 100644
index 0000000..4f36610
--- /dev/null
+++ b/src/main/java/flow/f3/F3Listener.java
@@ -0,0 +1,7 @@
+package flow.f3;
+
+@LogFlow(flowId = F3Listener.FLOW)
+public class F3Listener {
+    static final String FLOW = "F3_Manually";
+    private CommonUtil util;
+}
diff --git a/src/main/java/flow/f4/F4Batch.java b/src/main/java/flow/f4/F4Batch.java
new file mode 100644
index 0000000..eede901
--- /dev/null
+++ b/src/main/java/flow/f4/F4Batch.java
@@ -0,0 +1,8 @@
+package flow.f4;
+
+@LogFlow(flowId = "F4_Scheduler")
+public class F4Batch {
+    private CommonUtil util;
+    @Value("${legacy.export.path}")
+    private String path;
+}
diff --git a/src/main/java/service/impl/F1ServiceImpl.java b/src/main/java/service/impl/F1ServiceImpl.java
new file mode 100644
index 0000000..b45c4ba
--- /dev/null
+++ b/src/main/java/service/impl/F1ServiceImpl.java
@@ -0,0 +1,8 @@
+package service.impl;
+
+public class F1ServiceImpl implements F1Service {
+    private SoapClient client;
+    private CommonUtil util;
+
+    public void run() { client.call(); }
+}
diff --git a/src/main/java/shared/CommonUtil.java b/src/main/java/shared/CommonUtil.java
new file mode 100644
index 0000000..b94f8a8
--- /dev/null
+++ b/src/main/java/shared/CommonUtil.java
@@ -0,0 +1,5 @@
+package shared;
+
+/** Used by every flow: infrastructure. */
+public class CommonUtil {
+}
diff --git a/src/main/java/shared/SoapClient.java b/src/main/java/shared/SoapClient.java
new file mode 100644
index 0000000..dc645e2
--- /dev/null
+++ b/src/main/java/shared/SoapClient.java
@@ -0,0 +1,8 @@
+package shared;
+
+public class SoapClient {
+    @Value("${soap.client.url}")
+    private String url;
+
+    public void call() { }
+}
diff --git a/src/main/java/shared/package-info.java b/src/main/java/shared/package-info.java
new file mode 100644
index 0000000..22aa1dc
--- /dev/null
+++ b/src/main/java/shared/package-info.java
@@ -0,0 +1 @@
+package shared;
diff --git a/src/main/resources/application.yml b/src/main/resources/application.yml
new file mode 100644
index 0000000..48e08c0
--- /dev/null
+++ b/src/main/resources/application.yml
@@ -0,0 +1,8 @@
+soap:
+  client:
+    url: https://soap.example.com/v1
+f2:
+  job:
+    cron: 0 0 * * * *
+server:
+  port: 8080

### 2026-01-02T10:00:00+01:00 F1: retry on SOAP fault
diff --git a/src/main/java/service/impl/F1ServiceImpl.java b/src/main/java/service/impl/F1ServiceImpl.java
index b45c4ba..5291332 100644
--- a/src/main/java/service/impl/F1ServiceImpl.java
+++ b/src/main/java/service/impl/F1ServiceImpl.java
@@ -4,5 +4,5 @@ public class F1ServiceImpl implements F1Service {
     private SoapClient client;
     private CommonUtil util;
 
-    public void run() { client.call(); }
+    public void run() { client.call(); client.call(); }
 }

### 2026-01-02T10:00:00+01:00 F1: retry on SOAP fault
diff --git a/src/main/java/service/impl/F1ServiceImpl.java b/src/main/java/service/impl/F1ServiceImpl.java
index b45c4ba..5291332 100644
--- a/src/main/java/service/impl/F1ServiceImpl.java
+++ b/src/main/java/service/impl/F1ServiceImpl.java
@@ -4,5 +4,5 @@ public class F1ServiceImpl implements F1Service {
     private SoapClient client;
     private CommonUtil util;
 
-    public void run() { client.call(); }
+    public void run() { client.call(); client.call(); }
 }

### 2026-01-06T10:00:00+01:00 F2: new cron
diff --git a/src/main/resources/application.yml b/src/main/resources/application.yml
index 48e08c0..7cb1c19 100644
--- a/src/main/resources/application.yml
+++ b/src/main/resources/application.yml
@@ -3,6 +3,6 @@ soap:
     url: https://soap.example.com/v1
 f2:
   job:
-    cron: 0 0 * * * *
+    cron: 0 30 * * * *
 server:
   port: 8080

### 2026-01-07T10:00:00+01:00 SOAP endpoint v2
diff --git a/src/main/resources/application.yml b/src/main/resources/application.yml
index 7cb1c19..1a94147 100644
--- a/src/main/resources/application.yml
+++ b/src/main/resources/application.yml
@@ -1,6 +1,6 @@
 soap:
   client:
-    url: https://soap.example.com/v1
+    url: https://soap.example.com/v2
 f2:
   job:
     cron: 0 30 * * * *

### 2026-01-07T11:00:00+01:00 F2: skip holidays
diff --git a/src/main/java/flow/f2/F2Job.java b/src/main/java/flow/f2/F2Job.java
index 932cc3f..e69d641 100644
--- a/src/main/java/flow/f2/F2Job.java
+++ b/src/main/java/flow/f2/F2Job.java
@@ -6,4 +6,5 @@ public class F2Job {
     private CommonUtil util;
     @Value("${f2.job.cron}")
     private String cron;
+    private boolean skipHolidays;
 }

### 2026-01-08T10:00:00+01:00 Feature b (squash)
diff --git a/src/main/java/flow/f2/F2Job.java b/src/main/java/flow/f2/F2Job.java
index 932cc3f..e69d641 100644
--- a/src/main/java/flow/f2/F2Job.java
+++ b/src/main/java/flow/f2/F2Job.java
@@ -6,4 +6,5 @@ public class F2Job {
     private CommonUtil util;
     @Value("${f2.job.cron}")
     private String cron;
+    private boolean skipHolidays;
 }
diff --git a/src/main/resources/application.yml b/src/main/resources/application.yml
index 48e08c0..1a94147 100644
--- a/src/main/resources/application.yml
+++ b/src/main/resources/application.yml
@@ -1,8 +1,8 @@
 soap:
   client:
-    url: https://soap.example.com/v1
+    url: https://soap.example.com/v2
 f2:
   job:
-    cron: 0 0 * * * *
+    cron: 0 30 * * * *
 server:
   port: 8080

### 2026-01-09T10:00:00+01:00 Docs
diff --git a/README.txt b/README.txt
index 6e06f5c..feb0f7a 100644
--- a/README.txt
+++ b/README.txt
@@ -1 +1,3 @@
 api-x
+
+See the wiki.

### 2026-01-13T10:00:00+01:00 F3: new mapping
diff --git a/src/main/java/flow/f3/F3Listener.java b/src/main/java/flow/f3/F3Listener.java
index 84307d2..0d6a283 100644
--- a/src/main/java/flow/f3/F3Listener.java
+++ b/src/main/java/flow/f3/F3Listener.java
@@ -5,4 +5,5 @@ public class F3Listener {
     static final String FLOW = "F3_Manually";
     private CommonUtil util;
     private int retries;
+    private F3Mapper mapper;
 }
diff --git a/src/main/java/flow/f3/F3Mapper.java b/src/main/java/flow/f3/F3Mapper.java
new file mode 100644
index 0000000..691b238
--- /dev/null
+++ b/src/main/java/flow/f3/F3Mapper.java
@@ -0,0 +1,4 @@
+package flow.f3;
+
+public class F3Mapper {
+}

### 2026-01-14T10:00:00+01:00 F3 notes
diff --git a/docs/f3.md b/docs/f3.md
new file mode 100644
index 0000000..c720d7e
--- /dev/null
+++ b/docs/f3.md
@@ -0,0 +1,3 @@
+# F3
+
+Mapping rules.

### 2026-01-15T10:00:00+01:00 Legacy export notes
diff --git a/docs/legacy.txt b/docs/legacy.txt
new file mode 100644
index 0000000..ef79a51
--- /dev/null
+++ b/docs/legacy.txt
@@ -0,0 +1 @@
+Export goes to the legacy share.

### 2026-01-16T10:00:00+01:00 Shared helper
diff --git a/src/main/java/shared/CommonUtil.java b/src/main/java/shared/CommonUtil.java
index b94f8a8..6a84311 100644
--- a/src/main/java/shared/CommonUtil.java
+++ b/src/main/java/shared/CommonUtil.java
@@ -2,4 +2,5 @@ package shared;
 
 /** Used by every flow: infrastructure. */
 public class CommonUtil {
+    public static int one() { return 1; }
 }

### 2026-01-17T10:00:00+01:00 F1: local tweak
diff --git a/src/main/java/flow/f1/F1Controller.java b/src/main/java/flow/f1/F1Controller.java
index 9d0bd2e..9fbfd8f 100644
--- a/src/main/java/flow/f1/F1Controller.java
+++ b/src/main/java/flow/f1/F1Controller.java
@@ -4,6 +4,6 @@ package flow.f1;
 public class F1Controller {
     private F1Service service;
 
-    @PostMapping("/f1/send")
-    public void send() { log(); service.run(); }
+    @PostMapping("/f1/send/v2")
+    public void send() { service.run(); }
 }


## SOURCE (feature/a)
### src/main/java/flow/f1/F1Controller.java
package flow.f1;

@LogFlow(flowId = "F1_Manually")
public class F1Controller {
    private F1Service service;

    @PostMapping("/f1/send/v2")
    public void send() { service.run(); }
}

### src/main/java/flow/f1/F1Service.java
package flow.f1;

public interface F1Service {
    void run();
}

### src/main/java/flow/f2/F2Job.java
package flow.f2;

@LogFlow(triggerType = TriggerType.SCHEDULER, flowId = "F2_Scheduler")
public class F2Job {
    private SoapClient client;
    private CommonUtil util;
    @Value("${f2.job.cron}")
    private String cron;
}

### src/main/java/flow/f3/F3Listener.java
package flow.f3;

@LogFlow(flowId = F3Listener.FLOW)
public class F3Listener {
    static final String FLOW = "F3_Manually";
    private CommonUtil util;
}

### src/main/java/flow/f4/F4Batch.java
package flow.f4;

@LogFlow(flowId = "F4_Scheduler")
public class F4Batch {
    private CommonUtil util;
    @Value("${legacy.export.path}")
    private String path;
}

### src/main/java/service/impl/F1ServiceImpl.java
package service.impl;

public class F1ServiceImpl implements F1Service {
    private SoapClient client;
    private CommonUtil util;

    public void run() { client.call(); client.call(); }
}

### src/main/java/shared/SoapClient.java
package shared;

public class SoapClient {
    @Value("${soap.client.url}")
    private String url;

    public void call() { }
}

### src/main/java/shared/CommonUtil.java
package shared;

/** Used by every flow: infrastructure. */
public class CommonUtil {
}

### src/main/java/shared/SoapClient.java
package shared;

public class SoapClient {
    @Value("${soap.client.url}")
    private String url;

    public void call() { }
}

### src/main/resources/application.yml
soap:
  client:
    url: https://soap.example.com/v1
f2:
  job:
    cron: 0 0 * * * *
server:
  port: 8080


## SESSIONS (only to understand the reasons, never copy into the notes)
[0 characters, not saved]