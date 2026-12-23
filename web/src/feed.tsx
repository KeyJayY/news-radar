import {useEffect, useRef, useState} from 'react'
import {ArrowUpRight, Bookmark, ChevronDown, ExternalLink, Plus, Search, SlidersHorizontal, X} from 'lucide-react'
import {timeLabel, matches, moods, similar, topicsOf, type Article} from './data'

// Local monograms keep the reader usable offline and avoid tracking by publishers.
const marks: Record<string,[string,string,string?]> = {
  TVN24:['24','#174cac'],
  'Polsat News':['P','#ea791a'],
  RMF24:['RMF','#ffda1a','#152c71'],
  Interia:['i','#df2b32'],
  WP:['wp','#dc1827'],
  Onet:['O','#ffca05','#171717'],
  'TVP Info':['TVP','#be1e28'],
  'Money.pl':['m','#cf132e'],
  'Business Insider':['BI','#113850'],
  Defence24:['D','#465840'],
  Antyweb:['aw','#242624'],
  "Spider's Web":['SW','#1c1c1c'],
  Niebezpiecznik:['N!','#bd262b'],
  Bankier:['B','#165396'],
  'Nauka w Polsce':['N','#137d78'],
}

export function Outlet({name}:{name:string}) {
  const [label,background,color='#fff'] = marks[name] ?? [name.charAt(0),'#527284']
  return <span aria-hidden className="outlet" data-mark={label} style={{background,color}}><span>{label}</span></span>
}

function Mood({value}:{value:number}) {
  const m=moods.find(m=>m.value===value)!
  return <span className="mood"><i style={{background:m.color}}/><span>{m.name}</span></span>
}

function ArticleTopics({article}:{article:Article}) {
  return <span className="article-topics">
    {topicsOf(article).map(name=><span key={name} className="topic">{name}</span>)}
  </span>
}

type ListProps = {
  pool: Article[]
  now: number
  saved: Article[]
  save: (article:Article)=>void
}

