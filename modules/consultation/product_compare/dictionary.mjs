import {personal,signature} from "./personal.mjs";
import {companyTerms} from "./insurers.mjs";
import {terms,compact,categories,catalog} from "./catalog.mjs";
import {counts,suggestions,classify} from "./classify.mjs";

const $=id=>document.getElementById(id);
function make(tag,txt){
  const node=document.createElement(tag);
  node.textContent=txt;
  return node;
}
const notice=s=>$("memory").textContent=s;
const disabled="브라우저 저장소를 사용할 수 없어 현재 화면에만 반영합니다.";
let vault=null,ready=Promise.resolve(),scope="",getRows=()=>[],refresh=()=>{};
const saved=()=>vault?.list().length||0;
function label(){
  const count=saved();
  $("ruleTitle").textContent="담보명 사전   ·   내가 저장한 분류 "+count+"건";
  $("forgetAll").disabled=!count;
}
function unavailable(){vault=null;label();notice(disabled);}
export function connect(account,get,rerender){
  if(!account||scope===account)return;
  getRows=get;refresh=rerender;
  if(scope&&scope!==account){location.reload();return;}
  scope=account;
  ready=personal(account).then(store=>{vault=store;label();}).catch(unavailable);
}
export async function restore(rows){
  await ready;
  if(!vault){notice(disabled);return;}
  try{
    const n=await vault.recall(rows);
    notice(n?"내 분류 "+n+"건을 적용했습니다. 가입금액과 보험료는 이번 자료에서 읽었습니다.":"");
  }catch{unavailable();}
}
async function manage(){
  if(!$("personal").open)return;
  try{
    label();
    const records=[];
    for(const id of vault?.list()||[]){
      const rule=await vault.read(id);
      const row=getRows().find(r=>r.ruleId===id);
      const name=row?row.company+" · "+row.name+" → ":"";
      const caption=rule?[row?"":rule.insurer,rule.group,catalog.get(rule.axis)?.name||rule.custom].filter(Boolean).join(" / "):"기록 확인 불가";
      const block=make("div",""),forget=make("button","삭제");
      block.className="pair";
      block.append(make("span",name+caption+" · "+id.slice(0,6)),forget);
      forget.onclick=()=>remove(id);
      records.push(block);
    }
    $("rules").replaceChildren(...records);
  }catch{unavailable();}
}
function remove(id){
  if(!vault||!window.confirm(id?"이 분류 기록을 삭제할까요?":"이 브라우저에서 내 분류 기록을 모두 삭제할까요?"))return;
  try{
    if(id)vault.forget(id);else vault.clear();
    for(const r of getRows())if(r.ruleId&&(!id||r.ruleId===id)){
      if(r.recalled)delete r.mapping;
      delete r.recalled;delete r.ruleId;
    }
    notice("분류 기록을 삭제했습니다. 직접 수정한 현재 행은 유지합니다.");
    refresh();void manage();
  }catch{unavailable();}
}
$("forgetAll").onclick=()=>remove();
$("personal").ontoggle=manage;
$("size").textContent=counts.companies+"개사 공개 표현 "+counts.names+"건 · 표준 비교 항목 "+counts.axes+"개 · 공통 표기 "+counts.forms+"개(표기 변형 포함). 판매 여부나 약관 일치를 뜻하지 않습니다.";
$("find").oninput=()=>{
  const q=compact($("find").value),results=[];
  const emit=(name,term,x)=>{
    if(q&&compact(name+term+x.name+x.group).includes(q)&&results.length<60)
      results.push(make("p",name+" · "+term+" → "+x.group+" / "+x.name));
  };
  if(q){
    const match=classify({name:q});
    if(match.axis&&!terms.has(q))emit("표기 대조",q,catalog.get(match.axis));
    for(const [co,data] of companyTerms)for(const [term,x] of data)emit(co,term,x);
    for(const [term,x] of terms)emit("공통",term,x);
  }
  $("hits").replaceChildren(...results);
  if(q&&!results.length)$("hits").append(make("p","등록된 표현이 없습니다. 원문 대조에서 분류를 지정할 수 있습니다."));
  if(results.length===60)$("hits").append(make("p","앞 60건을 표시합니다. 검색어를 더 입력해 주세요."));
};
function fill(id,names){
  const list=$(id);
  if(!list.children.length)for(const name of names)list.append(new Option(name,name));
}
export function prepare(r,fields){
  fill("groupList",categories);
  fill("axisList",[...catalog.values()].map(x=>x.name));
  const {group,axis,name}=fields;
  group.setAttribute("list","groupList");axis.setAttribute("list","axisList");
  group.maxLength=axis.maxLength=80;axis.placeholder="목록 선택 또는 새 항목 입력";
  const original=classify(r);
  $("remember").checked=!!vault;
  $("remember").disabled=!vault;
  $("storageNote").textContent=!vault?disabled:"보험사와 분류만 기억합니다. 표준 항목을 비우면 원문별로 분리됩니다. 새 분류에 고객 정보를 넣지 마세요.";
  function choose(entry){
    axis.value=entry?.name||"";group.value=entry?.group||"분류 미정";
  }
  const offers=$("candidates");
  offers.replaceChildren(make("small",original.via+" · 후보"));
  for(const item of suggestions(r)){
    const btn=make("button",item.name);btn.type="button";
    btn.onclick=()=>choose(item);offers.append(btn);
  }
  const separate=make("button","원문별로 분리");
  separate.type="button";separate.onclick=()=>{axis.value="";};offers.append(separate);
  axis.oninput=()=>{
    const match=terms.get(compact(axis.value));
    if(match)group.value=match.group;
  };
  group.onchange=()=>{
    const match=terms.get(compact(axis.value));
    if(match&&match.group!==group.value.trim())axis.value="";
  };
  name.oninput=()=>{
    const next=classify({...r,name:name.value,mapping:null,label:"",group:"",company:fields.company.value});
    axis.value=catalog.get(next.axis)?.name||"";group.value=next.group;
  };
  return original;
}
export function decision(a,original,r){
  const item=terms.get(compact(a.axis));
  const custom=item?"":a.axis;
  if(custom&&(!a.group||a.group==="분류 미정"))throw Error("새 표준 항목에 사용할 보장군을 지정해 주세요.");
  const group=a.group||item?.group||"분류 미정",axis=item?.key||"";
  if(group===original.group&&axis===original.axis&&custom===(original.custom||"")&&a.name===r.name)return undefined;
  if(group==="분류 미정"&&axis)throw Error("보장군을 선택해 주세요.");
  return group==="분류 미정"?null:{group,axis,custom};
}
export async function remember(r,mapping){
  const want=$("remember").checked;
  r.mapping=mapping;r.recalled=false;
  await ready;
  if(!vault){notice(disabled);return;}
  try{
    if(!want||!mapping){
      const id=await vault.idFor(r);
      if(id)vault.forget(id);
      delete r.ruleId;
      notice("현재 행만 수정했습니다. 이 조건의 자동 적용을 해제했습니다.");
    }else{
      r.ruleId=await vault.save(r,mapping);
      notice(r.ruleId?"분류를 기억했습니다. 같은 자료 조건에서 다음 첨부부터 자동 적용됩니다.":
        "보험사·상품·원본 담보명을 확인할 수 없어 이번 화면에만 반영했습니다.");
    }
    label();void manage();
  }catch{unavailable();}
}
export function resetClassification(r,newInfo){
  if(r.mapping&&signature(r)!==signature({...r,...newInfo})){
    delete r.mapping;delete r.recalled;delete r.ruleId;
  }
}
export function clearDictionaryView(){
  $("rules").replaceChildren();$("hits").replaceChildren();$("find").value="";
  $("personal").open=false;notice("");
}
