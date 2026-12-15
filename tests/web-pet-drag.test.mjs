import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";

const html = readFileSync(new URL("../docs/index.html", import.meta.url), "utf8");
const source = html.match(/function hitPet\(mx, my\) \{[\s\S]*?(?=\/\/ Build Roster \+ Hero Sprite Preview)/)[0];

function suite(source, check) {
  function fixture(){
    const handlers={}, docHandlers={}, opts={};
    let time=0;
    const p={x:100,y:200,vx:0,vy:0,climbing:1,climbWallX:100,climbTargetCard:{}};
    const win={addEventListener(n,f,o){handlers[n]=f;opts[n]=o}};
    const doc={body:{style:{}},hidden:false,addEventListener(n,f){docHandlers[n]=f}};
    const run=new Function("window","document","performance","pets","canvas","stagePoint",`let dragPet=null, dragTouch=null, lastMX=0,lastMY=0,lastDragTime=0,dragOffsetX=0,dragOffsetY=0,mouseX=0,petSize=84;\n${source}\nreturn {active:()=>dragPet, touch:()=>dragTouch, endPetDrag};`);
    const state=run(win,doc,{now:()=>time},[p],{width:390,height:700},e=>({x:e.clientX-10,y:e.clientY-20}));
    const normal={closest:()=>null}, interactive={closest:()=>({})};
    const t=(id,x,y)=>({identifier:id,clientX:x+10,clientY:y+20});
    function event(n,touches,changed,target=normal,cancelable=true){const e={touches,changedTouches:changed,target,cancelable,prevented:false,preventDefault(){this.prevented=true}};handlers[n](e);return e}
    function mouse(n,x,y,extra={}){const e={clientX:x+10,clientY:y+20,target:normal,button:0,buttons:1,prevented:false,preventDefault(){this.prevented=true},...extra};handlers[n](e);return e}
    return {p,handlers,doc,docHandlers,opts,state,t,event,mouse,normal,interactive,advance(ms){time+=ms}};
  }
  let f=fixture(), t=f.t(7,120,225);check(f.opts.touchstart.passive===false&&f.opts.touchmove.passive===false,"non-passive touch handlers");
  check(f.event("touchstart",[t],[t]).prevented&&f.state.active()===f.p,"touch grabs pet");
  check(f.p.climbing===0&&f.p.vx===0,"climb cleared on grab");
  f.advance(20);let m=f.t(7,160,255);check(f.event("touchmove",[m],[m]).prevented&&f.p.x===140&&f.p.y===230,"touch drag preserves finger offset");
  check(f.event("touchend",[],[m]).prevented&&f.state.active()===null&&f.p.vx===520&&f.p.vy===480,"touch toss bounded");
  f=fixture();t=f.t(2,5,5);check(!f.event("touchstart",[t],[t]).prevented&&!f.event("touchmove",[t],[t]).prevented,"normal scrolling unaffected");
  t=f.t(2,120,225);check(!f.event("touchstart",[t],[t],f.interactive).prevented&&!f.state.active(),"underlying controls protected");
  check(!f.event("touchstart",[t],[t],f.normal,false).prevented&&!f.state.active(),"uncancelable start ignored");
  f.event("touchstart",[t],[t]);f.advance(20);m=f.t(2,999,999);f.event("touchmove",[m],[m]);check(f.p.x===306&&f.p.y===613,"viewport clamps");
  f.advance(150);f.event("touchend",[],[m]);check(f.p.vx===0&&f.p.vy===0,"stationary release drops");
  f=fixture();t=f.t(4,120,225);f.event("touchstart",[t],[t]);m=f.t(4,180,280);f.advance(20);f.event("touchmove",[m],[m]);f.event("touchcancel",[],[m]);check(!f.state.active()&&f.p.vx===0&&f.p.vy===0,"cancel clears fling");
  f=fixture();t=f.t(4,120,225);f.event("touchstart",[t],[t]);const second=f.t(5,220,220);check(!f.event("touchstart",[t,second],[second]).prevented&&!f.state.active(),"second finger cancels drag");
  f=fixture();check(f.mouse("mousedown",120,225).prevented,"mouse starts drag");f.advance(20);f.mouse("mousemove",160,255);f.mouse("mouseup",160,255);check(!f.state.active()&&f.p.vx===520,"mouse toss preserved");
  f=fixture();check(!f.mouse("mousedown",120,225,{button:2}).prevented&&!f.state.active(),"right click ignored");f.mouse("mousedown",120,225);f.handlers.blur();check(!f.state.active(),"blur releases");
  f=fixture();t=f.t(1,120,225);f.event("touchstart",[t],[t]);f.doc.hidden=true;f.docHandlers.visibilitychange();check(!f.state.active(),"hidden page releases");
  f=fixture();t=f.t(1,120,225);f.event("touchstart",[t],[t]);f.event("touchend",[],[f.t(9,120,225)]);check(f.state.active()===f.p,"unrelated touch ignored");f.state.endPetDrag(true);check(f.state.touch()===null,"reset clears touch identifier");
}

test("pet touch and mouse gesture regression", () => {
  suite(source, (ok, label) => assert.ok(ok, label));
});
