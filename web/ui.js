"use strict";
const $=s=>document.querySelector(s), tabs=[...document.querySelectorAll("nav button")];
const body=$("#content"), historyBox=$("#history");
let current, demo;
function add(parent,tag,text,cls){
  const el=document.createElement(tag);
  el.textContent=text??"";
  if(cls) el.className=cls;
  parent.append(el);
  return el;
}

function focusSource(n){
  const rows=[...$("#sources").querySelectorAll("details")];
  rows.forEach((d,i)=>{d.open=n===i+1});
  rows[n-1]?.scrollIntoView({block:"nearest"});
}
function sourceList(r){
  const box=$("#sources");
  box.replaceChildren();
  add(box,"h3",r.profile?"检索摘要":r.id?"引用原文":"官方文档摘要");
  r.refs.forEach(([name,url,text],i)=>{
    const d=add(box,"details");
    const summary=add(d,"summary");
    add(summary,"span",i+1);
    const caption=add(summary,"div");
    let label=name;
    try{
      const u=new URL(url);
      if(r.id&&!r.profile) label=decodeURIComponent(u.pathname.split("/").filter(Boolean).pop()||name).replaceAll("-"," ");
      add(caption,"small",u.hostname);
    }catch{/* Non-web locators remain plain text. */}
    add(caption,"b",label);
    add(d,"pre",text);
    if(/^https?:\/\//i.test(url)){
      const a=add(d,"a","查看来源 ↗");
      a.href=url;a.target="_blank";a.rel="noopener noreferrer";
    }
  });
  if(!r.refs.length)add(box,"p","没有引用记录");
}
function cited(parent,text){
  for(const part of text.split(/(\[\d+\])/g)){
    const n=Number(part.slice(1,-1));
    if(/^\[\d+\]$/.test(part)&&current.refs[n-1]){
      const button=add(parent,"button",n,"cite");
      button.setAttribute("aria-label","查看来源 "+n);
      button.title=current.refs[n-1][0];
      button.onclick=()=>focusSource(n);
    }else parent.append(part);
  }
}
function report(r){
  if(r.id){
    add(body,"h2",(r.profile?"联网调研":"归档核验结论")+" · "+r.summary);
    add(body,"p",r.profile?"费用上限 ¥"+(r.limit/100).toFixed(2)+" · 已预留 ¥"+(r.reserved/100).toFixed(2)+"，实际扣款以服务商账单为准。":"模型核验结果仅代表该次运行，未独立核实事实。编号按证据版本合并，导出保留原始脚注。");
    for(const line of r.report.split(/\r?\n/)){
      if(!line || line.startsWith("[^cit_")) continue;
      const text=line.replace(/^#+ /,"").replace(/\\([\\.\-()])/g,"$1")
        .replace(/\[\^(cit_\w+)\]/g,(s,id)=>r.ids[id]?"["+r.ids[id]+"]":s);
      cited(add(body,line.startsWith("#")?"h3":"div"),text);
    }
    return;
  }
  add(body,"small","选型建议");
  add(body,"h2",r.summary);
  add(body,"p","基于当前约束推导，未执行性能测试。");
  r.reasons.forEach(t=>cited(add(body,"div"),t));
  add(body,"h3","方案对比");
  const table=add(body,"table");
  [["比较维度","SQLite","PostgreSQL"],...r.rows].forEach((row,i)=>{
    const tr=add(table,"tr");
    row.forEach(t=>cited(add(tr,i?"td":"th"),t));
  });
  add(body,"h3","下一步验证");
  add(body,"div",r.caveat);
}
function tab(index){
  tabs.forEach((t,i)=>t.classList.toggle("on",i===index));
  const r=current;
  body.replaceChildren();
  if(index===0) report(r);
  if(index===1){
    if(r.links?.length){
      add(body,"h3","结论与证据关系");
      for(const link of r.links){
        const line=add(body,"div","","event");
        add(line,"b",link.statement);
        cited(line," · 主张 v"+link.version+" · "+link.relation+" → ["+link.number+"]");
      }
    }
    add(body,"b",r.profile?"搜索摘要，未抓取网页正文":r.id?"归档中被引用的证据版本":"官方资料摘要 · 离线预置");
    r.refs.forEach(([name,url,text],i)=>{
      const d=add(body,"details");
      add(d,"summary","["+(i+1)+"] "+name);
      if(/^https?:\/\//i.test(url)){
        const a=add(d,"a",url);
        a.href=url; a.target="_blank"; a.rel="noopener noreferrer";
      }
      add(d,"pre",text);
      d.open=!i;
    });

  }
  if(index===2){
    add(body,"b",r.profile?"检索与汇总依赖":r.id?"检查点 DAG · "+r.id:"并列比较三个维度，再按部署与写入约束汇总");
    add(body,"div",r.query,"node");
    layers(r.tasks).forEach((group,i)=>{
      add(body,"small","↓　层级 "+(i+1)+"　·　"+group.length+" 个任务","arrow");
      const lane=add(body,"div","","lane");
      group.forEach(([name,objective,status,deps])=>{
        const d=add(lane,"details");
        add(d,"summary",name);
        if(status)add(d,"i",status);
        if(deps)add(d,"p","前置任务　"+(deps.join(" / ")||"无"));
        add(d,"div",objective);
        d.open=true;
      });
    });
    add(body,"small","↓　汇总","arrow");
    add(body,"div",r.summary,"node");
    if(r.id){
      const roles={"verification.red_completed":"红方审查","verification.blue_completed":"蓝方复核","verification.judge_completed":"裁决"};
      for(const [time,event,info] of r.events){
        if(roles[event])add(body,"div",time+"　"+roles[event]+"　"+info,"event");
      }
    }
  }
  if(index===3){
    add(body,"b",r.id?"Trace · 归档时间 UTC":"离线推导步骤");
    const filter=add(body,"select");
    filter.setAttribute("aria-label","筛选执行记录");
    const list=add(body,"div");
    filter.hidden=!r.id;
    for(const [label,value] of [["全部事件",""],["任务调度","runtime."],["工具调用","tool."],["证据入库","evidence."],["主张关系","claim."],["红蓝核验与裁决","verification."]])
      add(filter,"option",label).value=value;
    filter.onchange=()=>{
    list.replaceChildren();
    r.events.filter(([,event])=>event.startsWith(filter.value)).forEach(([time,event,info])=>{
      const row=add(list,"div","","event");
      add(row,"span",time); add(row,"b",event); add(row,"div",info);
    });
    if(!list.children.length)add(list,"p","该分类没有记录");
    };
    filter.onchange();
  }
}
tabs.forEach((t,i)=>t.onclick=()=>tab(i));
function show(r){
  $("#launch").hidden=true;
  $("#research").classList.toggle("on",false);
  current=r;
  $("#error").textContent="";
  $("#studio").classList.toggle("on",!r?.id);
  $("#runs").classList.toggle("on",!!r?.id);
  $("form").hidden=!!r?.id;
  $("#mode").textContent=r?.id?"RUN ARCHIVE   /   "+r.mode.toUpperCase():"RESEARCH AGENT   /   离线规则演示";
  $("h1").textContent=r?.id?"调研运行回放":"SQLite 还是 PostgreSQL？";
  $("#subtitle").textContent=r?.id?(r.mode==="mock"?"MOCK · 固定测试资料，仅演示执行过程，不回答所提交的问题。":"运行记录 · "+r.status+" · 只读"):"按访问方式和写入要求比较数据库，项目名仅用于报告标题。";
  $("#output").hidden=!r;
  if(!r) return;
  $("#query").textContent=r.query;
  sourceList(r);
  const flow=$("#flow");
  flow.replaceChildren();
  add(flow,"h3",r.id?"运行概览":"推导过程");
  [[2,"任务拆解",r.tasks.length+" 项"],[1,"引用证据",r.refs.length+" 份"],[3,"执行记录",r.events.length+" 条"],[0,r.id?"核验结论":"方案建议",r.id?r.summary:r.summary.split(" ").pop()]].forEach(([idx,name,value])=>{
    const b=add(flow,"button");
    add(b,"span",name);add(b,"b",value+"　›");
    b.onclick=()=>{tab(idx);$("#panel").scrollIntoView({block:"start"})};
  });
  if(r.id)lastArchive=r;
  tab(0);
}
$("form").onsubmit=e=>{
  e.preventDefault();
  try{
    demo=selection($("#project").value,$("#remote").selectedIndex===1,$("#parallel").selectedIndex===1);
    show(demo);
  }catch(err){$("#error").textContent=err.message}
};
$("form").oninput=()=>{demo=null;show(null)};
$("#studio").onclick=()=>show(demo);
$("#save").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([current.report],{type:"text/markdown;charset=utf-8"}));
  a.download="ResearchOS-report.md";a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
