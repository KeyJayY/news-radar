export type Article = {
  id: string
  title: string
  url: string
  summary: string
  source: string
  topic: string
  sentiment: -1 | 0 | 1
  ts: number
}

export type Snapshot = {
  articles: Article[]
  sources: string[]
  cloud: boolean
  demo: boolean
  updated: number
  errors: string[]
}

export const palette = ['#b3f55e', '#79b5ff', '#ad90fc', '#ffb765', '#55decb']
export const moods = [
  {value: 1, name: 'Pozytywny', color: palette[0]},
  {value: 0, name: 'Neutralny', color: '#8198ba'},
  {value: -1, name: 'Negatywny', color: '#ff8686'},
]

export function buckets(items: Article[], start: number, duration: number, n: number) {
  const values = Array<number>(n).fill(0)
  for (const item of items) {
    const index = Math.floor((item.ts - start) / duration * n)
    if (index >= 0 && index < n) values[index]++
  }
  return values
}

export function ranking(items: Article[]) {
  const groups = new Map<string, Article[]>()
  for (const item of items) {
    if (!groups.has(item.topic)) groups.set(item.topic, [])
    groups.get(item.topic)!.push(item)
  }
  return [...groups].sort((a,b) => b[1].length - a[1].length)
}

export function timeLabel(ts: number, day = false) {
  const date = new Date(ts * 1000)
  return day ? date.toLocaleDateString('pl', {month:'short', day:'numeric'}) :
    date.toLocaleTimeString('pl', {hour:'2-digit', minute:'2-digit'})
}

export function age(ts: number, now: number) {
  const m = Math.floor((now - ts) / 60)
  return m < 1 ? 'teraz' : m < 60 ? m + ' min temu' :
    m < 1440 ? Math.floor(m / 60) + ' godz. temu' : timeLabel(ts, true)
}

export function matches(article: Article, query: string) {
  const text = [article.title, article.summary, article.source, article.topic].join(' ').toLowerCase()
  return text.includes(query.trim().toLowerCase())
}

// Rank coverage by vocabulary shared between headlines. Avoid same-outlet copies.
function tokens(title: string) {
  return new Set(title.toLowerCase().match(/[\p{L}\d]{4,}/gu)?.filter(
    word => !['przez','który','które','jest','przed','tego','więcej','jego','tylko','wiemy','będzie','oraz','roku','relacja'].includes(word)
  ).map(word => word.slice(0,6)))
}

export function similar(article: Article, items: Article[]) {
  const base = tokens(article.title)
  return items.filter(a => a.source !== article.source).map(a => {
    const terms = tokens(a.title)
    const common = [...terms].filter(t => base.has(t)).length
    return {a, score: common < 2 ? 0 : common / (base.size + terms.size - common)}
  }).filter(r => r.score >= 0.14).sort((a,b) => b.score - a.score).slice(0,4).map(r => r.a)
}
