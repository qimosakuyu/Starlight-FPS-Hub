// Valve share codes. Layout reference and independent fixtures: akiver/csgo-sharecode.
const CrosshairCode = (() => {
  const alphabet = 'ABCDEFGHJKLMNOPQRSTUVWXYZabcdefhijkmnopqrstuvwxyz23456789';
  const sum = b => b.slice(1).reduce((n,x) => (n+x)&255, 0);
  const signed = x => x > 127 ? x - 256 : x;
  function decode(code) {
    const modern = /^CS[a-zA-Z0-9]{44}$/.test(code);
    if (!modern && !/^CSGO(-[a-zA-Z0-9]{5}){5}$/.test(code)) throw Error('准星码格式错误');
    let n = 0n;
    for (const ch of [...code.slice(modern ? 2 : 5).replaceAll('-', '')].reverse()) {
      const i = alphabet.indexOf(ch);
      if (i < 0) throw Error('准星码字符错误');
      n = n*57n + BigInt(i);
    }
    const b = new Uint8Array(modern ? 32 : 18);
    for (let j=b.length-1;j>=0;j--,n>>=8n) b[j]=Number(n&255n);
    if (n || b[0]!==sum(b)) throw Error('准星码校验失败');
    const version = modern ? 0 : b[1];
    if (modern ? b[1]!==1 : ![1,3,4].includes(version)) throw Error('未知准星码版本');
    const v = {version, raw:b, color:5, useAlpha:true, outlineWidth:1};
    if (version===1) return Object.assign(v, {
      gap:signed(b[2])/10, outlineWidth:b[3]/2, r:b[4],g:b[5],b:b[6],alpha:b[7],
      recoil:!!(b[8]&128),distance:b[8]&7,fixed:signed(b[9])/10,color:b[10]&7,
      outline:+!!(b[10]&8),inner:(b[10]>>4)/10,outer:(b[11]&15)/10,ratio:(b[11]>>4)/10,
      thick:b[12]/10,style:(b[13]>>1)&7,dot:!!(b[13]&16),weapon:!!(b[13]&32),
      useAlpha:!!(b[13]&64),t:!!(b[13]&128),size:b[14]/10
    });
    const view = new DataView(b.buffer), bits=view.getUint32(modern?18:10,true);
    const i=modern?4:2;
    Object.assign(v,{style:b[i]&(modern?31:15),recoil:!!(b[i]&(modern?32:16)),
      dot:!!(b[i]&64),t:!!(b[i]&128),r:b[i+1],g:b[i+2],b:b[i+3],alpha:b[i+4],
      height:view.getUint16(modern?2:14,true),distance:bits&127});
    if (!modern) return Object.assign(v,{gap:b[7],size:b[8],spread:b[9],inner:((bits>>7)&31)/20,
      outer:(((bits>>12)&15)+6)/20,ratio:((bits>>16)&127)/100,thick:(bits>>23)&31,
      outline:version===3?+!!(b[2]&32):(bits>>28)&3});
    if (!v.height) throw Error('准星码屏幕高度无效');
    return Object.assign(v,{height:Math.max(240,v.height),style:Math.min(9,v.style),
      outline:Math.min(2,b[13]>>6),thick:Math.min(32,b[13]&63),gap:Math.max(-3840,Math.min(3840,view.getInt16(14,true))),
      size:b[16],spread:b[17],inner:Math.min(100,(bits>>7)&127)/100,
      outer:Math.min(100,30+((bits>>14)&127))/100,ratio:Math.min(100,(bits>>21)&127)/100,
      scopeColor:!!(bits&(1<<28)),scopeScale:Math.min(200,10+b[22])/100,
      outlineR:b[9],outlineG:b[10],outlineB:b[11],outlineA:b[12]});
  }

  function encode(v, version=v.version??1) {
    const modern=version===0;
    const b=new Uint8Array(version===v.version && v.raw ? v.raw : modern?32:18);
    const view=new DataView(b.buffer);
    function field(key,min,max,scale=1,def=0) {
      const x=Number(v[key]??def), n=Math.round(x*scale);
      if (!Number.isFinite(x)||n<min||n>max||Math.abs(n-x*scale)>1e-5)
        throw Error(key+' 超出该格式范围或精度');
      return n;
    }
    const rgba=['r','g','b','alpha'].map(k=>field(k,0,255,1,255));
    b[1]=modern?1:version;
    if (version===1) {
      b[2]=field('gap',-128,127,10);
      b[3]=field('outlineWidth',0,255,2,1);
      b.set(rgba,4);
      b[8]=(b[8]&120)|field('distance',0,7,1,7)|(v.recoil?128:0);
      b[9]=field('fixed',-128,127,10);
      b[10]=field('color',0,7,1,5)|(v.outline?8:0)|(field('inner',0,15,10,1)<<4);
      b[11]=field('outer',0,15,10,.5)|(field('ratio',0,15,10,.3)<<4);
      b[12]=field('thick',0,255,10);
      b[13]=(b[13]&1)|(field('style',0,7,1,4)<<1)|(v.dot?16:0)|(v.weapon?32:0)|(v.useAlpha===false?0:64)|(v.t?128:0);
      b[14]=field('size',0,255,10);
    } else {
      const i=modern?4:2;
      b[i]=field('style',0,modern?9:15,1,4)|(v.recoil?(modern?32:16):0)|(v.dot?64:0)|(v.t?128:0);
      b.set(rgba,i+1);
      view.setUint16(modern?2:14,field('height',1,65535,1,1080),true);
      let bits=field('distance',0,127,1,7);
      if (modern) {
        b.set(['outlineR','outlineG','outlineB','outlineA'].map(k=>field(k,0,255,1,k==='outlineA'?255:0)),9);
        b[13]=field('thick',0,32)|(field('outline',0,2)<<6);
        view.setInt16(14,field('gap',-3840,3840),true);
        b[16]=field('size',0,255);
        b[17]=field('spread',0,255);
        bits|=(field('inner',0,100,100,1)<<7)|((field('outer',30,100,100,.5)-30)<<14)|
          (field('ratio',0,100,100,.3)<<21)|(v.scopeColor?1<<28:0);
        view.setUint32(18,bits|(view.getUint32(18,true)&0xe0000000),true);
        b[22]=field('scopeScale',10,200,100,1)-10;
      } else {
        b[7]=field('gap',0,255); b[8]=field('size',0,255); b[9]=field('spread',0,255);
        bits|=(field('inner',0,31,20,1)<<7)|((field('outer',6,21,20,.5)-6)<<12)|
          (field('ratio',0,127,100,.3)<<16)|(field('thick',0,31)<<23);
        if (version===3) b[2]|=v.outline?32:0;
        else if (version===4) bits|=field('outline',0,3)<<28;
        else throw Error('未知准星码版本');
        view.setUint32(10,bits,true);
      }
    }
    b[0]=sum(b);
    let n=b.reduce((a,x)=>a*256n+BigInt(x),0n), s='';
    for (let j=0;j<(modern?44:25);j++,n/=57n) s+=alphabet[Number(n%57n)];
    return modern?'CS'+s:'CSGO-'+s.match(/.{5}/g).join('-');
  }
  return {decode,encode};
})();
if (typeof module!=='undefined') module.exports=CrosshairCode;