let lastArchive;
function remember(r){
  lastArchive=r;
  historyBox.querySelector("p")?.remove();
  const b=add(historyBox,"button",r.mode.toUpperCase()+" · "+r.query);
  b.title=r.query;
  b.onclick=()=>{$("#library").close();show(r)};
  return b;
}
$("#runs").onclick=async()=>{
  $("#library").showModal();
  if(typeof location==="undefined"||location.protocol!=="http:")return;
  const list=$("#saved");
  list.replaceChildren();
  try{
    const res=await fetch("/api/runs");
    if(!res.ok)throw Error();
    const items=await res.json();
    if(items.length)add(list,"small","服务端历史");
    for(const item of items){
      const completed=item.status==="completed";
      const label=completed?"查看报告":item.resume?"恢复执行":"不可恢复";
      const kind=item.profile==="interactive"?"轻量调研":"完整工作流";
      const button=add(list,"button",item.mode.toUpperCase()+" · "+kind+" · "+item.status+" · "+item.query+"　"+label);
      button.disabled=!completed&&!item.resume;
      button.onclick=async()=>{
        if(!completed&&(activeJob||!confirm(item.mode==="real"?"恢复 REAL 将使用服务端单次授权，可能产生费用。确认继续？":"从原检查点恢复执行？")))return;
        button.disabled=true;
        try{
          const url="/api/runs/"+item.id;
          if(completed){
            const res=await fetch(url+"/result");
            if(!res.ok)throw Error();
            const run=await archive(await res.json());
            $("#library").close();show(run);return;
          }
          const response=await fetch(url+"/resume",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({resume:true})});
          if(!response.ok)throw Error();
          const {id,mode,query}=await response.json();
          $("#library").close();
          sessionStorage.setItem("research-job",JSON.stringify({id,mode}));
          subscribe({id,mode,query,events:[]});
        }catch{add(list,"p","操作失败，请检查任务状态、归档完整性或授权。")}
        finally{button.disabled=false}
      };
    }
  }catch{add(list,"p","暂时无法读取本地历史。")}
};
$("#close").onclick=()=>$("#library").close();
$("#import").onclick=()=>$("#files").click();
$("#files").onchange=async e=>{
  try{
    const files={};
    for(const f of e.target.files){
      if(f.webkitRelativePath.split("/").length!==2 || !["run_state.json","checkpoint.json","trace.jsonl","evidence.jsonl","claims.jsonl","verification.json","interactive.json","report.md"].includes(f.name))continue;
      if(f.size>16*1024*1024) throw Error();
      files[f.name]=await f.text();
    }
    remember(await archive(files)).click();
  }catch{
    $("#error").textContent="读取失败。请选择包含完整报告和证据的单个 run_ 目录，每个文件限 16 MB。";
  }finally{e.target.value=""}
};
const board=$("#board"),cursor=$("#cursor");
let session, timer;
function pause(){
  clearInterval(timer);
  $("#play").textContent="播放";
  timer=null;
}
const translations={
  created:"已创建",planning:"规划中",ready:"就绪",running:"执行中",verifying:"核验中",
  evaluating:"评估中",completed:"已完成",started:"执行中",succeeded:"成功",failed:"失败",
  blocked:"阻塞",cancelled:"已取消",paused:"已暂停"
};
function draw(count){
  const {run,live}=session, events=run.events;
  $("#replay").hidden=!events.length;
  if(!events.length)return;
  count=Math.max(1,Math.min(events.length,count));
  cursor.max=events.length;
  cursor.value=count;
  const state=timeline(events,count);
  $("#stage").textContent=translations[state.status]||state.status||"等待状态提交";
  $("#position").textContent=count+" / "+events.length+" 条　+"+(state.elapsed/1000).toFixed(1)+" s";
  $("#step").disabled=$("#finish").disabled=count===events.length;
  const phases=$("#milestones");
  phases.replaceChildren();
  ["规划","调度","证据","主张","核验","评估"].forEach((label,i)=>{
    const dest=session.marks.get(i);
    const b=add(phases,"button",label,state.visits.has(i)?"seen":"");
    b.disabled=live||dest===undefined;
    b.onclick=()=>{pause();draw(dest+1)};
  });
  const metrics=$("#metrics");
  const review=$("#review");
  review.replaceChildren();
  const roles={"verification.red_completed":"红方审查","verification.blue_completed":"蓝方复核","verification.judge_completed":"最终裁决"};
  for(let i=0;i<count;i++){
    const [time,type,info]=events[i];
    if(Object.hasOwn(roles,type)){
      const row=add(review,"div");
      add(row,"b",roles[type]+"　");
      add(row,"span",time+" UTC　"+info.replace("finding_count=","发现问题 ").replace("action_count=","处理动作 ").replace("decision_count=","裁决数 "));
    }
  }
  metrics.replaceChildren();
  for(const [name,value] of [["成功搜索",state.tools.get("web_search")||0],["成功浏览",state.tools.get("web_browser")||0],["证据入库",state.evidence],["创建主张",state.claims]]){
    const item=add(metrics,"div");
    add(item,"span",name); add(item,"b",value);
  }
  const tracks=$("#tracks");
  tracks.replaceChildren();
  if(!state.tasks.size)add(tracks,"p","尚未出现任务事件");
  for(const [name,task] of state.tasks){
    const title=add(tracks,"div","","bar");
    add(title,"span",name);
    add(title,"b",translations[task.status]||task.status);
    const rail=add(tracks,"div","","rail");
    for(const {start,end} of task.segments){
      const bar=add(rail,"span","",end===undefined?"active":"");
      bar.style.left=100*start/events.length+"%";
      bar.style.width=100*((end??count-1)-start+1)/events.length+"%";
    }
  }
  const feed=$("#feed");
  feed.replaceChildren();
  events.slice(Math.max(0,count-6),count).reverse().forEach(([time,type,info])=>{
    const item=add(feed,"div");
    add(item,"time",time); add(item,"b",type);
    if(info)add(item,"div",info);
  });
  if(count===events.length)pause();
}
function begin(run,live){
  $("#connect").hidden=false;
  pause();
  session={run,live,marks:timeline(run.events,run.events.length).visits};
  $("#topic").textContent=run.query;
  $("#origin").textContent=(live?"实时监听":"历史回放")+"　/　"+run.mode.toUpperCase();
  $("#notice").textContent=live?"每 2 秒读取已落盘事件，关闭看板停止监听。":"每秒回放约 4 条事件。点击阶段跳转到首次记录，绿色条带表示执行中，紫色表示已结束。";
  for(const id of ["play","step","finish","cursor"])$("#"+id).hidden=live;
  $("#connect").textContent=live?"停止监听":"连接运行目录";
  $("#viewReport").hidden=live;
  draw(live?run.events.length:1);
}
$("#monitor").onclick=()=>{
  board.showModal();
  $("#connect").hidden=false;
  if(activeJob)return watch(activeJob);
  if(lastArchive?.events.length)begin(lastArchive,false);
  else{
    $("#origin").textContent="执行看板";
    $("#topic").textContent="选择正在写入的运行目录，或导入完整归档";
    $("#replay").hidden=true;
    for(const id of ["play","step","finish","viewReport"])$("#"+id).hidden=true;
    $("#connect").textContent="连接运行目录";
    $("#notice").textContent="";
  }
};
function stop(){
  pause();
  clearTimeout(session?.poll);
  session=null;
}
$("#dismiss").onclick=()=>{stop();board.close()};
board.oncancel=stop;
cursor.oninput=()=>{pause();draw(Number(cursor.value))};
$("#step").onclick=()=>{pause();draw(Number(cursor.value)+1)};
$("#finish").onclick=()=>{pause();draw(session.run.events.length)};
$("#play").onclick=()=>{
  if(timer)return pause();
  if(Number(cursor.value)===session.run.events.length)draw(1);
  $("#play").textContent="暂停";
  timer=setInterval(()=>draw(Number(cursor.value)+1),250);
};
$("#viewReport").onclick=()=>{
  const run=session.run;
  stop();board.close();show(run);
};
async function readLocal(dir,name){
  const file=await (await dir.getFileHandle(name)).getFile();
  if(file.size>16*1024*1024)throw Error("文件超过 16 MB");
  return file.text();
}
async function snapshot(dir){
  const state=JSON.parse(await readLocal(dir,"run_state.json"));
  return liveSnapshot(state,await readLocal(dir,"trace.jsonl"));
}
async function poll(dir,owner){
  if(owner!==session)return;
  try{
    const run=await snapshot(dir);
    if(owner!==session)return;
    if(run.id!==owner.run.id || run.mode!==owner.run.mode || run.events.length<owner.run.events.length)
      throw Error("运行目录改变");
    if(owner.run.events.length!==run.events.length){
      owner.run=run;
      owner.marks=timeline(run.events,run.events.length).visits;
      draw(run.events.length);
    }
    const status=run.events.findLast(e=>e[1]==="run.transition_committed")?.[3].status;
    $("#notice").textContent="最后读取 "+new Date().toLocaleTimeString()+" · 每 2 秒刷新";
    if(["completed","failed","cancelled"].includes(status)){
      if(status==="completed"){
        const files={"run_state.json":await readLocal(dir,"run_state.json")};
        const extra=JSON.parse(files["run_state.json"]).profile==="interactive-v1"
          ?["interactive.json"]:["checkpoint.json","verification.json","evidence.jsonl","claims.jsonl"];
        for(const name of ["trace.jsonl","report.md",...extra])
          files[name]=await readLocal(dir,name);
        const result=await archive(files);
        if(owner!==session)return;
        if(result.id!==run.id)throw Error("归档不匹配");
        remember(result);
        begin(result,false);
        draw(result.events.length);
        $("#notice").textContent="运行已结束，已载入完整报告，可回放。";
      }else freeze("运行已结束，已停止监听。");
      return;
    }
  }catch{
    if(owner!==session)return;
    if(++owner.errors>=3)return freeze("读取连续失败，监听已停止。请检查目录、权限或报告完整性。");
    $("#notice").textContent="读取失败，保留上次快照，正在重试。";
    owner.poll=setTimeout(()=>poll(dir,owner),2000);
    return;
  }
  owner.errors=0;
  owner.poll=setTimeout(()=>poll(dir,owner),2000);
}
function freeze(reason){
  clearTimeout(session.poll);
  session={run:session.run,live:false};
  $("#origin").textContent="监听已停止　/　"+session.run.mode.toUpperCase();
  $("#connect").textContent="连接运行目录";
  $("#notice").textContent=reason;
}
$("#connect").onclick=async()=>{
  if(session?.live)return freeze("已停止读取，保留最后快照。");
  pause();
  if(typeof showDirectoryPicker!=="function"){
    $("#notice").textContent="当前浏览器不支持目录监听。请用桌面版 Edge 或 Chrome 打开，或导入完整归档。";
    return;
  }
  const previous=session;
  try{
    const dir=await showDirectoryPicker({mode:"read"});
    const run=await snapshot(dir);
    if(!board.open||session!==previous)return;
    begin(run,true);
    session.errors=0;
    const owner=session;
    owner.poll=setTimeout(()=>poll(dir,owner),2000);
  }catch(e){
    if(e.name!=="AbortError")$("#notice").textContent="请选含 run_state.json 和 trace.jsonl 的单个运行目录，每个文件限 16 MB。";
  }
};
const embedded=JSON.parse($("#data").textContent);
if(embedded)remember(embedded);
else add(historyBox,"p","尚未导入运行记录");
if(embedded && typeof location!=="undefined" && location.protocol==="file:")show(embedded);
else $("form").requestSubmit();
let activeJob=null;
function watch(job){
  begin(job,true);
  $("#connect").hidden=true;
  $("#origin").textContent="实时推送 · SSE　/　"+job.mode.toUpperCase();
  $("#notice").textContent="等待工作流事件。关闭看板后任务继续运行。";
}
function openResearch(){
  show(null);
  $("#studio").classList.toggle("on",false);
  $("#research").classList.toggle("on",true);
  $("form").hidden=true;
  $("#launch").hidden=false;
  $("#mode").textContent="RESEARCH AGENT   /   本地服务";
  $("h1").textContent="这次想调研什么？";
  $("#subtitle").textContent="提交问题后，执行看板会显示后端工作流的实时进度。";
  $("#engine").onchange();
}
let interactive=false, workflowReady=false;
function price(){
  const field=$("#limit");
  const fen=Math.round(Number(field.value)*100);
  const valid=field.value&&field.checkValidity()&&fen>=32&&fen<=200;
  const count=Math.min(3,Math.floor((fen-22)/10));
  $("#quote").textContent=valid?"最多 "+count+" 次基础搜索、2 次模型调用，预留不超过 ¥"+((22+count*10)/100).toFixed(2)+"。实际费用以服务商账单为准。":"请输入 0.32 至 2.00 元，最多两位小数。";
  return valid?fen:0;
}
$("#limit").oninput=price;
$("#engine").onchange=()=>{
  const paid=interactive&&$("#engine").value==="real";
  $("#paid").hidden=!paid;
  if(paid){
    price();
    $("#hint").textContent="问题将发送给 DeepSeek，检索词发送给 Tavily。仅核对摘要引用，不执行基准版红蓝核验。密钥仅供本次请求使用。";
    return;
  }
  $("#hint").textContent=$("#engine").value==="workflow"?
    "完整流程包含规划、检索、证据提取、交叉核验和报告。使用服务端一次性授权，费用上限由服务端控制。":
    "离线模式使用固定材料演示流程，不联网，不产生 API 费用。";
};
$("#research").onclick=openResearch;
async function configure(){
  const res=await fetch("/api/config");
  if(!res.ok)throw Error();
  const config=await res.json();
  const {real}=config;
  interactive=!!config.interactive;
  $("#deepField").hidden=!!config.deepseek;
  $("#tavField").hidden=!!config.tavily;
  const option=$("#engine").options[1];
  option.disabled=!interactive;
  option.textContent=interactive?"REAL · 轻量调研":"REAL · 轻量调研（未启用）";
  workflowReady=!!(config.workflow||(!interactive&&real));
  const full=$("#engine").options[2];
  full.disabled=!workflowReady;
  full.textContent=workflowReady?"REAL · 完整工作流":"REAL · 完整工作流（需授权）";
  $("#engine").value="mock";
  $("#engine").onchange();
}
function completeJob(job,error){
  if(job!==activeJob)return;
  job.source.close();
  if(session?.run===job){stop();board.close()}
  activeJob=null;
  $("#submitRun").disabled=false;
  sessionStorage.removeItem("research-job");
  if(error)$("#error").textContent=error;
}
function subscribe(job){
  activeJob=job;
  $("#submitRun").disabled=true;
  const path="/api/runs/"+job.id;
  const source=job.source=new EventSource(path+"/events");
  board.showModal();
  watch(job);
  source.addEventListener("trace",e=>{
    if(activeJob!==job)return;
    const [event]=projectEvents([JSON.parse(e.data)]);
    job.events.push(event);
    if(session?.run===job){
      session.marks=timeline(job.events,job.events.length).visits;
      draw(job.events.length);
      $("#notice").textContent="已接收 "+job.events.length+" 条后端事件 · 关闭看板不会取消任务";
    }
  });
  source.onerror=()=>{
    if(activeJob!==job)return;
    if(source.readyState===2)return completeJob(job,"事件连接已关闭，请检查服务或导入运行目录。");
    if(session?.run===job)$("#notice").textContent="连接中断，正在从上次事件位置重连…";
  };
  source.addEventListener("problem",e=>{job.problem=JSON.parse(e.data)});
  source.addEventListener("terminal",async e=>{
    source.close();
    if(JSON.parse(e.data)!=="completed")
      return completeJob(job,job.problem||"任务未完成，请检查运行日志、模式与预算授权。未切换到其他模式。");
    try{
      const res=await fetch(path+"/result");
      if(!res.ok)throw Error();
      const run=await archive(await res.json());
      if(run.mode!==job.mode||run.status!=="completed")throw Error();
      completeJob(job);
      remember(run).click();
    }catch{completeJob(job,"报告读取或校验失败，请检查运行目录。")}
  });
}
$("#submitRun").onclick=async()=>{
  const query=$("#question").value.trim(),full=$("#engine").value==="workflow";
  const mode=full?"real":$("#engine").value;
  if(!query){$("#error").textContent="请填写调研问题";return}
  if(activeJob||$("#submitRun").disabled)return;
  const payload={query,mode};
  if(full){
    if(!workflowReady||!confirm("确认使用服务端一次性授权运行完整工作流？会调用外部服务并产生费用，轻量调研的额度不适用。"))return;
    payload.workflow=true;
    payload.confirmed=true;
  }else if(interactive&&mode==="real"){
    payload.limit_fen=price();
    if(!payload.limit_fen)return;
    for(const [key,field,input] of [["deepseek","#deepField","#deepKey"],["tavily","#tavField","#tavKey"]]){
      if($(field).hidden)continue;
      const value=$(input).value.trim();
      if(!/^[A-Za-z0-9_.-]{10,256}$/.test(value)){
        $("#error").textContent="请填写有效的 "+key+" API Key";return;
      }
      payload[key]=value;
    }
    if(!confirm("确认将问题发给 DeepSeek、将检索词发给 Tavily 并执行一次付费调研？本次预算上限 ¥"+(payload.limit_fen/100).toFixed(2)+"。"))return;
    payload.confirmed=true;
    $("#deepKey").value=$("#tavKey").value="";
  }
  $("#submitRun").disabled=true;
  $("#error").textContent="";
  try{
    const res=await fetch("/api/runs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    if(!res.ok){
      $("#error").textContent=({409:"已有任务在运行",403:"真实模式未获授权或额度已使用",400:"请检查输入问题"})[res.status]||"无法提交任务";
      return;
    }
    const {id}=await res.json();
    sessionStorage.setItem("research-job",JSON.stringify({id,mode}));
    subscribe({id,mode,query,events:[]});
    if(full)await configure();
  }catch{$("#error").textContent="连接异常，请先检查服务与已有任务状态。"}
  finally{$("#submitRun").disabled=!!activeJob}
};
if(typeof location!=="undefined"&&location.protocol==="http:"){
  $("#research").hidden=false;
  openResearch();
  configure().then(()=>{
    const prior=JSON.parse(sessionStorage.getItem("research-job"));
    if(prior&&/^[0-9a-f]{32}$/.test(prior.id))subscribe({...prior,query:"恢复任务连接",events:[]});
  }).catch(()=>{$("#error").textContent="无法连接 ResearchOS 服务"});
}
