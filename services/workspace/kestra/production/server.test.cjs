const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {join} = require('node:path');
const {tmpdir} = require('node:os');
const {runner,digest} = require('./server.cjs');
function setup(t,generate,kind='decision'){
  const dir=fs.mkdtempSync(join(tmpdir(),'execution-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const results=join(dir,'results');
  const raw=JSON.stringify({flow:'history',steps:[
    {id:'intake.history',type:'agent',agent:'codex',prompt:'Проверить требования'},
    {id:'approve_plan',type:kind,reason:'wrong'}
  ]});
  const ticket=digest(raw);
  const input=join(dir,ticket+'.json');
  fs.writeFileSync(input,raw);
  fs.mkdirSync(join(dir,ticket));
  const decide=(parent)=>fs.writeFileSync(join(dir,ticket,'approve_plan.json'),JSON.stringify({
    ticket,step:'approve_plan',parent,accepted:true,evidence:'plan v1',author:'test'
  }));
  const run=(step='intake.history',id='execution1')=>runner(dir,results,generate)(ticket,'history',step,id);
  return {run,input,decide};
}
const answer=()=>({result:'Открытые вопросы',questions:[]});
test('resume reuses a saved result after worker restart',async t=>{
  let calls=0;
  const {run}=setup(t,()=>{calls++;return answer()});
  const initial=await run();
  assert.deepEqual(await run('intake.history','execution2'),{...initial,cached:true});
  assert.equal(calls,1);
});
test('bind decision to previous receipt',async t=>{
  const {run,decide}=setup(t,answer);
  const approve=()=>run('approve_plan');
  await assert.rejects(approve(),{code:'missing_predecessor'});
  const {revision}=await run();
  await assert.rejects(approve(),{code:'decision_required'});
  decide('other');
  await assert.rejects(approve(),{code:'decision_mismatch'});
  decide(revision);
  assert.equal((await approve()).cached,false);
});
test('a skipped stage cannot stand in for consent',async t=>{
  const {run}=setup(t,answer,'skip');
  await run();
  await assert.rejects(run('approve_plan'),{code:'decision_required'});
});
test('changed input rejected even on retry',async t=>{
  const {run,input}=setup(t,answer);
  await run();
  fs.appendFileSync(input,' ');
  await assert.rejects(run(),{code:'input_changed'});
});
test('unknown outcome blocks retry',async t=>{
  const {run}=setup(t,()=>{throw Error('offline')});
  await assert.rejects(run(),/offline/);
  await assert.rejects(run(),{code:'inspect_unfinished'});
});
const {profile} = require('../worker/models.cjs');
test('reasoning is selected by role for GPT and always high for local Qwen',()=>{
  for(const [role,effort] of [['factory','medium'],['deputy','high']]){
    const choice=profile('codex',role,'model = "test"\nmodel_reasoning_effort = "low"');
    assert.equal(choice.effort,effort);
    assert.deepEqual(choice.flags,['-c','model_reasoning_effort="'+effort+'"']);
    const local=profile('opencode',role,'{"model":"factory/qwen#low","permission":{"*":"deny"}}');
    assert.deepEqual(JSON.parse(local.source),{model:'factory/qwen#high',permission:{'*':'deny'}});
  }
  assert.throws(()=>profile('codex','unknown',''));
  assert.throws(()=>profile('bad','factory',''));
});
test('refuse invalid execution before contacting the deputy',()=>{
  const {deputy}=require('./server.cjs');
  assert.throws(()=>deputy('run\nother'),{code:'invalid_execution'});
});

test('observer accepts no executable commands or caller identity in URL',()=>{
  const {queryLine}=require('./server.cjs');
  const ip='192.0.2.10';
  assert.equal(queryLine(ip,'GET','/observer/resume/5'),'observer '+ip+' resume 5');
  for(const path of ['/run/x','/deputy','/observer/merge/1','/observer/status/05',
    '/observer/status/3?login=admin','/observer/status/1%0A','/observer/confirm/1/ok']){
    assert.throws(()=>queryLine(ip,'GET',path),{code:'invalid_query'});
  }
  assert.throws(()=>queryLine(ip,'POST','/observer/resume/5'),{code:'invalid_query'});
});
test('a revised plan revokes cached decisions and in-flight work',async t=>{
  let finish;
  const {input,run}=setup(t,()=>new Promise(resolve=>{finish=resolve}));
  const pending=run();
  fs.writeFileSync(input.replace(/\.json$/,'.superseded'),'{}');
  finish(answer());
  await assert.rejects(pending,{code:'plan_superseded'});
  await assert.rejects(run(),{code:'plan_superseded'});
});
