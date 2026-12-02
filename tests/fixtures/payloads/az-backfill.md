## HEADER
{
    "module":  "api-az",
    "kind":  "module",
    "trigger":  "hourly",
    "date":  "<DATE>",
    "currentBranch":  "feature/inv",
    "workInProgress":  "unchanged",
    "fetchFailed":  false,
    "notionParentPage":  "00000000-0000-0000-0000-000000000000",
    "knownFlows":  [
                       "ERP_5_Edi",
                       "INV_6_Invoices"
                   ],
    "branchExists":  {
                         "dev":  true,
                         "preprod":  true,
                         "release":  true
                     },
    "contextChanged":  [

                       ],
    "pages":  {
                  "ERP_5_Edi":  {
                                    "platform":  "Azure Functions",
                                    "ticket":  "[EDI-5](https://jira.example.com/browse/EDI-5), [EDI-6](https://jira.example.com/browse/EDI-6)",
                                    "status":  {
                                                   "dev":  "Sì",
                                                   "preprod":  "Sì",
                                                   "release":  "Sì"
                                               },
                                    "mergeTables":  [
                                                        {
                                                            "date":  "2026-01-01",
                                                            "dev":  "Sì",
                                                            "preprod":  "Sì",
                                                            "release":  "Sì"
                                                        }
                                                    ],
                                    "appConfig":  {
                                                      "dev":  {
                                                                  "key.edi.5.web.path":  "/v1/edi; sap: /v1/sap"
                                                              },
                                                      "preprod":  {
                                                                      "key.edi.5.web.path":  "/v2/it\u0027s; sap: /v1/sap"
                                                                  },
                                                      "release":  {
                                                                      "key.edi.5.web.path":  "/v2/it\u0027s; sap: /v1/sap"
                                                                  }
                                                  },
                                    "azure":  {
                                                  "dev":  {
                                                              "present":  true,
                                                              "exposedBase":  "https://edi-func-dev-we.azurewebsites.net/edi",
                                                              "values":  {
                                                                             "edi.5.web.host":  "https://edi-dev.example.com"
                                                                         }
                                                          },
                                                  "preprod":  {
                                                                  "present":  true,
                                                                  "exposedBase":  "https://edi-pre.example.com/edi",
                                                                  "values":  {
                                                                                 "edi.5.web.host":  "https://edi.example.com"
                                                                             }
                                                              },
                                                  "release":  {
                                                                  "present":  true,
                                                                  "exposedBase":  "https://edi-func-prod-we.azurewebsites.net/edi",
                                                                  "values":  {
                                                                                 "edi.5.web.host":  "https://edi.example.com"
                                                                             }
                                                              }
                                              }
                                },
                  "INV_6_Invoices":  {
                                         "platform":  "Azure Functions",
                                         "ticket":  "UNKNOWN",
                                         "status":  {
                                                        "dev":  "Parziale",
                                                        "preprod":  "Parziale",
                                                        "release":  "Parziale"
                                                    },
                                         "mergeTables":  [
                                                             {
                                                                 "date":  "2026-01-01",
                                                                 "dev":  "Sì",
                                                                 "preprod":  "Sì",
                                                                 "release":  "Sì"
                                                             }
                                                         ],
                                         "appConfig":  {
                                                           "dev":  {

                                                                   },
                                                           "preprod":  {

                                                                       },
                                                           "release":  {

                                                                       }
                                                       },
                                         "azure":  {
                                                       "dev":  {
                                                                   "present":  true,
                                                                   "exposedBase":  "https://edi-func-dev-we.azurewebsites.net/edi",
                                                                   "values":  {
                                                                                  "inv.6.storage.share":  "invoices"
                                                                              }
                                                               },
                                                       "preprod":  {
                                                                       "present":  true,
                                                                       "exposedBase":  "https://edi-pre.example.com/edi",
                                                                       "values":  {
                                                                                      "inv.6.storage.share":  "invoices"
                                                                                  }
                                                                   },
                                                       "release":  {
                                                                       "present":  true,
                                                                       "exposedBase":  "https://edi-func-prod-we.azurewebsites.net/edi",
                                                                       "values":  {
                                                                                      "inv.6.storage.share":  "invoices"
                                                                                  }
                                                                   }
                                                   }
                                     }
              },
    "fluxcd":  {
                   "dev":  {
                               "present":  false,
                               "tag":  "-",
                               "values":  {

                                          }
                           },
                   "preprod":  {
                                   "present":  false,
                                   "tag":  "-",
                                   "values":  {

                                              }
                               },
                   "release":  {
                                   "present":  false,
                                   "tag":  "-",
                                   "values":  {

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
{"date":"2026-01-01T09:00:00+01:00","author":"me","subject":"Initial functions","body":"","branches":["dev","preprod","release"],"presentIn":["dev","preprod","release"],"flows":["ERP_5_Edi","INV_6_Invoices"],"alreadyAnnotated":false,"files":["host.json","pom.xml","src/main/java/impl/Edi5.java","src/main/java/service/EdiService.java","src/main/java/service/impl/EdiServiceImpl.java","src/main/java/trigger/Edi5Function.java","src/main/java/trigger/Health.java","src/main/java/trigger/Inv6Function.java","src/main/java/util/EdiUtil.java","src/main/resources/application.properties"]}
{"date":"2026-01-02T10:00:00+01:00","author":"me","subject":"EDI: new dev host","body":"","branches":["dev"],"presentIn":["dev"],"flows":["ERP_5_Edi"],"alreadyAnnotated":false,"files":["src/main/resources/application-dev.properties"]}
{"date":"2026-01-03T10:00:00+01:00","author":"me","subject":"Swagger for pre","body":"","branches":["preprod"],"presentIn":["preprod"],"flows":["Da classificare"],"alreadyAnnotated":false,"files":["src/main/resources/swagger/pre/openapi.yaml"]}
{"date":"2026-01-04T10:00:00+01:00","author":"me","subject":"INV: archive invoices","body":"","branches":["feature/inv"],"presentIn":[],"flows":["INV_6_Invoices"],"alreadyAnnotated":false,"files":["src/main/java/trigger/Inv6Function.java"]}
## DIFFS
### 2026-01-01T09:00:00+01:00 Initial functions
diff --git a/host.json b/host.json
new file mode 100644
index 0000000..889f304
--- /dev/null
+++ b/host.json
@@ -0,0 +1 @@
+{ "version": "2.0", "extensions": { "http": { "routePrefix": "/edi/" } } }
diff --git a/pom.xml b/pom.xml
new file mode 100644
index 0000000..da9b743
--- /dev/null
+++ b/pom.xml
@@ -0,0 +1,5 @@
+<project>
+  <properties>
+    <functionAppName>edi-func-${env}-we</functionAppName>
+  </properties>
+</project>
diff --git a/src/main/java/impl/Edi5.java b/src/main/java/impl/Edi5.java
new file mode 100644
index 0000000..c31ed79
--- /dev/null
+++ b/src/main/java/impl/Edi5.java
@@ -0,0 +1,5 @@
+package impl;
+
+public interface Edi5 {
+    String FUNCTION_NAME = "ERP_5_Edi";
+}
diff --git a/src/main/java/service/EdiService.java b/src/main/java/service/EdiService.java
new file mode 100644
index 0000000..305a19b
--- /dev/null
+++ b/src/main/java/service/EdiService.java
@@ -0,0 +1,5 @@
+package service;
+
+public interface EdiService {
+    void send();
+}
diff --git a/src/main/java/service/impl/EdiServiceImpl.java b/src/main/java/service/impl/EdiServiceImpl.java
new file mode 100644
index 0000000..6350707
--- /dev/null
+++ b/src/main/java/service/impl/EdiServiceImpl.java
@@ -0,0 +1,7 @@
+package service.impl;
+
+public class EdiServiceImpl implements EdiService {
+    private EdiUtil util;
+
+    public void send() { }
+}
diff --git a/src/main/java/trigger/Edi5Function.java b/src/main/java/trigger/Edi5Function.java
new file mode 100644
index 0000000..4f711c7
--- /dev/null
+++ b/src/main/java/trigger/Edi5Function.java
@@ -0,0 +1,8 @@
+package trigger;
+
+public class Edi5Function {
+    private EdiService service;
+
+    @FunctionName(Edi5.FUNCTION_NAME)
+    public void run() { service.send(); }
+}
diff --git a/src/main/java/trigger/Health.java b/src/main/java/trigger/Health.java
new file mode 100644
index 0000000..763875b
--- /dev/null
+++ b/src/main/java/trigger/Health.java
@@ -0,0 +1,6 @@
+package trigger;
+
+public class Health {
+    @FunctionName("liveness")
+    public void live() { }
+}
diff --git a/src/main/java/trigger/Inv6Function.java b/src/main/java/trigger/Inv6Function.java
new file mode 100644
index 0000000..8a312b3
--- /dev/null
+++ b/src/main/java/trigger/Inv6Function.java
@@ -0,0 +1,9 @@
+package trigger;
+
+public class Inv6Function {
+    @Value("${inv.6.storage.share}")
+    private String share;
+
+    @FunctionName(value = "INV_6_Invoices")
+    public void run() { }
+}
diff --git a/src/main/java/util/EdiUtil.java b/src/main/java/util/EdiUtil.java
new file mode 100644
index 0000000..aa3ab4c
--- /dev/null
+++ b/src/main/java/util/EdiUtil.java
@@ -0,0 +1,10 @@
+package util;
+
+public class EdiUtil {
+    @Value("${edi.5.web.host}")
+    private String host;
+    @Value("${edi.5.web.path}")
+    private String path;
+    @Value("${edi.5.auth.user}")
+    private String user;
+}
diff --git a/src/main/resources/application.properties b/src/main/resources/application.properties
new file mode 100644
index 0000000..629d1fc
--- /dev/null
+++ b/src/main/resources/application.properties
@@ -0,0 +1,5 @@
+edi.5.auth.user=a
+edi.5.auth.password=segretissima
+edi.5.web.host=https://edi.example.com
+inv.6.storage.share=invoices
+spring.datasource.host=db.example.com

### 2026-01-02T10:00:00+01:00 EDI: new dev host
diff --git a/src/main/resources/application-dev.properties b/src/main/resources/application-dev.properties
new file mode 100644
index 0000000..b18d608
--- /dev/null
+++ b/src/main/resources/application-dev.properties
@@ -0,0 +1,2 @@
+edi.5.web.host=https://edi-dev.example.com
+spring.datasource.host=db-dev.example.com

### 2026-01-03T10:00:00+01:00 Swagger for pre
diff --git a/src/main/resources/swagger/pre/openapi.yaml b/src/main/resources/swagger/pre/openapi.yaml
new file mode 100644
index 0000000..9d73a92
--- /dev/null
+++ b/src/main/resources/swagger/pre/openapi.yaml
@@ -0,0 +1,3 @@
+openapi: 3.0.1
+servers:
+  - url: https://edi-pre.example.com/

### 2026-01-04T10:00:00+01:00 INV: archive invoices
diff --git a/src/main/java/trigger/Inv6Function.java b/src/main/java/trigger/Inv6Function.java
index 8a312b3..7a79a92 100644
--- a/src/main/java/trigger/Inv6Function.java
+++ b/src/main/java/trigger/Inv6Function.java
@@ -5,5 +5,5 @@ public class Inv6Function {
     private String share;
 
     @FunctionName(value = "INV_6_Invoices")
-    public void run() { }
+    public void run() { archive(); }
 }


## SOURCE (feature/inv)
### src/main/java/impl/Edi5.java
package impl;

public interface Edi5 {
    String FUNCTION_NAME = "ERP_5_Edi";
}

### src/main/java/service/EdiService.java
package service;

public interface EdiService {
    void send();
}

### src/main/java/service/impl/EdiServiceImpl.java
package service.impl;

public class EdiServiceImpl implements EdiService {
    private EdiUtil util;

    public void send() { }
}

### src/main/java/trigger/Edi5Function.java
package trigger;

public class Edi5Function {
    private EdiService service;

    @FunctionName(Edi5.FUNCTION_NAME)
    public void run() { service.send(); }
}

### src/main/java/trigger/Inv6Function.java
package trigger;

public class Inv6Function {
    @Value("${inv.6.storage.share}")
    private String share;

    @FunctionName(value = "INV_6_Invoices")
    public void run() { archive(); }
}

### src/main/java/util/EdiUtil.java
package util;

public class EdiUtil {
    @Value("${edi.5.web.host}")
    private String host;
    @Value("${edi.5.web.path}")
    private String path;
    @Value("${edi.5.auth.user}")
    private String user;
}


## SESSIONS (only to understand the reasons, never copy into the notes)
[0 characters, not saved]