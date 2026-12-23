import {createRoot} from 'react-dom/client'
import {useCallback, useEffect, useRef, useState} from 'react'
import {Bookmark, RefreshCw, X} from 'lucide-react'
import '@fontsource-variable/archivo'
import '@fontsource-variable/source-serif-4/standard.css'
import '@fontsource-variable/source-serif-4/standard-italic.css'
import '@fontsource/ibm-plex-mono/500.css'
import {matches, ranking, timeLabel, type Article, type Snapshot} from './data'
import {Feed, Keywords, clear, type Filters} from './feed'
import {History, Report, Tone, Topics} from './charts'
import './style.css'

const tabs = ['Przegląd','Wiadomości','Obserwowane','Zapisane']

function read<T>(key:string, fallback:T):T {
  try {
    const value=JSON.parse(localStorage.getItem('radar.'+key) || 'null')
    return Array.isArray(value)?value as T:fallback
  } catch {return fallback}
}

function App() {
  const [demo,setDemo]=useState(new URLSearchParams(location.search).get('demo')==='true')
  const [data,setData]=useState<Snapshot>()
  const [fault,setFault]=useState(false)
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  const [now,setNow]=useState(Date.now()/1000)
  const [tab,setTab]=useState(0)
  const [hours,setHours]=useState(24)
  const [filters,filter]=useState<Filters>(clear)
  const [allSaved,setSaved]=useState(()=>read<Article[]>('saved',[]))
  const [words,setWords]=useState(()=>read<string[]>('watch',[]))
  const queueTimer=useRef<number|undefined>(undefined)
  const seq=useRef(0)

  function persist(key:string,values:unknown[]) {
    try {localStorage.setItem('radar.'+key,JSON.stringify(values))}
    catch {setNotice('Przeglądarka nie pozwala zapisać ustawień. Zmiany pozostaną do zamknięcia strony.')}
  }

  const load=useCallback(async()=>{
    const request=++seq.current
    try {
      const response=await fetch('/api/news?demo='+demo,{signal:AbortSignal.timeout(30000)})
      if(!response.ok) throw new Error()
      const news:Snapshot=await response.json()
      if(seq.current!==request) return
      setData(news)
      setNow(Date.now()/1000)
      setFault(false)
    } catch {if(seq.current===request)setFault(true)}
  },[demo])

  useEffect(()=>{
    load()
    const timer=window.setInterval(()=>{if(!document.hidden)load()},90000)
    const visible=()=>{if(!document.hidden)load()}
    document.addEventListener('visibilitychange',visible)
    return ()=>{
      seq.current++
      clearInterval(timer)
      clearTimeout(queueTimer.current)
      document.removeEventListener('visibilitychange',visible)
    }
  },[load])
  useEffect(()=>{
    if(notice) {
      const timer=setTimeout(()=>setNotice(''),6000)
      return ()=>clearTimeout(timer)
    }
  },[notice])

  async function collect() {
    setBusy(true)
    try {
      const res=await fetch('/api/collect',{method:'POST',signal:AbortSignal.timeout(60000)})
      if(res.status===429) {setNotice('Aktualizacja była przed chwilą. Spróbuj ponownie za moment.');return}
      if(res.status===503) await load()
      if(!res.ok) throw new Error()
      const result=await res.json()
      setNotice((result.queued?'Wpisy w kolejce • ':'Nowe publikacje • ')+result.added)
      if(result.queued){
        clearTimeout(queueTimer.current)
        queueTimer.current=window.setTimeout(load,15000)
        await new Promise(resolve=>setTimeout(resolve,3000))
      }
      await load()
    } catch {setNotice('Nie udało się odświeżyć kanałów RSS. Spróbuj ponownie.')}
    finally {setBusy(false)}
  }

  function switchMode(value:boolean) {
    if(value===demo)return
    const url=new URL(location.href)
    if(value)url.searchParams.set('demo','true')
    else url.searchParams.delete('demo')
    history.replaceState(null,'',url)
    setDemo(value)
    setData(undefined)
    setFault(false)
    setNotice('')
    filter(clear)
  }

  const canCollect=Boolean(data && !data.readOnly && !demo)
  const pool=data?.articles??[]
  const current=new Map(pool.map(article=>[article.id,article]))
  const saved=allSaved.filter(a=>a.id.startsWith('demo-')===demo).map(a=>current.get(a.id)??a)
  function save(a:Article) {
    const next=allSaved.some(x=>x.id===a.id)?allSaved.filter(x=>x.id!==a.id):[a,...allSaved]
    setSaved(next)
    persist('saved',next)
  }
  const keywords=<Keywords words={words} set={w=>{setWords(w);persist('watch',w)}}/>
  const all=pool.filter(a=>a.ts>=now-hours*3600)
  const items=tab===3?saved:tab===2?all.filter(a=>words.some(w=>matches(a,w))):all
  const chartProps={items:all,now,hours}
  const empty=tab===3?'Kliknij zakładkę przy wiadomości, aby zapisać ją w tej przeglądarce.':
    tab===2?(words.length?'Żadna wiadomość w tym okresie nie pasuje do obserwowanych fraz.':'Dodaj frazę, aby obserwować wiadomości.'):
    'Brak wiadomości w tym okresie. Wybierz szerszy zakres dat.'
  const heading=['Najnowsze wiadomości','Wszystkie wiadomości','Pasujące wiadomości','Zapisane wiadomości'][tab]
  function browse(next:number,fields=clear) {
    filter(fields)
    setTab(next)
    window.scrollTo({top:0})
  }
  const report=<Report key={String(demo)} demo={demo}/>
  return <>
    <header className="wrap">
      <div className="masthead">
        <div className="subtitle">
          <time>{new Date(now*1000).toLocaleDateString('pl',{weekday:'long',day:'numeric',month:'long',year:'numeric'})}</time>
          <span>{demo?'Wydanie demonstracyjne':data?.updated?'Aktualizacja '+timeLabel(data.updated):'Monitor wiadomości'}
            {data && <> · {data.sources.length-data.errors.length}/{data.sources.length} źródeł</>}</span>
        </div>
        <h1><button className="brand" aria-label="News Radar" onClick={()=>browse(0)}>News<img alt="" src="/radar.svg"/><em>Radar</em></button></h1>
        <div className="modes" aria-label="Tryb danych">
          <button aria-pressed={!demo} disabled={busy} onClick={()=>switchMode(false)}><i/>Live</button>
          <button aria-pressed={demo} disabled={busy} onClick={()=>switchMode(true)}>Demo</button>
          <button aria-label="Odśwież" className="icon refresh" title={canCollect?'Pobierz wiadomości z RSS':'Odśwież podgląd'} disabled={busy}
            onClick={canCollect?collect:load}><RefreshCw className={busy?'spin':''}/></button>
        </div>
      </div>
      <div className="sections">
        <nav aria-label="Sekcje">{tabs.map((label,i)=>
          <button key={i} aria-current={tab===i?'page':undefined} onClick={()=>browse(i)}>
            {i===3&&<Bookmark size={15}/>}{label}{i===3&&!!saved.length&&<small>{saved.length}</small>}
          </button>)}</nav>
        {tab!==3 ? <div className="period" aria-label="Zakres czasu">
          {[6,24,168].map(h=><button key={h} aria-pressed={hours===h} onClick={()=>setHours(h)}>{h===168?'7 dni':h+' godz.'}</button>)}
        </div> : <span className="hint">Zapisane w tej przeglądarce</span>}
      </div>
    </header>
    <main className="wrap">
      {demo && <div className="banner">Wydanie demo zawiera fikcyjne wiadomości. <button onClick={()=>switchMode(false)}>Wróć do Live</button></div>}
      {fault && <div className="banner" role="alert">Brak połączenia z API. {data&&'Widoczne są ostatnie pobrane dane.'}<button onClick={load}>Spróbuj ponownie</button></div>}
      {data?.bankierSection && <div className="banner">Z Bankiera pobieramy tylko dział „{data.bankierSection === 'gielda' ? 'giełda' : data.bankierSection}”.</div>}
      {!!data?.errors.length && <div className="banner">Niedostępne źródła • {data.errors.map(name=>data.errorDetails?.[name]?name+' ('+data.errorDetails[name]+')':name).join(', ')}</div>}
      {!data&&!fault&&tab!==3 && <div className="empty" role="status">Ładowanie wiadomości…</div>}
      {data && pool.length===0 && tab!==3 && !demo && <div className="card welcome">
        <img src="/radar.svg" alt="" width="50"/>
        <h2>Czekamy na pierwsze publikacje</h2>
        <p>{canCollect?'Uruchom pobieranie z kanałów RSS lub poznaj panel na przykładowych danych.':'Wiadomości są pobierane automatycznie co 15 minut.'}</p>
        <div className="actions">{canCollect && <button className="primary" disabled={busy} onClick={collect}>{busy?'Pobieranie…':'Pobierz wiadomości'}</button>}
        <button className="secondary" disabled={busy} onClick={()=>switchMode(true)}>Pokaż demo</button></div>
      </div>}
      {((data&&pool.length>0)||tab===3) && <>
        {tab===0 && <div className="layout overview">
          <History {...chartProps} ranks={ranking(all,true)}/>
          <Topics {...chartProps} ranks={ranking(all)} onSelect={topic=>browse(1,{...clear,topic})}/>
        </div>}
        <div className={'layout lists tab'+tab}>
          <Feed key={tab+String(demo)} {...{items,pool,now,saved,save,heading,filters,filter,empty}} sources={data?.sources??[]}/>
          <aside>
            {tab===0 && <Tone items={all} select={mood=>browse(1,{...clear,mood})}/>}
            {tab===1 && report}
            {keywords}
            {tab===0 && report}
          </aside>
        </div>
      </>}
    </main>
    {notice && <div className="toast" role="status">{notice}<button onClick={()=>setNotice('')} aria-label="Zamknij"><X size={16}/></button></div>}
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)

