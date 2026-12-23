import {useRef, useState} from 'react'
import {Outlet} from './feed'
import {ArrowDown, ArrowUpDown, ArrowUpRight, Info, X} from 'lucide-react'
import {buckets, moods, palette, timeLabel, type Article, type ranking} from './data'

type Series = {items: Article[], ranks: ReturnType<typeof ranking>, now:number, hours:number}

// Cubic segments with horizontal tangents never overshoot a bucket count.
function curve(values:number[], max:number, w:number, h:number) {
  const step = w / (values.length-1)
  const y = (i:number) => h - values[i] / max * h
  return values.reduce((path, _, i) => {
    if (!i) return 'M0 ' + y(0)
    const x = step*i
    return path + ' C' + (x-step*0.56) + ' ' + y(i-1) + ' ' + (x-step*0.44) + ' ' + y(i) + ' ' + x + ' ' + y(i)
  }, '')
}

const plural = new Intl.PluralRules('pl')
function countLabel(n:number) {
  switch(plural.select(n)) {
    case 'one': return 'wpis'
    case 'few': return 'wpisy'
    default: return 'wpisów'
  }
}

export function History({items, ranks, now, hours}: Series) {
  const [point,setPoint] = useState<number|null>(null)
  const [hidden,setHidden] = useState<string[]>([])
  const duration = hours * 3600, start = now - duration
  const n = hours === 168 ? 28 : 24
  const groups = ranks.slice(0,2)
  if (ranks.length>2) groups.push(['Pozostałe',ranks.slice(2).flatMap(([,rows])=>rows)])
  const series = groups.map(([name, data],i) => ({
    name, color:palette[i], values:buckets(data,start,duration,n),
  }))
  const shown = series.filter(s => !hidden.includes(s.name))
  // Draw tallest cumulative areas first. Matching tangents keep bands from crossing.
  const totals = Array<number>(n).fill(0)
  const layers = shown.map(s=>({...s,top:s.values.map((v,i)=>totals[i]+=v)})).reverse()
  const step = Math.max(1,Math.ceil(Math.max(...totals)/4))
  const max = step * 4
  const at = point === null ? null : Math.min(n-1,point)
  return <section className="card history">
    <div className="title"><h2>Rytm publikacji</h2>
      <button className="total" title="Do wiadomości" aria-label={'Do wiadomości, '+items.length+' '+countLabel(items.length)}
        onClick={()=>{
          const feed=document.getElementById('news')
          feed?.focus({preventScroll:true})
          feed?.scrollIntoView()
        }}>
        <b>{items.length}</b>
        <span>{countLabel(items.length)}</span>
        <span className="jump">Do wiadomości <ArrowDown size={13}/></span>
      </button></div>
    <p className="chart-note">Każdy wpis raz, według głównego tematu.</p>
    <div className="legend">
      {series.map(s => <button key={s.name} aria-pressed={!hidden.includes(s.name)}
        onClick={() => setHidden(hidden.includes(s.name) ? hidden.filter(h=>h!==s.name) :
          shown.length <= 1 ? [] : [...hidden,s.name])}>
          <i style={{background:s.color}}/>{s.name}
        </button>)}
    </div>
    <div className="plot" tabIndex={0} role="group" aria-label="Wykres publikacji. Strzałki w lewo i prawo wybierają przedział."
      onPointerMove={e => {
        const rect = e.currentTarget.getBoundingClientRect()
        setPoint(Math.max(0,Math.floor((e.clientX-rect.x)/rect.width*n)))
      }} onPointerLeave={()=>setPoint(null)} onBlur={()=>setPoint(null)}
      onKeyDown={e => {
        if (e.key === 'Escape') setPoint(null)
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          setPoint(Math.max(0,Math.min(n-1,(at ?? (e.key==='ArrowRight'?-1:n))+(e.key==='ArrowRight'?1:-1))))
        }
      }}>
      {[4,3,2,1,0].map((x,i)=><div className="gridline" key={x} style={{top:i*25+'%'}}><span>{x*step}</span></div>)}
      <svg viewBox="0 0 640 178" preserveAspectRatio="none" aria-hidden
        style={{left:50/n+'%',width:100*(n-1)/n+'%'}}>
        <defs>
          <pattern id="ink" patternUnits="userSpaceOnUse" width="3" height="3">
            <circle cx="1" cy="1" r=".72" fill="#fff" opacity=".29"/>
          </pattern>
        </defs>
        {layers.map(s=>{
          const d = curve(s.top,max,640,178)
          const shape = d+' L640 178 L0 178 Z'
          return <g key={s.name}>
            <path d={shape} fill={s.color}/>
            <path d={shape} fill="url(#ink)"/>
            <path d={d} fill="none" stroke="var(--paper)" strokeWidth="1.5" vectorEffect="non-scaling-stroke"/>
          </g>
        })}
      </svg>
      <div className="ticks">{Array.from({length:hours===168?8:7},(_,i)=>
        <span key={i}>{timeLabel(start + duration * i / (hours===168?7:6),hours===168)}</span>)}</div>
      {at!==null && <div className="crosshair" style={{left:(at+.5)/n*100+'%'}}>
        {layers.map(s=><i style={{top:100*(1-s.top[at]/max)+'%',background:s.color}} key={s.name}/>)}
        <div role="status" className={'tooltip'+(at>=n/2?' reverse':'')}>
          <strong>{timeLabel(start+at*duration/n,true)}, {timeLabel(start+at*duration/n)} – {timeLabel(start+(at+1)*duration/n)}</strong>
          {shown.map(s=><div key={s.name}><i style={{background:s.color}}/>{s.name}<b>{s.values[at]}</b></div>)}
        </div></div>}
    </div>
  </section>
}

