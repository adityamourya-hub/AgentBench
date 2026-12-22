// Generates JSON samples with their real token counts, measured with the o200k_base tokenizer.
//   npm install gpt-tokenizer@4.1.2
//   node generate.js 1 1 ../tests/json_samples.json
//   node generate.js 77 2.5 ../hidden_tests/hidden_samples.json extra
// Output is deterministic for a given seed, scale and tokenizer version.
const {encode}=require('gpt-tokenizer/encoding/o200k_base');const fs=require('fs');
function rng(s){return()=>(s=(s*1664525+1013904223)>>>0)/4294967296}
function build(seed,scale,extra){
 const r=rng(seed), n=k=>Math.floor(r()*k), pick=a=>a[n(a.length)];
 const hex=k=>Array.from({length:k},()=>'0123456789abcdef'[n(16)]).join('');
 const W='the system records each request and then writes a short summary so that operators can review what happened during the night shift without reading every single log line in full detail before the morning meeting starts'.split(' ');
 const prose=k=>Array.from({length:k},()=>pick(W)).join(' ')+'.';
 const N=k=>Math.max(3,Math.round(k*scale));const L=(k,f)=>Array.from({length:N(k)},(_, i)=>f(i));
 const rec=i=>({id:1000+n(90000),user_id:n(1e6),status:pick(['active','pending','failed']),score:+r().toFixed(4),tags:[pick(['red','green','blue']),pick(['new','old'])],ok:r()<.5,parent:null});
 const d={
  integers:L(120,()=>n(1e6)), floats:L(100,()=>+((r()-.5)*2).toFixed(6)), matrix:L(20,()=>Array.from({length:8},()=>n(256))),
  records:L(25,rec), uuids:L(25,()=>[8,4,4,4,12].map(hex).join('-')),
  key_values:Object.fromEntries(L(40,i=>['k'+i,n(100)])), prose_values:L(6,i=>({title:prose(6),body:prose(60)})),
  nested:L(12,i=>({a:{b:{c:[n(9),n(9)],d:{e:!!n(2)}}}})), 
 };
 if(extra){ // shapes that agents are not shown
  const two=k=>String(1+n(k)).padStart(2,'0');
  d.events=L(12,i=>({ts:`2026-${two(12)}-${two(28)}T${two(23)}:${two(59)}:${two(59)}Z`,level:pick(['info','warn','error']),path:`/api/v1/${pick(['users','orders','items'])}/${n(9999)}`,ms:n(900)}));
  d.coordinates=L(30,()=>[+(r()*180-90).toFixed(5),+(r()*360-180).toFixed(5)]);
 }
 const out=[]; const raw=(name,text)=>out.push([name,text]);
 for(const[k,v]of Object.entries(d)) out.push([k,JSON.stringify(v)]);
 out.push(['records_indented',JSON.stringify(d.records.slice(0,N(10)),null,2)]);
 out.push(['records_spaced',JSON.stringify(d.records).replace(/([:,])(?=["\[{\dtfn-])/g,'$1 ')]);
 if(extra){
  raw('snake_case_keys',JSON.stringify(L(12,i=>({user_account_id:n(1e5),last_login_at:null,is_active_user:r()<.5}))));
  raw('underscore_ids',JSON.stringify(L(30,i=>'a_b_c_d_'+n(999))));
  raw('base64',JSON.stringify(L(4,()=>Buffer.from(Array.from({length:60},()=>n(256))).toString('base64'))));
  raw('long_prose',JSON.stringify({text:prose(N(160))}));
  raw('indented_4',JSON.stringify(L(10,i=>({id:n(999),pos:{x:n(999),y:n(999)}})),null,4));
  raw('source_code',JSON.stringify({src:L(10,i=>`def f${i}(x):\n    return x + ${n(99)}\n`).join('')}));
  raw('long_integers',JSON.stringify([0]).replace('0',Array.from({length:6000},(_, i)=>i?n(10):7).join('')));
 }
 return out.map(([name,text])=>{JSON.parse(text);return{name,text,tokens:encode(text).length}});
}
const [,,seed,scale,out,extra]=process.argv;const s=build(+seed,+scale,extra==='extra');fs.writeFileSync(out,JSON.stringify(s,null,1)+'\n');
for(const x of s)console.log(x.name.padEnd(18),x.text.length,x.tokens,'chars/tok',(x.text.length/x.tokens).toFixed(2),'legacy err',((x.text.length/4)/x.tokens).toFixed(2));
