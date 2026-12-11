// Treat the number as a ceiling, not a required allocation. Touch-only and
// lower-capacity devices keep the original sequential path.
export function pdfPageConcurrency({mobile=false, finePointer=false, cores=0, memory}={}) {
  if(mobile||!finePointer||cores<4||(memory!==undefined&&memory<4))return 1;
  return cores>=6?4:2;
}

// Each lane handles one render/OCR at a time. Only finished text and hashes
// wait in the buffer, never page canvases. Commit in the original order.
export async function readPagesInOrder(pages, lanes, active, read, commit, settled) {
  const ready=new Map();
  let next=0,committed=0,failedCommit=false,error;
  async function run(lane){
    while(active()&&!failedCommit&&next<pages.length){
      const index=next++;
      let outcome;
      try{outcome={value:await read(pages[index],lane)};}
      catch{outcome={failed:true};}
      if(!active()||failedCommit)return;
      settled?.(pages[index],outcome);
      ready.set(index,outcome);
      while(active()&&ready.has(committed)){
        try{commit(pages[committed],ready.get(committed));}
        catch(cause){error=cause;failedCommit=true;return;}
        ready.delete(committed++);
      }
    }
  }
  // Wait for all started work before the caller destroys its shared PDF.
  await Promise.all(lanes.map(run));
  if(failedCommit)throw error;
}
