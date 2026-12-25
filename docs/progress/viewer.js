const $=id=>document.getElementById(id), buttons=[...document.querySelectorAll('#meta + .mode button')],list=$('list'),slider=$('split'),stage=$('stage');

// Each page sets versions, digits, scenes and crops. Three crops in a row belong to one scene.
const rows=scenes.map(([place,head,info=place],i)=>({name:place+' · '+head,head,info,sequence:crops.slice(3*i,3*i+3)}));
let view=0,grab=false;
rows.forEach((r,i)=>list.add(new Option((i+1)+' / '+rows.length+'   '+r.name,i)));
function show(k){
 view=k;buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===k)));
 stage.classList.toggle('single',k!==0);stage.classList.toggle('changed',k===4);
 $('gt').hidden=k!==3;$('a').hidden=k===2||k===3;$('b').hidden=k===1||k===3;
 stage.style.setProperty('--at',(k===1?100:slider.value)+'%');
}
function inspect(f,labels){
 const [x,y]=f.point;
 const l=Math.max(0,Math.min(144,x-24)), t=Math.max(0,Math.min(72,y-12));
 stage.style.setProperty('--l',(-100*l/48)+'%');
 stage.style.setProperty('--t',(-100*t/24)+'%');
 stage.style.setProperty('--u',(100*(x-l)/48)+'%');
 stage.style.setProperty('--v',(100*(y-t)/24)+'%');
 const values=document.createElement('div');
 labels.forEach((label,k)=>{
  const value=document.createElement('span'), tag=document.createElement('strong');
  tag.textContent=label;
  value.append(tag,f.rgb[k].join(' '));values.append(value);
 });
 $('readout').replaceChildren('RGB at ('+(f.x+x)+', '+(f.y+y)+')',values);
}
if($('zoom'))$('zoom').onclick=()=>{
 const zoomed=stage.classList.toggle('zoom');
 $('zoom').setAttribute('aria-pressed',String(zoomed));
 $('readout').hidden=!zoomed;
};
function frame(r,j){
 const f=r.sequence[j];$('meta').textContent=r.info+' · frame '+f.frame+(f.point?'':' · ('+f.x+', '+f.y+')');
 [...$('frames').children].forEach((button,k)=>button.setAttribute('aria-pressed',String(k===j)));
 const labels=[...versions,'Reference'];
 if(f.point)inspect(f,labels);
 $('left').textContent=labels[0];$('right').textContent=labels[1];
 ['a','b','gt'].forEach((id,k)=>{$(id).src=f.files[k];$(id).alt=r.name+' · '+labels[k]+', frame '+f.frame});
 $('scores').replaceChildren(...labels.slice(0,2).map((x,k)=>{let s=document.createElement('span');s.textContent=x+'  ·  '+f.mae[k].toFixed(digits);return s}));
 const delta=f.mae[1]-f.mae[0];
 $('caption').textContent=Math.abs(delta)<.00005 ? 'The two mean errors agree to four decimal places.' :
   'Mean RGB error '+(delta<0?'fell':'rose')+' by '+Math.abs(delta).toFixed(4)+' levels in this crop.';
}
function load(i){
 list.selectedIndex=(i+rows.length)%rows.length;const r=rows[list.selectedIndex];
 $('title').textContent=r.head;
 $('frames').replaceChildren(...r.sequence.map((f,j)=>{let b=document.createElement('button');b.textContent='Frame '+f.frame;b.onclick=()=>frame(r,j);return b}));
 frame(r,1);
 slider.value=i===0?slider.defaultValue:50;show(0);
}
buttons.forEach((b,i)=>b.onclick=()=>show(i));slider.oninput=()=>show(0);
list.onchange=()=>load(list.selectedIndex);$('prev').onclick=()=>load(list.selectedIndex-1);$('next').onclick=()=>load(list.selectedIndex+1);
function drag(e){let box=stage.getBoundingClientRect();slider.value=100*(e.clientX-box.left)/box.width;show(0)}
stage.onpointerdown=e=>{if(view===0){grab=true;stage.setPointerCapture(e.pointerId);drag(e)}};
stage.onpointermove=e=>{if(grab)drag(e)};stage.onlostpointercapture=()=>{grab=false};load(0)
