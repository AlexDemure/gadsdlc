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
