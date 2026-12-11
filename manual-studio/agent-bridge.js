(()=>{"use strict";
const API="https://frame-studio-ai-control-api.onrender.com";
const $=id=>document.getElementById(id);
let pairingCode=null,sessionToken=null,pairTimer=null,commandTimer=null,busy=false;
function status(s){const n=$("agentBridgeStatus");if(n)n.textContent=s}
function panel(){
 const host=$("agentPanel");if(!host||$("agentBridgeControls"))return;
 const box=document.createElement("section");box.id="agentBridgeControls";
 box.style.cssText="border:1px solid #536987;border-radius:10px;padding:10px;margin-top:10px;background:#0b1522";
 box.innerHTML='<b>Live editor control</b><p class="small">Pair this browser with your authenticated MCP agent. The private browser token stays in this tab.</p><div class="action-row"><button id="agentPairStart" class="primary">Start secure pairing</button><button id="agentPairStop">Disconnect</button></div><div style="font:700 24px ui-monospace,monospace;letter-spacing:5px" id="agentPairCode">------</div><div class="small" id="agentBridgeStatus">Not connected</div>';
 host.append(box);
 $("agentPairStart").onclick=startPairing;
 $("agentPairStop").onclick=disconnect;
}
async function startPairing(){
 disconnect();status("Creating a short-lived pairing code…");
 try{
  const r=await fetch(API+"/v1/editor/pairing",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
  if(!r.ok)throw new Error("Pairing service returned "+r.status);
  const d=await r.json();pairingCode=d.pairing_code;
  $("agentPairCode").textContent=pairingCode;status("Enter this code in your MCP agent using frame_studio_pair_editor. Expires in 5 minutes.");
  pairTimer=setInterval(checkPairing,1500);
 }catch(e){status("Pairing failed: "+e.message)}
}
async function checkPairing(){
 if(!pairingCode||sessionToken)return;
 try{
  const r=await fetch(API+"/v1/editor/pairing/"+pairingCode);
  if(!r.ok)throw new Error("Pairing code expired");
  const d=await r.json();
  if(d.paired&&d.session_token){sessionToken=d.session_token;clearInterval(pairTimer);pairTimer=null;status("Connected · waiting for AI commands");commandTimer=setInterval(pollCommands,700)}
 }catch(e){status(e.message);clearInterval(pairTimer);pairTimer=null}
}
async function pollCommands(){
 if(!sessionToken||busy)return;busy=true;
 try{
  const r=await fetch(API+"/v1/editor/commands",{headers:{"X-Editor-Session":sessionToken}});
  if(r.status===401){disconnect();status("Session expired. Pair again.");return}
  if(!r.ok)throw new Error("Command poll failed: "+r.status);
  const d=await r.json();
  for(const cmd of d.commands||[]){
   let result;
   try{
    if(!window.frameStudioAgent?.execute)throw new Error("Editor command bridge is unavailable");
    result=await window.frameStudioAgent.execute(cmd.action,cmd.payload||{});
   }catch(e){result={ok:false,error:e.message}}
   await fetch(API+"/v1/editor/results",{method:"POST",headers:{"Content-Type":"application/json","X-Editor-Session":sessionToken},body:JSON.stringify({id:cmd.id,action:cmd.action,...result})});
   status(result.ok===false?"Command failed: "+(result.error||"unknown error"):"Executed "+cmd.action);
  }
 }catch(e){status(e.message)}finally{busy=false}
}
function disconnect(){
 if(pairTimer)clearInterval(pairTimer);if(commandTimer)clearInterval(commandTimer);
 pairTimer=commandTimer=null;pairingCode=null;sessionToken=null;busy=false;
 if($("agentPairCode"))$("agentPairCode").textContent="------";
 if($("agentBridgeStatus"))$("agentBridgeStatus").textContent="Disconnected";
}
panel();
const oldPrompt=$("agentConnect");
if(oldPrompt)oldPrompt.addEventListener("click",()=>{
 const p=$("agentPrompt");
 if(p)p.value="Frame Studio MCP endpoint: "+API+"/mcp\nAuthenticate with X-Agent-Key using the secret stored in your MCP client. Never paste the secret into this browser or source code.\nStart secure pairing in the open editor, then call frame_studio_pair_editor with the six-digit code shown. Use frame_studio_editor_command to control the paired editor. The browser holds its private session token.";
});
window.addEventListener("beforeunload",disconnect);
})();