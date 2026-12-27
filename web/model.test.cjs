const {test}=require("node:test");
const assert=require("node:assert/strict");
const {selection,archive,layers}=require("./model.js");
test("DAG layers preserve parallel work and joins",()=>{
  const all=layers([["c","","",["a","b"]],["a"],["b"]]);
  assert.deepEqual(all.map(g=>g.map(t=>t[0])),[["a","b"],["c"]]);
});
test("reject cycles and missing dependencies",()=>{
  for(const id of ["a","missing"])assert.throws(()=>layers([["a","","",[id]]]));
});
const {createHash}=require("node:crypto");

for(const remote of [false,true]){
  for(const parallel of [false,true]){
    test("decision remote="+remote+" parallel="+parallel,()=>{
      const r=selection("知识库",remote,parallel);
      assert.match(r.summary,remote||parallel?/PostgreSQL/:/SQLite/);
      assert.ok(r.report.includes(r.query));
      for(const [,url] of r.refs)assert.ok(r.report.includes(url));
    });
  }
}
test("reject blank project",()=>assert.throws(()=>selection("  ",true,true)));

function fixture(){
  const run_id="run_test";
  const report="Fact [^cit_a]";
  const citation={citation_id:"cit_a",source_id:"s",evidence_id:"e",evidence_revision:2,expected_evidence_content_hash:createHash("sha256").update("test").digest("hex")};
  const pack=o=>JSON.stringify({run_id,...o});
  const record=(record_type,p)=>JSON.stringify({record_type,payload:{run_id,...p}});
  return {
    "run_state.json":pack({config:{mode:"mock"},input_snapshot:{query:"Q"}}),
    "checkpoint.json":JSON.stringify({checkpoint:{run_id,dag:{tasks:[]}}}),
    "trace.jsonl":pack({timestamp:"2026-01-01T00:00:00Z",event_type:"verification.started",attributes:{}}),
    "verification.json":pack({markdown_sha256:createHash("sha256").update(report).digest("hex"),citation_assignments:[{citation},{citation:{...citation,citation_id:"cit_b"}}]}),
    "report.md":report,
    "evidence.jsonl":[pack({record_count:3}),record("source",{source_id:"s",canonical_locator:"https://example.org"}),
      record("evidence",{source_id:"s",evidence_id:"e"}),
      record("revision",{evidence_id:"e",revision:2,content:"test",content_hash:createHash("sha256").update("test").digest("hex")})].join("\n")
  };
}
test("project trace and merge citations to one pinned revision",async()=>{
  const a=await archive(fixture());
  assert.equal(a.mode,"mock");
  assert.equal(a.refs.length,1);
  assert.equal(a.ids.cit_a,a.ids.cit_b);
  assert.equal(a.events[0][1],"verification.started");
});
test("reject substituted report",async()=>await assert.rejects(archive({...fixture(),"report.md":"other"}),/不匹配/));
test("reject mixed run IDs",async()=>{
  const f=fixture();
  f["trace.jsonl"]=f["trace.jsonl"].replace("run_test","other");
  await assert.rejects(archive(f),/不同任务/);
});
test("reject missing version",async()=>{
  const f=fixture();
  f["evidence.jsonl"]=f["evidence.jsonl"].replace('"revision":2','"revision":1');
  await assert.rejects(archive(f),/缺少引用版本/);
});

test("reject changed evidence even if recorded metadata is unchanged",async()=>{
  const f=fixture();
  f["evidence.jsonl"]=f["evidence.jsonl"].replace('"content":"test"','"content":"altered"');
  await assert.rejects(archive(f),/正文摘要/);
});
test("bind cited claim revision to the pinned support edge",async()=>{
  const f=fixture(), v=JSON.parse(f["verification.json"]);
  v.citation_assignments.length=1;
  const link=v.citation_assignments[0];
  Object.assign(link,{edge_id:"edge",relation:"supports"});
  Object.assign(link.citation,{claim_id:"c",claim_revision:2});
  f["verification.json"]=JSON.stringify(v);
  const run_id="run_test";
  const record=(record_type,p)=>({record_type,payload:{run_id,...p}});
  f["claims.jsonl"]=[{run_id,record_count:3},
    record("claim_revision",{claim_id:"c",revision:2,statement:"Claim"}),
    record("edge",{edge_id:"edge",claim_id:"c",evidence_id:"e"}),
    record("edge_revision",{edge_id:"edge",claim_revision:2,evidence_revision:2,relation:"supports"})
  ].map(x=>JSON.stringify(x)).join("\n");
  assert.equal((await archive(f)).links[0].statement,"Claim");
  f["claims.jsonl"]=f["claims.jsonl"].replace("supports","contradicts");
  await assert.rejects(archive(f),/关系不匹配/);
});
