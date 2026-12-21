"use strict";
(() => {
  const el = id => document.getElementById(id);
  const message=el("bookMsg"), fileInput=el("loadBook");
  el("saveBook").onclick=()=>{
    loadSim();
    if(!simOrders.length) return;
    const url=URL.createObjectURL(new Blob([simSnapshot()],{type:"application/json"}));
    const link=document.createElement("a");
    link.href=url;
    link.download="MatchPredict-"+location.hostname+"-"+Date.now()+".json";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  };
  function valid(order) {
    if(!order || !Number.isFinite(order.id) || !Number.isFinite(order.stake) || order.stake<=0 ||
       !Number.isFinite(order.payout) || order.payout<0 ||
       !["待结算","中奖","未中","退票"].includes(order.status) ||
       !/^\d{4}-\d{2}-\d{2}$/.test(orderDay(order)) ||
       [order.label,order.strategy,order.time].some(s=>typeof s!=="string"||/[<>]/.test(s))) return false;
    return Array.isArray(order.legs) && order.legs.length>0 && order.legs.length<=10 &&
      order.legs.every(leg=>leg && Array.isArray(leg.names) && leg.names.length>0 &&
        (leg.line==null||Number.isSafeInteger(leg.line)) && leg.names.length<=3 && new Set(leg.names).size===leg.names.length && leg.names.every(n=>["主胜","平","客胜"].includes(n)));
  }
  el("chooseBook").onclick=()=>fileInput.click();
  fileInput.onchange=async()=>{
    const file=fileInput.files[0];
    fileInput.value="";
    if (!file) return;
    try {
      if(file.size>5000000) throw Error();
      const orders=JSON.parse(await file.text()).simOrders;
      if(!Array.isArray(orders)||!orders.length||!orders.every(valid)) throw Error();
      if(!confirm("备份中有 "+orders.length+" 笔记录，是否合并缺少的订单？"))return;
      let added=0, reason="";
      await updateSimBook(()=>{
        const known=new Set(simOrders.map(o=>String(o.id)));
        const extra=orders.filter(o=>{
          if(known.has(String(o.id)))return false;
          known.add(String(o.id));
          return true;
        });
        const balance=officialRound(simBalance+extra.reduce((sum,o)=>sum+o.payout-o.stake,0));
        if(balance<0){reason="合并后余额不足，已保留原账本。";return;}
        simBalance=balance;
        simInvested=officialRound(simInvested+extra.reduce((sum,o)=>sum+o.stake,0));
        simOrders=[...simOrders,...extra].sort((a,b)=>b.id-a.id);
        simCount=simOrders.length;
        added=extra.length;
      });
      const saved=readSimBook();
      const ids=new Set(saved?.simOrders.map(o=>String(o.id))||[]);
      message.textContent=reason||(orders.every(o=>ids.has(String(o.id)))?"已合并 "+added+" 笔，重复记录已跳过。":"保存未完成，请检查浏览器存储权限。");
    } catch {message.textContent="无法导入，请使用本站下载的有效账本。";}
  };
  if(location.hash==="#sim")document.querySelector('[data-page="sim"]').click();
})();
