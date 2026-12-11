(()=>{
'use strict';
const $=id=>document.getElementById(id);
const modal=$('animatedDrawings'),canvas=$('rigCanvas'),ctx=canvas.getContext('2d',{alpha:true});
if(!modal||!canvas||!ctx)return;
let img=null,raf=0,playing=false,last=0,elapsed=0,drag=null,showRig=true;
const names=['Head','Neck','L Shoulder','R Shoulder','L Elbow','R Elbow','L Hand','R Hand','L Hip','R Hip','L Knee','R Knee','L Foot','R Foot'];
let joints=[];
const defaults=[[.50,.12],[.50,.25],[.39,.29],[.61,.29],[.32,.43],[.68,.43],[.25,.55],[.75,.55],[.43,.55],[.57,.55],[.40,.76],[.60,.76],[.35,.94],[.65,.94]];
const links=[[0,1],[1,2],[1,3],[2,4],[4,6],[3,5],[5,7],[1,8],[1,9],[8,9],[8,10],[10,12],[9,11],[11,13]];
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function resetJoints(){joints=defaults.map(([x,y])=>({x,y}));draw()}
function sizeCanvas(){const w=Math.max(320,Math.min(900,canvas.parentElement.clientWidth-20));const h=Math.min(520,Math.max(260,Math.round(w*.62)));canvas.width=w;canvas.height=h;draw()}
function fitImage(){if(!img)return;const max=1600,s=Math.min(1,max/Math.max(img.naturalWidth,img.naturalHeight));const w=Math.round(img.naturalWidth*s),h=Math.round(img.naturalHeight*s);const c=document.createElement('canvas');c.width=w;c.height=h;c.getContext('2d').drawImage(img,0,0,w,h);const im=new Image();im.onload=()=>{img=im;draw()};im.src=c.toDataURL('image/png')}
function pose(t){
 const p=joints.map(j=>({...j}));const mode=$('rigMotion').value;const speed=+$('rigSpeed').value/100;const a=t*speed;
 const move=(i,dx,dy)=>{p[i].x+=dx;p[i].y+=dy};
 if(mode==='walk'){
  const s=Math.sin(a*2.4),c=Math.cos(a*2.4);move(8,0,.018*Math.abs(s));move(9,0,.018*Math.abs(s));move(10,-.055*s,.035*Math.max(0,s));move(11,.055*s,.035*Math.max(0,-s));move(12,-.08*s,0);move(13,.08*s,0);move(4,-.04*s,.015*c);move(5,.04*s,-.015*c);move(6,-.07*s,.01*c);move(7,.07*s,-.01*c);
 }else if(mode==='dance'){
  const s=Math.sin(a*3.2),c=Math.cos(a*3.2);move(1,.025*s,0);move(2,-.06*c,-.03);move(3,.06*c,-.03);move(4,-.10*s,-.08*Math.max(0,c));move(5,.10*s,-.08*Math.max(0,-c));move(6,-.15*s,-.12);move(7,.15*s,-.12);move(10,-.04*s,.02);move(11,.04*s,-.02);
 }else if(mode==='jump'){
  const lift=Math.max(0,Math.sin(a*1.7))*.13;move(0,0,-lift);for(const i of [1,2,3,4,5,6,7,8,9,10,11,12,13])move(i,0,-lift);
  const kick=Math.max(0,Math.sin(a*1.7));move(10,-.045*kick,-.035*kick);move(11,.045*kick,-.035*kick);move(6,-.08*kick,-.06*kick);move(7,.08*kick,-.06*kick);
 }
 return p.map(j=>({x:clamp(j.x,0,1),y:clamp(j.y,0,1)}));
}
function draw(time=0){
 const w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);
 ctx.fillStyle='#0a111c';ctx.fillRect(0,0,w,h);
 if(!img){ctx.fillStyle='#9eb1c9';ctx.font='14px system-ui';ctx.textAlign='center';ctx.fillText('Upload a drawing to start rigging',w/2,h/2);return}
 const s=Math.min((w-32)/img.width,(h-32)/img.height),iw=img.width*s,ih=img.height*s,ox=(w-iw)/2,oy=(h-ih)/2;
 ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality='high';ctx.drawImage(img,ox,oy,iw,ih);
 if(!showRig)return;
 const pts=playing?pose(time):joints;
 ctx.save();ctx.lineWidth=Math.max(2,w/260);ctx.strokeStyle='#63b5ff';ctx.fillStyle='#f4fbff';ctx.lineCap='round';ctx.lineJoin='round';
 links.forEach(([a,b])=>{ctx.beginPath();ctx.moveTo(ox+pts[a].x*iw,oy+pts[a].y*ih);ctx.lineTo(ox+pts[b].x*iw,oy+pts[b].y*ih);ctx.stroke()});
 pts.forEach((p,i)=>{const x=ox+p.x*iw,y=oy+p.y*ih,r=i===0?7:5;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();ctx.stroke();if(!playing){ctx.font='9px system-ui';ctx.fillStyle='#d8eaff';ctx.fillText(names[i],x+7,y-6);ctx.fillStyle='#f4fbff'}});
 ctx.restore();
}
function loop(ts){if(!playing)return;if(!last)last=ts;elapsed+=(ts-last)/1000;last=ts;draw(elapsed);raf=requestAnimationFrame(loop)}
function stop(){playing=false;cancelAnimationFrame(raf);raf=0;last=0;$('rigPlay').textContent='▶ Play';draw(elapsed)}
function open(){modal.classList.add('open');sizeCanvas()}
function close(){stop();modal.classList.remove('open')}
$('animatedDrawingsOpen').addEventListener('click',open);
$('rigClose').addEventListener('click',close);
modal.addEventListener('click',e=>{if(e.target===modal)close()});
$('rigUpload').addEventListener('change',e=>{const f=e.target.files&&e.target.files[0];if(!f)return;if(!f.type.startsWith('image/'))return;const url=URL.createObjectURL(f),im=new Image();im.onload=()=>{if(img&&img.src.startsWith('blob:'))URL.revokeObjectURL(img.src);img=im;resetJoints();fitImage();URL.revokeObjectURL(url)};im.src=url;e.target.value=''});
$('rigReset').addEventListener('click',resetJoints);
$('rigMotion').addEventListener('change',()=>{elapsed=0;draw()});
$('rigSpeed').addEventListener('input',()=>{if(!playing)draw(elapsed)});
$('rigShow').addEventListener('change',e=>{showRig=e.target.checked;draw(elapsed)});
$('rigPlay').addEventListener('click',()=>{if(playing){stop();return}if(!img)return;playing=true;$('rigPlay').textContent='Ⅱ Pause';last=0;raf=requestAnimationFrame(loop)});
function point(e){const r=canvas.getBoundingClientRect();return{x:(e.clientX-r.left)*canvas.width/r.width,y:(e.clientY-r.top)*canvas.height/r.height}}
function transform(){if(!img)return null;const s=Math.min((canvas.width-32)/img.width,(canvas.height-32)/img.height),iw=img.width*s,ih=img.height*s;return{iw,ih,ox:(canvas.width-iw)/2,oy:(canvas.height-ih)/2}}
canvas.addEventListener('pointerdown',e=>{if(playing||!img)return;const p=point(e),tr=transform();let best=-1,dist=20; joints.forEach((j,i)=>{const d=Math.hypot(p.x-(tr.ox+j.x*tr.iw),p.y-(tr.oy+j.y*tr.ih));if(d<dist){dist=d;best=i}});if(best>=0){drag=best;canvas.setPointerCapture(e.pointerId)}});
canvas.addEventListener('pointermove',e=>{if(drag===null)return;const p=point(e),tr=transform();joints[drag]={x:clamp((p.x-tr.ox)/tr.iw,0,1),y:clamp((p.y-tr.oy)/tr.ih,0,1)};draw()});
canvas.addEventListener('pointerup',()=>drag=null);canvas.addEventListener('pointercancel',()=>drag=null);
$('rigAddCanvas').addEventListener('click',()=>{if(!img)return;stop();draw(elapsed);const out=document.createElement('canvas');out.width=img.width;out.height=img.height;const c=out.getContext('2d');c.drawImage(img,0,0);if(showRig){const sx=img.width,sy=img.height;c.strokeStyle='#1689ed';c.fillStyle='#fff';c.lineWidth=Math.max(3,sx/300);links.forEach(([a,b])=>{c.beginPath();c.moveTo(joints[a].x*sx,joints[a].y*sy);c.lineTo(joints[b].x*sx,joints[b].y*sy);c.stroke()});joints.forEach(p=>{c.beginPath();c.arc(p.x*sx,p.y*sy,Math.max(4,sx/180),0,Math.PI*2);c.fill();c.stroke()})}window.frameStudioInsertImage?.(out.toDataURL('image/png'));close()});
window.addEventListener('resize',()=>{if(modal.classList.contains('open'))sizeCanvas()});
resetJoints();
})();