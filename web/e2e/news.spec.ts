import {test, expect} from '@playwright/test'

test.beforeEach(async({page})=>{
  await page.goto('/')
  await expect(page.locator('.entry-body').first()).toBeVisible()
})

test('chart, report and topic filters', async({page})=>{
  const button = (name:string)=>page.getByRole('button',{name,exact:true})
  await button('7 dni').click()
  await expect(page.locator('.total b')).toHaveText('720')
  await page.locator('.plot').press('ArrowRight')
  await expect(page.locator('.tooltip')).toBeVisible()
  await page.locator('.plot').press('Escape')
  await button('Pobierz raport źródeł').click()
  await expect(page.locator('.report .bar')).toHaveCount(15)
  await page.locator('.rank-sort').click()
  await expect(page.getByRole('heading',{name:'Dynamika tematów'})).toBeVisible()
  const changes = (await page.locator('.topics > .ranking button b').allTextContents()).map(Number)
  expect(changes).toEqual([...changes].sort((a,b)=>b-a))
  await page.locator('.ranking button').first().click()
  const topic = await page.getByLabel('Temat',{exact:true}).inputValue()
  expect(topic).not.toEqual('')
  await expect(page.locator('.entry .article-topics').first()).toContainText(topic)
  await page.getByLabel('Szukaj wiadomości').fill('@@nothing@@')
  await expect(page.locator('.entry')).toHaveCount(0)
  await button('Wyczyść filtry').click()
  await expect(page.locator('.entry')).toHaveCount(12)
  await button('Pokaż więcej').click()
  await expect(page.locator('.entry')).toHaveCount(24)
})

test('reader, persisted bookmarks and keyword watch', async({page})=>{
  const first = page.locator('.entry-body').first()
  const title = await first.locator('.headline').innerText()
  await first.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading').first()).toHaveText(title)
  await dialog.getByRole('button',{name:'Zapisz',exact:true}).click()
  await page.keyboard.press('Escape')
  await page.getByLabel('Nowa fraza').fill('uczelnie')
  await page.getByRole('button',{name:'Dodaj frazę'}).click()
  await page.reload()
  await page.locator('nav').getByText('Zapisane').click()
  await expect(page.locator('.entry')).toHaveCount(1)
  await expect(first.locator('.headline')).toHaveText(title)
  await page.locator('.save').click()
  await expect(page.locator('.entry')).toHaveCount(0)
  await page.locator('nav').getByText('Obserwowane').click()
  await expect(first).toContainText('uczelnie')
  await page.getByLabel('Przestań obserwować uczelnie').click()
  await expect(page.locator('.entry')).toHaveCount(0)
})

test('legacy links only show the live dashboard and real bookmarks', async({page}, info)=>{
  await page.evaluate(()=>document.fonts.ready)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width)
  await page.screenshot({path:'../.local/'+info.project.name+'.png'})
  const first = page.locator('.entry-body').first()
  const headline = await first.locator('.headline').innerText()
  await page.locator('.save').first().click()
  await page.evaluate(()=>{
    const saved=JSON.parse(localStorage.getItem('radar.saved')!)
    localStorage.setItem('radar.saved',JSON.stringify([...saved,{...saved[0],id:'demo-1',url:'',title:'Fikcyjny wpis'}]))
  })
  await page.goto('/?demo=true')
  await expect(page.locator('.live')).toHaveText('Live')
  await expect(page.getByText(/demo|demonstracyjne/i)).toHaveCount(0)
  await expect(first.locator('.headline')).toHaveText(headline)
  await page.locator('nav').getByText('Zapisane').click()
  await expect(page.locator('.entry')).toHaveCount(1)
  await expect(first.locator('.headline')).toHaveText(headline)
})


test('stacked topics and sentiment agree with displayed data', async({page})=>{
  const legend = page.locator('.legend button')
  await expect(legend).toHaveCount(3)
  await expect(page.locator('.ring circle')).toHaveCount(4)
  await expect(page.locator('.ring b')).toHaveText(await page.locator('.total b').innerText())
  await expect(page.locator('.entry .outlet')).toHaveCount(12)
  const percentages=await page.locator('.tone-list b').allTextContents()
  expect(percentages.reduce((sum,s)=>sum+parseInt(s),0)).toEqual(100)
  const plot = page.locator('.plot')
  await plot.press('ArrowRight')
  const rows = page.locator('.tooltip div')
  await expect(rows).toHaveCount(3)
  await legend.first().click()
  await expect(legend.first()).toHaveAttribute('aria-pressed','false')
  await plot.press('ArrowRight')
  await expect(rows).toHaveCount(2)
  await plot.press('Escape')
  await page.locator('.tone-list button').first().click()
  await expect(page.getByLabel('Sentyment',{exact:true})).toHaveValue('1')
  await expect(page.locator('.entry .mood').first()).toHaveText('Pozytywny')
})

