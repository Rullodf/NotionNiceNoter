# Builds the fixed repositories used by Save-Golden.ps1 and stores them as git bundles in repos\.
# Dates and authors are fixed, so the commit SHAs do not change. Run it only to change the fixtures,
# then regenerate the payloads with Save-Golden.ps1. ASCII only.
# Published branches are refs/heads/*; local-only branches are refs/local/* (Save-Golden fetches them as local branches).
$ErrorActionPreference = 'Stop'
$out = Join-Path $PSScriptRoot 'repos'
$T = Join-Path ([IO.Path]::GetTempPath()) 'annota-fixtures-build'
if (Test-Path $T) { Remove-Item $T -Recurse -Force }
New-Item -ItemType Directory $T, $out -Force | Out-Null
$env:GIT_CONFIG_GLOBAL = "$T\gitconfig"; $env:GIT_CONFIG_NOSYSTEM = '1'
[IO.File]::WriteAllText("$T\gitconfig", "[user]`nname = Me`nemail = me@x.it`n[init]`ndefaultBranch = main`n[core]`nautocrlf = false`n")

function G {
    $ErrorActionPreference = 'Continue'
    $o = & git -C $script:R @args 2>&1
    if ($LASTEXITCODE) { throw "git $($args -join ' ') failed: $o" }
}
function Set-Who([string]$date, [string]$who) {
    if ($who -notmatch '^(.*) <(.*)>$') { throw "bad author $who" }
    $env:GIT_AUTHOR_NAME = $Matches[1]; $env:GIT_AUTHOR_EMAIL = $Matches[2]
    $env:GIT_COMMITTER_NAME = $Matches[1]; $env:GIT_COMMITTER_EMAIL = $Matches[2]
    $env:GIT_AUTHOR_DATE = $date; $env:GIT_COMMITTER_DATE = $date
}
# $files: path -> content ($null deletes). Contents are written with LF and without BOM.
function Commit([string]$msg, [string]$date, $files, [string]$who = 'Me <me@x.it>') {
    foreach ($k in $files.Keys) {
        $p = Join-Path $script:R $k
        if ($null -eq $files[$k]) { Remove-Item -LiteralPath $p; continue }
        New-Item -ItemType Directory (Split-Path $p) -Force | Out-Null
        [IO.File]::WriteAllText($p, ($files[$k] -replace "`r`n", "`n"))
    }
    Set-Who $date $who
    G add -A; G commit -q -m $msg
}
function Merge([string]$branch, [string]$msg, [string]$date, [switch]$Squash) {
    Set-Who $date 'Me <me@x.it>'
    if ($Squash) { G merge -q --squash $branch; G commit -q -m $msg } else { G merge -q --no-ff -m $msg $branch }
}
function Pick([string]$rev, [string]$date) { Set-Who $date 'Me <me@x.it>'; G cherry-pick $rev }
# Moves a branch to refs/local/<name>: it exists only in the developer's clone.
function Set-Local([string]$branch) { G update-ref "refs/local/$branch" "refs/heads/$branch"; G checkout -q main; G branch -q -D $branch }
function Save-Bundle([string]$name) {
    G checkout -q main
    $b = Join-Path $out "$name.bundle"
    if (Test-Path $b) { Remove-Item $b }
    G bundle create -q $b --all
}
function D([string]$day, [string]$time = '10:00') { "2026-01-${day}T${time}:00+01:00" }

