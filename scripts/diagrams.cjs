// Run from the repository root with npm install --prefix .local mermaid@11
// and node scripts/diagrams.cjs. The resulting page works fully offline.
const fs = require('node:fs')
const { chromium } = require('../web/node_modules/playwright')
const names = ['C1 · System context','C2 · Containers','C3 · Components','C4 · Code','RSS import','GCP deployment']
const captions = [
  'Readers compare news coverage. The project operator manages the demo environment.',
  'Pub/Sub lets the collector fetch articles while the worker analyzes and stores earlier batches.',
  'The API handles dashboard requests and scheduled imports. The worker processes batches from Pub/Sub.',
  'CloudStore checks article IDs in Firestore before publishing new items. LocalStore deduplicates during insertion.',
  'If a write fails, Pub/Sub delivers the batch again. Each article keeps its original ID.',
  'The optional public reader shares an image with the private API and worker. Terraform manages the project.'
]

async function build(){
 const browser = await chromium.launch({channel:'chrome'})
 try {
  const page = await browser.newPage({viewport:{width:1440,height:940}})
  await page.addScriptTag({path:'.local/node_modules/mermaid/dist/mermaid.min.js'})
  const diagrams=fs.readFileSync('docs/architektura.md','utf8').split('```mermaid').slice(1).map(s=>s.split('```')[0].trim())
  if (diagrams.length !== names.length) throw Error('Unexpected diagram count')
  await page.evaluate(()=>window.mermaid.initialize({
    startOnLoad:false,theme:'base',deterministicIds:true,deterministicIDSeed:'radar',
    themeVariables:{
      fontFamily:'Arial, sans-serif',primaryColor:'#edf4f2',primaryTextColor:'#102a40',
      primaryBorderColor:'#1d5862',lineColor:'#3c596c',secondaryColor:'#ffedc8',
      tertiaryColor:'#f2f6fa',clusterBkg:'#faf8f1',clusterBorder:'#a7a596',edgeLabelBackground:'#fff'
    },
    flowchart:{nodeSpacing:48,rankSpacing:60,htmlLabels:false}
  }))
  const svgs=[]
  for(const [index,diagram] of diagrams.entries()){
    const svg=await page.evaluate(async({index,diagram})=>
      (await window.mermaid.render('figure'+index,diagram)).svg,{index,diagram})
    svgs.push('<section hidden><p>'+captions[index]+'</p><div>'+svg+'</div></section>')
  }
  const html=`<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>News Radar • Architecture</title>
<style>
*{box-sizing:border-box}body{margin:0;font:15px system-ui;color:#162636;background:#fff}
header{display:flex;align-items:center;gap:22px;padding:14px 3%;background:#faf8f1;color:#1d201e;border-bottom:3px double;flex-wrap:wrap}
b{font: bold 27px Georgia,serif;letter-spacing:-1px}b span{font-style:italic; color:#bf3419}nav{display:flex;flex-wrap:wrap;gap:3px}
button{color:inherit;background:transparent;border:0;cursor:pointer;font:inherit;padding:9px 12px}
button:hover,#zoom{background:#e5e2d9}button[aria-pressed=true]{color:white;background:#1d201e}
#zoom{margin-left:auto}section>p{text-align:center;font-size:16px;margin:12px auto;padding:0 12px}
section>div{height:calc(100dvh - 135px);overflow:auto;padding:0 16px}
.edgeLabel rect.background{opacity:1!important;fill:#fff!important;stroke:#fff!important;stroke-width:3px!important}
section>div>svg{width:100%!important;height:100%!important;max-width:none!important}
body.large section>div>svg{width:170%!important;height:170%!important}
@media(max-width:1050px){header{gap:7px;padding:9px}nav{order:3}button{padding:7px;font-size:13px}section>p{font-size:13px}section>div{height:68dvh}}
@media print{header{display:none}section[hidden],section{display:block;break-after:page}section>div{height:85vh}}
</style>
<header><b>News<span>Radar</span></b>
<nav>${names.map(n=>'<button>'+n+'</button>').join('')}</nav>
<button id="zoom">Zoom in</button></header>
${svgs.join('\n')}
<script>
const buttons=[...document.querySelectorAll('nav button')], views=[...document.querySelectorAll('section')],zoom=document.getElementById('zoom')
let index=0
function show(i){
 index=(i+buttons.length)%buttons.length
 views.forEach((v,n)=>{v.hidden=n!==index;buttons[n].setAttribute('aria-pressed',String(n===index))})
 document.body.classList.remove('large')
 zoom.textContent='Zoom in'
}
buttons.forEach((b,n)=>b.onclick=()=>show(n))
zoom.onclick=()=>zoom.textContent=document.body.classList.toggle('large')?'Fit to screen':'Zoom in'
document.onkeydown=e=>{if(e.key==='ArrowRight')show(index+1);if(e.key==='ArrowLeft')show(index-1)}
show(0)
</script></html>`
  fs.writeFileSync('docs/diagramy.html',html)
  await page.setContent(html)
  for(const [index,name] of names.entries()){
    await page.locator('nav button').nth(index).click()
    await page.locator('section:visible > div > svg').waitFor()
    await page.screenshot({path:'.local/diagram-'+index+'.png'})
    console.log(name)
  }
 } finally {await browser.close()}
}
build().catch(e=>{console.error(e);process.exitCode=1})
