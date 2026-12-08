(()=>{const me=Math.random().toString(36).slice(2,8);const known=new Set();let cb=null,last=null;
const R={presence:async p=>{last=p;window.__relay({id:me,p});},onPeers:(f)=>{cb=f;}};
setInterval(()=>{if(last)window.__relay({id:me,p:last});},1500);
window.__deliver=m=>{if(!cb)return;if(m.bye){known.delete(m.id);cb({left:[{peer:m.id}],joined:[],updated:[]});return;}
  const peer={peer:m.id,isMe:false,kind:'viewer',presence:m.p};if(known.has(m.id))cb({left:[],joined:[],updated:[peer]});else{known.add(m.id);cb({left:[],joined:[peer],updated:[]});}};
window.claude={use:async k=>k==='room'?R:null};})();
