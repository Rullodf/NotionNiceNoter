# End-to-end tests on throwaway repositories. Claude is replaced by a stub: nothing reaches Notion.
# -Filter only limits the results shown, since every check depends on the steps before it. ASCII only.
param([string]$Filter = '*')
$repo = Split-Path $PSScriptRoot; $T = Join-Path ([IO.Path]::GetTempPath()) 'annota-tests'
$script:Failed = 0; $script:Passed = 0
if (Test-Path $T) { Remove-Item $T -Recurse -Force }
New-Item -ItemType Directory "$T\annota\skill", "$T\root", "$T\prof\.claude\skills\annota", "$T\prof\.local\bin" | Out-Null
Copy-Item "$repo\*.ps1", "$repo\install.py", "$repo\uninstall.py", "$repo\template.md" "$T\annota"
Copy-Item "$repo\skill\SKILL.md" "$T\annota\skill"
Copy-Item "$repo\annota" "$T\annota\annota" -Recurse -Exclude __pycache__
# Safety net: the sandbox must never register real scheduled tasks.
Set-Content "$T\annota\Install-Annota.ps1" "throw 'not in the sandbox'"
Add-Content "$T\annota\annota\tasks.py" "`n`ndef register(base=None):`n    raise RuntimeError('not in the sandbox')" -Encoding ascii
$c = [ordered]@{ dryRun = $false; root = "$T\root"; modulePattern = 'api-*'; libPath = "$T\root\lib"; model = 'stub'; skill = 'annota'
  notionParentPage = '00000000-0000-0000-0000-000000000000'; fluxPath = "$T\flux"; fluxRef = 'origin/main'
  appConfigPath = ''; appConfigRef = 'main'
  fluxOverlays = @{ dev = @('dev'); preprod = @('preprod', 'pre'); release = @('prod') }; jiraBrowseUrl = 'https://jira.example.com/browse/'
  sharedBranches = [ordered]@{ dev = @('dev', 'develop'); preprod = @('preprod'); release = @('release') }; ignoredBranches = @('main', 'master')
  claudeTimeoutSeconds = 60; maxDiffChars = 120000; maxSourceChars = 80000; maxTranscriptChars = 20000 }
