"""Ana sayfa üretici: docs/index.html ve docs/news.json."""
from __future__ import annotations

import json
from pathlib import Path

from . import core

DOCS = core.ROOT / "docs"
DONEM_AD = {"day": "son 1 gün", "week": "son 1 hafta", "month": "son 1 ay"}

TEMPLATE = """<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Perplexity Radarı</title>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--ink:#16273F;--paper:#F4F2EF;--card:#fff;--accent:#8E2430;--mute:#66727F;--line:#DDD8D0}
*{box-sizing:border-box;margin:0}
body{background:var(--paper);color:var(--ink);font:16px/1.55 "IBM Plex Sans",sans-serif}
header{background:var(--accent);color:#fff;padding:28px 24px}
.wrap{max-width:880px;margin:0 auto}
header h1{font:700 26px/1.1 "Space Grotesk",sans-serif;letter-spacing:.04em;text-transform:uppercase}
header .wrap{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
.baslat{border:1px solid rgba(255,255,255,.6);border-radius:999px;padding:8px 16px;color:#fff;text-decoration:none;
  font:500 13px/1.2 "IBM Plex Mono",monospace;white-space:nowrap}
.baslat:hover,.baslat:focus-visible{background:#fff;color:var(--accent)}
header .stamp{font:400 12px/1.5 "IBM Plex Mono",monospace;opacity:.75;margin-top:8px}
.filters{display:flex;flex-wrap:wrap;gap:8px;padding:18px 24px}
.chip{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 14px;
  font:400 13px "IBM Plex Mono",monospace;cursor:pointer;color:var(--mute)}
.chip.on{background:var(--ink);border-color:var(--ink);color:#fff}
main{padding:0 24px 64px}
.day{margin-top:30px}
.day h2{font:500 13px "IBM Plex Mono",monospace;letter-spacing:.14em;text-transform:uppercase;
  color:var(--mute);border-bottom:1px solid var(--line);padding-bottom:8px}
.item{padding:14px 0;border-bottom:1px solid var(--line)}
.item h3{overflow-wrap:anywhere;font:600 16.5px/1.4 "IBM Plex Sans",sans-serif}
.item h3 a{color:inherit;text-decoration:none}
.item h3 a:hover{text-decoration:underline;text-decoration-color:var(--accent)}
.meta{margin-top:4px;font:400 12.5px "IBM Plex Mono",monospace;color:var(--mute);display:flex;gap:14px;flex-wrap:wrap}
.rel{color:var(--accent)}
.belirsiz{border:1px dashed var(--mute);border-radius:4px;padding:0 6px}
.bg{background:var(--accent);color:#fff;border-radius:4px;padding:1px 7px;font-weight:500}
.neden{margin-top:5px;font:400 14px/1.45 "IBM Plex Sans",sans-serif;color:var(--mute)}
.empty{margin-top:48px;color:var(--mute);font-style:italic}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:0 24px 12px}
.row .lbl{font:500 11px "IBM Plex Mono",monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--mute);margin-right:4px}
.filters.row{padding-top:18px}
.chip .n{opacity:.6;margin-left:4px}
.act{margin-left:auto;border:0;background:none;color:var(--accent);font:500 13px "IBM Plex Mono",monospace;cursor:pointer;padding:5px 4px}
.act:hover{text-decoration:underline}
.day h2{cursor:pointer;user-select:none;display:flex;justify-content:space-between;gap:12px}
.day h2:hover{color:var(--ink)}
.day h2 .ok{display:inline-block;width:1em;transition:transform .15s}
.day.kapali h2 .ok{transform:rotate(-90deg)}
.day.kapali .item{display:none}
@media (max-width:600px){.filters,.row{padding-left:16px;padding-right:16px}main{padding:0 16px 48px}.act{margin-left:0}}
</style></head>
<body>
<header><div class="wrap"><div><h1><span lang="en">Perplexity</span> Radarı</h1>
<div class="stamp">__DURUM__</div></div>
<a class="baslat" href="https://github.com/umutmertun94-star/perplexity-radar/actions/workflows/tara.yml" target="_blank" rel="noopener">Taramayı başlat</a></div></header>
<div class="wrap">
<nav class="filters row" id="filters"></nav>
<nav class="row" id="tarihler"></nav>
<main id="list"></main></div>
<script>
const ITEMS=__ITEMS_JSON__;
const LABELS=__LABELS_JSON__;
const TARANDI=__TARANDI__;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>"&#"+c.charCodeAt(0)+";");
const adres=u=>/^https?:\\/\\//i.test(u||"")?esc(u):"#";
const ANAHTAR="perplexity-radar-kapali";
let cat="hepsi", tarih="hepsi";
let kapali=new Set();
try{kapali=new Set(JSON.parse(localStorage.getItem(ANAHTAR)||"[]"))}catch(e){}
function kaydet(){try{localStorage.setItem(ANAHTAR,JSON.stringify([...kapali]))}catch(e){}}
const TARIHLER=[...new Set(ITEMS.map(i=>i.first_seen||""))].sort().reverse();
function chip(txt,on,fn,n){const b=document.createElement("button");b.className="chip"+(on?" on":"");
  b.innerHTML=esc(txt)+(n!=null?`<span class="n">${n}</span>`:"");b.onclick=fn;return b}
function render(){
  const f=document.getElementById("filters");f.innerHTML='<span class="lbl">Konu</span>';
  ["hepsi",...new Set(ITEMS.map(i=>i.category))].forEach(c=>
    f.appendChild(chip(c==="hepsi"?"Tümü":(LABELS[c]||c),cat===c,()=>{cat=c;render()},
      ITEMS.filter(i=>(c==="hepsi"||i.category===c)&&(tarih==="hepsi"||i.first_seen===tarih)).length)));
  const t=document.getElementById("tarihler");t.innerHTML='<span class="lbl">Tarih</span>';
  const say=d=>ITEMS.filter(i=>(cat==="hepsi"||i.category===cat)&&i.first_seen===d).length;
  t.appendChild(chip("Tüm tarihler",tarih==="hepsi",()=>{tarih="hepsi";render()},
    ITEMS.filter(i=>cat==="hepsi"||i.category===cat).length));
  TARIHLER.forEach(d=>t.appendChild(chip(d,tarih===d,()=>{tarih=d;render()},say(d))));
  const herbiri=TARIHLER.slice(1);
  const hepsiKapali=herbiri.length&&herbiri.every(d=>kapali.has(d));
  const btn=document.createElement("button");btn.className="act";
  btn.textContent=hepsiKapali?"Hepsini aç":"Eskileri kapat";
  btn.onclick=()=>{if(hepsiKapali)kapali.clear();else{kapali=new Set(herbiri)}kaydet();render()};
  if(herbiri.length&&tarih==="hepsi")t.appendChild(btn);

  let items=ITEMS.filter(i=>(cat==="hepsi"||i.category===cat)&&(tarih==="hepsi"||i.first_seen===tarih));
  items=[...items].sort((a,b)=>(b.first_seen||"").localeCompare(a.first_seen||"")||(b.relevance||0)-(a.relevance||0));
  const list=document.getElementById("list");list.innerHTML="";
  if(!items.length){list.innerHTML=`<p class="empty">${!TARANDI?"Henüz tarama yapılmadı":ITEMS.length?"Bu seçimde haber yok.":"Listelenecek haber yok."}</p>`;return}
  let cur=null,sec=null;
  items.forEach(i=>{
    if(i.first_seen!==cur){cur=i.first_seen;const d=cur;
      sec=document.createElement("section");sec.className="day"+(kapali.has(d)&&tarih==="hepsi"?" kapali":"");
      const h=document.createElement("h2");
      h.innerHTML=`<span><span class="ok">▾</span> ${esc(d)} taraması</span><span>${items.filter(x=>x.first_seen===d).length} haber</span>`;
      h.onclick=()=>{kapali.has(d)?kapali.delete(d):kapali.add(d);kaydet();render()};
      sec.appendChild(h);list.appendChild(sec);}
    const a=document.createElement("article");a.className="item";
    const rel=i.relevance!=null?`<span class="rel">önem ${esc(i.relevance)}/10</span>`:"";
    const bg=i.buyuk_gelisme?`<span class="bg">büyük gelişme · ${esc(i.yanki)} site</span>`:"";
    const neden=(i.buyuk_gelisme&&i.neden)?`<div class="neden">${esc(i.neden)}</div>`:"";
    const yayin=i.published?`<span>${esc(i.published)}</span>`:i.tarih_belirsiz?`<span class="belirsiz">tarih belirsiz</span>`:"";
    a.innerHTML=`<h3><a href="${adres(i.url)}" target="_blank" rel="noopener">${esc(i.title)}</a></h3>
      <div class="meta"><span>${esc(LABELS[i.category]||i.category)}</span><span>${esc(i.site||i.source)}</span>${yayin}${rel}${bg}</div>${neden}`;
    sec.appendChild(a);});
}
render();
</script></body></html>
"""


