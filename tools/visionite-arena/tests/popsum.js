const L = require("fs").readFileSync(process.argv[2] || "pops3.txt","utf8").trim().split("\n").filter(Boolean).map(JSON.parse);
const by = new Map();
for (const e of L) { const k = e.frame + "/" + e.who; if (!by.has(k)) by.set(k, { ...e, bones: [], mx: 0 }); const o = by.get(k); o.bones.push(e.bone + ":" + e.m); o.mx = Math.max(o.mx, e.m); }
const ev = [...by.values()];
console.log("events", L.length, "figure-frames", ev.length, ">20:", L.filter(e=>e.m>20).length, ">30:", L.filter(e=>e.m>30).length, ">45:", L.filter(e=>e.m>45).length, "max", Math.max(...L.map(e=>e.m)));
const cat = e => e.who === "G" ? "goalie" : e.cele > 0.02 || e.act >= 8 ? "cele/act" + e.act : e.act === 5 ? "receive" : e.act ? "act" + e.act : e.sig ? "sig" + e.sig : Math.abs(e.md) > 1.3 ? "backward/pivot md" : e.brk > 0.05 ? "brake" : e.sp < 1.5 ? "slow<1.5" : "skate";
const c = {}; for (const e of ev) { const k = cat(e); c[k] = c[k] || { n: 0, bones: 0, mx: 0 }; c[k].n++; c[k].bones += e.bones.length; c[k].mx = Math.max(c[k].mx, e.mx); }
console.log(c);
for (const e of ev.sort((a,b)=>b.bones.length-a.bones.length).slice(0, +(process.argv[3] || 16))) console.log(e.frame, e.who, cat(e), "sp", e.sp, "acc", e.acc, "md", e.md, "eff", e.eff, "brk", e.brk, "cele", e.cele, "act", e.act, "hands", e.hands, "ph", e.ph, "|", e.bones.join(" "));
