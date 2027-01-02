'use strict';
const fs = require('node:fs');
const {join} = require('node:path');
const {spawn} = require('node:child_process');
const readline = require('node:readline');

function failure(publicReason) {
  return Object.assign(new Error(publicReason), {publicReason});
}

// One private, tool-free invocation per request. No user home, MCP settings or inherited credentials.
function profile(harness, role, source) {
  if (!['factory','deputy'].includes(role)) throw failure('unsupported role');
  if (harness === 'codex') {
    const id = /^model\s*=\s*"([^"]+)"/m.exec(source)?.[1];
    if (!id) throw failure('missing model');
    const effort = role === 'deputy' ? 'high' : 'medium';
    return {id, effort, flags:['-c','model_reasoning_effort="'+effort+'"'], source};
  }
  if (harness !== 'opencode') throw failure('unsupported harness');
  const cfg = JSON.parse(source);
  if (!cfg.model || typeof cfg.model !== 'string') throw failure('missing model');
  const id = cfg.model.split('#')[0];
  cfg.model = id+'#high';
  return {id, effort:'high', flags:[], source:JSON.stringify(cfg)};
}

async function generate(harness, prompt, role='factory') {
  if (typeof prompt !== 'string' || !prompt.length || prompt.length > 90000)
    throw failure('invalid prompt');
  const home = fs.mkdtempSync('/tmp/worker-');
  const env = {
    PATH:process.env.PATH, HOME:home, LANG:'C.UTF-8', CODEX_HOME:join(home,'.codex'),
    XDG_CONFIG_HOME:join(home,'.config'), XDG_DATA_HOME:join(home,'.local/share'),
    XDG_CACHE_HOME:join(home,'.cache'), XDG_STATE_HOME:join(home,'.local/state'),
    OPENCODE_DISABLE_AUTOUPDATE:'true', OPENCODE_DISABLE_MODELS_FETCH:'true'
  };
  try {
    const codex = harness === 'codex';
    if (!codex && harness !== 'opencode') throw failure('unsupported harness');
    const config = codex ? join(env.CODEX_HOME, 'config.toml') : join(env.XDG_CONFIG_HOME,'opencode/opencode.json');
    fs.mkdirSync(require('node:path').dirname(config), {recursive:true});
    const choice = profile(harness, role, fs.readFileSync(codex ? '/profiles/config.toml' : '/profiles/opencode.json','utf8'));
    fs.writeFileSync(config,choice.source,{mode:0o600});
    const args = codex
      ? ['codex','exec','--ephemeral','--skip-git-repo-check','--sandbox','read-only','--json','-c','features.shell_tool=false',...choice.flags,'-']
      : ['opencode','run','--standalone','--archived','--format','json'];
    const p = spawn('timeout', ['-k','3','75',...args], {cwd:home, env, stdio:['pipe','pipe','ignore']});
    const done = new Promise((resolve,reject) => { p.once('close', resolve); p.once('error',reject); });
    p.stdin.on('error',()=>{});
    p.stdin.end(prompt);
    let output = '', forbidden = false, size = 0;
    for await (const line of readline.createInterface({input:p.stdout})) {
      size += line.length;
      let e;
      try { e=JSON.parse(line); } catch { continue; }
      if (e.type === 'tool_use' || (e.type === 'item.started' &&
          ['command_execution','file_change','mcp_tool_call'].includes(e.item?.type)) || size > 2000000) {
        forbidden = true;
        p.kill('SIGTERM');
      }
      if (e.type === 'item.completed' && e.item?.type === 'agent_message') output=e.item.text;
      if (e.type === 'text') output=e.part.text;
    }
    const code = await done;
    if (forbidden) throw failure('tool or budget violation');
    if (code !== 0 || !output || output.length>4096) throw failure(harness+' did not return a result');
    try { return JSON.parse(output.trim().replace(/^```(?:json)?\s*/,'').replace(/\s*```$/,'')); }
    catch { throw failure('invalid model JSON'); }
  } finally {
    // A CLI can finish writing its session after the foreground process exits.
    // Cleanup must never cause a completed inference to be submitted again.
    try {
      await fs.promises.rm(home,{recursive:true,force:true,maxRetries:3,retryDelay:150});
    } catch (e) {
      console.error('Temporary profile cleanup failed', e.code);
      process.exitCode = 1;
    }
  }
}
module.exports={generate,failure,profile};