def _js(veri) -> str:
    """<script> içine gömülecek JSON: "<" kaçışlanır ki başlık betiği kapatamasın."""
    return json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c")


def _durum(kosu: dict | None, bekleyen: int) -> str:
    if not kosu:
        return "Henüz tarama yapılmadı"
    metin = f"son tarama: {kosu['tarih'].replace('T', ' ')} · dönem: {DONEM_AD[kosu['donem']]}"
    return metin + (f" · {bekleyen} haber filtre bekliyor" if bekleyen else "")


def write_dashboard(items: dict[str, dict], kosu: dict | None) -> Path:
    """kosu: son koşunun özeti; hiç tarama yapılmadıysa None."""
    DOCS.mkdir(parents=True, exist_ok=True)
    shown = [{k: v for k, v in i.items() if not k.startswith("_")} for i in items.values() if core.yayinda(i)]
    shown.sort(key=lambda i: (i.get("first_seen") or "", i["relevance"]), reverse=True)
    html = (TEMPLATE
            .replace("__DURUM__", _durum(kosu, sum(bool(i.get("filtre_bekliyor")) for i in items.values())))
            .replace("__TARANDI__", "true" if kosu else "false")
            .replace("__LABELS_JSON__", _js(core.CATEGORY_LABELS))
            .replace("__ITEMS_JSON__", _js(shown)))
    out = DOCS / "index.html"
    out.write_text(html, encoding="utf-8", newline="\n")
    (DOCS / "news.json").write_text(json.dumps(shown, ensure_ascii=False, indent=1) + "\n",
                                    encoding="utf-8", newline="\n")
    return out