export function Topics({ranks,now,hours,onSelect}:Series & {onSelect:(topic:string)=>void}) {
  const [change,setChange] = useState(false)
  const indexDialog = useRef<HTMLDialogElement>(null)
  const topics = ranks.map(([name,items],i)=>{
    const values = buckets(items,now-hours*3600,hours*3600,16)
    const delta = values.reduce((sum,n,index)=>sum+(index<8?-n:n),0)
    return {name,count:items.length,values,delta,color:i<2?palette[i]:palette[2]}
  })
  if (change) topics.sort((a,b)=>b.delta-a.delta)
  const half = hours / 2
  const rows = topics.map(({name,values,count,delta,color},i)=>{
    return <button key={name} onClick={()=>onSelect(name)} title={'Pokaż wiadomości • '+name}>
      <span className="ordinal">{String(i+1).padStart(2,'0')}</span>
      <span>{name}</span>
      <svg viewBox="0 0 78 22" preserveAspectRatio="none" aria-hidden>
        <path d={curve(values,Math.max(1,...values),78,22)} stroke={color} fill="none" strokeWidth="1.8" vectorEffect="non-scaling-stroke"/>
      </svg>
      <b className={!change||!delta?'':delta>0?'gain':'loss'}>
        {change?(delta>0?'+':'')+delta:count}
      </b>
    </button>
  })
  return <section className="card topics">
    <div className="title">
      <h2>{change?'Dynamika tematów':'Popularne tematy'}</h2>
      <button className="rank-sort" onClick={()=>setChange(!change)}
        aria-pressed={change} title={change?'Sortuj według liczby publikacji':'Sortuj według zmiany liczby publikacji'}>
        {change?'Zmiana':'Publikacje'} <ArrowUpDown size={13}/>
      </button>
    </div>
    <p className="chart-note">Jeden wpis może dotyczyć kilku tematów.</p>
    {change && <p className="comparison">Liczba publikacji z ostatnich {half} godz. w porównaniu z poprzednimi {half} godz.</p>}
    <div className="ranking">
      {rows.slice(0,5)}
      {!ranks.length && <p className="hint">Brak publikacji w tym okresie.</p>}
    </div>
    {topics.length>5 && <>
      <button className="all-topics" aria-haspopup="dialog" onClick={()=>indexDialog.current?.showModal()}>
        Wszystkie tematy ({topics.length}) <ArrowUpRight size={15}/>
      </button>
      <dialog ref={indexDialog} className="topic-index" aria-labelledby="topics-heading"
        onClick={e=>{if(e.target===e.currentTarget)indexDialog.current?.close()}}>
        <div className="title">
          <h2 id="topics-heading">{change?'Dynamika tematów':'Wszystkie tematy'}</h2>
          <button className="icon" aria-label="Zamknij tematy" onClick={()=>indexDialog.current?.close()}><X/></button>
        </div>
        <div className="ranking">{rows}</div>
      </dialog>
    </>}
  </section>
}

