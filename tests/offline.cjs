// Run with node --test tests/offline.cjs. All messages are synthetic.
const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')
const script = fs.readFileSync(path.join(__dirname, '../yapwrapped/offline.html'), 'utf8')
  .split('<script>')[1].split('</script>')[0]

test('offline awards filter bots, disambiguate names, escape HTML and page through the roster', () => {
  const nodes = {}
  const document = {querySelector: s => nodes[s] ??= {style:{}}}
  const context = vm.createContext({document})
  vm.runInContext(script,context)
  const row = {type:'message',date:'2026-01-01T12:00:00',from:'Lee'}
  const messages = Array.from({length:9}, (_,i)=>({...row,from_id:'user'+(i+1)}))
  messages.push({...row,from:'WeatherBot'}, {...row,from_id:'channel22'},
    {...row,from_id:'user90',is_bot:true}, {...row,from_id:'user90'},
    {...row,from:'<img src=x>',from_id:'user100'})
  context.chat = {messages}
  vm.runInContext("data=chat;show('all');index=5;render()",context)
  assert.equal(vm.runInContext('stats.total',context),10)
  assert.equal(vm.runInContext('stats.awards.length',context),10)
  assert.match(nodes['#card'].innerHTML,/Lee · 1/)
  assert.match(nodes['#card'].innerHTML,/1 message sent/)
  assert.equal(vm.runInContext("evidence('Voice note DJ',5)",context),'5 voice notes sent')
  assert.doesNotMatch(nodes['#card'].innerHTML,/Lee · 5/)
  nodes['#later'].onclick()
  nodes['#later'].onclick()
  assert.match(nodes['#card'].innerHTML,/Lee · 9/)
  assert.match(nodes['#card'].innerHTML,/&lt;img src=x&gt;/)
  assert.equal(nodes['#later'].disabled,true)
  nodes['#earlier'].onclick()
  assert.match(nodes['#card'].innerHTML,/Lee · 5/)
})

test('sample viewer jumps to awards, swipes, advances, and replays', () => {
  const script = fs.readFileSync(path.join(__dirname, '../yapwrapped/preview.template'), 'utf8')
    .split('<script>')[1].split('</script>')[0]
  const nodes = {
    '#deck': {clientWidth:360, children:Array.from({length:10},()=>({}))},
    nav: {children:[],append(button){this.children.push(button)}}
  }
  const document = {querySelector:s=>nodes[s]??={},createElement:()=>({setAttribute(){}})}
  vm.runInNewContext(script,{document})
  nodes.nav.children[8].onclick()
  assert.equal(nodes.strong.textContent,'Awards')
  assert.equal(nodes['#deck'].scrollLeft,8*360)
  nodes['#next'].onclick()
  assert.equal(nodes.strong.textContent,'Summary')
  nodes['#next'].onclick()
  assert.equal(nodes.strong.textContent,'Messages')
  nodes['#deck'].scrollLeft=2*360
  nodes['#deck'].onscroll()
  assert.equal(nodes.strong.textContent,'Chat pace')
  document.onkeydown({key:'ArrowLeft',preventDefault(){}})
  assert.equal(nodes.strong.textContent,'Mic check')
})
