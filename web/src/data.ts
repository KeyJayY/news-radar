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
  readOnly?: boolean
  demo: boolean
  updated: number
  errors: string[]
  errorDetails?: Record<string,string>
}

export const palette = ['#df4526', '#eaae31', '#1d5862']
export const moods = [
  {value: 1, name: 'Pozytywny', color: palette[2]},
  {value: 0, name: 'Neutralny', color: '#aaa79b'},
  {value: -1, name: 'Negatywny', color: palette[0]},
]

export function buckets(items: Article[], start: number, duration: number, n: number) {
  const values = Array<number>(n).fill(0)
  for (const item of items) {
    const index = Math.floor((item.ts - start) / duration * n)
    if (item.ts === start+duration) values[n-1]++
    else if (index >= 0 && index < n) values[index]++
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
