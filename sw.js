const VERSION='shinecity-v2';
const APP=new URL(self.location).searchParams.get('app')||'ShineCity_fixed.html';
const SHELL=['./'+APP];
const CDN=['https://cdn.tailwindcss.com/3.4.17','https://unpkg.com/lucide@0.460.0/dist/umd/lucide.min.js','https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js'];
self.addEventListener('install',e=>e.waitUntil(caches.open(VERSION).then(async c=>{
  await c.addAll(SHELL);
  await Promise.allSettled(CDN.map(u=>fetch(u,{mode:'no-cors'}).then(r=>c.put(u,r))));
}).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n.startsWith('shinecity-')&&n!==VERSION).map(n=>caches.delete(n)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET')return;
  e.respondWith(fetch(e.request).then(r=>{if(r.ok||r.type==='opaque'){const k=r.clone();caches.open(VERSION).then(c=>c.put(e.request,k))}return r})
    .catch(async()=>await caches.match(e.request)||(e.request.mode==='navigate'&&await caches.match('./'+APP))||Response.error()));
});