test('partial RSS failure keeps headlines available until recovery', async({page})=>{
  await page.route('**/api/news',async route=>{
    const response=await route.fetch()
    const data=await response.json()
    await route.fulfill({json:{...data,errors:['Bankier','TVN24'],
      errorDetails:{Bankier:'HTTP 503',TVN24:'HTTP 403'}}})
  })
  await page.reload()
  await expect(page.locator('.banner')).toContainText('Bankier (HTTP 503), TVN24 (HTTP 403)')
  await expect(page.locator('.subtitle')).toContainText('13/15 źródeł')
  await expect(page.locator('.entry')).toHaveCount(12)
  await page.unroute('**/api/news')
  await page.reload()
  await expect(page.locator('.subtitle')).toContainText('15/15 źródeł')
  await expect(page.locator('.banner')).toHaveCount(0)
})

test('open every topic and browse a category outside the top five', async({page})=>{
  const button = page.getByRole('button',{name:'Wszystkie tematy (18)'})
  await button.click()
  const modal = page.getByRole('dialog',{name:'Wszystkie tematy'})
  await expect(modal.locator('.ranking button')).toHaveCount(18)
  await expect(modal.locator('.ordinal').last()).toHaveText('18')
  await page.keyboard.press('Escape')
  await expect(button).toBeFocused()
  await button.click()
  await modal.getByRole('button',{name:/Cyberbezpieczeństwo/}).click()
  await expect(page.getByLabel('Temat',{exact:true})).toHaveValue('Cyberbezpieczeństwo')
  await expect(page.locator('.entry .article-topics').first()).toContainText('Cyberbezpieczeństwo')
})

test('filter new publisher stories and show the correct publisher marks', async({page})=>{
  await page.getByRole('button',{name:'Filtry',exact:true}).click()
  for(const [name,mark] of [['WP','wp'],['Onet','O'],['TVP Info','TVP'],['Money.pl','m'],['Business Insider','BI'],['Defence24','D'],['Antyweb','aw']]) {
    await page.getByLabel('Źródło',{exact:true}).selectOption(name)
    await expect(page.locator('.entry .publisher strong>span:last-child').first()).toHaveText(name)
    await expect(page.locator(`.entry .outlet[data-mark="${mark}"]`)).toHaveCount(12)
  }
})

test('skip to stories and collapse filters without losing a selection', async({page})=>{
  await page.getByRole('button',{name:/Do wiadomości/}).click()
  await expect(page.locator('#news')).toBeFocused()
  const filters=page.getByRole('button',{name:'Filtry',exact:true})
  const publisher=page.getByLabel('Źródło',{exact:true})
  await filters.click()
  await publisher.selectOption('TVN24')
  await filters.click()
  await expect(publisher).toBeHidden()
  await expect(page.locator('.selection')).toContainText('TVN24')
  await filters.click()
  await expect(publisher).toHaveValue('TVN24')
  await page.getByRole('button',{name:'Wyczyść filtry'}).click()
  await expect(publisher).toHaveValue('')
})

test('align headings, publisher marks and tone indicators across responsive layouts', async({page},info)=>{
  const widths=info.project.name==='mobile'?[320,375,520,521,768,880]:[881,992,1010,1011,1100,1101,1440]
  await page.evaluate(()=>document.fonts.ready)
  await expect(page.locator('.overview')).toHaveCSS('border-bottom-style','solid')
  await expect(page.locator('.overview')).toHaveCSS('border-bottom-width','1px')
  for(const width of widths) {
    await page.setViewportSize({width,height:940})
    const deltas=await page.evaluate(()=>{
      const center=(node:Element)=>{
        const rect=node.getBoundingClientRect()
        return rect.top+rect.height/2
      }
      const diff=(parent:Element,left:string,right:string)=>
        Math.abs(center(parent.querySelector(left)!)-center(parent.querySelector(right)!))
      const results:Record<string,number>={}
      if(window.innerWidth>880) {
        results.top=diff(document.body,'.history h2','.topics h2')
        results.bottom=diff(document.body,'.feed h2','.tone h2')
        results.search=diff(document.body,'.feed h2','.searchbox')
      }
      for(const row of document.querySelectorAll('.entry')) {
        results.mark=Math.max(results.mark||0,diff(row,'.outlet','.publisher strong>span:last-child'))
        if(window.innerWidth>720)
          results.tone=Math.max(results.tone||0,diff(row,'.mood i','.mood span'))
      }
      results.overflow=Math.max(0,document.documentElement.scrollWidth-window.innerWidth)
      return results
    })
    for(const [name,delta] of Object.entries(deltas))
      expect(delta,name+' at '+width+'px').toBeLessThanOrEqual(0.5)
  }
  await page.locator('.entry-body').first().click()
  await expect(page.locator('dialog[open] .title')).toHaveCSS('border-bottom-style','solid')
})

