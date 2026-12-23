import {useState} from 'react'
import {Activity, ArrowUpDown, ChartNoAxesColumn, Info, PieChart, TrendingUp} from 'lucide-react'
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

export function History({items, ranks, now, hours}: Series) {
  const [point,setPoint] = useState<number|null>(null)
  const [hidden,setHidden] = useState<string[]>([])
  const duration = hours * 3600, start = now - duration
  const n = hours === 168 ? 28 : 24
  const series = [['Wszystkie', items] as const, ...ranks.slice(0,2)].map(([name, data],i) => ({
    name, color:palette[i], values:buckets(data,start,duration,n),
  }))
  const shown = series.filter(s => !hidden.includes(s.name))
  const step = Math.max(1,Math.ceil(Math.max(0,...shown.flatMap(s=>s.values))/4))
  const max = step * 4
  const at = point === null ? null : Math.min(n-1,point)
  return <section className="card history">
    <div className="title"><h2><Activity/>Aktywność mediów</h2>
      <span className="total"><b>{items.length}</b> publikacji</span></div>
    <div className="legend">
      {series.map(s => <button key={s.name} aria-pressed={!hidden.includes(s.name)}
        onClick={() => setHidden(hidden.includes(s.name) ? hidden.filter(h=>h!==s.name) :
          shown.length === 1 ? [] : [...hidden,s.name])}>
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
          <linearGradient id="wash" x1="0" x2="0" y1="0" y2="1">
            <stop stopColor={palette[0]} stopOpacity=".22"/><stop offset="1" stopColor={palette[0]} stopOpacity=".008"/>
          </linearGradient>
        </defs>
        {shown.map(s=>{
          const d = curve(s.values,max,640,178)
          return <g key={s.name}>
            {s.name==='Wszystkie' && <path d={d+' L640 178 L0 178 Z'} fill="url(#wash)"/>}
            <path d={d} fill="none" stroke={s.color} strokeWidth={s.name==='Wszystkie'?2.4:1.75} vectorEffect="non-scaling-stroke"/>
          </g>
        })}
      </svg>
      <div className="ticks">{Array.from({length:hours===168?8:7},(_,i)=>
        <span key={i}>{timeLabel(start + duration * i / (hours===168?7:6),hours===168)}</span>)}</div>
      {at!==null && <div className="crosshair" style={{left:(at+.5)/n*100+'%'}}>
        {shown.map(s=><i style={{top:100*(1-s.values[at]/max)+'%',background:s.color}} key={s.name}/>)}
        <div role="status" className={'tooltip'+(at>=n/2?' reverse':'')}>
          <strong>{timeLabel(start+at*duration/n,true)}, {timeLabel(start+at*duration/n)} – {timeLabel(start+(at+1)*duration/n)}</strong>
          {shown.map(s=><div key={s.name}><i style={{background:s.color}}/>{s.name}<b>{s.values[at]}</b></div>)}
        </div></div>}
    </div>
  </section>
}

export function Topics({ranks,now,hours,onSelect}:Series & {onSelect:(topic:string)=>void}) {
  const [change,setChange] = useState(false)
  const topics = ranks.map(([name,items],i)=>{
    const values = buckets(items,now-hours*3600,hours*3600,16)
    const delta = values.reduce((sum,n,index)=>sum+(index<8?-n:n),0)
    return {name,count:items.length,values,delta,color:palette[(i+1)%palette.length]}
  })
  if (change) topics.sort((a,b)=>b.delta-a.delta)
  const half = hours / 2
  return <section className="card topics">
    <div className="title">
      <h2><TrendingUp/>{change?'Dynamika tematów':'Popularne tematy'}</h2>
      <button className="rank-sort" onClick={()=>setChange(!change)}
        aria-pressed={change} title={change?'Sortuj według liczby publikacji':'Sortuj według zmiany liczby publikacji'}>
        {change?'Zmiana':'Publikacje'} <ArrowUpDown size={13}/>
      </button>
    </div>
    {change && <p className="comparison">Liczba publikacji z ostatnich {half} godz. w porównaniu z poprzednimi {half} godz.</p>}
    <div className="ranking">
      {topics.slice(0,5).map(({name,values,count,delta,color},i)=>{
        return <button key={name} onClick={()=>onSelect(name)} title={'Pokaż wiadomości • '+name}>
          <span className="ordinal">{'0'+(i+1)}</span>
          <span>{name}</span>
          <svg viewBox="0 0 78 22" preserveAspectRatio="none" aria-hidden>
            <path d={curve(values,Math.max(1,...values),78,22)} stroke={color} fill="none" strokeWidth="1.7" vectorEffect="non-scaling-stroke"/>
          </svg>
          <b className={!change||!delta?'':delta>0?'gain':'loss'}>
            {change?(delta>0?'+':'')+delta:count}
          </b>
        </button>
      })}
      {!ranks.length && <p className="hint">Brak publikacji w tym okresie.</p>}
    </div>
  </section>
}

export function Tone({items,select}:{items:Article[],select:(value:string)=>void}) {
  let offset = 0
  const stats = moods.map(m => {
    const n = items.filter(a=>a.sentiment===m.value).length
    const share = items.length ? n/items.length*100 : 0
    const part = {...m,n,share,offset}
    offset += share
    return {...part, percent:Math.round(offset)-Math.round(part.offset)}
  })
  return <section className="card tone">
    <div className="title"><h2><PieChart/>Sentyment</h2>
      <details><summary aria-label="Jak obliczamy sentyment?"><Info size={16}/></summary>
        <p>Orientacyjna ocena na podstawie słów w tytule i opisie RSS. Algorytm może mylnie ocenić kontekst.</p></details>
    </div>
    <div className="tone-grid">
      <div className="ring">
        <svg viewBox="0 0 120 120" aria-hidden>
          <circle cx="60" cy="60" r="52" stroke="var(--line)" strokeWidth="12" fill="none"/>
          {stats.map(s=><circle key={s.name} cx="60" cy="60" r="52" transform="rotate(-90 60 60)" fill="none" stroke={s.color}
            strokeWidth="12" pathLength="100" strokeDasharray={Math.max(0,s.share-Math.min(.85,s.share*.1))+' 100'} strokeDashoffset={-s.offset}/>)}
        </svg>
        <div><b>{items.length}</b> publikacji</div>
      </div>
      <div className="tone-list">{stats.map(s=><button key={s.name} onClick={()=>select(String(s.value))}>
        <i style={{background:s.color}}/>{s.name}<b>{s.percent}%</b>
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
    <div className="title"><h2><ChartNoAxesColumn/>Raport źródeł</h2><span>7 dni</span></div>
    {data && <>
      {Object.entries(data.counts).sort((a,b)=>b[1]-a[1]).map(([source,n])=>
        <div className="bar" key={source}><span>{source}</span>
          <div><div style={{width:100*n/Math.max(1,...Object.values(data.counts))+'%'}}/></div><b>{n}</b></div>)}
      <p className="hint">{Object.keys(data.counts).length?'Liczba publikacji':'Brak danych'} • {data.engine}</p>
    </>}
    {state==='error' && <p role="alert">Nie udało się pobrać raportu.</p>}
    <button className="secondary wide" disabled={state==='loading'} onClick={load}>
      {state==='loading'?'Pobieranie…':data?'Odśwież raport':'Pobierz raport źródeł'}
    </button>
  </section>
}
