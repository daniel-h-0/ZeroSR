const $=id=>document.getElementById(id)
let index=0,frame=0,mode=0,zoom=1,sheets=[],token=0,timer=null
const views=['a','b','ref'].map(id=>$(id).getContext('2d',{willReadFrequently:true}))
const off=document.createElement('canvas').getContext('2d',{willReadFrequently:true})
const buttons=['text','clean','diff'],sizes=['fit','zoom2','zoom4']
function paint(){
 if(!sheets.length)return
 const row=items[index],{w,h}=row,vw=Math.round(w/zoom)
 const x=frame%4*w+Math.round((w-vw)*Number($('pan').value)/100),y=Math.floor(frame/4)*h
 for(const [id,ctx] of views.entries()){
  if(ctx.canvas.width!==vw||ctx.canvas.height!==h){ctx.canvas.width=vw;ctx.canvas.height=h}
  ctx.drawImage(sheets[2*id+(mode===1?1:0)],x,y,vw,h,0,0,vw,h)
  if(mode===2){
   off.canvas.width=vw;off.canvas.height=h
   off.drawImage(sheets[2*id+1],x,y,vw,h,0,0,vw,h)
   const above=ctx.getImageData(0,0,vw,h),below=off.getImageData(0,0,vw,h).data
   for(let j=0;j<above.data.length;j++)if(j%4!==3)above.data[j]=4*Math.abs(above.data[j]-below[j])
   ctx.putImageData(above,0,0)
   if($('mark').checked&&id<2){
    ctx.strokeStyle='#ff6b9b';ctx.lineWidth=1
    for(const pos of row.points[id][frame])ctx.strokeRect(pos%w-x+frame%4*w-2.5,Math.floor(pos/w)-2.5,6,6)
   }
  }
 }
 $('cleared').hidden=mode!==2||!row.scores[0].vacated
 $('counts').textContent='Newly clear sites in this frame · '+row.counts[frame].toLocaleString('en-US')+'. Above 20 levels in the full region · '+names[0]+' '+row.points[0][frame].length+' / '+names[1]+' '+row.points[1][frame].length+'.'
 $('frame').textContent=String(frame).padStart(2,'0')+' / 23'
 $('scrub').value=frame
 for(const btn of $('chart').children)btn.setAttribute('aria-current',String(Number(btn.dataset.f)===frame))
 for(const [j,tag] of ['e540','e720'].entries()){
  const score=row.scores[j].frame_mae[frame]
  $(tag).textContent=frame<4?'Warm-up':score===null?'No text':'Error '+score.toFixed(2)
 }
 $('native').textContent=mode===2?'On vs off':mode===1?'Control':'Reference'
}
function pause(){
 clearInterval(timer);timer=null;$('play').textContent='Play';$('play').setAttribute('aria-pressed','false')
}
function jump(n){pause();frame=(n+24)%24;paint()}
function toggle(){
 if(timer!==null){pause();return}
 if(!sheets.length)return
 timer=setInterval(()=>{frame=(frame+1)%24;paint()},1000/6)
 $('play').textContent='Pause';$('play').setAttribute('aria-pressed','true')
}
function setMode(n){mode=n;buttons.forEach((id,i)=>$(id).setAttribute('aria-pressed',String(n===i)));paint()}
function setZoom(n){
 zoom=2**n;sizes.forEach((id,i)=>$(id).setAttribute('aria-pressed',String(n===i)))
 $('panbox').hidden=zoom===1;paint()
}
function describe(row){
 $('note').textContent=row.note
 $('scores').replaceChildren()
 const visible=row.scores[0].vacated>0
 for(const [key,title] of [['mae','Text error'],['jump','Frame-to-frame change'],['vacated','Newly clear sites'],['vacated_mae','Background error'],['vacated_delta','On / off difference'],['vacated_over20','Differences above 20']]){
  if(!visible&&key.startsWith('vacated'))continue
  const tr=$('scores').insertRow()
  tr.insertCell().textContent=title
  for(const score of row.scores){
   const num=score[key]
   tr.insertCell().textContent=num===null?'—':key==='vacated'||key==='vacated_over20'?num.toLocaleString('en-US'):num.toFixed(2)
  }
 }
 $('explain').textContent='Text error is mean absolute brightness error near the native strokes, out of 255. Frame-to-frame change measures how much the signed error shifts at those screen positions.'+(visible?' Newly clear sites had a stroke one frame earlier and are now more than two pixels from any stroke. On / off compares the largest RGB channel difference there. Motion decisions and scene drift can also cause differences.':'')
 $('chart').replaceChildren()
 const top=Math.max(1,...row.scores.flatMap(t=>t.frame_mae))
 for(let i=0;i<24;i++){
  const b=document.createElement('button')
  b.dataset.f=i
  const pair=row.scores.map(s=>s.frame_mae[i])
  b.title='Frame '+i+' · '+(i<4?'Warm-up':pair[0]===null?'No text':pair.map(x=>x.toFixed(2)).join(' / '))
  b.setAttribute('aria-label',b.title)
  for(const v of pair){
   const line=document.createElement('i')
   line.style.height=(v===null?0:100*v/top)+'%';b.append(line)
  }
  b.onclick=()=>jump(i);$('chart').append(b)
 }
}
async function choose(n){
 pause();const ticket=++token
 index=(n+items.length)%items.length
 const row=items[index];sheets=[]
 $('list').selectedIndex=index;$('views').setAttribute('aria-busy','true')
 $('mark').checked=false;$('pan').value=50;setMode(0);setZoom(0)
 frame=row.start;describe(row)
 try{
  const loaded=await Promise.all(row.files.map(async file=>{const img=new Image();img.src=file;await img.decode();return img}))
  if(ticket!==token)return
  sheets=loaded;paint();$('views').setAttribute('aria-busy','false')
 }catch(error){if(ticket===token)$('note').textContent='The images could not load. Open the complete offline download in a browser.'}
}
items.forEach((x,i)=>$('list').add(new Option((i+1)+' / '+items.length+'   '+x.title,String(i))))
$('prev').onclick=()=>choose(index-1);$('next').onclick=()=>choose(index+1)
$('list').onchange=()=>choose($('list').selectedIndex)
buttons.forEach((id,i)=>$(id).onclick=()=>setMode(i))
sizes.forEach((id,i)=>$(id).onclick=()=>setZoom(i))
$('scrub').oninput=()=>jump(Number($('scrub').value));$('pan').oninput=paint;$('mark').onchange=paint
$('back').onclick=()=>jump(frame-1);$('step').onclick=()=>jump(frame+1);$('play').onclick=toggle
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
document.addEventListener('keydown',e=>{
 if(e.altKey||e.ctrlKey||e.metaKey||['INPUT','SELECT'].includes(e.target.tagName))return
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();jump(frame+(e.key==='ArrowLeft'?-1:1))}
 if(e.key===' '&&e.target.tagName!=='BUTTON'){e.preventDefault();toggle()}
})
choose(0)
