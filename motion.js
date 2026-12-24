/* Visual-only interactions. No model, statistics, or data changes. */
(() => {
  "use strict";
  function dailyMotionMode(now=Date.now()) {
    // Fixed Beijing starting point; 5-hour intervals continue across midnight.
    const first=Date.UTC(2026,11,24)-8*3600000;
    const slot=Math.floor((now-first)/(5*3600000));
    return ["fade","slide","scale"][((slot%3)+3)%3];
  }
  function swipeIntent(dx,dy) {
    if(Math.abs(dx)<48 || Math.abs(dx)<1.5*Math.abs(dy))return 0;
    return dx<0 ? 1 : -1;
  }
  function travelDistance(width,mobile=width<=740){return mobile?Math.max(80,Math.min(136,width*.27)):36}
  if(typeof module!=="undefined"&&module.exports){module.exports={dailyMotionMode,swipeIntent,travelDistance};return}
  window.MatchPredictMotion={swipeIntent};
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const motionRoot=document.documentElement;
  const motionEnabled = () => !reduce.matches || motionRoot.dataset.fullMotion==="true";
  const preference=document.getElementById("motionPreference");
  const syncPreference=()=>{if(!preference)return;const full=motionRoot.dataset.fullMotion==="true";preference.setAttribute("aria-pressed",String(full));preference.textContent=full?"动效：完整":"动效：跟随系统"};
  if(preference){
    preference.addEventListener("click",()=>{const full=motionRoot.dataset.fullMotion!=="true";if(full)motionRoot.dataset.fullMotion="true";else delete motionRoot.dataset.fullMotion;
      try{if(full)localStorage.setItem("mp-full-motion","1");else localStorage.removeItem("mp-full-motion")}catch{}
      syncPreference();
    });syncPreference();
  }
  const canAnimate = () => motionEnabled() && typeof Element.prototype.animate === "function";
  window.MatchPredictMotion.motionEnabled=motionEnabled;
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
    if(!motionEnabled())return;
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
  const pageAnimations=new Map();
  function stopPageAnimations(){
    for(const [element,animation] of pageAnimations){animation.cancel();element.classList.remove("mp-page-enter")}
    pageAnimations.clear();
  }
  function enterPage(element,mode,direction){
    // iOS WebKit can coalesce style changes around display toggles.
    // WAAPI runs explicit transform/opacity keyframes after the visible page is laid out.
    const mobile=innerWidth<=960 || matchMedia("(any-pointer:coarse)").matches;
    element.dataset.mpMotion=mode;
    element.style.setProperty("--mp-travel",direction*travelDistance(innerWidth,mobile)+"px");
    element.classList.remove("mp-page-enter");
    if(mobile && canAnimate()){
      const before=mode==="slide"?{opacity:.25,transform:"translate3d("+direction*travelDistance(innerWidth,mobile)+"px,0,0)"}:
        mode==="scale"?{opacity:.13,transform:"scale(.90)"}:{opacity:.08,transform:"translate3d(0,20px,0)"};
      try{
        const animation=element.animate([{...before,transformOrigin:"center top"},{opacity:1,transform:"none",transformOrigin:"center top"}],{duration:mode==="slide"?480:510,easing:"cubic-bezier(.22,.75,.2,1)",fill:"both"});
        pageAnimations.set(element,animation);
        animation.onfinish=()=>{if(pageAnimations.get(element)===animation){pageAnimations.delete(element);animation.cancel()}};
        return;
      }catch(error){/* Fall back to standard CSS on older Safari. */}
    }
    pulse(element,"mp-page-enter");
  }
  document.addEventListener("click",e=>{
    const button=e.target.closest?.(".nav button[data-page]");
    if(!button||!motionEnabled())return;
    const nav=[...document.querySelectorAll(".nav button[data-page]")];
    const from=nav.findIndex(b=>b.classList.contains("active")), to=nav.indexOf(button);
    if(from===to)return;
    const direction=to>=from?1:-1, page=pageIds[button.dataset.page];
    const swept=button.dataset.mpSwipe==="1";
    delete button.dataset.mpSwipe;
    cancelAnimationFrame(pendingPage);stopPageAnimations();
    pendingPage=requestAnimationFrame(()=>{
      const target=document.getElementById(page);
      if(!target || !button.classList.contains("active"))return;
      const mode=swept?"slide":dayMode();
      document.documentElement.dataset.motionMode=mode;
      document.documentElement.dataset.motionDirection=direction>0?"next":"previous";
      document.documentElement.dataset.motionTrigger=swept?"swipe":"tap";
      const targets=[target];
      if(["history","scores"].includes(button.dataset.page))targets.push(document.getElementById("secondaryCalendarBar"));
      for(const element of targets.filter(Boolean))enterPage(element,mode,direction);
    });
  },true);
  // Date changes are horizontal transitions too. The controls stay stationary.
  document.addEventListener("click",e=>{
    const date=e.target.closest?.("button.date-step[data-issue]");
    if(!date||date.disabled||!motionEnabled())return;
    const dir=date.getAttribute("aria-label")==="上一比赛日"?-1:1;
    const strip=date.closest(".days")?.id;
    const lists={issueDays:["saleList"],scoreDays:["analysisDestination"],resultDays:["resultsList"],bdDays:["bdMatches","bdResults"]};
    requestAnimationFrame(()=>{
      for(const id of (lists[strip]||[])){
        const el=document.getElementById(id);
        if(el){el.style.setProperty("--mp-date-travel",dir*(innerWidth<=740?48:22)+"px");pulse(el,"mp-date-enter")}
      }
    });
  },true);
  document.addEventListener("animationend",e=>{
    if(e.animationName.startsWith("mp-page-"))e.target.classList.remove("mp-page-enter");
    if(e.animationName==="mp-date-slide")e.target.classList.remove("mp-date-enter");
    if(e.animationName==="mp-swipe-return")e.target.classList.remove("mp-swipe-return");
    if(e.animationName==="mp-press")e.target.classList.remove("mp-pressed");
  });
})();
