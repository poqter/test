// No URL, cloud service or remote language model is used by this worker.
let readLine;
async function openModels(payload){
 const parts=await Promise.all(payload.map(async data=>{
  const compressed=Uint8Array.from(atob(data),ch=>ch.charCodeAt(0));
  return new Uint8Array(await new Response(new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
 }));
 const tess=await TesseractCore({wasmBinary:parts[0],printErr:()=>{},print:()=>{}});
 readLine=HWContract.reader(tess,parts[1],parts[2]);
}
self.onmessage=async({data})=>{
 try{
  if(data.models){await openModels(data.models);self.postMessage({ready:true});return}
  let image;
  try{image=await createImageBitmap(data.file)}
  catch{throw Error('이미지를 열 수 없습니다. 파일 형식을 확인해 주세요.')}
  const {width:w,height:h}=image;
  if(w*h>38500000||w>16000||h>16000){image.close();throw Error('이미지가 너무 큽니다. 고객 정보 창만 캡처해 주세요.')}
  const canvas=new OffscreenCanvas(w,h),ctx=canvas.getContext('2d',{willReadFrequently:true});
  ctx.fillStyle='white';ctx.fillRect(0,0,w,h);ctx.drawImage(image,0,0);image.close();
  const pixels=ctx.getImageData(0,0,w,h).data;canvas.width=1;canvas.height=1;
  if(data.pick){
   const d=HWContract.locate(pixels,w,h);
   const found=HWContract.phone.scan(d,data.base,readLine,data.pick);
   self.postMessage({found,hint:HWContract.phone.relative(d,data.pick)});return;
  }
  const result=HWContract.extract(pixels,w,h,readLine,data.hint);
  self.postMessage({result});
 }catch(err){self.postMessage({error:data.models?'인식 자료를 불러오지 못했습니다. 최신 Edge 또는 Chrome에서 다시 열어 주세요.':(/[가-힣]/.test(err.message)?err.message:'화면 구조를 읽지 못했습니다. 원본 이미지를 확인하세요.')})}
};
