"use strict";
var CACHE="tw-resilience-v2.1-paper",SHELL=["./","./index.html","./resilience.html","./preparedness.html","./literacy.html","./verify.html","./travel-safety.html","./topics.html","./knowledge.html","./manifest.webmanifest","./style.css?v=20261217-paper","./app.js?v=20261217-redesign","./config.js?v=20261217-paper","./support/index.html","./education.js?v=20261204-p4","./literacy.js?v=20261204-p4","./data/resilience.json","./data/literacy_questions.json","./assets/favicon.svg?v=20261217-redesign","./assets/logo.svg?v=20261217-redesign","./assets/logo.svg?v=20261217-redesign","./assets/pwa-icon-192.png","./assets/pwa-icon-512.png"];
self.addEventListener("install",function(e){e.waitUntil(caches.open(CACHE).then(function(c){return c.addAll(SHELL);}));self.skipWaiting();});
self.addEventListener("activate",function(e){e.waitUntil(caches.keys().then(function(a){return Promise.all(a.filter(function(k){return k.indexOf("tw-resilience-")===0&&k!==CACHE;}).map(function(k){return caches.delete(k);}));}).then(function(){return self.clients.claim();}));});
function markOffline(r){return r.text().then(function(t){t=t.replace(/<body[^>]*>/i,function(x){return x+'<div id="offline-status-banner" role="status" class="offline-banner">目前離線：本頁是已快取內容；動態觀測資料與官方警示可能過期，請恢復連線後核實。</div>';});return new Response(t,{status:r.status,statusText:r.statusText,headers:r.headers});});}
self.addEventListener("fetch",function(e){var u=new URL(e.request.url);if(u.origin!==self.location.origin)return;
var live=/\/data\/(news|events|pla_activity|military_daily|source_health|national_security|maritime)\.json$/.test(u.pathname);
if(live){e.respondWith(fetch(new Request(e.request,{cache:"no-store"})).catch(function(){return new Response(JSON.stringify({status:"offline",message:"離線狀態，動態資料尚未取得；未知資料不等於零。"}),{status:503,headers:{"Content-Type":"application/json;charset=utf-8","X-Data-State":"offline"}});}));return;}
if(e.request.mode==="navigate"){
var shellPage=/\/(?:|index\.html|resilience\.html|preparedness\.html|literacy\.html|verify\.html|travel-safety\.html|topics\.html|knowledge\.html)$/.test(u.pathname);
if(!shellPage)return;
e.respondWith(fetch(e.request).then(function(r){if(r.ok)caches.open(CACHE).then(function(c){c.put(e.request,r.clone());});return r;}).catch(function(){return caches.match(e.request).then(function(r){if(r)return markOffline(r);return caches.match("./resilience.html").then(markOffline);});}));return;
}
var cacheable=SHELL.some(function(p){return new URL(p,self.location.href).pathname===u.pathname;});if(!cacheable)return;e.respondWith(caches.match(e.request).then(function(cached){var p=fetch(e.request).then(function(r){if(r.ok)caches.open(CACHE).then(function(c){c.put(e.request,r.clone());});return r;});return p.catch(function(){return cached||Response.error();});}));
});