function Details({article, pool, saved, save, set}:ListProps & {article:Article,set:(a?:Article)=>void}) {
  const ref = useRef<HTMLDialogElement>(null)
  const related = similar(article,pool)
  const active = saved.some(a=>a.id===article.id)
  useEffect(()=>{
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  },[])
  return <dialog ref={ref} aria-labelledby="headline" onCancel={()=>set()}
    onClick={e=>{if(e.target===e.currentTarget)set()}}>
    <div className="story">
      <div className="title"><span className="by"><Outlet name={article.source}/><span>{article.source}</span></span>
        <button className="icon" aria-label="Zamknij" onClick={()=>set()}><X/></button></div>
      <h2 id="headline">{article.title}</h2>
      <div className="meta"><time>{new Date(article.ts*1000).toLocaleString('pl')}</time>
        <ArticleTopics article={article}/><Mood value={article.sentiment}/></div>
      <p>{article.summary||'Źródło nie udostępniło opisu.'}</p>
      <p className="hint">{article.analysisMethod?.startsWith('gemini-')
        ? <><strong>Ocena tonu · Gemini</strong> — {article.sentimentReason}</>
        : 'Ocena tonu na podstawie reguł językowych.'}</p>
      <div className="actions">
        {/^https?:\/\//i.test(article.url) && <a className="primary" href={article.url} target="_blank" rel="noopener noreferrer">Otwórz artykuł <ExternalLink size={16}/></a>}
        <button className="secondary" onClick={()=>save(article)}><Bookmark size={16} fill={active?'currentColor':'none'}/>{active?'Usuń z zapisanych':'Zapisz'}</button>
      </div>
      <h3>Podobne nagłówki w innych mediach</h3>
      {related.length===0 && <p className="hint">Nie znaleziono podobnych nagłówków.</p>}
      {related.map(a=><button key={a.id} className="related" onClick={()=>{set(a);ref.current?.scrollTo(0,0)}}>
        <span className="by"><Outlet name={a.source}/><span>{a.source}</span><Mood value={a.sentiment}/></span>
        <span>{a.title} <ArrowUpRight size={14}/></span>
      </button>)}
    </div>
  </dialog>
}

export type Filters = {topic:string,also?:string,mood:string,source:string,query:string}
export const clear:Filters = {topic:'',mood:'',source:'',query:''}
export function Feed(props:ListProps & {
  items:Article[],heading:string,filters:Filters,filter:(f:Filters)=>void,sources:string[],empty:string,
}) {
  const {items,heading,saved,save,now,pool,filters,filter,sources,empty}=props
  const [article,setArticle]=useState<Article>()
  const [show,setShow]=useState(Boolean(filters.topic||filters.source||filters.mood))
  const [limit,setLimit]=useState(12)
  const {topic,also,mood,source,query}=filters
  const topicOptions=[...new Set([...pool,...items].flatMap(topicsOf))].sort((a,b)=>a.localeCompare(b,'pl'))
  const relatedTopics=new Set(topic ? items.filter(a=>topicsOf(a).includes(topic)).flatMap(topicsOf) : [])
  relatedTopics.delete(topic)
  if(also) relatedTopics.add(also)
  const filtered=items.filter(a=>(!topic||topicsOf(a).includes(topic))&&(!also||topicsOf(a).includes(also))&&(!source||source===a.source)&&
    (!mood||String(a.sentiment)===mood)&&matches(a,query))
  const selected=[source,[topic,also].filter(Boolean).join(' + '),moods.find(m=>String(m.value)===mood)?.name].filter(Boolean)
  const hasFilters=selected.length>0 || query!==''
  useEffect(()=>setLimit(12),[filters])
  return <section className="card feed" id="news" tabIndex={-1} aria-labelledby="feed-title">
    <div className="title">
      <h2 id="feed-title">{heading}<small>{filtered.length}</small></h2>
      <div className="searchbox">
        <label><Search size={16}/><input aria-label="Szukaj wiadomości" type="search" placeholder="Szukaj…" value={query} onChange={e=>filter({...filters,query:e.target.value})}/></label>
        <button className="icon" aria-label="Filtry" title="Filtry" aria-controls="filters"
          aria-expanded={show} onClick={()=>setShow(!show)}><SlidersHorizontal/></button>
      </div>
    </div>
    <div id="filters" className="filters" hidden={!show}>
      <select aria-label="Temat" value={topic} onChange={e=>filter({...filters,topic:e.target.value,also:''})}>
        <option value="">Wszystkie tematy</option>
        {topicOptions.map(t=><option key={t}>{t}</option>)}
      </select>
      {relatedTopics.size>0 && <select aria-label="Drugi temat" value={also??''} onChange={e=>filter({...filters,also:e.target.value})}>
        <option value="">+ Drugi temat</option>
        {[...relatedTopics].sort((a,b)=>a.localeCompare(b,'pl')).map(t=><option key={t}>{t}</option>)}
      </select>}
      <select aria-label="Źródło" value={source} onChange={e=>filter({...filters,source:e.target.value})}>
        <option value="">Wszystkie źródła</option>
        {[...new Set([...sources,...items.map(a=>a.source)])].sort().map(s=><option key={s}>{s}</option>)}
      </select>
      <select aria-label="Sentyment" value={mood} onChange={e=>filter({...filters,mood:e.target.value})}>
        <option value="">Każdy sentyment</option>
        {moods.map(m=><option key={m.value} value={m.value}>{m.name}</option>)}
      </select>
    </div>
    {selected.length>0 && filtered.length>0 && <div className="selection">
      <span>{selected.join(' · ')}</span>
      <button onClick={()=>filter({...clear,query})}>Wyczyść filtry <X size={14}/></button>
    </div>}
    {!filtered.length && <div className="empty">
      {hasFilters?<><p>Nie znaleziono dopasowań.</p><button className="secondary" onClick={()=>filter(clear)}>Wyczyść filtry</button></>:empty}
    </div>}
    {filtered.slice(0,limit).map((a,i)=>{
      const lead=i===0&&!hasFilters
      const active=saved.some(x=>x.id===a.id)
      return <div key={a.id} className={lead?"entry lead":"entry"}>
        <button className="entry-body" onClick={()=>setArticle(a)}>
          <span>
            <span className="meta">
              <span className="publisher">
                <strong><Outlet name={a.source}/><span>{a.source}</span></strong>
                <time dateTime={new Date(a.ts*1000).toISOString()} title={new Date(a.ts*1000).toLocaleString('pl')}>
                  {timeLabel(a.ts)}{new Date(a.ts*1000).toDateString()!==new Date(now*1000).toDateString()&&<small>{timeLabel(a.ts,true)}</small>}
                </time>
              </span>
              <ArticleTopics article={a}/>
              <Mood value={a.sentiment}/>
            </span>
            <span className="headline">{a.title}</span>
            {lead && a.summary && a.summary!==a.title && <span className="standfirst">{a.summary}</span>}
          </span>
        </button>
        <button className="save" aria-pressed={active} title={active?'Usuń z zapisanych':'Zapisz'} aria-label={(active?'Usuń z zapisanych • ':'Zapisz • ')+a.title} onClick={()=>save(a)}><Bookmark fill={active?'currentColor':'none'}/></button>
      </div>
    })}
    {filtered.length>limit && <button className="more" onClick={()=>setLimit(limit+12)}>Pokaż więcej <ChevronDown size={16}/></button>}
    {article && <Details {...props} article={article} set={setArticle}/>}
  </section>
}

export function Keywords({words,set,focus=false}:{words:string[],set:(words:string[])=>void,focus?:boolean}) {
  const [text,setText]=useState('')
  const clean=text.trim()
  const duplicate=words.some(w=>w.toLowerCase()===clean.toLowerCase())
  return <section className="card keywords">
    <h2>Obserwowane frazy</h2>
    <p className="hint">Śledź publikacje zawierające wybrane słowa w tytule, opisie, źródle lub temacie.</p>
    <form onSubmit={e=>{e.preventDefault();if(clean&&!duplicate){set([...words,clean]);setText('')}}}>
      <input placeholder="Dodaj frazę…" aria-label="Nowa fraza" maxLength={70} value={text} onChange={e=>setText(e.target.value)} autoFocus={focus}/>
      <button className="primary" aria-label="Dodaj frazę" disabled={!clean||duplicate}><Plus size={18}/></button>
    </form>
    {duplicate && <p className="hint">Już obserwujesz tę frazę.</p>}
    <div className="chips">{words.map(w=><button key={w} aria-label={'Przestań obserwować '+w} onClick={()=>set(words.filter(x=>x!==w))}>{w}<X size={14}/></button>)}</div>
  </section>
}
