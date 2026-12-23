/* MatchPredict: restrained, accessible interactions. No model or data changes. */
(() => {
  "use strict";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const canAnimate = () => !reduce.matches && typeof Element.prototype.animate === "function";
  function dailyMotionMode(now=Date.now()) {
    // Beijing civil day, anchored to C on 2026-12-23.
    const day=Math.floor((now+8*3600000)/86400000);
    const first=Math.floor(Date.UTC(2026,11,23)/86400000);
    return ["scale","fade","slide"][((day-first)%3+3)%3];
  }
  const states=new WeakMap();
  const number=(v)=>parseFloat(v)||0;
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
      {duration:desired?230:190,easing:"cubic-bezier(.22,.7,.2,1)",fill:"both"});
    const state={animation,desired,initial};states.set(el,state);
    animation.onfinish=()=>{
      if(states.get(el)!==state)return;
      states.delete(el);el.open=desired;
      el.style.height=initial.height;el.style.overflow=initial.overflow;animation.cancel();
    };
    return true;
  }
  document.addEventListener("click",e=>{
    const summary=e.target.closest?.("summary");
    if(!summary||e.defaultPrevented||e.target.closest?.("a,button,input,select,textarea,[contenteditable]"))return;
    const details=summary.parentElement;
    if(details?.tagName!=="DETAILS"||!canAnimate())return;
    if(toggleDetails(details))e.preventDefault();
  });
  const pageIds={home:"homePage",history:"historyPage",scores:"scoresPage",sim:"simulationPage"};
  let pageAnimation;
  document.addEventListener("click",e=>{
    const button=e.target.closest?.(".nav button[data-page]");
    if(!button||!canAnimate())return;
    const nav=[...document.querySelectorAll(".nav button[data-page]")];
    const from=nav.findIndex(b=>b.classList.contains("active")), to=nav.indexOf(button);
    if(from===to)return;
    const direction=to>=from?1:-1, page=pageIds[button.dataset.page];
    requestAnimationFrame(()=>{
      const target=document.getElementById(page);
      if(!target || !button.classList.contains("active"))return;
      pageAnimation?.cancel();
      const mode=dailyMotionMode();
      const first=mode==="slide"?{opacity:.2,transform:"translateX("+(direction*18)+"px)"}:
        mode==="scale"?{opacity:.2,transform:"scale(.985)"}:{opacity:.15};
      const last=mode==="fade"?{opacity:1}:{opacity:1,transform:"none"};
      pageAnimation=target.animate([first,last],{duration:mode==="slide"?245:205,easing:"cubic-bezier(.22,.7,.2,1)"});
    });
  },true);
})();

