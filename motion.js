/* Visual-only interactions. No model, statistics, or data changes. */
(() => {
  "use strict";
  function dailyMotionMode(now=Date.now()) {
    const day=Math.floor((now+8*3600000)/86400000);
    const first=Math.floor(Date.UTC(2026,11,23)/86400000);
    return ["scale","fade","slide"][((day-first)%3+3)%3];
  }
  if(typeof module!=="undefined"&&module.exports){module.exports={dailyMotionMode};return}
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const canAnimate = () => !reduce.matches && typeof Element.prototype.animate === "function";
  const states=new WeakMap();
  const number=v=>parseFloat(v)||0;
  function toggleDetails(el){
    const summary=el.querySelector(":scope > summary");
    if(!summary || !canAnimate())return false;
    const old=states.get(el), from=el.getBoundingClientRect().height;
    const desired=!(old ? old.desired : el.open);
    const initial=old?.initial ?? {overflow:el.style.overflow,height:el.style.height};
    if(old){old.animation.cancel();states.delete(el)}
    el.style.height=initial.height;
    if(desired)el.open=true;
    const style=getComputedStyle(el), ss=getComputedStyle(summary);
    const closed=summary.getBoundingClientRect().height+number(style.paddingTop)+number(style.paddingBottom)+number(style.borderTopWidth)+number(style.borderBottomWidth)+number(ss.marginTop)+number(ss.marginBottom);
    const to=desired?el.getBoundingClientRect().height:closed;
    el.style.overflow="hidden";
    const animation=el.animate([{height:from+"px"},{height:Math.max(0,to)+"px"}],
      {duration:desired?360:300,easing:"cubic-bezier(.25,.8,.25,1)",fill:"both"});
    const state={animation,desired,initial};states.set(el,state);
    animation.onfinish=()=>{
      if(states.get(el)!==state)return;
      states.delete(el);el.open=desired;
      el.style.height=initial.height;el.style.overflow=initial.overflow;animation.cancel();
    };
    return true;
  }
  function dayMode(){return dailyMotionMode()}
  function pulse(el,cls){
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
  }
  document.addEventListener("click",e=>{
    if(reduce.matches)return;
    const control=e.target.closest?.("button:not(:disabled), summary");
    if(control) pulse(control,"mp-pressed");
    const summary=e.target.closest?.("summary");
    if(!summary||e.defaultPrevented||e.target.closest?.("a,button,input,select,textarea,[contenteditable]"))return;
    const details=summary.parentElement;
    if(details?.tagName!=="DETAILS"||!canAnimate())return;
    if(toggleDetails(details))e.preventDefault();
  });
  const pageIds={home:"homePage",history:"historyPage",scores:"scoresPage",sim:"simulationPage",beidan:"beidanPage"};
  let pendingPage=0;
  document.addEventListener("click",e=>{
    const button=e.target.closest?.(".nav button[data-page]");
    if(!button||reduce.matches)return;
    const nav=[...document.querySelectorAll(".nav button[data-page]")];
    const from=nav.findIndex(b=>b.classList.contains("active")), to=nav.indexOf(button);
    if(from===to)return;
    const direction=to>=from?1:-1, page=pageIds[button.dataset.page];
    cancelAnimationFrame(pendingPage);
    pendingPage=requestAnimationFrame(()=>{
      const target=document.getElementById(page);
      if(!target || !button.classList.contains("active"))return;
      const mode=dayMode();
      document.documentElement.dataset.motionMode=mode;
      const targets=[target];
      if(["history","scores"].includes(button.dataset.page))targets.push(document.getElementById("secondaryCalendarBar"));
      for(const element of targets.filter(Boolean)){
        element.dataset.mpMotion=mode;
        element.style.setProperty("--mp-travel",direction*36+"px");
        pulse(element,"mp-page-enter");
      }
    });
  },true);
  document.addEventListener("animationend",e=>{
    if(e.animationName.startsWith("mp-page-"))e.target.classList.remove("mp-page-enter");
    if(e.animationName==="mp-press")e.target.classList.remove("mp-pressed");
  });
})();