test('public refresh only reads existing data', async({page})=>{
  const methods:string[]=[]
  await page.route('**/api/**',async route=>{
    const req=route.request()
    methods.push(req.method())
    const response=await route.fetch()
    await route.fulfill({json:{...await response.json(),articles:[],readOnly:true}})
  })
  await page.reload()
  await expect(page.getByText('Czekamy na pierwsze publikacje')).toBeVisible()
  await expect(page.getByRole('button',{name:/Pobierz wiadomości|demo/i})).toHaveCount(0)
  await Promise.all([page.waitForResponse('**/api/news'),page.getByLabel('Odśwież',{exact:true}).click()])
  expect(methods).toEqual(['GET','GET'])
})

test('overlapping topics count once per topic and once per publication', async({page})=>{
  const ts=Math.floor(Date.now()/1000)-300
  const story={source:'WP',ts,summary:'',url:'',sentiment:0}
  const articles=[
    {...story,id:'1',title:'Rozmowy delegacji',topic:'Świat',topics:['Świat','Polityka']},
    {...story,id:'2',title:'Obrady parlamentu',topic:'Polityka',topics:['Polityka']},
    {...story,id:'3',title:'Turniej',topic:'Sport'}, // Legacy single-topic record
  ]
  await page.route('**/api/news',route=>route.fulfill({json:{
    articles,sources:['WP'],cloud:true,readOnly:true,updated:ts,errors:[],
  }}))
  await page.reload()
  await expect(page.locator('.total b')).toHaveText('3')
  await expect(page.locator('.ring b')).toHaveText('3')
  await expect(page.locator('.ranking button b')).toHaveText(['2','1','1'])
  await page.locator('.plot').press('ArrowLeft')
  await expect(page.locator('.tooltip div b')).toHaveText(['1','1','1'])
  await page.locator('.plot').press('Escape')
  await page.locator('.ranking button').filter({hasText:'Polityka'}).click()
  await expect(page.locator('.entry')).toHaveCount(2)
  await expect(page.locator('.entry').first().locator('.topic')).toHaveText(['Świat','Polityka'])
  await page.getByLabel('Drugi temat').selectOption('Świat')
  await expect(page.locator('.entry')).toHaveCount(1)
  await page.locator('.entry-body').click()
  await expect(page.locator('dialog[open] .topic')).toHaveText(['Świat','Polityka'])
  await page.keyboard.press('Escape')
  await page.getByLabel('Temat',{exact:true}).selectOption('Sport')
  await expect(page.getByLabel('Drugi temat')).toHaveCount(0)
  await expect(page.locator('.headline')).toHaveText('Turniej')
  await page.getByRole('button',{name:'Wyczyść filtry'}).click()
  await page.getByLabel('Szukaj wiadomości').fill('polityka')
  await expect(page.locator('.entry')).toHaveCount(2)
})

test('show analysis provenance and flag partial publisher coverage', async({page})=>{
  const ts=Math.floor(Date.now()/1000)-60
  const story={source:'Bankier',ts,summary:'',url:'',sentiment:1,topic:'Gospodarka'}
  const articles=[
    {...story,id:'1',title:'Spadek bezrobocia',analysisMethod:'gemini-3.1-flash-lite',
      sentimentReason:'Mniej osób pozostaje bez pracy.'},
    {...story,id:'2',title:'Wzrost płac',analysisMethod:'rules'},
  ]
  await page.route('**/api/news',route=>route.fulfill({json:{
    articles,sources:['Bankier'],bankierSection:'gielda',cloud:true,readOnly:true,updated:ts,errors:[],
  }}))
  await page.reload()
  await expect(page.getByText('Z Bankiera pobieramy tylko dział „giełda”.')).toBeVisible()
  await page.locator('.entry-body').filter({hasText:'Spadek bezrobocia'}).click()
  await expect(page.locator('dialog[open]')).toContainText('Gemini — Mniej osób pozostaje bez pracy.')
  await page.keyboard.press('Escape')
  await page.locator('.entry-body').filter({hasText:'Wzrost płac'}).click()
  await expect(page.locator('dialog[open]')).toContainText('na podstawie reguł językowych')
  await expect(page.locator('dialog[open]')).not.toContainText('Gemini')
})
