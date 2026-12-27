"use strict";

function selection(project, remote, parallel) {
  project = project.trim().replace(/\s+/g, " ");
  if (!project) throw Error("请填写项目名称");
  const refs = [
    ["SQLite · 适用场景与选型清单", "https://www.sqlite.org/whentouse.html",
      "适合应用本地存储。同一数据库同一时刻只有一个写者。多台主机直接读写共享文件时，应考虑客户端 / 服务器架构。"],
    ["PostgreSQL · 系统架构", "https://www.postgresql.org/docs/current/tutorial-arch.html",
      "数据库服务进程管理文件并接受多个客户端连接，应用可通过网络访问数据库。"],
    ["PostgreSQL · 并发控制", "https://www.postgresql.org/docs/current/mvcc-intro.html",
      "MVCC 让普通读写可以并行，多个事务更新同一行时仍需处理竞争。"]
  ];
  const rows = [
    ["部署方式", "嵌入应用，直接访问本地文件 [1]", "独立服务，支持网络连接 [2]"],
    ["写入并发", "同一数据库一次仅一个写者 [1]", "支持并发事务，热点行仍有竞争 [3]"],
    ["运维成本", "需管理文件备份与锁等待 [1]", "需管理服务、连接及备份 [2]"]
  ];
  const constraints = [remote ? "多主机直连" : "单机本地", parallel ? "并发写入" : "可排队写入"];
  const pick = remote || parallel ? "PostgreSQL" : "SQLite";
  const reasons = [];
  if (remote) reasons.push("多个节点需要直接访问同一数据库，建议由独立服务统一管理文件和连接 [1][2]。");
  if (parallel) reasons.push("写入不能统一排队，SQLite 的单写者限制可能形成瓶颈 [1][3]。");
  if (!remote && !parallel) reasons.push("数据与应用部署在同一台机器，写操作可以排队，嵌入式存储能减少服务维护工作 [1]。");
  const caveat = parallel ? "用实际请求回放热点行更新，测量锁等待和 P95 写入延迟。"
    : remote ? "先验证网络中断后的重连和事务重试，再确定连接池大小。"
    : "若后续引入多机直连或写入排队超出延迟目标，重新评估 PostgreSQL。";
  const query = project + " 在" + constraints.join("、") + "条件下，如何选择 SQLite 和 PostgreSQL？";
  const summary = "建议优先验证 " + pick;
  const report = ["# " + query, "## " + summary, ...reasons, "| 维度 | SQLite | PostgreSQL |\n|---|---|---|\n" +
    rows.map(r=>"| "+r.join(" | ")+" |").join("\n"), "## 验证建议", caveat, "## 资料来源",
    ...refs.map(([name,url],i)=>"["+(i+1)+"] "+name+" "+url), "离线规则推导，未执行性能测试或在线检索。"].join("\n\n");
  return {query,summary,rows,reasons,caveat,refs,report,
    tasks:rows.map(([name,a,b])=>[name,a+" / "+b]),
    events:[["输入约束",constraints.join(" · ")],...rows.map(r=>["比较",r[0]]),
      ["规则判断",remote || parallel ? "多主机直连或并发写入" : "本地且写入可排队"],["输出",summary]]};
}

function layers(tasks){
  const remaining = new Map(tasks.map(t=>[t[0],t]));
  const done = new Set(), groups=[];
  if(remaining.size!==tasks.length) throw Error("重复任务");
  while(remaining.size){
    const ready=[...remaining.values()].filter(t=>(t[3]||[]).every(id=>done.has(id)));
    if(!ready.length) throw Error("任务依赖不完整或存在环");
    groups.push(ready);
    for(const [id] of ready){done.add(id);remaining.delete(id)}
  }
  return groups;
}

function projectEvents(trace){
  return trace.map(({timestamp,event_type,attributes:a={},next_status})=>{
    const ms=Date.parse(timestamp);
    if(!Number.isFinite(ms)||typeof event_type!=="string") throw Error("事件格式错误");
    const info=[next_status,a.task_id,a.capability_id,a.action,a.disposition,
      ...["finding_count","action_count","decision_count","checkpoint_revision"]
        .filter(k=>k in a).map(k=>k+"="+a[k])].filter(Boolean).join(" · ");
    return [new Date(ms).toISOString().slice(11,19),event_type,info,
      {ms,task:a.task_id,status:next_status,capability:a.capability_id}];
  });
}

function liveSnapshot(state,raw){
  if(!state.run_id||!state.config?.mode) throw Error("缺少运行标识");
  const complete=raw.slice(0,raw.lastIndexOf("\n")+1).trim();
  const trace=complete?complete.split(/\r?\n/).map(line=>JSON.parse(line)):[];
  if(trace.some(t=>t.run_id!==state.run_id)) throw Error("运行标识不匹配");
  return {id:state.run_id,query:state.input_snapshot?.query||"输入已隐藏",
    mode:state.config.mode,events:projectEvents(trace)};
}

