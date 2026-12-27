/* Build a private, self-contained viewer from one trusted local run. */
const fs = require("node:fs");
const path = require("node:path");
const {archive} = require("./model.js");
const read = name => fs.readFileSync(path.join(__dirname,name),"utf8");
const files = {};
const names=["run_state.json","trace.jsonl","report.md"];
if(fs.existsSync(path.join(process.argv[2],"interactive.json")))names.push("interactive.json");
else names.push("checkpoint.json","verification.json","evidence.jsonl");
if(fs.existsSync(path.join(process.argv[2],"claims.jsonl")))names.push("claims.jsonl");
for (const name of names) {
  files[name] = fs.readFileSync(path.join(process.argv[2],name),"utf8");
}
async function build() {
const data = JSON.stringify(await archive(files)).replaceAll("<","\\u003c");
const html = read("index.html")
  .replace('<link rel="stylesheet" href="style.css">',()=>"<style>"+read("style.css")+"</style>")
  .replace(/<script src="(\w+\.js)"><\/script>/g,(_,name)=>"<script>"+read(name)+"</script>")
  .replace('type="application/json">null',()=>'type="application/json">'+data);
fs.mkdirSync("outputs",{recursive:true});
fs.writeFileSync("outputs/ResearchOS.html",html);
}
build().catch(error=>{ console.error(error); process.exitCode=1; });
