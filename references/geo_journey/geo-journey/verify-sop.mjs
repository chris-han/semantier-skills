import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { watchPreview } from '../shared/check-shell.mjs'
const origin='http://127.0.0.1:4884'
const browser=await chromium.launch({channel:'chromium'})
const page=await browser.newPage({viewport:{width:1440,height:900}})
const verify=watchPreview(page,origin)
page.setDefaultTimeout(10000)
const screen=page.getByTestId('geo-journey')
const b=(name)=>page.getByRole('button',{name,exact:true}).first()
async function choose(label,name){
 await page.getByRole('button',{name:label,exact:true}).click()
 await page.getByRole('menuitemradio',{name,exact:true}).click()
}
try{
 await page.goto(origin)
 await screen.waitFor()
 await b('加载熟练用户示例').click()
 await screen.getByRole('heading',{name:/SOP Dashboard/}).waitFor()
 await b('创建周期任务').click()
 await b('在 Operations 查看').click()
 await screen.waitFor({state:'hidden'})
 console.log('Operations visible text:',(await page.locator('body').innerText()).slice(0,1600))
 await page.goto(origin)
 await screen.waitFor()
 await choose('筛选平台','豆包')
 assert.equal(await screen.locator('tbody tr').count(),2)
 await b('模拟离开与重新打开').click()
 await screen.waitFor()
 assert.match(await screen.innerText(),/2\/2/)
 assert.equal(await screen.locator('tbody tr').count(),2)
 await b('在决策中处理').click()
 await b('返回原 Dashboard').click()
 assert.equal(await screen.locator('tbody tr').count(),2)
 await page.screenshot({path:'previews/geo-journey/dashboard-review.png'})
 await choose('模拟项目','项目 B · 星岭')
 await screen.getByRole('heading',{name:/SOP Dashboard/}).waitFor()
 assert.match(await screen.innerText(),/尚未建立监测责任/)
 await b('加载熟练用户示例').click()
 assert.match(await screen.innerText(),/B-v1/)
 await choose('模拟项目','项目 A · 澄川')
 await screen.getByRole('heading',{name:/SOP Dashboard/}).waitFor()
 assert.equal(await screen.locator('tbody tr').count(),2)
 assert.match(await screen.innerText(),/A-v2/)
 verify()
 console.log('PASS: direct dashboard, Operations navigation, mock reopened recurring cycles, platform filter restored, decision return, independent A/B state and no external requests')
}catch(e){
 console.log('FAILED: page text', (await page.locator('body').innerText()).slice(0,4000))
 throw e
}finally{await browser.close()}