function timeline(events,count){
  const tasks=new Map(),tools=new Map(),visits=new Map();
  let status="",evidence=0,claims=0,elapsed=0;
  for(let i=0;i<count;i++){
    const [,type,,meta]=events[i];
    elapsed=Math.max(elapsed,meta.ms-events[0][3].ms);
    if(type==="run.transition_committed")status=meta.status;
    if(meta.task && type.startsWith("runtime.task_")){
      const item=tasks.get(meta.task)||{segments:[]};
      item.status=type.slice("runtime.task_".length);
      const last=item.segments.at(-1);
      if(last && last.end===undefined && item.status!=="started")last.end=i;
      if(item.status==="started")item.segments.push({start:i});
      tasks.set(meta.task,item);
    }
    if(type==="tool.invocation_succeeded"){
      const name=meta.capability||"其他";
      tools.set(name,(tools.get(name)||0)+1);
    }
    if(type==="evidence.ingested") evidence++;
    if(type==="claim.created") claims++;
    for(const [index,prefix] of ["planning.","runtime.","evidence.","claim.","verification.","evaluation."].entries()){
      if(!visits.has(index)&&(type.startsWith(prefix)||(index===5&&status==="evaluating")))visits.set(index,i);
    }
  }
  return {status,tools,tasks,visits,evidence,claims,elapsed};
}

async function sha256(text){
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}

async function archive(files) {
  const read = name => JSON.parse(files[name+".json"]);
  const lines = name => files[name+".jsonl"].trim().split(/\r?\n/).map(s=>JSON.parse(s));
  const state = read("run_state"),trace=lines("trace");
  const report = files["report.md"];
  const hash = await sha256(report);
  if(state.profile==="interactive-v1"){
    const a=read("interactive");
    if(!state.run_id||state.status!=="completed"||a.run_id!==state.run_id||a.sha256!==hash||
      !trace.length||trace.some(t=>t.run_id!==state.run_id))throw Error("联网报告不匹配");
    layers(a.tasks);
    return {id:state.run_id,mode:state.config.mode,status:state.status,query:state.input_snapshot.query,
      profile:state.profile,summary:"引用编号已检查",tasks:a.tasks,refs:a.refs,ids:{},events:projectEvents(trace),
      report,limit:state.limit_fen,reserved:state.reserved_fen};
  }
  const cp = read("checkpoint").checkpoint, v = read("verification"),[head,...records] = lines("evidence");
  if(hash!==v.markdown_sha256) throw Error("报告与核验记录不匹配");
  if (!state.run_id || ![cp,v,head,...trace,...records.map(r=>r.payload)].every(r=>r.run_id===state.run_id)
      || !report?.trim() || head.record_count!==records.length || !trace.length)
    throw Error("归档不完整或来自不同任务");
  const owners = new Map(records.filter(x=>x.record_type==="evidence").map(({payload:p})=>[p.evidence_id,p.source_id]));
  const sources = new Map(records.filter(x=>x.record_type==="source").map(({payload:p})=>[p.source_id,p.canonical_locator]));
  const revisions = new Map(records.filter(x=>x.record_type==="revision").map(({payload:p})=>[p.evidence_id+"@"+p.revision,p]));
  const refs=[],numbers=new Map(),ids={},links=[];
  const statements=new Map(),edges=new Map(),relations=new Set();
  if(files["claims.jsonl"]!==undefined){
    const [header,...graph]=lines("claims");
    if(header.run_id!==state.run_id||header.record_count!==graph.length)throw Error("主张快照不完整");
    for(const {record_type:type,payload:x} of graph){
      if(x.run_id!==state.run_id)throw Error("主张来自不同任务");
      if(type==="claim_revision")statements.set(x.claim_id+"@"+x.revision,x.statement);
      if(type==="edge")edges.set(x.edge_id,x);
      if(type==="edge_revision")relations.add(JSON.stringify([x.edge_id,x.claim_revision,x.evidence_revision,x.relation]));
    }
  }
  for(const {citation:c,edge_id,relation} of v.citation_assignments){
    const key=c.evidence_id+"@"+c.evidence_revision;
    const rev=revisions.get(key), url=sources.get(c.source_id);
    if(!rev || owners.get(c.evidence_id)!==c.source_id || rev.content_hash!==c.expected_evidence_content_hash || !url) throw Error("缺少引用版本");
    if(!numbers.has(key)){
      if(await sha256(rev.content)!==rev.content_hash)throw Error("证据正文摘要不匹配");
      numbers.set(key,refs.push([key.slice(0,12)+"… @"+rev.revision,url,rev.content]));
    }
    if(files["claims.jsonl"]!==undefined){
      const statement=statements.get(c.claim_id+"@"+c.claim_revision),edge=edges.get(edge_id);
      if(!statement||!edge||edge.claim_id!==c.claim_id||edge.evidence_id!==c.evidence_id||
        !relations.has(JSON.stringify([edge_id,c.claim_revision,c.evidence_revision,relation])))
        throw Error("主张与证据关系不匹配");
      links.push({statement,version:c.claim_revision,relation,number:numbers.get(key)});
    }
    ids[c.citation_id]=numbers.get(key);
  }
  const events=projectEvents(trace);
  const tasks=cp.dag.tasks.map(t=>[t.task_id,t.objective,cp.task_states.find(x=>x.task_id===t.task_id)?.status,
    t.dependencies.map(dep=>typeof dep==="string"?dep:dep.task_id)]);
  layers(tasks);
  return {query:state.input_snapshot?.query||"输入已隐藏",mode:state.config.mode,status:state.status,
    id:state.run_id,summary:v.disposition,tasks,refs,events,report,ids,links};
}
if(typeof module!=="undefined") module.exports={selection,archive,layers,liveSnapshot,timeline,projectEvents};
