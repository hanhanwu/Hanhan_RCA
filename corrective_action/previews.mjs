// Capture local reports with Chrome's private DevTools pipe. No npm packages required.
import {spawn} from 'node:child_process';
import {mkdtempSync, readdirSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
const dir = new URL('./reports/', import.meta.url);
const profile = mkdtempSync(join(tmpdir(), 'rca-preview-'));
const browser = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ['--headless','--no-first-run','--disable-background-networking','--remote-debugging-pipe',
   '--user-data-dir='+profile, 'about:blank'], {stdio:['ignore','ignore','inherit','pipe','pipe']});
const waiting = new Map();
let seq=0, buffer='';
browser.stdio[4].setEncoding('utf8').on('data', chunk=>{
  buffer+=chunk;
  const messages=buffer.split('\0');
  buffer=messages.pop();
  for(const item of messages){
    const msg=JSON.parse(item);
    if(waiting.has(msg.id)){
      waiting.get(msg.id)(msg);
      waiting.delete(msg.id);
    }
  }
});
function send(method, params={}, sessionId){
  const id=++seq;
  return new Promise((resolve,reject)=>{
    waiting.set(id, msg=>msg.error ? reject(Error(msg.error.message)) : resolve(msg.result));
    browser.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0');
  });
}
try{
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  const {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
  const call=(method,params)=>send(method,params,sessionId);
  for(const file of readdirSync(dir).filter(f=>f.endsWith('.html'))){
    const url=new URL(file,dir).href;
    await call('Emulation.setDeviceMetricsOverride',{width:1240,height:600,deviceScaleFactor:1,mobile:false});
    await call('Page.navigate',{url});
    let height;
    for(let i=0;i<100 && !height;i++){
      await new Promise(resolve=>setTimeout(resolve,40));
      const {result}=await call('Runtime.evaluate',{expression:
        'location.href==='+JSON.stringify(url)+' && document.readyState==="complete" && document.querySelector("main") && document.documentElement.scrollHeight'});
      height=result.value;
    }
    if(!height) throw Error('Could not load '+file);
    const {result}=await call('Runtime.evaluate',{expression:
      '[...document.querySelectorAll("main,.scroll,.node")].some(el=>el.scrollWidth>el.clientWidth+1)'});
    if(result.value) throw Error('Overflow in '+file);
    const {data}=await call('Page.captureScreenshot',{captureBeyondViewport:true,clip:{x:0,y:0,width:1240,height,scale:1}});
    writeFileSync(new URL(file.replace('.html','.png'),dir),Buffer.from(data,'base64'));
    console.log(file,height);
  }
}finally{
  if(browser.exitCode===null){
    const exit=once(browser,'exit');
    browser.kill();
    await exit;
  }
  rmSync(profile,{recursive:true,force:true});
}