$c | ConvertTo-Json -Depth 5 | Out-File "$T\annota\config.json" -Encoding ascii
'{"api-x":{"flows":[{"name":"F1","branches":["feature/a"]}]}}' | Out-File "$T\annota\flows.json" -Encoding ascii
'x' | Out-File "$T\prof\.claude\skills\annota\SKILL.md"
@"
`$d = Split-Path `$PSCommandPath
[IO.File]::WriteAllText("`$d\args.txt", (`$args -join '|'))
`$r = New-Object IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
[IO.File]::WriteAllText("`$d\in.txt", `$r.ReadToEnd())
if (Test-Path "`$d\fail") { 'boom' } else { 'done'; 'ANNOTA_OK' }
"@ | Out-File "$T\prof\.local\bin\claude.ps1" -Encoding ascii
$ia = [IO.File]::ReadAllText("$T\annota\Invoke-Annota.ps1")
$callOld = 'Invoke-Proc $claude (@('
if (-not $ia.Contains($callOld)) { throw 'Claude call not found' }
$ia = $ia.Replace($callOld, 'Invoke-Proc ''powershell.exe'' (@(''-NoProfile'', ''-ExecutionPolicy'', ''Bypass'', ''-File'', ($claude -replace ''exe$'', ''ps1''), ')
[IO.File]::WriteAllText("$T\annota\Invoke-Annota.ps1", $ia)
$bin = "$T\prof\.local\bin"
$env:GIT_CONFIG_GLOBAL = "$T\gitconfig"
"[user]`nname = Me`nemail = me@x.it`n[init]`ndefaultBranch = main`n[core]`nautocrlf = false" | Out-File "$T\gitconfig" -Encoding ascii
$env:GIT_CONFIG_NOSYSTEM = '1'
function G { $ErrorActionPreference = 'Continue'; & git -C $script:R @args 2>$null | Out-Null }
git init -q --bare "$T\origin.git"; $R = "$T\root\api-x"; git clone -q "$T\origin.git" $R 2>$null
function Commit($file, $msg, $who = 'Me <me@x.it>') { $p = "$R\$file"; New-Item -ItemType Directory (Split-Path $p) -Force | Out-Null; Add-Content $p $msg; G add -A; G commit -q --author=$who -m $msg }
function Run($trig) { Remove-Item "$bin\in.txt" -ErrorAction SilentlyContinue
  $up = $env:USERPROFILE; $env:USERPROFILE = "$T\prof"
  $o = powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$T\annota\Invoke-Annota.ps1" -RepoPath $R -Trigger $trig
  $env:USERPROFILE = $up; $script:Last = "$o"
  $script:In = if (Test-Path "$bin\in.txt") { [IO.File]::ReadAllText("$bin\in.txt") } else { '' } }
function Check($name, $ok) { if ($ok) { $script:Passed++ } else { $script:Failed++ }; if (-not $ok -or $name -like $Filter) { if ($ok) { "OK   $name" } else { "FAIL $name  <$Last>" } } }
$f = 'src/main/java/flow/f1/A.java'
Commit $f '@LogFlow(flowId = "F1_Manually", x = 1) init'; G push -q origin main
$FX = "$T\fluxsrc"; git init -q --bare "$T\flux.git"; git clone -q "$T\flux.git" $FX 2>$null
function Put($p, $text) { $q = "$FX\namespaces\n\workloads\$p"; New-Item -ItemType Directory (Split-Path $q) -Force | Out-Null; [IO.File]::WriteAllText($q, $text) }
function FxPush($m) { $o = $script:R; $script:R = $FX; G add -A; G commit -q -m $m; G push -q origin main; $script:R = $o; Remove-Item "$T\flux\.git\FETCH_HEAD" -ErrorAction SilentlyContinue }
function Kust($tag) { "apiVersion: k/v1`nkind: Kustomization`nimages:`n  - name: r.io/api-xx`n    newTag: 9.9.9`n  - name: r.io/api-x`n    newTag: $tag`nconfigMapGenerator:`n  - name: other-env`n    literals:`n      - WRONG_URL=https://wrong`n  - name: x-env`n    literals:`n      - SOAP_URL=https://soap-$tag`n      - X_PASSWORD=segretissima`n      - BAD_URL=https://u:segretissima@h`n      - DB_SQL_URL=jdbc:segretissima`n      - SIG_URL=https://h/a?sig=segretissima`npatches:`n  - path: patch-x.yaml`n" }
Put 'base\x.yaml' "apiVersion: apps/v1`nkind: Deployment`nmetadata:`n  name: x-dp`nspec:`n  replicas: 0`n  template:`n    spec:`n      containers:`n        - name: x`n          image: r.io/api-x:TAG`n          env:`n            - name: KEY_SECRET_PATH`n              valueFrom:`n                secretKeyRef:`n                  name: s`n          envFrom:`n            - configMapRef:`n                name: x-env`n---`napiVersion: v1`nkind: ConfigMap`nmetadata:`n  name: x-env`ndata:`n  BASE_URL: `"https://base`" # c`n"
$patch = "apiVersion: apps/v1`nkind: Deployment`nmetadata:`n  name: x-dp`nspec:`n  replicas: 1`n  template:`n    spec:`n      containers:`n        - name: x`n          env:`n            - name: SERVLET_CONTEXT_PATH`n              value: /n-dev/x/api`n"
Put 'overlays\dev\kustomization.yaml' (Kust '1.0.0'); Put 'overlays\dev\patch-x.yaml' $patch; FxPush 'a'
git clone -q "$T\flux.git" "$T\flux" 2>$null; Set-Content "$T\flux\mio.txt" 'lavoro locale'
G checkout -q -b dev; G push -q -u origin dev
G checkout -q -b feature/a
Run hourly; Check 'first run records only the baseline' ($Last -match 'baseline' -and -not $In)
Run hourly; Check 'nothing new: no Claude' ($Last -match 'nothing new' -and -not $In)
Commit $f 'mio-uno'; Commit $f 'collega-uno' 'Other <o@x.it>'
Run hourly; Check 'my branch: mine and colleague commits' ($In -match 'mio-uno' -and $In -match '"author":"Other"' -and $Last -match 'annotated')
Check 'flow recognized' ($In -match '"flows":\["F1"\]')
Check 'source included' ($In -match '## SOURCE \(feature/a\)')
$a = [IO.File]::ReadAllText("$bin\args.txt"); Check 'limited tools' ($a -match 'dontAsk' -and $a -match 'Skill,ToolSearch' -and $a -notmatch 'Bash|delete')
Run hourly; Check 'already noted is not repeated' ($Last -match 'nothing new')
G checkout -q dev; G merge -q --no-ff feature/a -m mrg; G push -q origin dev
Run hourly; Check 'arrival on dev detected' ($In -match '"presentIn":\["dev"\]' -and $In -match '"alreadyAnnotated":true')
Check 'dev: colleague excluded' ($In -notmatch '"author":"Other"')
Check 'missing preprod = not foreseen' ($In -match '"preprod":\s+false')
G checkout -q -b preprod; G push -q origin preprod; G checkout -q -b feature/b dev
Run hourly
Commit 'README.txt' 'x-doc'; G checkout -q preprod; G merge -q feature/b; G push -q origin preprod
Run hourly; Check 'preprod detected' ($In -match '"presentIn":\["preprod"\]')
Check 'file without flow = Da classificare' ($In -match 'Da classificare')
G checkout -q -b other dev; Commit $f 'altrui' 'Other <o@x.it>'; G push -q origin other; G checkout -q dev; G branch -D other
Run hourly; Check 'untouched branch ignored' (-not $In)
G checkout -q main; Commit $f 'su-main'; G checkout -q feature/b
Run hourly; Check 'main ignored' (-not $In)
Add-Content "$R\$f" 'wip-riga'
Run hourly; Check 'hourly: uncommitted work not noted' (-not $In)
Run close; Check 'close: uncommitted work noted' ($In -match 'wip-riga' -and $In -match '"workInProgress":\s+"changed"')
Run close; Check 'same uncommitted work not repeated' (-not $In)
New-Item "$bin\fail" -ItemType File | Out-Null
Commit $f 'mio-due'
Run hourly; Check 'Claude failure reported' ($Last -match 'ERROR')
Remove-Item "$bin\fail"
Run hourly; Check 'retries after a failure, uncommitted work cleared' ($In -match 'mio-due' -and $In -match '"cleared"')
Commit $f ('accenti ' + [char]0xE0 + [char]0x20AC); Run hourly; Check 'UTF-8 intact' ($In.Contains('accenti ' + [char]0xE0 + [char]0x20AC) -or $In -match 'accenti \\u00e0')
# -SavePayload: the payload is written without sessions, Claude is not called and the state does not move.
Commit $f 'mio-salvato'
$tdir = "$T\prof\.claude\projects\" + ((Resolve-Path -LiteralPath $R).ProviderPath.TrimEnd('\') -replace '[^A-Za-z0-9]', '-')
New-Item -ItemType Directory $tdir -Force | Out-Null
('{"type":"user","timestamp":"' + [datetime]::UtcNow.ToString('o') + '","message":{"content":"sessione-segreta"}}') | Out-File "$tdir\s.jsonl" -Encoding ascii
$sf = (Get-ChildItem "$T\annota\state\api-x-*.json")[0].FullName; $st0 = [IO.File]::ReadAllText($sf)
Remove-Item "$bin\in.txt" -ErrorAction SilentlyContinue
$up = $env:USERPROFILE; $env:USERPROFILE = "$T\prof"
$o = powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$T\annota\Invoke-Annota.ps1" -RepoPath $R -Trigger hourly -SavePayload "$T\saved.md"
$env:USERPROFILE = $up; $script:Last = "$o"
$sv = if (Test-Path "$T\saved.md") { [IO.File]::ReadAllText("$T\saved.md") } else { '' }
Check 'save payload: written, Claude not called' ($sv -match 'mio-salvato' -and -not (Test-Path "$bin\in.txt"))
Check 'save payload: sessions counted, not saved' ($sv -match '\[[1-9]\d* characters, not saved\]' -and $sv -notmatch 'sessione-segreta')
Check 'save payload: state untouched' ([IO.File]::ReadAllText($sf) -eq $st0)
Commit $f 'mio-tre'
$m =New-Object Threading.Mutex($false, 'Local\Annota-Watcher')
$env2 = $env:USERPROFILE; $env:USERPROFILE = "$T\prof"
$j = 1..2 | ForEach-Object { Start-Process powershell.exe -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$T\annota\Invoke-Annota.ps1`" -RepoPath `"$R`" -Trigger hourly" }
$j | Wait-Process; $env:USERPROFILE = $env2
$log = Get-Content "$T\annota\logs\*.log" | Select-Object -Last 2
Check 'two runs at once: only one notes' ((@($log -match 'annotated').Count -eq 1) -and (@($log -match 'nothing new').Count -eq 1))

foreach ($sb in 'dev', 'preprod', 'release') {
  if ($sb -eq 'release') { G checkout -q -b release preprod } else { G checkout -q $sb }
  Run hourly
  Add-Content "$R\$f" "sporco-$sb"; Run close; Check "${sb}: uncommitted work ignored" (-not $In -and $Last -match 'nothing new')
  Commit $f "commit-$sb"; Run close; Check "${sb}: commit noted" ($In -match "commit-$sb" -and $In -notmatch 'WORK IN PROGRESS')
}
Add-Content "$R\$f" 'resta-sporco'; Commit $f 'x-misto'; Add-Content "$R\$f" 'solo-locale'; Run close
Check 'commit + dirty tree: only the commit' ($In -match 'x-misto' -and $In -notmatch 'solo-locale')
G checkout -q -b feature/c; Run close; Check 'working branch: uncommitted work still noted' ($In -match 'solo-locale')

G reset -q --hard; G checkout -q -b feature/d
Commit 'src/main/java/flow/nuovo/B.java' '@LogFlow(triggerType = T.S, flowId = "DI_9_Nuovo_Scheduler")'
Run hourly; Check 'AKS: new flowId recognized' ($In -match '"flows":\["DI_9_Nuovo"\]')
Commit 'src/main/java/impl/Demo_7_Prova.java' 'String FUNCTION_NAME = "Demo_7_Prova";'
Commit 'src/main/java/trigger/Demo_7_ProvaFunction.java' '@FunctionName(Demo_7_Prova.FUNCTION_NAME)'
Commit 'src/main/java/trigger/Live.java' '@FunctionName("liveness")'
Run hourly; Check 'Azure: FunctionName from a constant' ($In -match '"flows":\["Demo_7_Prova"\]')
Check 'liveness is not a flow' ($In -notmatch '"flows":\["liveness')
New-Item -ItemType Directory "$R\src\main\java\flow\wip" -Force | Out-Null
Set-Content "$R\src\main\java\flow\wip\C.java" '@LogFlow(flowId = "DI_10_Wip_Manually")'
Run close; Check 'uncommitted flow recognized' ($In -match 'flows=DI_10_Wip')

G reset -q --hard; G clean -fdq; Run hourly; Run hourly; Check 'clean start' (-not $In)
function FluxState { (git -C "$T\flux" rev-parse HEAD) + (git -C "$T\flux" branch --show-current) + ((git -C "$T\flux" status --porcelain) -join '') + ((Get-ChildItem "$T\flux" -Recurse -File | ForEach-Object { "$($_.Name)$($_.Length)$($_.LastWriteTimeUtc.Ticks)" }) -join '') }
$fs0 = FluxState
function Get-StateUtc { (Get-Content (Get-ChildItem "$T\annota\state\*.json")[0].FullName -Raw | ConvertFrom-Json).transcriptUtc | ForEach-Object { ([datetimeoffset]$_).UtcTicks } }
$before = Get-StateUtc
function Tk($fl, $k) { $ErrorActionPreference = 'Continue'; powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$T\annota\Set-Ticket.ps1" -Module api-x -Flow $fl -Ticket $k 2>&1 | Out-Null; $LASTEXITCODE }
function Head { ($In -replace '(?s)^.*?## HEADER\s*', '' -replace '(?s)## TEMPLATE.*$', '') | ConvertFrom-Json }
Check 'ticket: link accepted' ((Tk 'F1_Manually' 'https://jira.example.com/browse/abc-80?x=1') -eq 0)
Check 'ticket: invalid text rejected' ((Tk 'F1' 'pippo') -ne 0)
Run hourly; $hd = Head
Check 'ticket: noted without commits, with link' ($hd.pages.F1.ticket -eq '[ABC-80](https://jira.example.com/browse/ABC-80)')
Check 'change: only F1' ((@($hd.contextChanged) -join ',') -eq 'F1')
Check 'ticket: unknown = UNKNOWN' ($hd.pages.DI_9_Nuovo.ticket -eq 'UNKNOWN')
Check 'template sent' ($In -match '## TEMPLATE' -and $In -match '>Endpoint chiamati<')
Check 'source included without commits' ($In -match '## SOURCE')
Check 'sessions not consumed' ((Get-StateUtc) -eq $before)
Run hourly; Check 'ticket: not repeated' (-not $In)
[void](Tk 'F1' 'ABC-80,XYZ-1'); Run hourly; Check 'ticket: several tickets' ((Head).pages.F1.ticket -match 'ABC-80\), \[XYZ-1\]')
Check 'flux: right tag for the module' ((Head).fluxcd.dev.tag -eq '1.0.0' -and (Head).fluxcd.dev.present)
Check 'flux: missing environment' ((Head).fluxcd.release.present -eq $false -and (Head).fluxcd.release.tag -eq '-')
$v = (Head).fluxcd.dev.values
Check 'flux: base, generator and patch merged' ($v.BASE_URL -eq 'https://base' -and $v.SOAP_URL -eq 'https://soap-1.0.0' -and $v.SERVLET_CONTEXT_PATH -eq '/n-dev/x/api')
Check 'flux: no secrets and no other module' ($In -notmatch 'segretissima' -and $In -notmatch 'https://wrong' -and $In -notmatch '"KEY_SECRET_PATH"')
Put 'overlays\dev\kustomization.yaml' (Kust '1.0.1'); FxPush 'b'
Run hourly; Check 'flux: new tag updates the pages' ((Head).fluxcd.dev.tag -eq '1.0.1' -and @((Head).contextChanged).Count -ge 2)
Run hourly; Check 'flux: not repeated' (-not $In)
Put 'overlays\prod\kustomization.yaml' (Kust '1.0.1'); Put 'overlays\prod\patch-x.yaml' ($patch -replace 'replicas: 1', 'replicas: 0'); FxPush 'c'
Run hourly; Check 'flux: zero replicas = not present' (-not $In)
Check 'flux: folder untouched' ((FluxState) -eq $fs0)
$yes = 'S' + [char]0xEC
G checkout -q -b feature/e dev; Commit $f 'solo-feature'; Run hourly
Check 'status: work not on dev = Parziale' ((Head).pages.F1.status.dev -eq 'Parziale')
Check 'status: flow never carried = No' ((Head).pages.DI_9_Nuovo.status.dev -eq 'No')
Check 'status: no branch and no overlay = No' ((Head).pages.F1.status.release -eq 'No')
G checkout -q dev; G push -q origin dev; G checkout -q feature/e; G checkout -q dev
$allb = @(git -C $R for-each-ref --format='%(refname:short)' refs/heads | Where-Object { $_ -notin 'main', 'dev', 'feature/e' }); foreach ($bb in $allb) { G branch -q -D $bb }
foreach ($bb in 'preprod') { G push -q origin --delete $bb }; G fetch -q --prune
G merge -q --squash feature/e; G commit -q -m sq; G push -q origin dev
Run hourly; Run hourly; Commit $f 'ultimo'; G push -q origin dev; Run hourly
Check 'status: squash, then dev moves on = Yes' ($In -match 'ultimo' -and (Head).pages.F1.status.dev -eq $yes)
G checkout -q feature/e; G merge -q -X theirs dev; Commit 'README.txt' 'z'; Run hourly
Check 'status: all on dev = Yes' ((Head).pages.F1.status.dev -eq $yes)
Put 'overlays\preprod\kustomization.yaml' (Kust '2.0.0'); Put 'overlays\preprod\patch-x.yaml' $patch; FxPush 'd'
Run hourly; Check 'status: overlay without branch' ((Head).pages.F1.status.preprod -eq "$yes (overlay)")
$cfgF = "$T\annota\config.json"; $cb = Get-Content $cfgF -Raw; $cb.Replace('flux"', 'assente"') | Out-File $cfgF -Encoding ascii
Run hourly; Check 'flux unreadable: no false update' (-not $In)
$cb | Out-File $cfgF -Encoding ascii; Run hourly; Check 'flux readable again: nothing new' (-not $In)
Remove-Item "$T\annota\tickets.json"; Run hourly; Check 'ticket: removed goes back to UNKNOWN' ((Head).pages.F1.ticket -eq 'UNKNOWN')
Move-Item "$T\annota\template.md" "$T\annota\t2.md"; Commit $f 'senza-template'; Run hourly
Check 'missing template: stops without writing' (-not $In -and $Last -match 'template.md is missing')
Move-Item "$T\annota\t2.md" "$T\annota\template.md"; Run hourly; Check 'template back: resumes' ($In -match 'senza-template')
# Merge tables: one per day my work reached a stage, counting squash merges.
G reset -q --hard; G checkout -q dev; $f2 = 'src/main/java/flow/f2/B.java'
$env:GIT_AUTHOR_DATE = '2026-01-01T10:00:00+01:00'; Commit $f2 '@LogFlow(flowId = "F2")'; G push -q origin dev
G checkout -q -b feature/f2
$env:GIT_AUTHOR_DATE = '2026-01-02T10:00:00+01:00'; Commit $f2 'f2-second'; Remove-Item Env:GIT_AUTHOR_DATE
Run hourly; $mt = @((Head).pages.F2.mergeTables)
Check 'merge table: stops at the last merged day' ($mt.Count -eq 1 -and $mt[0].date -eq '2026-01-01' -and $mt[0].dev -eq $yes -and $mt[0].release -eq '-')
Check 'merge table: unmerged day left out' (@($mt | ForEach-Object { $_.date }) -notcontains '2026-01-02')
G checkout -q dev; G merge -q --squash feature/f2; G commit -q -m 'squash f2'; G push -q origin dev; G checkout -q feature/f2
Run hourly; $mt = @((Head).pages.F2.mergeTables); $today = (Get-Date).ToString('yyyy-MM-dd')
Check 'merge table: squash merge counted' ($mt.Count -eq 1 -and $mt[0].date -eq $today -and $mt[0].dev -eq $yes)
Run hourly; Check 'merge table: not repeated' (-not $In)
# Flow of a file from the code, whatever the file names: dependencies, configuration keys, branch.
G reset -q --hard; G checkout -q -b feature/edi dev
function Put-Code($rel, $text) { $p = "$R\$rel"; New-Item -ItemType Directory (Split-Path $p) -Force | Out-Null; [IO.File]::WriteAllText($p, $text) }
function Save($msg) { G add -A; G commit -q -m $msg }
Put-Code 'src/main/java/trigger/Edi5Function.java' "class Edi5Function { @FunctionName(`"ERP_5_Edi`") void run() { new EdiService(); } }"
Put-Code 'src/main/java/service/EdiService.java' 'interface EdiService { }'
Put-Code 'src/main/java/service/impl/EdiServiceImpl.java' 'class EdiServiceImpl implements EdiService { EdiUtil u; }'
Put-Code 'src/main/java/util/EdiUtil.java' 'class EdiUtil { @Value("${edi.5.auth.user}") String user; }'
Put-Code 'src/main/resources/application.properties' "edi.5.auth.user=a`nother.key=b`n"
Save 'edi-create'; Run hourly
Put-Code 'src/main/java/util/EdiUtil.java' 'class EdiUtil { @Value("${edi.5.auth.user}") String user; int changed; }'; Save 'edi-util'
Put-Code 'src/main/resources/application.properties' "edi.5.auth.user=c`nother.key=b`n"; Save 'edi-config'
Put-Code 'docs/notes.txt' 'x'; Save 'edi-docs'
Run hourly
function FlowOf($subject) { if ($In -match ('"subject":"' + $subject + '"[^\r\n]*?"flows":\[([^\]]*)\]')) { $Matches[1] } }
Check 'dependencies: file reached through an interface' ((FlowOf 'edi-util') -eq '"ERP_5_Edi"')
Check 'configuration: key read by the flow' ((FlowOf 'edi-config') -eq '"ERP_5_Edi"')
Check 'branch: only flow of the branch' ((FlowOf 'edi-docs') -eq '"ERP_5_Edi"')
G checkout -q dev; Put-Code 'src/main/resources/application-other.properties' "other.key=z`n"; Save 'other-config'; G push -q origin dev
Run hourly; Check 'configuration: unknown key on dev stays unclassified' ((FlowOf 'other-config') -eq '"Da classificare"')
G merge -q --no-edit feature/edi
Put-Code 'pom.xml' '<project><properties><functionAppName>edi-func-${env}-we</functionAppName></properties></project>'
Put-Code 'src/main/resources/application.properties' "edi.5.auth.user=c`nedi.5.auth.password=segretissima`nedi.5.web.host=https://edi.example.com`nother.key=z`n"
Put-Code 'src/main/resources/application-dev.properties' "edi.5.web.host=https://edi-dev.example.com`nspring.datasource.host=db.example.com`n"
Save 'azure-config'; G push -q origin dev
Run hourly; $az = (Head).pages.ERP_5_Edi.azure
Check 'azure: exposed base from pom.xml' ($az.dev.exposedBase -eq 'https://edi-func-dev-we.azurewebsites.net/api' -and $az.dev.present)
Check 'azure: environment value wins, secrets and databases left out' ($az.dev.values.'edi.5.web.host' -eq 'https://edi-dev.example.com' -and -not (@($az.dev.values.PSObject.Properties.Name) -match 'password|datasource'))
Check 'azure: stage without branch' ($az.release.present -eq $false -and -not $az.release.exposedBase)

# APP_CONFIGURATION from a Liquibase repository: contexts, ignore, include order, update, rename, delete.
$CM = "$T\common"; git init -q $CM 2>$null; $o = $script:R; $script:R = $CM
$lb = 'src/main/resources/database/changelog'
Put-Code "$lb\changelog-master.xml" "<databaseChangeLog><!-- <include file=`"/database/changelog/x.xml`"/> --><include file=`"/database/changelog/app-dev.xml`" context=`"dev`"/><include file=`"/database/changelog/app-prod.xml`" context=`"prod`"/></databaseChangeLog>"
Put-Code "$lb\app-dev.xml" @"
<databaseChangeLog>
<changeSet id="1" author="a" context="dev"><sql>INSERT INTO DATA_COMMON.APP_CONFIGURATION ([resource-group], module, [consumer-source], [key], value) VALUES (N'rg', N'old-name', N'default', N'key.edi.5.web.path', N'/v1/old'), ('rg', 'old-name', 'default', 'key.edi.5.auth.password', 'segretissima');</sql></changeSet>
<changeSet id="2" author="a" context="dev"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET module = 'api-x' WHERE module = 'old-name';
UPDATE DATA_COMMON.APP_CONFIGURATION SET value = '/v1/it''s-new' WHERE [key] = 'key.edi.5.web.path' AND module = 'api-x';</sql></changeSet>
<changeSet id="3" author="a" context="dev" ignore="true"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'ignored' WHERE [key] = 'key.edi.5.web.path';</sql></changeSet>
<changeSet id="4" author="a" context="prod"><sql>UPDATE DATA_COMMON.APP_CONFIGURATION SET value = 'wrong context' WHERE module = 'api-x';</sql></changeSet>
<changeSet id="5" author="a" context="dev"><sql>INSERT INTO DATA_COMMON.APP_CONFIGURATION ([resource-group], module, [consumer-source], [key], value) VALUES ('rg', 'api-x', 'default', 'key.edi.5.web.host', 'https://gone');
DELETE FROM DATA_COMMON.APP_CONFIGURATION WHERE [key] = 'key.edi.5.web.host';
UPDATE DATA_COMMON.APP_CONFIGURATION SET value = REPLACE(value, 'a', 'b') WHERE module = 'api-x';</sql></changeSet>
</databaseChangeLog>
"@
Put-Code "$lb\app-prod.xml" '<databaseChangeLog/>'
G add -A; G commit -q -m lb; $script:R = $o
$k = [IO.File]::ReadAllText("$T\annota\config.json") | ConvertFrom-Json; $k.appConfigPath = $CM; $k | ConvertTo-Json -Depth 5 | Out-File "$T\annota\config.json" -Encoding ascii
Put-Code 'src/main/java/util/EdiUtil.java' 'class EdiUtil { @Value("${edi.5.auth.user}") String user; @Value("${edi.5.web.path}") String path; }'; Save 'edi-path'; G push -q origin dev
Run hourly; $ac = (Head).pages.ERP_5_Edi.appConfig
Check 'app config: replayed in order, renamed module, quotes' ($ac.dev.'key.edi.5.web.path' -eq "/v1/it's-new")
Check 'app config: deleted row gone, secrets left out' (-not $ac.dev.'key.edi.5.web.host' -and $In -notmatch 'segretissima')
Check 'app config: other environment untouched' (@($ac.release.PSObject.Properties).Count -eq 0)
Check 'app config: unsupported SQL logged, not guessed' ((Get-Content "$T\annota\logs\*.log" -Raw) -match 'statements not understood' -and $In -notmatch 'REPLACE')
Run hourly; Check 'app config: cached, not repeated' (-not $In -and (Test-Path "$T\annota\state\appconfig.json"))

# Guided setup, with the answers on stdin.
Copy-Item "$env:SystemRoot\System32\where.exe" "$T\prof\.local\bin\claude.exe"
function Setup([string[]]$answers, $script = 'install.py') {
  $psi = New-Object Diagnostics.ProcessStartInfo (Get-Command python.exe).Source, "-B `"$T\annota\$script`""
  $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
  $psi.EnvironmentVariables['USERPROFILE'] = "$T\prof"
  $p = [Diagnostics.Process]::Start($psi); $o = $p.StandardOutput.ReadToEndAsync(); $er = $p.StandardError.ReadToEndAsync()
  foreach ($a in $answers) { $p.StandardInput.WriteLine($a) }
  $p.StandardInput.Close()
  if (-not $p.WaitForExit(60000)) { $p.Kill() }
  $script:Last = $o.Result + $er.Result; $p.ExitCode
}
function Cfg { [IO.File]::ReadAllText("$T\annota\config.json") | ConvertFrom-Json }
$id = '0123456789abcdef0123456789abcdef'
Remove-Item "$T\annota\config.json", "$T\annota\flows.json"
# Invalid folder, page and answer first: each must be asked again. No scheduled tasks are registered.
$code = Setup @("$T\missing", "$T\root", '', '', 'no page here', "https://www.notion.so/My-page-${id}?v=1", '', '', 'https://jira.example.com/', 'y', 'y', 'n', 'n')
$k = Cfg
Check 'setup: new configuration' ($code -eq 0 -and $k.root -eq "$T\root" -and $k.dryRun -eq $true -and $k.libPath -eq '' -and $k.fluxPath -eq '')
Check 'setup: page ID from the link' ($k.notionParentPage -eq '01234567-89ab-cdef-0123-456789abcdef')
Check 'setup: Jira prefix' ($k.jiraBrowseUrl -eq 'https://jira.example.com/browse/')
Check 'setup: lists stay lists' ($k.fluxOverlays.dev -is [array] -and @($k.sharedBranches.dev).Count -eq 2)
Check 'setup: flows.json created' (Test-Path "$T\annota\flows.json")
$sk = "$T\prof\.claude\skills\annota\SKILL.md"; Set-Content $sk 'mine'
$k.maxDiffChars = 5; $k | ConvertTo-Json -Depth 5 | Out-File "$T\annota\config.json" -Encoding ascii
$code = Setup @('', '', '', '', "$T\flux", '', '', '', 'n', 'y', 'n', 'n'); $k = Cfg
Check 'setup: run again keeps the values' ($code -eq 0 -and $k.maxDiffChars -eq 5 -and $k.root -eq "$T\root" -and $k.jiraBrowseUrl -eq 'https://jira.example.com/browse/')
Check 'setup: changed values applied' ($k.fluxPath -eq "$T\flux" -and $k.dryRun -eq $false)
Check 'setup: different skill kept' ((Get-Content $sk) -eq 'mine')
$code = Setup @('', '', '', '', '-', '', '', '', 'y', 'y', 'n')
Check 'setup: skill replaced with a backup' ((Cfg).fluxPath -eq '' -and (Get-Content "$sk.bak") -eq 'mine' -and (Get-Content $sk -TotalCount 1) -eq '---')
$before = [IO.File]::ReadAllText("$T\annota\config.json")
$code = Setup @('', 'other-*', '', '', '', '', '', 'y', 'n')
Check 'setup: refusing saves nothing' ($code -eq 1 -and [IO.File]::ReadAllText("$T\annota\config.json") -eq $before)
$ch = "$repo\skill\SKILL.md"; Check 'template and skill present' ((Test-Path $ch) -and (Test-Path "$repo\template.md"))
Check 'scripts are ASCII' (-not (Get-ChildItem "$repo\*.ps1", "$repo\install.py", "$repo\uninstall.py", "$repo\tests\*.ps1" | Where-Object { [IO.File]::ReadAllText($_.FullName) -match '[^\x00-\x7F]' }))
# Uninstall, in the sandbox: the real scheduled tasks point to another folder and must survive.
$tasksBefore = @(Get-ScheduledTask Annota-* -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName + $_.Actions[0].Arguments })
$code = Setup @('n') 'uninstall.py'
Check 'uninstall: refusing changes nothing' ($code -eq 1 -and (Test-Path "$T\annota\config.json") -and (Test-Path $sk))
$code = Setup @('', 'n', 'n') 'uninstall.py'
Check 'uninstall: skill and data kept unless asked' ($code -eq 0 -and (Test-Path "$T\annota\config.json") -and (Test-Path $sk))
$tasksAfter = @(Get-ScheduledTask Annota-* -ErrorAction SilentlyContinue | ForEach-Object { $_.TaskName + $_.Actions[0].Arguments })
Check 'uninstall: tasks of another folder untouched' (($tasksBefore -join '|') -eq ($tasksAfter -join '|'))
$code = Setup @('y', 'y', 'y') 'uninstall.py'
Check 'uninstall: skill and data removed on request' ($code -eq 0 -and -not (Test-Path "$T\prof\.claude\skills\annota") -and -not (Test-Path "$T\annota\config.json") -and -not (Test-Path "$T\annota\state") -and (Test-Path "$T\annota\Invoke-Annota.ps1"))
"$($script:Passed) passed, $($script:Failed) failed"
exit [int]($script:Failed -gt 0)