// Same synchronous, DOM-free pixel/reader interface on desktop and in the WORKSPACE worker.
// All evidence, including the cache, belongs to exactly one invocation.
((H) => {
  'use strict';
  const locate = H.locate, extract = H.extract;
  const compact = t => t.replace(/\s/g, '');
  const segment = (c,l,r) => H.segment(c,l/c.s,r/c.s);
  const agree = (a,b,min=80) => a.t && a.t===b.t && Math.min(a.q,b.q)>=min;
  const plain = ({t,q}) => ({t:compact(t),q});

  // The original locator measures the blue band and column dividers. A vertically
  // resized window needs independent Y calibration. Require three actual long rules
  // before moving the header. Never move the contract rows or phone search manually.
  function alignHeader(d) {
    const y0=d.ys[0], x0=d.xs[0], x1=d.xs.at(-1);
    const pitch=(d.ys.at(-1)-y0)/(d.ys.length-1), sy=pitch/26;
    const rules=[];
    for(let y=Math.max(0,Math.floor(y0-7.4*pitch));y<y0-1.6*pitch;y++){
      let ink=0;
      for(let x=x0;x<x1;x+=4)if(d.gray[y*d.w+x]<224)ink++;
      if(ink>(x1-x0)*.17)rules.push(y);
    }
    if(rules.length>pitch*1.6)return;
    const anchors=[];
    for(const a of rules){
      if(Math.abs(y0-a-162*sy)>pitch*.85)continue;
      for(const b of rules){
        const v=(b-a)/108;
        if(Math.abs(v-sy)>.075*sy)continue;
        if([1,2].every(j=>rules.some(y=>Math.abs(y-a-j*36*v)<=2*v))){
          anchors.push({a,v,error:Math.abs(v-sy)+Math.abs(a+162*v-y0)/162});
        }
      }
    }
    const best=anchors.sort((a,b)=>a.error-b.error)[0];
    if(!best)return;
    const shift=best.a+18*best.v-(y0-144*d.s);
    if(Math.abs(shift)<3*d.s&&Math.abs(best.v-d.s)<.07*d.s)return;
    for(const box of Object.values(d.header)){
      for(const j of [1,3])box[j]=Math.round(best.a+(162+(box[j]-y0)/d.s)*best.v);
    }
  }

  // Capture the boxes already found by the pinned reader, without scanning the canvas twice.
  let observe;
  H.locate=(...args)=>{
    const d=locate(...args);
    alignHeader(d);
    if(observe)observe(d);
    return d;
  };

  function pixelReader(read) {
    const cache=new Map(), known=new WeakMap();
    return (c,...args)=>{
      if(!c.box||c.blank)return read(c,...args);
      let match=known.get(c);
      if(!match){
        const key=[c.w,c.h,c.l,c.r,c.u,c.v].join();
        match=cache.get(key);
        if(!match || !c.a.every((p,i)=>p===match.pixels[i])){
          match={pixels:c.a,results:new Map()};
          if(cache.size<160)cache.set(key,match);
        }
        known.set(c,match);
      }
      const opts=JSON.stringify(args);
      if(!match.results.has(opts))match.results.set(opts,read(c,...args));
      return match.results.get(opts);
    };
  }

  // Compare syllables by initial, vowel and final. No name list and no substitution
  // of a customer or contractor name for another person's independently read name.
  function similar(a,b) {
    if(a.length!==b.length || a===b)return false;
    const parts=x=>[Math.floor(x/588),Math.floor(x/28)%21,x%28];
    let diff=0;
    for(let i=0;i<a.length;i++){
      if(a[i]===b[i])continue;
      if(!/[가-힣]/.test(a[i])||!/[가-힣]/.test(b[i]))return false;
      const x=parts(a.charCodeAt(i)-44032),y=parts(b.charCodeAt(i)-44032);
      diff+=x.filter((v,j)=>v!==y[j]).length;
    }
    return diff===1;
  }

  function nameEvidence(cell,read) {
    const {c,votes}=cell;
    const valid=v=>H.valid('B',v.t);
    const stable=votes.length>=2&&valid(votes[0])&&votes.every(v=>v.t===votes[0].t);
    if(stable&&c.v-c.u+1>=11&&Math.max(...votes.map(v=>v.q))>=88)return;
    const extra=[3.5,4].map(z=>plain(read(c,'kor',z,1)));
    if(!stable||c.v-c.u+1<11||!agree(...extra)||extra[0].t!==votes[0].t)extra.push(plain(read(c,'kor',5,1)),plain(read(c,'kor',6,1)));
    const all=[...votes,...extra].filter(valid);
    const candidates=[...new Set(all.map(v=>v.t))].map(t=>({
      t,base:votes.filter(v=>v.t===t).length,
      fine:extra.filter(v=>v.t===t&&v.q>=78).length,
      q:Math.max(...all.filter(v=>v.t===t).map(v=>v.q))
    }));
    return candidates.sort((a,b)=>b.fine-a.fine||b.base-a.base||b.q-a.q);
  }

  // Compare ink, not filenames or masked identifiers. Never use a pixel
  // distance alone as proof of a name or a product.
  function inkDistance(a,b) {
    const w=a.r-a.l+1,h=a.v-a.u+1;
    if(w!==b.r-b.l+1||h!==b.v-b.u+1)return 1;
    let sum=0;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const ink=(z)=>Math.max(0,220-z.a[(z.u+y)*z.w+x+z.l]);
      sum+=Math.abs(ink(a)-ink(b));
    }
    return sum/(w*h*220);
  }

  function refineName(row,j,cell,read,client,reference) {
    const current=row.values[j], options=nameEvidence(cell,read);
    if(row.warnings[j]==='화면 상단 고객과 계약자가 다름'&&H.valid('B',current))delete row.warnings[j];
    if(!options){
      if(cell.votes.every(v=>v.t===current)&&cell.votes.length>=2&&H.valid('B',current))return;
      row.warnings[j]='이름 확인';return;
    }
    const same=options.find(v=>v.t===client);
    if(same&&same.base>=2&&client===current&&same.q>=85){
      delete row.warnings[j];return;
    }
    if(same&&same.fine>=2&&same.q>=86&&similar(current,client)&&inkDistance(cell.c,reference)<.021){
      row.values[j]=same.t;delete row.warnings[j];return;
    }
    const [best,other]=options;
    if(!best)return;
    const local=best.fine>=3&&best.q>=87&&(!other||best.fine>other.fine);
    const confirmed=client===best.t&&best.fine>=2&&best.base>=1&&best.q>=87&&inkDistance(cell.c,reference)<.1;
    if(best.t!==current&&similar(current,best.t)&&
       ((local&&best.base>=1)||confirmed||(best.fine===4&&best.q>=89))){
      row.values[j]=best.t;
    }
    if(best.t===row.values[j]&&(local||confirmed||!other&&best.base>=2&&best.q>=85)){
      delete row.warnings[j];
    }else if(other||best.base<2)row.warnings[j]='이름 판독 차이';
  }

  function runs(c) {
    const out=[];
    for(let x=c.l;x<=c.r;x++){
      let u=c.h,v=-1;
      for(let y=0;y<c.h;y++)if(c.a[y*c.w+x]<156){u=Math.min(u,y);v=y}
      if(v<0)continue;
      if(!out.length||out.at(-1).r!==x-1)out.push({l:x,u,v});
      const g=out.at(-1);
      g.r=x;g.u=Math.min(g.u,u);g.v=Math.max(g.v,v);
    }
    return out;
  }

  function maskedPolicy(row,c,read) {
    const mask=H.marks(c);
    if(!mask.n)return;
    const left=segment(c,0,mask.start-1);
    const [a,b]=[read(left,'eng',4,0,'0123456789'),read(left,'eng',3,1,'0123456789')].map(plain);
    const digits=agree(a,b,65)&&/^\d+$/.test(a.t)?a.t:'';
    row.values[15]=digits+'*'.repeat(mask.n);
    row.warnings[15]=[row.warnings[15]?.includes('표 아래쪽')?row.warnings[15]:'','일부 가려진 증권번호'].filter(Boolean).join(' · ');
  }

  function headerDetails(row,k,c,read) {
    const j=k==='C'?2:3;
    if(row.warnings[j]?.includes('가렸'))return;
    if(!row.warnings[j]&&!(k==='D'&&parseInt(row.values[j],10)>130))return;
    const choices=[3.5,4,5].map(z=>{
      const {t,q}=plain(read(c,'kor',z,1));
      const value=k==='C'?t.replace(/[[({]([음양])[\])}]$/,'($1)'):t.replace(/^(\d{1,3})\/([남여])$/,'$1 / $2');
      return {t:value,q};
    }).filter(v=>H.valid(k,v.t)&&v.q>=78&&(k!=='D'||parseInt(v.t,10)<=130));
    const candidate=choices.find(v=>choices.filter(o=>v.t===o.t).length>=2);
    if(candidate&&(!H.valid(k,row.values[j])||candidate.t===row.values[j]||k==='D'&&parseInt(row.values[j],10)>130)){
      row.values[j]=candidate.t;delete row.warnings[j];
    }
  }

  // Very small unmasked address text can lose a stroke during sharpening.
  // Require unanimity on native grayscale and unchanged digits/punctuation.
  function smallText(out,cell,read){
    const {c}=cell,original=out.rows[0]?.values[5];
    if(!original||!c||c.s>.82||c.v-c.u+1>11||/[*…]/.test(original)||H.marks(c).n)return;
    const a=read(c,'kor',5.5,1);
    if(a.t===original||!similar(original,a.t))return;
    const more=[6,3.8,4.2].map(z=>read(c,'kor',z,1));
    if(more.every(b=>agree(a,b,84)))for(const row of out.rows)row.values[5]=a.t;
    else for(const row of out.rows)row.warnings[5]||='작은 글자 판독 차이';
  }

  const paired = t => t.replace(/[{[]/g,'(').replace(/[}\]]/g,')');
  function balanced(t){
    let depth=0;
    for(const ch of t){
      if(ch==='(')depth++;
      if(ch===')'&&--depth<0)return false;
    }
    return depth===0;
  }

  // A word boundary is accepted only if the English span and the mixed full
  // line independently agree. Read digits and versions in their own brackets.
  function mixedProduct(c,parts,whole,read) {
    const gaps=parts.slice(1).map((g,i)=>[parts[i].r+1,g.l])
      .filter(([l,r])=>r-l>=3*c.s&&l-c.l>=12*c.s&&c.r-r>=12*c.s);
    for(const [l,r] of gaps.reverse().slice(0,3)){
      const left=segment(c,0,(l+r)/2);
      const a=read(left,'eng',3,1),b=read(left,'eng',4,1);
      if(!agree(a,b,82)||!/^[A-Za-z][A-Za-z0-9 -]+$/.test(a.t))continue;
      const head=compact(a.t);
      const mixed=whole.mixed.filter(v=>compact(v.t).startsWith(head));
      if(!mixed.length||!whole.en.some(v=>compact(v.t).startsWith(head)))continue;
      const right=segment(c,(l+r)/2,c.w);
      const suffix=[read(right,'kor',4,0),read(right,'kor',3,1),read(right,'kor',4,1)].map(plain);
      const v=suffix.find(v=>/^[가-힣]{2,}(?:\([가-힣]+\))*$/.test(v.t)&&
        suffix.filter(o=>agree(v,o,80)).length>=2&&mixed.some(o=>compact(o.t)===head+v.t));
      const brand=mixed.map(v=>v.t.match(/^[A-Za-z][A-Za-z0-9 -]*/)?.[0]?.trim()).find(t=>t&&compact(t)===head)||a.t;
      if(v)return brand+' '+v.t;
      const group=latinGroup(c,parts,whole,read,r);
      if(!group)continue;
      const front=segment(c,(l+r)/2,group.l),end=segment(c,group.r,c.w);
      const korean=z=>[3,4,3.5].map(scale=>{
        const v=plain(read(z,'kor',scale,1));
        return {...v,t:paired(v.t)};
      });
      const first=korean(front),last=end.blank?[]:korean(end);
      if(!agree(first[0],first[1],82)||!/^[가-힣]+$/.test(first[0].t))continue;
      const tail=last.find(v=>/^\([가-힣]+\)$/.test(v.t)&&last.filter(o=>agree(v,o,76)).length>=2);
      if(!end.blank&&!tail)continue;
      if(mixed.some(v=>compact(v.t).startsWith(head+first[0].t)&&compact(v.t).endsWith(tail?.t||'')))
        return brand+' '+first[0].t+group.text+(tail?.t||'');
    }
  }

  function latinGroup(c,parts,whole,read,start) {
    const h=c.v-c.u+1;
    const narrow=parts.filter(g=>g.l>start&&g.r-g.l+1<=.32*h&&g.v-g.u+1>=.87*h);
    // The opening bracket may touch the first letter after resampling.
    // Only split on a measured gap and require the exact same bracketed code
    // in both English line reads and both independent crops.
    const code=compact(whole.en[0].t).match(/\([A-Za-z]\d{1,3}\)$/)?.[0];
    if(code&&compact(whole.en[1].t).endsWith(code)){
      for(const p of parts.slice(-code.length-1)){
        const width=(c.r-p.l+1)/h;
        if(width<1.1||width>code.length*.8||p.v-p.u+1<h*.85)continue;
        const z=segment(c,p.l-1,c.w);
        const a=plain(read(z,'eng',3,1)),b=plain(read(z,'eng',4,1));
        if(agree(a,b,75)&&a.t===code)return {l:p.l-1,r:c.r+1,text:code};
      }
    }
    for(let i=1;i<narrow.length&&i<7;i++){
      const l=narrow[i-1].l-1,r=narrow[i].r+2;
      if(r-l<1.1*h||r-l>8*h)continue;
      const z=segment(c,l,r);
      const a=plain(read(z,'eng',3,1)),b=plain(read(z,'eng',4,1));
      if(!agree(a,b,75)||!/^\([a-zA-Z][a-zA-Z0-9.-]*\)$/.test(a.t))continue;
      if(whole.en.some(v=>compact(v.t).includes(a.t)))return {l,r,text:a.t};
    }
  }

  // A short Latin suffix can touch the preceding Korean syllable. Require an
  // independent read on each side and preserve a narrow final capital only
  // when it is supported by the unrestricted English read of the full line.
  function acronym(c,parts,t,whole,read) {
    const last=parts.at(-1),prev=parts.at(-2);
    const height=last.v-last.u+1;
    const split=Math.round(prev.r-.72*height);
    const right=segment(c,split,c.w),left=segment(c,0,split);
    const a=plain(read(right,'eng',3,1)),b=plain(read(right,'kor+eng',4,1));
    if(!agree(a,b,80)||!/^[A-Z][A-Za-z]$/.test(a.t))return;
    const head=[4,3.5,5].map(z=>plain(read(left,'kor',z,1)));
    const k=head.find(v=>head.filter(o=>agree(o,v,85)).length>=2&&t.startsWith(v.t)&&t.length<=v.t.length+2);
    if(!k)return;
    const observed=whole.en.map(v=>compact(v.t));
    if(a.t.endsWith('l')&&!observed.some(v=>v.endsWith(a.t[0]+'I')))
      observed.push(compact(read(c,'eng',4,3).t),compact(read(c,'eng',5,0).t));
    if(observed.every(v=>v.endsWith(a.t))&&/[A-Z]$/.test(a.t))return k.t+a.t;
    const caps=[3,4,5,3.5].map(z=>read(right,'eng',z,1,'ABCDEFGHIJKLMNOPQRSTUVWXYZ').t);
    const suffix=caps.find(v=>/^[A-Z]{2}$/.test(v)&&v===a.t.replace(/l$/,'I')&&
      caps.filter(o=>o===v).length>=2&&observed.some(o=>o.endsWith(v)));
    if(suffix)return k.t+suffix;
  }

  function refineProduct(row,cell,read) {
    const {c,votes}=cell,original=row.values[6],parts=runs(c);
    if(!original||parts.length<2)return;
    const flag=why=>{row.warnings[6]=why};
    if(/[.…]{1,3}$/.test(original)||row.warnings[6]?.includes('잘림')){
      flag('화면에 상품명 일부만 표시됨');return;
    }
    const last=parts.at(-1),prev=parts.at(-2),height=c.v-c.u+1;
    const tail=last.r-last.l+1<=.23*height&&last.v-last.u+1>.62*height&&
        prev.r-prev.l+1>.44*height&&Math.abs(last.v-prev.v)<=.15*height&&
        Math.abs(last.u-prev.u)<=.22*height&&!original.endsWith(')');
    const conflict=votes.some(v=>v.t!==votes[0].t);
    const possible=tail||/[a-zA-Z\d]/.test(original)||votes.some(v=>/^[^\s]*\d{2,}[가-힣]/.test(v.t));
    if(!possible&&!conflict&&!row.warnings[6]&&balanced(original)&&!/[{}[\]]/.test(original))return;
    const set=votes.map(v=>paired(v.t));
    if(new Set(set).size===1&&balanced(set[0])&&/[{}[\]]/.test(original)&&votes.some(v=>v.t===set[0])){
      row.values[6]=set[0];
    }
    if(possible){
      const whole={};
      for(const [k,lang] of [['mixed','kor+eng'],['en','eng']])
        whole[k]=[read(c,lang,3,1),read(c,lang,4,0)];
      if(whole.mixed.every(v=>v.t===original)&&whole.en.every(v=>v.t.startsWith(original.split(' ')[0]+' '))){
        if(row.warnings[6]==='영문과 한글 상품명 대조')delete row.warnings[6];
        return;
      }
      let candidate;
      if(/^\d|^[a-zA-Z]/.test(original)||whole.mixed.some(v=>/^[a-zA-Z]{2,}/.test(v.t)))
        candidate=mixedProduct(c,parts,whole,read);
      if(!candidate&&tail)candidate=acronym(c,parts,original,whole,read);
      if(!candidate&&/\([/\d]\d+\)$/.test(original)){
        const group=latinGroup(c,parts,whole,read,c.l);
        if(group&&c.r<group.r&&whole.en.every(v=>compact(v.t).endsWith(group.text))&&
           group.text.slice(2).match(/^\d+\)$/)&&original.endsWith(group.text.slice(2)))
          candidate=original.replace(/\([/\d]\d+\)$/,group.text);
      }
      if(candidate){
        row.values[6]=candidate;delete row.warnings[6];return;
      }
      const version=row.values[6].match(/\d+(?:\.\d+)+$/)?.[0];
      if(version&&new Set(set).size===1&&whole.en.some(v=>compact(v.t).endsWith(version)))return;
      if(whole.en.some(v=>/\([a-zA-Z][a-zA-Z\d.]*\)/.test(v.t))||tail&&conflict||
         /^\d{2,}[가-힣]/.test(original)||!balanced(original))flag('상품명 영문·숫자 확인');
    }
    // Different passes can disagree on opposite brackets. Both sides must
    // actually occur in reads of the same otherwise identical text.
    const forms=new Set(set);
    const complete=[...forms].filter(t=>balanced(t)&&votes.filter(v=>paired(v.t)===t).length>=2&&
      votes.some(v=>paired(v.t)===t&&v.t.includes('('))&&votes.some(v=>paired(v.t)===t&&v.t.includes(')')));
    if(complete.length===1&&/[{}[\]]/.test(row.values[6]))row.values[6]=complete[0];
    if(!balanced(row.values[6])||/[{}[\]]/.test(row.values[6]))flag('상품명 괄호 확인');
    if(conflict&&new Set(set).size>1){
      const extra=plain(read(c,'kor',3.6,1));
      if(!votes.some(v=>agree(v,extra,82)&&paired(v.t)===compact(row.values[6])))flag('상품명 판독 차이');
    }
  }

  // For a disputed Korean word after a parenthesized label, ask for two
  // independent reads of the word itself. A second row is corroboration only.
  function productCheck(rows,grid,cells,read) {
    for(const [i,row] of rows.entries()){
      if(row.warnings[6]!=='상품명 판독 차이')continue;
      const t=row.values[6],prefix=t.match(/^\([가-힣]\)(?=[가-힣]+$)/)?.[0];
      if(!prefix)continue;
      const c=cells.get(grid.records[i].G).c;
      const peers=rows.filter((r,j)=>j!==i&&!r.warnings[6]&&r.values[6].startsWith(prefix)&&
        r.values[6].length===t.length&&[...t].filter((ch,k)=>ch!==r.values[6][k]).length===1&&
        inkDistance(c,cells.get(grid.records[j].G).c)<.075);
      if(!peers.length||new Set(peers.map(p=>p.values[6])).size!==1)continue;
      const parts=runs(c),end=parts.find(g=>g.l-c.l>1.1*(c.v-c.u+1)&&g.r-g.l<.35*(c.v-c.u+1));
      if(!end||end.r-c.l>2.2*(c.v-c.u+1))continue;
      const word=segment(c,end.r+2,c.w),a=plain(read(word,'kor',5,1)),b=plain(read(word,'kor',5.5,1));
      if(agree(a,b,68)&&prefix+a.t===peers[0].values[6]){
        row.values[6]=prefix+a.t;delete row.warnings[6];
      }
    }
  }

  // A small header may consistently lose a stroke in grayscale. When the
  // table disagrees, require the *header* to yield the alternative under
  // two thresholds/scales and word segmentation. Never infer identity from
  // the two roles alone. This reference is used only to check local readings.
  function headerReference(client,grid,cells,read){
    const {c,votes}=client;
    if(!c)return;
    const opts=nameEvidence(client,read);
    let value;
    if(opts?.[0]?.fine>=3||opts?.[0]?.base>=2&&opts[0].fine>=2)value=opts[0].t;
    else if(!opts&&votes.length>=2&&agree(votes[0],votes[1],77))value=votes[0].t;
    if(c.v-c.u+1>11&&value)return value;
    const [b,e]=['B','E'].map(k=>cells.get(grid.records[0][k]));
    if(!b.c||!e.c)return value;
    const trusted=v=>v.votes.length>=2&&agree(v.votes[0],v.votes[1],80);
    if(!trusted(b)||!trusted(e)||b.votes[0].t!==e.votes[0].t)return value;
    const t=b.votes[0].t;
    if(t===value||!H.valid('B',t)||Math.min(inkDistance(c,b.c),inkDistance(c,e.c))>.1)return value;
    if(value&&!similar(t,value))return value;
    const x=plain(read(c,'kor',3,4)),y=plain(read(c,'kor',5,4));
    if(!agree(x,y,78)||x.t!==t)return value;
    if(!value&&votes.filter(v=>v.t===t).length>=2)return x.t;
    const word=plain(read(c,'kor',3.5,3,'',13));
    return agree(x,word,75)?x.t:value;
  }

  H.extract=(px,w,h,reader,hint)=>{
    const read=pixelReader(reader),cells=new Map();
    let grid;
    observe=d=>{
      grid=d;
      for(const line of [d.header,...d.records])for(const [key,box] of Object.entries(line)){
        if(['client','B','E','G','P','C','D','F'].includes(key))cells.set(box,{key,votes:[]});
      }
    };
    const record=(c,...args)=>{
      const slot=cells.get(c.box);
      const result=read(c,...args);
      if(slot&&c.w===c.box[2]-c.box[0]){
        slot.c=c;
        slot.votes.push(plain(result));
      }
      return result;
    };
    let out;
    try{out=extract(px,w,h,record,hint)}finally{observe=null}
    const header=k=>cells.get(grid.header[k]);
    const client=header('client');
    const customer=headerReference(client,grid,cells,read);
    for(const [i,row] of out.rows.entries()){
      const get=k=>cells.get(grid.records[i][k]);
      for(const [k,j] of [['B',1],['E',4]])if(get(k).c)refineName(row,j,get(k),read,customer,client.c);
      if(get('P').c)maskedPolicy(row,get('P').c,read);
      if(get('G').c)refineProduct(row,get('G'),read);
      for(const k of ['C','D'])if(header(k).c)headerDetails(row,k,header(k).c,read);
    }
    smallText(out,header('F'),read);
    productCheck(out.rows,grid,cells,read);
    return out;
  };
})(globalThis.HWContract);