# ---------------------------------------------------------------- api-x (AKS)
$script:R = "$T\api-x"; & git init -q $script:R
$soap = "package shared;`n`npublic class SoapClient {`n    @Value(`"`${soap.client.url}`")`n    private String url;`n`n    public void call() { }`n}`n"
$impl = "package service.impl;`n`npublic class F1ServiceImpl implements F1Service {`n    private SoapClient client;`n    private CommonUtil util;`n`n    public void run() { client.call(); }`n}`n"
$f1 = "package flow.f1;`n`n@LogFlow(flowId = `"F1_Manually`")`npublic class F1Controller {`n    private F1Service service;`n`n    @PostMapping(`"/f1/send`")`n    public void send() { service.run(); }`n}`n"
$f2 = "package flow.f2;`n`n@LogFlow(triggerType = TriggerType.SCHEDULER, flowId = `"F2_Scheduler`")`npublic class F2Job {`n    private SoapClient client;`n    private CommonUtil util;`n    @Value(`"`${f2.job.cron}`")`n    private String cron;`n}`n"
$f3 = "package flow.f3;`n`n@LogFlow(flowId = F3Listener.FLOW)`npublic class F3Listener {`n    static final String FLOW = `"F3_Manually`";`n    private CommonUtil util;`n}`n"
$f4 = "package flow.f4;`n`n@LogFlow(flowId = `"F4_Scheduler`")`npublic class F4Batch {`n    private CommonUtil util;`n    @Value(`"`${legacy.export.path}`")`n    private String path;`n}`n"
$yml = "soap:`n  client:`n    url: https://soap.example.com/v1`nf2:`n  job:`n    cron: 0 0 * * * *`nserver:`n  port: 8080`n"
Commit 'Initial flows' (D '01' '09:00') ([ordered]@{
    'src/main/java/flow/f1/F1Controller.java' = $f1
    'src/main/java/flow/f1/F1Service.java' = "package flow.f1;`n`npublic interface F1Service {`n    void run();`n}`n"
    'src/main/java/service/impl/F1ServiceImpl.java' = $impl
    'src/main/java/flow/f2/F2Job.java' = $f2
    'src/main/java/flow/f3/F3Listener.java' = $f3
    'src/main/java/flow/f4/F4Batch.java' = $f4
    'src/main/java/shared/SoapClient.java' = $soap
    'src/main/java/shared/CommonUtil.java' = "package shared;`n`n/** Used by every flow: infrastructure. */`npublic class CommonUtil {`n}`n"
    'src/main/java/shared/package-info.java' = "package shared;`n"
    'src/main/resources/application.yml' = $yml
    'README.txt' = "api-x`n" })
G branch dev; G branch preprod
G checkout -q -b feature/a dev
Commit 'F1: retry on SOAP fault' (D '02') @{ 'src/main/java/service/impl/F1ServiceImpl.java' = ($impl -replace 'client.call\(\); ', 'client.call(); client.call(); ') }
$pickMe = (& git -C $R rev-parse HEAD).Trim()
Commit 'F1: log request id' (D '03') @{ 'src/main/java/flow/f1/F1Controller.java' = ($f1 -replace 'service.run\(\);', 'log(); service.run();') } 'Other <o@x.it>'
G checkout -q dev; Merge feature/a 'Merge feature/a into dev' (D '04'); G tag t/x-dev-a
G checkout -q preprod; Pick $pickMe (D '05')
G checkout -q -b feature/b dev
Commit 'F2: new cron' (D '06') @{ 'src/main/resources/application.yml' = ($yml -replace '0 0 \* \* \* \*', '0 30 * * * *') }
Commit 'SOAP endpoint v2' (D '07') @{ 'src/main/resources/application.yml' = ($yml -replace '0 0 \* \* \* \*', '0 30 * * * *' -replace '/v1', '/v2') }
Commit 'F2: skip holidays' (D '07' '11:00') @{ 'src/main/java/flow/f2/F2Job.java' = ($f2 -replace 'private String cron;', "private String cron;`n    private boolean skipHolidays;") }
G checkout -q dev; Merge feature/b 'Feature b (squash)' (D '08') -Squash
Commit 'Docs' (D '09') @{ 'README.txt' = "api-x`n`nSee the wiki.`n" }
Commit 'Colleague fix on F3' (D '10') @{ 'src/main/java/flow/f3/F3Listener.java' = ($f3 -replace 'private CommonUtil util;', "private CommonUtil util;`n    private int retries;") } 'Other <o@x.it>'
G checkout -q -b other dev
Commit 'Other work on F4' (D '11') @{ 'src/main/java/flow/f4/F4Batch.java' = ($f4 -replace 'private String path;', "private String path;`n    private int size;") } 'Other <o@x.it>'
G checkout -q main
Commit 'Hotfix on main' (D '12') @{ 'src/main/java/shared/CommonUtil.java' = "package shared;`n`n/** Used by every flow: infrastructure. */`npublic class CommonUtil {`n    public static String trim(String s) { return s.trim(); }`n}`n" }
# Local only: not pushed.
G checkout -q -b feature/c dev
Commit 'F3: new mapping' (D '13') @{ 'src/main/java/flow/f3/F3Mapper.java' = "package flow.f3;`n`npublic class F3Mapper {`n}`n"; 'src/main/java/flow/f3/F3Listener.java' = ($f3 -replace 'private CommonUtil util;', "private CommonUtil util;`n    private int retries;`n    private F3Mapper mapper;") }
G tag t/x-c-first
Commit 'F3 notes' (D '14') @{ 'docs/f3.md' = "# F3`n`nMapping rules.`n" }
Set-Local feature/c
G checkout -q -b feature/legacy dev
Commit 'Legacy export notes' (D '15') @{ 'docs/legacy.txt' = "Export goes to the legacy share.`n" }
Set-Local feature/legacy
G checkout -q -b feature/hub dev
Commit 'Shared helper' (D '16') @{ 'src/main/java/shared/CommonUtil.java' = "package shared;`n`n/** Used by every flow: infrastructure. */`npublic class CommonUtil {`n    public static int one() { return 1; }`n}`n" }
Set-Local feature/hub
# feature/a: one more local commit that is not pushed.
G checkout -q -b feature/a-local feature/a
Commit 'F1: local tweak' (D '17') @{ 'src/main/java/flow/f1/F1Controller.java' = ($f1 -replace '"/f1/send"', '"/f1/send/v2"') }
G update-ref refs/local/feature/a HEAD; G checkout -q main; G branch -q -D feature/a-local
Save-Bundle 'api-x'

# ---------------------------------------------------------------- api-az (Azure Functions)
$script:R = "$T\api-az"; & git init -q $script:R
$util = "package util;`n`npublic class EdiUtil {`n    @Value(`"`${edi.5.web.host}`")`n    private String host;`n    @Value(`"`${edi.5.web.path}`")`n    private String path;`n    @Value(`"`${edi.5.auth.user}`")`n    private String user;`n}`n"
$props = "edi.5.auth.user=a`nedi.5.auth.password=segretissima`nedi.5.web.host=https://edi.example.com`ninv.6.storage.share=invoices`nspring.datasource.host=db.example.com`n"
Commit 'Initial functions' (D '01' '09:00') ([ordered]@{
    'pom.xml' = "<project>`n  <properties>`n    <functionAppName>edi-func-`${env}-we</functionAppName>`n  </properties>`n</project>`n"
    'host.json' = "{ `"version`": `"2.0`", `"extensions`": { `"http`": { `"routePrefix`": `"/edi/`" } } }`n"
    'src/main/java/impl/Edi5.java' = "package impl;`n`npublic interface Edi5 {`n    String FUNCTION_NAME = `"ERP_5_Edi`";`n}`n"
    'src/main/java/trigger/Edi5Function.java' = "package trigger;`n`npublic class Edi5Function {`n    private EdiService service;`n`n    @FunctionName(Edi5.FUNCTION_NAME)`n    public void run() { service.send(); }`n}`n"
    'src/main/java/service/EdiService.java' = "package service;`n`npublic interface EdiService {`n    void send();`n}`n"
    'src/main/java/service/impl/EdiServiceImpl.java' = "package service.impl;`n`npublic class EdiServiceImpl implements EdiService {`n    private EdiUtil util;`n`n    public void send() { }`n}`n"
    'src/main/java/util/EdiUtil.java' = $util
    'src/main/java/trigger/Health.java' = "package trigger;`n`npublic class Health {`n    @FunctionName(`"liveness`")`n    public void live() { }`n}`n"
    'src/main/java/trigger/Inv6Function.java' = "package trigger;`n`npublic class Inv6Function {`n    @Value(`"`${inv.6.storage.share}`")`n    private String share;`n`n    @FunctionName(value = `"INV_6_Invoices`")`n    public void run() { }`n}`n"
    'src/main/resources/application.properties' = $props })
G branch release
G checkout -q -b dev
Commit 'EDI: new dev host' (D '02') @{ 'src/main/resources/application-dev.properties' = "edi.5.web.host=https://edi-dev.example.com`nspring.datasource.host=db-dev.example.com`n" }
G checkout -q -b preprod release
Commit 'Swagger for pre' (D '03') @{ 'src/main/resources/swagger/pre/openapi.yaml' = "openapi: 3.0.1`nservers:`n  - url: https://edi-pre.example.com/`n" }
G checkout -q -b feature/inv dev
Commit 'INV: archive invoices' (D '04') @{ 'src/main/java/trigger/Inv6Function.java' = "package trigger;`n`npublic class Inv6Function {`n    @Value(`"`${inv.6.storage.share}`")`n    private String share;`n`n    @FunctionName(value = `"INV_6_Invoices`")`n    public void run() { archive(); }`n}`n" }
Set-Local feature/inv
Save-Bundle 'api-az'

# ---------------------------------------------------------------- lib (library)
$script:R = "$T\lib"; & git init -q $script:R
Commit 'Library base' (D '01' '09:00') @{ 'src/main/java/lib/Log.java' = "package lib;`n`npublic class Log {`n}`n" }
Commit 'Colleague change' (D '02') @{ 'src/main/java/lib/Log.java' = "package lib;`n`npublic class Log {`n    int level;`n}`n" } 'Other <o@x.it>'
G checkout -q -b feature/lib-x
Commit 'Library: add tracing' (D '03') @{ 'src/main/java/lib/Trace.java' = "package lib;`n`npublic class Trace {`n}`n" }
G checkout -q -b feature/lib-local
Commit 'Library: local only' (D '04') @{ 'src/main/java/lib/Trace.java' = "package lib;`n`npublic class Trace {`n    String id;`n}`n" }
Set-Local feature/lib-local
Save-Bundle 'lib'

# ---------------------------------------------------------------- fluxcd
$script:R = "$T\fluxcd"; & git init -q $script:R
function Kust([string]$tag, [string]$patch) {
    "apiVersion: kustomize.config.k8s.io/v1beta1`nkind: Kustomization`nimages:`n  - name: registry.example.com/api-xx`n    newTag: 9.9.9`n  - name: registry.example.com/api-x`n    newTag: `"$tag`"`nconfigMapGenerator:`n  - name: other-env`n    literals:`n      - WRONG_URL=https://wrong`n  - name: x-env`n    literals:`n      - SOAP_URL=https://soap-$tag`n      - X_PASSWORD=segretissima`n      - BAD_URL=https://u:segretissima@h`n      - DB_SQL_URL=jdbc:segretissima`n      - SIG_URL=https://h/a?sig=segretissima`npatches:`n  - path: $patch`n"
}
$base = "apiVersion: apps/v1`nkind: Deployment`nmetadata:`n  name: x-dp`nspec:`n  replicas: 0`n  template:`n    spec:`n      containers:`n        - name: x`n          image: registry.example.com/api-x:TAG`n          env:`n            - name: KEY_SECRET_PATH`n              valueFrom:`n                secretKeyRef:`n                  name: s`n            - name: CRON_F2`n              value: `"0 0 * * * *`"`n          envFrom:`n            - configMapRef:`n                name: x-env`n---`napiVersion: v1`nkind: ConfigMap`nmetadata:`n  name: x-env`ndata:`n  BASE_URL: `"https://base`" # comment`n  REDIS_HOST: redis.example.com`n"
function Patch([int]$replicas, [string]$ctx) { "apiVersion: apps/v1`nkind: Deployment`nmetadata:`n  name: x-dp`nspec:`n  replicas: $replicas`n  template:`n    spec:`n      containers:`n        - name: x`n          env:`n            - name: SERVLET_CONTEXT_PATH`n              value: $ctx`n" }
$w = 'namespaces/n/workloads'
Commit 'api-x overlays' (D '01' '09:00') ([ordered]@{
    "$w/base/x.yaml" = $base
    "$w/overlays/dev/kustomization.yaml" = (Kust '1.0.0' 'patch-x.yaml'); "$w/overlays/dev/patch-x.yaml" = (Patch 1 '/n-dev/x/api')
    "$w/overlays/pre/kustomization.yaml" = (Kust '1.1.0' 'patch-x.yaml'); "$w/overlays/pre/patch-x.yaml" = (Patch 2 '/n-pre/x/api')
    "$w/overlays/prod/kustomization.yaml" = (Kust '1.2.0' 'patch-x.yaml'); "$w/overlays/prod/patch-x.yaml" = (Patch 1 '/n/x/api')
    "$w/overlays/test/kustomization.yaml" = (Kust '0.0.1' 'patch-x.yaml'); "$w/overlays/test/patch-x.yaml" = (Patch 0 '/n-test/x/api') })
Save-Bundle 'fluxcd'

# ---------------------------------------------------------------- integration-common-data (Liquibase)
$script:R = "$T\common"; & git init -q $script:R
$lb = 'src/main/resources/database/changelog'
$ins = 'INSERT INTO DATA_COMMON.APP_CONFIGURATION ([resource-group], module, [consumer-source], [key], value) VALUES'
Commit 'APP_CONFIGURATION' (D '01' '09:00') ([ordered]@{
    "$lb/changelog-master.xml" = "<databaseChangeLog>`n  <!-- <include file=`"/database/changelog/old.xml`"/> -->`n  <include file=`"/database/changelog/app-all.xml`"/>`n  <include file=`"app-dev.xml`" relativeToChangelogFile=`"true`" context=`"dev`"/>`n  <include file=`"/database/changelog/app-pre.xml`" context=`"pre, preprod`"/>`n</databaseChangeLog>`n"
    "$lb/app-all.xml" = "<databaseChangeLog>`n<changeSet id=`"1`" author=`"a`"><sql>$ins (N'rg', N'api-x', N'default', N'key.soap.client.url', N'https://soap-common/v1'), ('rg', 'api-x', 'default', 'key.soap.client.password', 'segretissima');`n$ins ('rg', 'API-AZ', 'default', 'key.edi.5.web.path', '/v1/edi'), ('rg', 'api-az', 'sap', 'key.edi.5.web.path', '/v1/sap');</sql></changeSet>`n<changeSet id=`"2`" author=`"a`" context=`"!dev`"><sql><![CDATA[UPDATE [sqldb-datacommon] DATA_COMMON.APP_CONFIGURATION SET value = '/v2/it''s' WHERE [key] = 'key.edi.5.web.path' AND [consumer-source] = 'default';]]></sql></changeSet>`n</databaseChangeLog>`n"
    "$lb/app-dev.xml" = "<databaseChangeLog>`n<changeSet id=`"3`" author=`"a`"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'https://soap-dev/v1' WHERE [key] = 'key.soap.client.url' AND module = 'api-x'; -- dev endpoint`nUPDATE DATA_COMMON.APP_CONFIGURATION SET value = REPLACE(value, 'v1', 'v9') WHERE module = 'api-x';</sql></changeSet>`n<changeSet id=`"4`" author=`"a`" ignore=`"true`"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'ignored' WHERE module = 'api-x';</sql></changeSet>`n</databaseChangeLog>`n"
    "$lb/app-pre.xml" = "<databaseChangeLog>`n<changeSet id=`"5`" author=`"a`"><sql>DELETE FROM DATA_COMMON.APP_CONFIGURATION WHERE [key] = 'key.soap.client.url' AND module = 'api-x';`nINSERT INTO DATA_COMMON.APP_CONFIGURATION ([key], module, value) SELECT [key], 'api-x', value FROM DATA_COMMON.APP_CONFIGURATION;</sql></changeSet>`n</databaseChangeLog>`n" })
Save-Bundle 'common'

Remove-Item Env:GIT_AUTHOR_*, Env:GIT_COMMITTER_*
Get-ChildItem $out -Filter *.bundle | ForEach-Object { "{0,-14} {1,8} bytes" -f $_.Name, $_.Length }
