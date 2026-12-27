const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");

// Exercise handlers without a browser. No layout or native dialog assertions.
class Element {
  children=[];
  style={};
  classList={toggle:()=>{}};
  constructor(tag){ this.tag=tag; }
  append(child){ this.children.push(child); }
  replaceChildren(){ this.children=[]; }
  querySelectorAll(tag){
    return this.children.flatMap(c=>c instanceof Element ?
      [...(c.tag===tag?[c]:[]),...c.querySelectorAll(tag)]:[]);
  }
  querySelector(tag){return this.querySelectorAll(tag)[0]}
  setAttribute(key,v){this[key]=v}
  click(){this.onclick()}
  scrollIntoView(){this.scrolled=true}
  close(){this.open=false}
  showModal(){this.open=true}
  requestSubmit(){this.onsubmit({preventDefault(){}})}
}
function setup(events=[],extra={}){
  const read=name=>fs.readFileSync(path.join(__dirname,name),"utf8");
  const html=read("index.html");
  const nodes={};
  for(const [,tag,id] of html.matchAll(/<(\w+)[^>]*?\sid="([^"]+)"/g))
    nodes["#"+id]=new Element(tag);
  for(const tag of ["form","h1"])nodes[tag]=new Element(tag);
  const tabs=Array.from(html.match(/<nav>(.*?)<\/nav>/s)[1].matchAll(/<button>/g),()=>new Element("button"));
  nodes["#project"].value="研发知识库";
  nodes["#engine"].options=[{},{},{}];
  nodes["#limit"].checkValidity=()=>true;
  nodes["#data"].textContent=JSON.stringify({
    id:"run_test",query:"Archive query",mode:"mock",status:"completed",
    tasks:[],events,refs:[],report:"Archived report",summary:"verified"
  });
  const document={querySelector:key=>nodes[key],querySelectorAll:()=>tabs,createElement:t=>new Element(t)};
  vm.runInNewContext(read("ui.js"),{document,URL,clearInterval,clearTimeout,...require("./model.js"),...extra});
  assert.equal(nodes["#error"].textContent,"");
  return nodes;
}
test("citation expands its own source while retaining the comparison",()=>{
  const page=setup();
  const panel=page["#content"], table=panel.querySelector("table");
  assert.ok(table);
  const cite=panel.querySelectorAll("button").find(b=>b.textContent===2);
  cite.click();
  assert.equal(page["#sources"].querySelectorAll("details")[1].open,true);
  assert.equal(panel.querySelector("table"),table);
});
test("archive switch preserves selection and clears stale sources",()=>{
  const page=setup();
  page["#runs"].click();
  assert.ok(page["#library"].open);
  page["#history"].querySelector("button").click();
  assert.equal(page["#library"].open,false);
  assert.equal(page["#query"].textContent,"Archive query");
  assert.equal(page["#sources"].querySelectorAll("details").length,0);
  page["#studio"].click();
  assert.equal(page.form.hidden,false);
  assert.equal(page["#sources"].querySelectorAll("details").length,3);
});
const {liveSnapshot,timeline}=require("./model.js");
const state={run_id:"test",config:{mode:"mock"}};
function record(event_type,attributes={},next_status){
  return JSON.stringify({run_id:"test",timestamp:"2026-01-02T12:00:00Z",event_type,attributes,next_status})+"\n";
}
const first=record("run.transition_committed",{},"running");
const log=first+record("runtime.task_started",{task_id:"a"})+
  record("tool.invocation_succeeded",{capability_id:"web_search"})+
  record("runtime.task_succeeded",{task_id:"a"})+record("run.transition_committed",{},"completed");
test("partial lines wait for newline and mixed runs fail closed",()=>{
  assert.equal(liveSnapshot(state,log.slice(0,-1)).events.length,4);
  assert.throws(()=>liveSnapshot({...state,run_id:"other"},log));
});
test("replay rewinds task intervals and tool counts",()=>{
  const run=liveSnapshot(state,log);
  const done=timeline(run.events,5),start=timeline(run.events,2);
  assert.equal(done.tasks.get("a").segments[0].end,3);
  assert.equal(done.tools.get("web_search"),1);
  assert.equal(start.tasks.get("a").segments[0].end,undefined);
  assert.equal(start.tools.size,0);
  const page=setup(run.events);
  page["#monitor"].click();
  page["#finish"].click();
  assert.equal(page["#stage"].textContent,"已完成");
  page["#cursor"].value=1;
  page["#cursor"].oninput();
  assert.equal(page["#stage"].textContent,"执行中");
  assert.equal(page["#tracks"].querySelector("span"),undefined);
  page["#step"].click();
  assert.equal(page["#tracks"].querySelector("span").textContent,"a");
});
test("live polling reads new events, stop invalidates queued callbacks",async()=>{
  let tick,raw=first,reads=0;
  const dir={getFileHandle:async name=>({getFile:async()=>({text:()=>{
    reads++;
    return name==="trace.jsonl"?raw:JSON.stringify(state);
  }})})};
  const page=setup([],{
    showDirectoryPicker:async()=>dir,setTimeout:fn=>{tick=fn}
  });
  page["#monitor"].click();
  await page["#connect"].onclick();
  assert.equal(page["#cursor"].value,1);
  raw=log.slice(0,-1);
  await tick();
  assert.equal(page["#cursor"].value,4);
  await page["#connect"].onclick();
  const before=reads;
  await tick();
  assert.equal(reads,before);
});

