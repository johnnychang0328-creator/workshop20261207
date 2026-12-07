"""Offline configuration + V3 hook regression checks. Does not invoke an AI model."""
import hashlib, json, re, shutil, subprocess, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
K=ROOT/'.kiro'
results=[]
def check(name,condition,detail=''):
    results.append({'check':name,'passed':bool(condition),'detail':detail})
    print(('PASS ' if condition else 'FAIL ')+name+((': '+detail) if detail else ''))
agents={p.stem:json.loads(p.read_text(encoding='utf-8-sig')) for p in (K/'agents').glob('*.json')}
workers=set(agents)-{'architect'}
check('11 agents and 10 workers',len(agents)==11 and len(workers)==10)
check('Only JSON profiles in agent discovery directory',not list((K/'agents').glob('*.md')))
for name,a in agents.items():
    uri=a['prompt'].removeprefix('file://')
    check(f'{name}: prompt resolves relative to agent', (K/'agents'/uri).is_file())
    check(f'{name}: migrated schema',not any(x in a for x in ['allowedTools','toolAliases','useLegacyMcpJson']) and 'permissions' in a)
    check(f'{name}: flat V3 hooks',isinstance(a['hooks'],list) and all(h['trigger'] in ['SessionStart','UserPromptSubmit','PreToolUse','PostToolUse','Stop'] and h['action']['type']=='command' for h in a['hooks']))
    for h in a['hooks']:
        script=re.search(r'\./\.kiro/hooks/([^" ]+)',h['action']['command'])
        check(f'{name}: hook {h["name"]} exists',bool(script) and (K/'hooks'/script[1]).is_file())
    rules=a['permissions']['rules']
    if name=='architect':
        check('architect: named V3 dispatch selectors', {'subagent/'+n for n in workers} <= set(a['tools']) and 'subagent/architect' in a['excludedTools'])
        check('architect: exact worker allowlist',set(a['toolsSettings']['subagent']['availableAgents'])==workers)
        check('architect: rejects unknown/architect delegation',any(r['capability']=='subagent' and r['effect']=='deny' and set(r.get('exclude',[]))==workers for r in rules))
    else:
        check(f'{name}: no nested delegation',{'subagent','invoke_sub_agent'} <= set(a['excludedTools']) and {'capability':'subagent','effect':'deny'} in rules)
    for r in a.get('resources',[]):
        if isinstance(r,str) and r.startswith('file://') and not any(c in r for c in '*?{'):
            check(f'{name}: resource {r}',(ROOT/r[7:]).is_file())
for p in (K/'skills').glob('*/SKILL.md'):
    text=p.read_text(encoding='utf-8-sig')
    check(f'skill metadata: {p.parent.name}',text.startswith('---\n') and bool(re.search(r'^name:\s*\S+',text,re.M)) and bool(re.search(r'^description:\s*\S+',text,re.M)))
pwsh=shutil.which('pwsh')
check('PowerShell 7 available',bool(pwsh))
def run_hook(script,inp,code=0,tool='fs_write',cwd=None):
    event={'hook_event_name':'PreToolUse','cwd':str(cwd or ROOT),'session_id':'offline-migration-test','tool_name':tool,'tool_input':inp}
    p=subprocess.run([pwsh,'-NoLogo','-NoProfile','-NonInteractive','-File',str(K/'hooks'/script)],input=json.dumps(event),capture_output=True,text=True,encoding='utf-8',cwd=ROOT)
    check(f'{script}: {tool} {inp.get("path",inp.get("command","batch"))}',p.returncode==code,f'exit={p.returncode}, expected={code}; '+p.stderr[:180] if p.returncode!=code else '')
if pwsh:
    run_hook('guard-code-writes.ps1',{'path':'src/main.ts','text':'const x=1'},2)
    run_hook('guard-code-writes.ps1',{'path':'docs/design.md','text':'design'},0)
    run_hook('guard-code-writes.ps1',{'path':'src/main.ts','newStr':'const x=2','oldStr':'const x=1'},2,'str_replace')
    run_hook('guard-code-writes.ps1',{'path':'src/main.ts'},2,'delete_file')
    run_hook('guard-code-writes.ps1',{'ops':[{'path':'docs/design.md','content':'ok'},{'path':'src/app.py','content':'print(1)'}]},2)
    run_hook('check-dependency-pins.ps1',{'path':'package.json','text':json.dumps({'dependencies':{'demo':'^1.0.0'}})},2)
    run_hook('check-dependency-pins.ps1',{'path':'package.json','text':json.dumps({'dependencies':{'demo':'1.0.0'}})},0)
    run_hook('check-secrets.ps1',{'path':'src/config.py','text':'token="ghp_'+'Z'*36+'"'},2)
    run_hook('check-secrets.ps1',{'path':'src/config.py','text':'value = 42'},0)
    run_hook('guard-destructive-commands.ps1',{'command':'terraform destroy'},2,'execute_pwsh')
    run_hook('guard-destructive-commands.ps1',{'command':'git status'},0,'execute_pwsh')
    run_hook('guard-destructive-commands.ps1',{'command':'docker system prune'},2,'execute_bash')
    run_hook('config-drift-guard.ps1',{'path':'.kiro/agents/coder.json','text':'{}'},2)
    run_hook('config-drift-guard.ps1',{'path':'docs/guide.md','text':'guide'},0)
    with tempfile.TemporaryDirectory(prefix='kiro-v3-hook-') as td:
        target=Path(td)/'package.json'
        target.write_text('{"dependencies":{"demo":"1.0.0"}}',encoding='utf-8')
        run_hook('check-dependency-pins.ps1',{'path':str(target),'oldStr':'1.0.0','newStr':'^2.0.0'},2,'str_replace')
        target=Path(td)/'config.py'; target.write_text('token="ghp_',encoding='utf-8')
        run_hook('check-secrets.ps1',{'path':str(target),'text':'Z'*36+'"'},2,'fs_append')
        run_hook('check-secrets.ps1',{'path':str(target),'oldStr':'ghp_','newStr':'ghp_'+'Z'*36},2,'str_replace')
    parser="$bad = @(); Get-ChildItem -LiteralPath '.kiro' -Filter '*.ps1' -Recurse | Where-Object { $_.FullName -notmatch '[\\\\/]archive[\\\\/]' } | ForEach-Object { $tok=$null; $errs=$null; [void][Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$tok,[ref]$errs); foreach($e in $errs) { $bad += ($_.Name + ': ' + $e.Message) } }; $bad; if($bad.Count) { exit 1 }"
    parsed=subprocess.run([pwsh,'-NoLogo','-NoProfile','-NonInteractive','-Command',parser],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    check('PowerShell scripts parse',parsed.returncode==0,parsed.stdout[:500] if parsed.returncode else '')
report={'checks':len(results),'passed':sum(r['passed'] for r in results),'failed':sum(not r['passed'] for r in results),'results':results,'limits':['Offline only; no model conversation, real delegation or MCP startup performed.']}
(ROOT/'migration').mkdir(exist_ok=True)
(ROOT/'migration/validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['results','limits']}))
raise SystemExit(bool(report['failed']))