export function Tone({items,select}:{items:Article[],select:(value:string)=>void}) {
  const [highlight,setHighlight] = useState<number|null>(null)
  let offset = 0
  const stats = moods.map(m => {
    const n = items.filter(a=>a.sentiment===m.value).length
    const share = items.length ? n/items.length*100 : 0
    const part = {...m,n,share,offset}
    offset += share
    return {...part, percent:Math.round(offset)-Math.round(part.offset)}
  })
  const active = stats.find(m=>m.value===highlight)
  return <section className="card tone">
    <div className="title"><h2>Ton wiadomości</h2>
      <details><summary aria-label="Jak obliczamy sentyment?"><Info size={16}/></summary>
        <p>Ton tytułu i opisu RSS ocenia Gemini lub zestaw reguł językowych. Otwórz wiadomość, żeby sprawdzić metodę. Ocena może być błędna.</p></details>
    </div>
    <div className="tone-grid">
      <div className="ring" aria-hidden>
        <svg viewBox="0 0 120 120">
          <circle cx="60" cy="60" r="48" stroke={items.length?"var(--paper)":"var(--line)"} strokeWidth="18" fill="none"/>
          {stats.filter(s=>s.n>0).map(s=>
            <circle key={s.value} cx="60" cy="60" r="48" transform="rotate(-90 60 60)" fill="none"
              stroke={s.color} strokeWidth={highlight===s.value?22:18} pathLength="100"
              strokeDasharray={s.share-(s.share===100?0:Math.min(.6,s.share*.12))+' 100'} strokeDashoffset={-s.offset}
              onMouseEnter={()=>setHighlight(s.value)} onMouseLeave={()=>setHighlight(null)}
              onClick={()=>select(String(s.value))}/>
          )}
        </svg>
        <div><b>{active?.n??items.length}</b>{active?.name??countLabel(items.length)}</div>
      </div>
      <div className="tone-list">{stats.map(s=><button key={s.name} onClick={()=>select(String(s.value))}
        onMouseEnter={()=>setHighlight(s.value)} onMouseLeave={()=>setHighlight(null)}
        onFocus={()=>setHighlight(s.value)} onBlur={()=>setHighlight(null)}>
        <i style={{background:s.color}}/><span>{s.name}</span><b>{s.percent}%</b>
      </button>)}</div>
    </div>
  </section>
}

export function Report({demo}:{demo:boolean}) {
  const [data,setData] = useState<{engine:string,counts:Record<string,number>}>()
  const [state,setState] = useState('idle')
  async function load() {
    setState('loading')
    try {
      const r=await fetch('/api/report?demo='+demo)
      if(!r.ok) throw new Error()
      setData(await r.json())
      setState('done')
    } catch {setState('error')}
  }
  return <section className="card report">
    <div className="title"><h2>Raport źródeł</h2><span>7 dni</span></div>
    {data && <>
      {Object.entries(data.counts).sort((a,b)=>b[1]-a[1]).map(([source,n])=>
        <div className="bar" key={source}><span><Outlet name={source}/>{source}</span>
          <div><div style={{width:100*n/Math.max(1,...Object.values(data.counts))+'%'}}/></div><b>{n}</b></div>)}
      <p className="hint">{Object.keys(data.counts).length?'Liczba publikacji':'Brak danych'} • {data.engine}</p>
    </>}
    {state==='error' && <p role="alert">Nie udało się pobrać raportu.</p>}
    <button className="secondary wide" disabled={state==='loading'} onClick={load}>
      {state==='loading'?'Pobieranie…':data?'Odśwież raport':'Pobierz raport źródeł'}
    </button>
  </section>
}