test("submit, SSE trace and terminal report switch",async()=>{
  const handlers={};
  const source=class {
    constructor(url){assert.equal(url,"/api/runs/test/events")}
    addEventListener(name,callback){handlers[name]=callback}
    close(){handlers.closed=true}
  };
  const result={id:"run_a",status:"completed",mode:"mock",query:"SQLite",events:[],refs:[],tasks:[],report:"Report",summary:"verified"};
  const page=setup([],{
    EventSource:source,
    sessionStorage:{setItem(){},removeItem(){}},
    fetch:async(path,options)=>{
      if(path==="/api/runs"){
        assert.deepEqual(JSON.parse(options.body),{query:"SQLite",mode:"mock"});
        return {ok:true,json:async()=>({id:"test"})};
      }
      assert.equal(path,"/api/runs/test/result");
      return {ok:true,json:async()=>result};
    },
    archive:async files=>files
  });
  page["#engine"].value="mock";
  page["#question"].value="SQLite";
  await page["#submitRun"].onclick();
  assert.equal(page["#board"].open,true);
  handlers.trace({data:first});
  assert.equal(page["#stage"].textContent,"执行中");
  await handlers.terminal({data:'"completed"'});
  assert.equal(handlers.closed,true);
  assert.equal(page["#board"].open,false);
  assert.equal(page["#query"].textContent,"SQLite");
  assert.equal(page["#submitRun"].disabled,false);
});

test("REAL cap, confirmation and ephemeral credentials",async()=>{
  let approved=false,submitted;
  const page=setup([],{
    location:{protocol:"http:"},
    sessionStorage:{getItem:()=>null},
    confirm:()=>approved,
    fetch:async(path,opt)=>{
      if(path==="/api/config")return {ok:true,json:async()=>({interactive:true,real:true})};
      submitted=JSON.parse(opt.body);
      return {ok:false,status:409};
    }
  });
  await new Promise(resolve=>setImmediate(resolve));
  page["#engine"].value="real";
  page["#limit"].value="0.50";
  page["#engine"].onchange();
  assert.equal(page["#paid"].hidden,false);
  page["#question"].value="Agent memory";
  page["#deepKey"].value="example-deep";
  page["#tavKey"].value="example-tavily";
  await page["#submitRun"].onclick();
  assert.equal(submitted,undefined);
  approved=true;
  page["#limit"].value="2.01";
  await page["#submitRun"].onclick();
  assert.equal(submitted,undefined);
  page["#limit"].value="0.50";
  await page["#submitRun"].onclick();
  assert.equal(submitted.limit_fen,50);
  assert.equal(submitted.confirmed,true);
  assert.equal(page["#deepKey"].value,"");
  assert.equal(page["#tavKey"].value,"");
});

test("server history opens completed runs and blocks restart of lite tasks",async()=>{
  const page=setup([],{
    location:{protocol:"http:"},sessionStorage:{getItem:()=>null},
    fetch:async path=>({ok:true,json:async()=>path==="/api/config"?{real:false}:
      path==="/api/runs"?[{id:"abc",mode:"mock",status:"completed",query:"Recovered"},
        {id:"def",mode:"real",status:"running",query:"Interrupted",resume:false}]:
        {id:"run_a",mode:"mock",query:"Recovered",tasks:[],events:[],refs:[],report:"ok"}}),
    archive:async value=>value
  });
  await page["#runs"].onclick();
  const buttons=page["#saved"].querySelectorAll("button");
  assert.equal(buttons[1].disabled,true);
  await buttons[0].onclick();
  assert.equal(page["#query"].textContent,"Recovered");
});

test("a file export opens the archived report without submitting a new job",()=>{
  const page=setup([], {location:{protocol:"file:"}});
  assert.equal(page["#query"].textContent,"Archive query");
  assert.equal(page.form.hidden,true);
  assert.match(page["#subtitle"].textContent,/MOCK/);
  page["#studio"].click();
  assert.equal(page.form.hidden,false);
});
