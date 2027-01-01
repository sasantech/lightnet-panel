let pages
localize(()=>{
pages={
 dashboard:t('Dashboard','داشبورد'),
 servers:t('Servers','سرورها'), tunnels:t('Tunnels','تونل‌ها'),topology:t('Topology','توپولوژی'),monitoring:t('Monitoring','مانیتورینگ'),automation:t('Automation','خودکارسازی'),accounts:t('Providers','ارائه‌دهندگان'),dns:'CDN',
 notes:t('Notes','یادداشت‌ها'),backup:t('Backup & Restore','پشتیبان و بازیابی'),
 security:t('Security','امنیت'),audit:t('Activity log','گزارش فعالیت'),settings:t('Settings','تنظیمات'),update:t('Update','به‌روزرسانی')
}
})
const entries=Object.entries, keys=Object.keys, count=o=>keys(o).length
const box=(p,c)=>{const el=add(p,'div','');el.className=c;return el}
const action=(p,label,fn)=>{const b=add(p,'button',label);b.type='button';b.onclick=e=>b.closest('dialog')&&fn.constructor.name==='AsyncFunction'?busyAction(b,fn,e):fn(e);return b}
let edit,save,empty
localize(()=>{
edit=t('Edit','ویرایش'),save=t('Save','ذخیره'),empty=t('Nothing to display','موردی برای نمایش وجود ندارد')
})
const fmt=n=>n.toLocaleString(fa?'fa-IR':'en')
const date=ts=>ts?new Date(ts*1000).toLocaleString(fa?'fa-IR':'en-GB',{dateStyle:'short',timeStyle:'short'}):'—'
let labels
localize(()=>{
labels={...messages,telegram:'Telegram Alerts',telegramAlert:t('Telegram notification','اعلان تلگرام'),telegramFailed:t('Delivery failed','ارسال ناموفق'),autoRecovery:t('Auto Recovery','بازیابی خودکار'),recoveryDefaults:t('Recovery defaults','پیش‌فرض بازیابی'),queued:t('Start requested','درخواست شروع'),skipped:t('Already active','از قبل فعال'),ok:t('Success','موفق'),preview:t('Preview','پیش‌نمایش'),stopped:t('Stopped','متوقف'),
 stale:t('Stale','نیاز به تازه‌سازی'),running:t('Running','در حال اجرا'),unknown:t('Unknown','نامشخص'),
 setup:t('Admin setup','ساخت مدیر'),login:t('Sign in','ورود'),server:pages.servers,
 note:pages.notes,tunnel:pages.tunnels,settings:pages.settings,account:pages.accounts,
 export:t('Export','خروجی پشتیبان'),restore:t('Restore','بازیابی'),import:t('Import','درون‌ریزی')}
Object.assign(messages,{
 telegramFailed:t('Telegram delivery failed. Check the bot token, chat ID, permissions and network access.','ارسال به تلگرام ناموفق بود. توکن، شناسه گفتگو، مجوز ربات و دسترسی اینترنت را بررسی کنید.'),
 telegramToken:t('Enter a valid bot token.','توکن معتبر ربات را وارد کنید.'),
 telegramChat:t('Enter a numeric chat ID or @channel.','شناسه عددی گفتگو یا نام کانال با @ را وارد کنید.'),
 telegramEvents:t('Select at least one alert type.','حداقل یک نوع اعلان انتخاب کنید.'),
 telegramOffline:t('Telegram requires the outbound service and monitoring.','تلگرام به سرویس ارتباط خروجی و مانیتورینگ نیاز دارد.'),
 expiredReboot:t('Confirmation expired. Request reboot again.','مهلت تأیید تمام شد. دوباره درخواست ریبوت بدهید.'),
 rebootDenied:t('Check systemd and root or passwordless sudo permissions.','systemd و مجوز root یا sudo بدون رمز را بررسی کنید.'),
 rebootUnknown:t('No acknowledgement. Check uptime before retrying.','پاسخ قطعی نرسید. پیش از تلاش دوباره آپ‌تایم را بررسی کنید.'),
 missing:t('Token required','توکن لازم است'),remote:t('Service unavailable or request rejected','سرویس در دسترس نیست یا درخواست رد شد'),invalid:t('Check input or recovery key','ورودی یا کلید بازیابی را بررسی کنید')})
})
const main=$('main'),nav=add(document.body,'nav',''),sections={},anchors={}
const modal=add(document.body,'dialog','')
modal.id='modal'
document.body.classList.add('workspace')
nav.append($('header b'))
const icons=[
 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 'M3 4h18v6H3z M3 14h18v6H3z M6 7h1 M6 17h1',
 'M3 7h17l-4-4 M21 17H4l4 4',
 'M9 3h6v5H9z M3 16h6v5H3z M15 16h6v5h-6z M12 8v4 M6 16v-4h12v4',
 'M2 12h5l3-8 4 16 3-8h5 M3 22h18',
 'M13 2L4 14h7l-1 8 10-13h-7z',
 'M6 19a5 5 0 0 1-1-10 7 7 0 0 1 14 2 4 4 0 0 1-1 8z',
 'M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0 M2 12h20 M12 2q-9 10 0 20 9-10 0-20',
 'M4 3h16v13l-5 5H4z M15 21v-5h5 M8 8h8 M8 12h5',
 'M4 10a8 8 0 1 1 1 7 M4 4v6h6 M12 8v5l3 2',
 'M2 12h5l3-8 4 16 3-8h5',
 'M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8 12l3 3 5-6',
 'M3 7h4m4 0h10 M3 17h10m4 0h4 M7 5h4v4H7z M13 15h4v4h-4z',
 'M20 6v5h-5 M20 11a8 8 0 1 0-2 7 M12 7v9 M8 12l4 4 4-4'
]
const tunnelViews=['tunnels','monitoring','automation']
const menuKey=key=>tunnelViews.includes(key)?'tunnels':key
const tunnelTabs=box(main,'tunnel-tabs')
tunnelTabs.setAttribute('role','navigation')
tunnelTabs.setAttribute('aria-label',pages.tunnels)
for(const key of tunnelViews)add(tunnelTabs,'a',pages[key]).href='#'+key
for(const [key,title] of entries(pages)){
 sections[key]=box(main,'page');sections[key].dataset.view=key
 const iconPath=icons.shift()
 if(menuKey(key)!==key)continue
 const a=anchors[key]=add(nav,'a','')
 a.href='#'+key
 a.onclick=e=>{e.preventDefault();location.hash=key;route()}
 const icon=document.createElementNS('http://www.w3.org/2000/svg','svg')
 icon.setAttribute('viewBox','0 0 24 24')
 icon.setAttribute('aria-hidden','true')
 const path=document.createElementNS(icon.namespaceURI,'path')
 path.setAttribute('d',iconPath)
 icon.append(path)
 a.append(icon)
 add(a,'span',title)
}
const mobileNav=matchMedia('(max-width:940px)')
const drawer=add(document.body,'dialog','')
drawer.className='drawer'
drawer.setAttribute('aria-label',t('Navigation','منوی صفحات'))
const toggle=action($('header'),'',()=>{
 if(mobileNav.matches){
  drawer.showModal()
  toggle.setAttribute('aria-expanded','true')
 }else{
  localStorage.rail=localStorage.rail==='1'?'0':'1'
  syncRail()
 }
})
toggle.className='rail-toggle'
toggle.setAttribute('aria-controls','side-menu')
nav.id='side-menu'
const closeMenu=action(nav,'×',()=>drawer.close())
closeMenu.className='drawer-close'
closeMenu.setAttribute('aria-label',t('Close menu','بستن منو'))
drawer.onclick=e=>{if(e.target===drawer)drawer.close()}
drawer.onclose=()=>{if(mobileNav.matches)toggle.setAttribute('aria-expanded','false')}
nav.addEventListener('click',e=>{if(drawer.open&&e.target.closest('a'))drawer.close()})
window.addEventListener('hashchange',()=>drawer.close())
function syncRail(){
 const mobile=mobileNav.matches
 const narrow=!mobile&&localStorage.rail==='1'
 document.body.classList.toggle('rail',narrow)
 if(!mobile)drawer.close()
 const parent=mobile?drawer:document.body
 if(nav.parentElement!==parent)parent.append(nav)
 toggle.setAttribute('aria-expanded',String(!mobile&&!narrow))
 toggle.title=mobile?t('Menu','منو'):narrow?t('Expand sidebar','باز کردن نوار کناری'):t('Collapse sidebar','جمع کردن نوار کناری')
 toggle.setAttribute('aria-label',toggle.title)
}
mobileNav.addEventListener('change',syncRail)
syncRail()
const pinned=new Set((localStorage.pinnedPages||'').split(',').filter(k=>Object.hasOwn(pages,k)).map(menuKey))
const pin=action($('header'),'',()=>{
 const key=nav.querySelector('.current').hash.slice(1)
 if(pinned.has(key))pinned.delete(key)
 else pinned.add(key)
 localStorage.pinnedPages=[...pinned].join(',')
 organizeNav()
 updatePin(key)
})
pin.className='pin-page'
function updatePin(key){
 pin.textContent=pinned.has(key)?'★':'☆'
 pin.title=pinned.has(key)?t('Unpin page','برداشتن از برگزیده‌ها'):t('Pin page','افزودن به برگزیده‌ها')
 pin.setAttribute('aria-label',pin.title)
 pin.setAttribute('aria-pressed',String(pinned.has(key)))
}
function organizeNav(){
 nav.querySelectorAll('.nav-group').forEach(el=>el.remove())
 const groups=[
  [t('Pinned','برگزیده‌ها'),[...pinned]],
  [t('Infrastructure','زیرساخت'),['dashboard','servers','tunnels','topology']],
  [t('Services','سرویس‌ها'),['accounts','dns']],
  [t('Workspace','محیط کار'),['notes','backup','audit','security','settings','update']]
 ]
 groups.forEach(([name,items],i)=>{
  const visible=items.filter(k=>!i||!pinned.has(k))
  if(!visible.length)return
  add(nav,'div',name).className='nav-group'
  for(const key of visible){
   const a=anchors[key]
   const version=key==='update'&&nav.querySelector('.release-summary span')?.textContent
   a.title=version?pages[key]+' · '+version:pages[key]
   a.setAttribute('aria-label',a.title)
   nav.append(a)
  }
 })
}
organizeNav()
const defaultColors={
 light:{button:'#5882bd',sidebar:'#ffffff',background:'#f4f7fc',surface:'#ffffff'},
 dark:{button:'#5882bd',sidebar:'#181b1f',background:'#141618',surface:'#1c1f22'}
}
function colorLuminance(color){
 const rgb=color.slice(1).match(/../g).map(hex=>{
  const c=parseInt(hex,16)/255
  return c<=.04045?c/12.92:((c+.055)/1.055)**2.4
 })
 return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]
}
function readableInk(color){
 return colorLuminance(color)>.179?'#000000':'#ffffff'
}
function applyAppearance(colors){
 const body=document.body
 const mode=body.classList.contains('dark')?'dark':'light'
 const ink=colors?.[mode]?.buttonText
 const valid=color=>typeof color==='string'&&/^#[a-f0-9]{6}$/i.test(color)
 body.classList.toggle('custom-ink',valid(ink))
 body.style.setProperty('--chosen-ink',valid(ink)?ink:'')
 for(const role of ['button','sidebar','background','surface']){
  const color=colors?.[mode]?.[role]
  const custom=typeof color==='string'&&/^#[a-f0-9]{6}$/i.test(color)&&color!==defaultColors[mode][role]
  if(role==='surface'||role==='background'){
   body.classList.toggle('invert-'+role,custom&&readableInk(color)!==readableInk(defaultColors[mode][role]))
  }
  body.classList.toggle('custom-'+role,custom)
  body.style.setProperty('--custom-'+role,custom?color:'')
  body.style.setProperty('--custom-'+role+'-ink',custom?readableInk(color):'')
 }
}
function appearanceCard(parent,colors,sync){
 const form=add(parent,'form','')
 form.className='overview-panel appearance'
 add(form,'h2',t('Appearance','ظاهر پنل'))
 add(form,'small',t('Preview each theme before saving. Choose a color or enter a HEX code.','رنگ هر تم را انتخاب کنید یا کد HEX وارد کنید و پیش‌نمایش را قبل از ذخیره ببینید.'))
 const grid=box(form,'appearance-grid')
 const draft=form.themeDraft={}
 for(const mode of ['light','dark']){
  const panel=box(grid,'appearance-mode')
  const head=box(panel,'appearance-head')
  add(head,'strong',mode==='light'?t('Light theme','تم روشن'):t('Dark theme','تم تاریک'))
  const sample=box(panel,'appearance-sample '+mode+'-sample')
  const side=add(sample,'span',t('Servers','سرورها'))
  const tile=box(sample,'appearance-tile')
  const button=add(tile,'span',t('Add Server','افزودن سرور'))
  const targets={sidebar:side,background:sample,surface:tile,button}
  const warning=add(panel,'small',t('Low button contrast. Try automatic text color.','خوانایی متن دکمه کم است. رنگ خودکار را امتحان کنید.'))
  warning.className='warn'
  warning.setAttribute('role','status')
  let automatic=true
  let textPicker,textHex
  function paintInk(){
   const ink=draft[mode].buttonText||(draft[mode].button===defaultColors[mode].button?'#050b13':readableInk(draft[mode].button))
   button.style.color=ink
   const a=colorLuminance(ink)+.05,b=colorLuminance(draft[mode].button)+.05
   warning.hidden=Math.max(a,b)/Math.min(a,b)>=4.5
   if(automatic&&textPicker)textPicker.value=textHex.value=ink
  }
  draft[mode]={}
  const resetters=[]
  for(const [role,label] of [['button',t('Buttons','دکمه‌ها')],['sidebar',t('Sidebar','نوار کناری')],
   ['background',t('Page background','پس‌زمینهٔ پنل')],['surface',t('Cards & panels','کادرها و کارت‌ها')],
   ['buttonText',t('Button text','متن دکمه‌ها')]]){
   const id=mode+'-'+role
   const row=box(panel,'appearance-color')
   add(row,'label',label).htmlFor=id
   const picker=add(row,'input','')
   picker.type='color'
   picker.id=id
   const hex=add(row,'input','')
   hex.dir='ltr'
   hex.autocomplete='off'
   hex.setAttribute('aria-label',head.textContent+' · '+label+' HEX')
   hex.pattern='#[0-9A-Fa-f]{6}'
   hex.required=true
   hex.maxLength=7
   function set(color){
    if(typeof color!=='string'||!/^#[0-9a-f]{6}$/i.test(color))return
    draft[mode][role]=picker.value=color.toLowerCase()
    hex.value=color
    if(role==='buttonText'){
     automatic=false
     auto.checked=false
    }else{
     targets[role].style.background=color
     targets[role].style.color=readableInk(color)
    }
    paintInk()
   }
   picker.oninput=()=>set(picker.value)
   hex.oninput=()=>set(hex.value)
   let auto
   if(role==='buttonText'){
    textPicker=picker
    textHex=hex
    const label=add(panel,'label','')
    label.className='auto-ink'
    auto=add(label,'input','')
    auto.type='checkbox'
    label.append(t('Automatic button text','رنگ خودکار متن دکمه‌ها'))
    function resetInk(){
     automatic=auto.checked=true
     delete draft[mode].buttonText
     paintInk()
    }
    auto.onchange=()=>auto.checked?resetInk():set(picker.value)
    resetters.push(resetInk)
    resetInk()
   }else{
    resetters.push(()=>set(defaultColors[mode][role]))
    set(defaultColors[mode][role])
   }
   set(colors?.[mode]?.[role])
  }
  action(head,t('Reset to defaults','بازگشت به پیش‌فرض'),()=>resetters.forEach(reset=>reset())).className='appearance-reset'
 }
 const submit=add(form,'button',t('Save appearance','ذخیرهٔ ظاهر'))
 submit.className='primary'
 form.onsubmit=async e=>{
  e.preventDefault()
  form.inert=true
  try{
   const result=await api('appearance',{colors:draft})
   if(result){
    activeColors=result
    applyAppearance(result)
    notify(t('Appearance saved','ظاهر پنل ذخیره شد'))
    await sync()
   }
  }finally{form.inert=false}
 }
}
let activeColors
const theme=()=>{
 document.body.classList.toggle('dark',localStorage.theme==='dark')
 applyAppearance(activeColors)
}
theme()
action($('header'),'◐',()=>{localStorage.theme=localStorage.theme==='dark'?'light':'dark';theme()})
const jump=add(document.body,'dialog','')
jump.className='quick-nav'
let jumpTitle
localize(()=>{
jumpTitle=t('Find a page','جستجوی صفحه')
})
add(jump,'h2',jumpTitle)
const input=add(jump,'input','')
input.type='search'
input.placeholder=jumpTitle
input.setAttribute('aria-label',jumpTitle)
const results=box(jump,'jump-results')
for(const [key,title] of entries(pages)){
 const link=add(results,'a',title)
 link.href='#'+key
 link.onclick=()=>jump.close()
}
input.oninput=()=>{
 for(const a of results.children)a.hidden=!a.textContent.toLowerCase().includes(input.value.trim().toLowerCase())
}
input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();results.querySelector('a:not([hidden])')?.click()}}
action(jump,t('Close','بستن'),()=>jump.close())
function openJump(){
 if(document.querySelector('dialog[open]'))return
 input.value=''
 input.oninput()
 openWindow(jump)
 input.focus()
}
const finder=action($('header'),t('Find a page','جستجوی صفحه'),openJump)
finder.className='finder'
add(finder,'kbd','Ctrl K')
finder.title=jumpTitle+' · Ctrl K'
finder.setAttribute('aria-label',jumpTitle)
finder.lastChild.dir='ltr'
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]')){
  e.preventDefault()
  openJump()
 }
})
const liveStatus=add(document.createDocumentFragment(),'small','')
liveStatus.className='panel-live'
$('header').prepend(liveStatus)
let statusFilters
localize(()=>{
statusFilters={
 servers:{online:t('Online','آنلاین'),offline:t('Offline','آفلاین')},
 tunnels:{running:t('Running','فعال'),disconnected:t('Disconnected','قطع‌شده')}
}
})
const statusMembers={servers:new Map(),tunnels:new Map()}
function statusSelection(key){
 const [page,query]=location.hash.slice(1).split('?')
 const value=new URLSearchParams(query).get('status')
 return page===key&&Object.hasOwn(statusFilters[key],value)?value:''
}
function watchStatus(key,signal,render){
 const root=sections[key]
 const bar=box(root,'status-filter')
 const label=add(bar,'span','')
 const clear=add(bar,'a',t('Clear filter','حذف فیلتر'))
 clear.href='#'+key
 let previous
 function refresh(event){
  const selected=statusSelection(key)
  if(event?.type==='hashchange'&&previous===selected)return
  const entering=!!selected&&previous!==selected
  previous=selected
  bar.hidden=!selected
  label.textContent=statusFilters[key][selected]||''
  render(selected,entering)
 }
 root.addEventListener('membershipchange',refresh,{signal})
 window.addEventListener('hashchange',refresh,{signal})
 refresh()
}
function updatePage(root){
 const card=box(root,'sheet update-card')
 add(card,'h2',t('Lightnet Panel updates','به‌روزرسانی پنل Lightnet'))
 const versions=box(card,'update-versions')
 function version(title){
  const cell=box(versions,'')
  add(cell,'small',title)
  return add(cell,'bdi','—')
 }
 const current=version(t('Installed version','نسخهٔ فعلی'))
 const latest=version(t('Latest on GitHub','آخرین نسخهٔ گیت‌هاب'))
 const checked=add(card,'small','')
 checked.className='release-checked'
 const status=add(card,'p','')
 status.setAttribute('role','status')
 const summary=box(nav,'release-summary')
 nav.querySelector('b').after(summary)
 const installed=add(summary,'bdi','')
 const label=add(summary,'span','')
 const report=box(card,'update-report')
 report.hidden=true
 const headline=box(report,'update-head')
 const phase=add(headline,'strong','')
 const percent=add(headline,'bdi','')
 const bar=add(report,'progress','')
 bar.max=100
 const stats=add(report,'small','')
 const steps=add(report,'ol','')
 const outcome=add(report,'strong','')
 const logs=add(report,'details','')
 const caption=add(logs,'summary','')
 const entries=add(logs,'div','')
 entries.setAttribute('role','log')
 function renderRun(run){
  report.hidden=!run
  if(!run)return ''
  const names={
   check:t('Check installation','بررسی نصب فعلی'),backup:t('Encrypted backup','پشتیبان‌گیری رمزگذاری‌شده'),
   source:t('Verify release revision','بررسی نسخهٔ گیت‌هاب'),engines:t('Prepare engines','آماده‌سازی موتورها'),
   download:t('Download images','دانلود بستهٔ نصب'),verify:t('Verify SHA-256','بررسی صحت فایل'),
   install:t('Load images','نصب تصاویر داکر'),restart:t('Restart panel','راه‌اندازی مجدد پنل'),
   health:t('Check health, admin and version','بررسی سلامت پنل، مدیر و نسخه'),
   rollback:t('Rolling back…','بازگشت به نسخهٔ قبلی…'),restored:t('Previous release restored','نسخهٔ قبلی بازگردانده شد'),
   rollbackFailed:t('Rollback failed. Manual review required.','بازگشت ناموفق بود. بررسی دستی لازم است.'),
   done:t('Update complete','به‌روزرسانی کامل شد'),failed:t('Update failed','به‌روزرسانی ناموفق بود')
  }
  const done=run.result==='done',failed=run.result==='failed'
  const index=run.steps.indexOf(run.step)
  const fraction=run.step==='download'&&run.total?Math.min(1,run.size/run.total):0
  const value=done?100:Math.max(0,Math.floor(100*(index+fraction)/run.steps.length))
  report.dataset.result=run.result
  phase.textContent='v'+run.target+' · '+(done?names.done:failed?names.failed+' · '+names[run.step]:names[run.rollback||run.step])
  percent.textContent=value+'%'
  bar.value=value
  bar.setAttribute('aria-label',t('Installation progress','پیشرفت نصب'))
  const mb=n=>(n/1048576).toFixed(1)+' MiB'
  const clock=[Math.floor(run.elapsed/60),run.elapsed%60].map(n=>String(n).padStart(2,'0')).join(':')
  const metrics=[t('Elapsed','زمان سپری‌شده')+' '+clock]
  if(run.size!=null){
   metrics.push(mb(run.size)+(run.total?' / '+mb(run.total):''))
   if(run.step==='download'&&!failed&&!run.rollback)metrics.push(mb(run.speed)+'/s')
  }
  stats.textContent=metrics.join(' · ')
  steps.replaceChildren()
  run.steps.forEach((key,i)=>{
   const state=done||i<index?'ok':i>index?'pending':failed||run.rollback?'error':'active'
   const row=add(steps,'li','')
   row.dataset.state=state
   add(row,'span',({ok:'✓',error:'!',pending:'○',active:'●'})[state])
   add(row,'span',names[key])
   if(state==='active')row.setAttribute('aria-current','step')
  })
  outcome.textContent=names[run.rollback]||''
  outcome.hidden=!run.rollback
  caption.textContent=t('View logs','مشاهدهٔ گزارش')
  const lines=run.events.map(([stamp,key])=>new Date(stamp*1000).toLocaleTimeString(fa?'fa-IR':'en-GB')+'  ·  '+names[key]).join('\n')
  if(entries.textContent!==lines){
   const follow=entries.scrollTop+entries.clientHeight>=entries.scrollHeight-10
   entries.textContent=lines
   if(follow)entries.scrollTop=entries.scrollHeight
  }
  return value+'%'
 }
 const changes=box(card,'release-notes')
 changes.hidden=true
 add(changes,'h3',t('What’s new','تغییرات نسخهٔ جدید'))
 const body=add(changes,'div','')
 body.dir='auto'
 const link=add(changes,'a',t('Full release on GitHub ↗','مشاهدهٔ نسخه در گیت‌هاب ↗'))
 link.target='_blank'
 link.rel='noopener noreferrer'
 const buttons=box(card,'tools')
 const refresh=action(buttons,t('Check for updates','بررسی نسخهٔ جدید'),()=>load('check'))
 const apply=action(buttons,t('Update now','به‌روزرسانی'),async()=>{
  const selected=info
  if(await askPanel(t('Update Lightnet Panel?','پنل به‌روز شود؟'),
   t('A local backup will be created before restarting the panel. Your data and sign-in stay in place.',
     'قبل از ری‌استارت پنل بکاپ محلی گرفته می‌شود. اطلاعات و مشخصات ورود شما حفظ می‌شوند.'),
   t('Update now','به‌روزرسانی'),[[t('Version','نسخه'),selected.latest]])){
   load('apply',selected.commit)
  }
 })
 apply.className='primary'
 apply.hidden=true
 let hints
 localize(()=>{hints={
  checking:t('Checking GitHub…','در حال بررسی گیت‌هاب…'),
  updating:t('Backing up and updating. The panel may disconnect briefly.','در حال پشتیبان‌گیری و به‌روزرسانی؛ ممکن است پنل لحظاتی قطع شود.'),
  checkFailed:t('Could not read the GitHub version. Check connectivity and try again.','دریافت نسخه از گیت‌هاب ناموفق بود. اتصال را بررسی و دوباره تلاش کنید.'),
  failed:t('Update failed. Check the updater service log before retrying.','به‌روزرسانی ناموفق بود. گزارش سرویس lightnet-updater را بررسی کنید.'),
  expired:t('Check the latest version again before updating.','قبل از نصب دوباره نسخه را بررسی کنید.'),
  unavailable:t('The host update service is unavailable. Run the installer once and choose Update.','سرویس به‌روزرسانی در دسترس نیست. یک بار نصب‌کننده را با گزینهٔ ۱ اجرا کنید.')
 }
 card.querySelector('h2').textContent=t('Lightnet Panel updates','به‌روزرسانی پنل Lightnet')
 current.previousElementSibling.textContent=t('Installed version','نسخهٔ فعلی')
 latest.previousElementSibling.textContent=t('Latest on GitHub','آخرین نسخهٔ گیت‌هاب')
 changes.querySelector('h3').textContent=t('What’s new','تغییرات نسخهٔ جدید')
 link.textContent=t('Full release on GitHub ↗','مشاهدهٔ نسخه در گیت‌هاب ↗')
 refresh.textContent=t('Check for updates','بررسی نسخهٔ جدید')
 apply.textContent=t('Update now','به‌روزرسانی')
 })
 let timer,info,initialVersion,retries=0,pending=false,lastCheck=0
 function schedule(delay){
  clearTimeout(timer)
  timer=setTimeout(()=>{if(!document.hidden)load('status')},delay)
 }
 function paintVersion(){
  current.textContent=info.current||'—'
  installed.textContent=info.current?'v'+info.current:''
  latest.textContent=info.latest||'—'
  checked.hidden=!info.checked
  checked.textContent=t('Last successful check','آخرین بررسی موفق')+' · '+date(info.checked)
  const busy=['updating','checking'].includes(info.status)
  const known=['ready','done'].includes(info.status)&&!!info.latest
  const newer=known&&info.latest.localeCompare(info.current,'en',{numeric:true})>0
  refresh.disabled=busy
  apply.disabled=apply.hidden=!(info.status==='ready'&&newer)
  changes.hidden=!newer
  if(newer){
   body.textContent=info.notes||t('Release notes unavailable. See GitHub for details.','توضیحات دریافت نشد. تغییرات را در گیت‌هاب ببینید.')
   link.href='https://github.com/sasantech/lightnet-panel/releases/tag/v'+encodeURIComponent(info.latest)
  }
  const message=newer?t('Update available','نسخهٔ جدید'):known?t('Up to date','به‌روز است'):busy?t('Checking…','در حال بررسی'):t('Unknown','نامشخص')
  const progress=renderRun(info.run)
  label.textContent=info.status==='updating'?t('Updating','در حال نصب')+' '+(progress||'…'):info.status==='failed'?t('Update failed','خطای نصب'):message
  anchors.update.dataset.progress=info.status==='updating'?progress:''
  summary.dataset.state=newer?'new':known?'current':'unknown'
  anchors.update.classList.toggle('has-update',!!newer)
  anchors.update.title=pages.update+' · '+label.textContent
  anchors.update.setAttribute('aria-label',anchors.update.title)
  status.textContent=info.run&&info.status==='updating'?t('You can leave this page. Installation continues in the background.','می‌توانید از این صفحه خارج شوید. نصب در پس‌زمینه ادامه دارد.'):hints[info.status]||message
  return busy
 }
 document.addEventListener('panel-language',()=>{
  if(info&&!pending)paintVersion()
 })
 async function load(action,commit){
  if(pending)return
  pending=true
  clearTimeout(timer)
  if(action==='check'){
   lastCheck=Date.now()
   refresh.disabled=apply.disabled=true
   status.textContent=hints.checking
  }
  if(action==='apply')apply.disabled=refresh.disabled=true
  const controller=new AbortController()
  const limit=setTimeout(()=>controller.abort(),10000)
  const result=await api('panelUpdate',{action,commit,confirm:action==='apply'},false,true,controller.signal)
  clearTimeout(limit)
  pending=false
  if((!result||result.status==='unavailable')&&(action==='apply'||info?.status==='updating'||retries)&&++retries<600){
   status.textContent=t('Reconnecting to the panel…','در حال اتصال مجدد به پنل…')
   schedule(3000)
   return
  }
  retries=0
  info=result||{status:'unavailable',current:initialVersion}
  initialVersion ||= info.current
  const busy=paintVersion()
  if(info.status==='done'&&initialVersion&&info.current!==initialVersion){location.reload();return}
  const age=Date.now()-Math.max(lastCheck,(info.checked||0)*1000)
  if(action==='status'&&!busy&&info.status!=='failed'&&info.status!=='unavailable'&&
     (info.status==='idle'||age>=300000))return load('check')
  schedule(info.status==='updating'?1000:busy?2000:60000)
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)load('status')})
 load('status')
 return ()=>load('status')
}
const openUpdates=updatePage(sections.update)
function route(){
 const page=location.hash.slice(1).split('?')[0]
 const key=Object.hasOwn(pages,page)?page:'dashboard'
 const active=menuKey(key)
 tunnelTabs.hidden=active!=='tunnels'
 for(const link of tunnelTabs.children)link.setAttribute('aria-current',link.hash==='#'+key?'page':'false')
 for(const k of keys(pages))sections[k].hidden=k!==key
 for(const [k,link] of entries(anchors)){
  link.classList.toggle('current',active===k)
  link.setAttribute('aria-current',active===k?'page':'false')
 }
 if(key==='settings')showSettingsTab()
 updatePin(active)
 if(key==='backup')loadBackups(sections.backup)
 if(key==='update'&&sections.update.dataset.open!=='yes')openUpdates()
 sections.update.dataset.open=key==='update'?'yes':'no'
 const notice=$('#service-notice')
 if(notice)notice.hidden=key!=='dns'
 $('h1').textContent=pages[active]
 document.title=pages[key]+' · '+$('nav b').textContent
 window.scrollTo(0,0)
}
window.onhashchange=route
route()
function table(root,headers,rows){
 const wrap=box(root,'sheet')
 if(!rows.length){wrap.textContent=empty;return wrap}
 const sheet=add(wrap,'table','')
 const head=sheet.createTHead().insertRow()
 headers.forEach(k=>add(head,'th',k))
 const body=sheet.createTBody()
 for(const row of rows){
  const tr=body.insertRow()
  for(const [index,val] of row.entries()){
   const cell=tr.insertCell();cell.dataset.label=headers[index]
   if(typeof val==='function')val(cell)
   else cell.textContent=val??'—'
  }
 }
 return wrap
}
function activity(root,rows){
 table(root,[t('Action','عملیات'),t('Actor','عامل'),t('Result','نتیجه'),t('Time','زمان')],
 rows.map(([ts,actor,op,id,result])=>[cell=>{cell.textContent=labels[op]||op;cell.title=id},actor,
 cell=>add(cell,'span',labels[result]||result).className=['ok','preview'].includes(result)?'good':'warn',date(ts)]))
}
function search(parent,hint){
 const q=add(parent,'input','')
 q.type='search';q.placeholder=hint
 return q
}
function select(parent,items){
 const el=add(parent,'select','')
 for(const [v,label] of entries(items))el.add(new Option(label,v))
 return el
}
let recoveryTitle,recoveryLimit,recoveryDelay,rateLabel
localize(()=>{
recoveryTitle=t('Auto Recovery','بازیابی خودکار')
recoveryLimit=t('Maximum attempts per outage','حداکثر تلاش برای هر قطعی')
recoveryDelay=t('Retry interval (seconds)','فاصله تلاش‌ها (ثانیه)')
rateLabel=t('Traffic · Mbps','ترافیک · Mbps')
})
function retryForm(s,id,v,done){
 const cfg=v?.recovery||s.settings.recoveryDefaults||{}
 const fields={limit:[recoveryLimit,cfg.limit||3,'number'],delay:[recoveryDelay,cfg.delay||60,'number']}
 const f=form(id?'autoRecovery':'recoveryDefaults',id?recoveryTitle:t('Recovery defaults','پیش‌فرض بازیابی'),
  id?{enabled:[t('Enable for this tunnel','فعال‌سازی برای این تونل'),!!cfg.enabled,'checkbox'],...fields}:fields,
  id?{id}:{},d=>d,done)
 Object.assign(f.elements.limit,{min:1,max:10})
 Object.assign(f.elements.delay,{min:30,max:3600})
 const help=add(f,'small',id?t('Two failed service checks trigger a start of the affected side only. Manual Stop pauses recovery until Start. Attempts reset after one healthy minute.',
 'پس از دو بررسی ناموفق سرویس، فقط سمت متوقف‌شده شروع می‌شود. توقف دستی، بازیابی را تا شروع مجدد متوقف می‌کند. پس از یک دقیقه پایداری، شمارنده صفر می‌شود.'):
 t('Applies to new policies. Recovery stays off until enabled per tunnel.','فقط برای تنظیمات جدید است. بازیابی باید برای هر تونل جداگانه فعال شود.'))
 f.querySelector('.window-actions').before(help)
}
const quantity=(n,unit)=>Number.isFinite(n)?Number(n.toFixed(2))+' '+unit:'—'
const traffic=v=>v.rate?'↓ '+quantity(v.rate[0],'')+' ↑ '+quantity(v.rate[1],''):'—'
function spark(parent,samples,column,title){
 const wrap=box(parent,'pulse-chart')
 add(wrap,'small',title)
 const values=samples.map(p=>p[column])
 const valid=values.filter(Number.isFinite)
 if(!valid.length){add(wrap,'bdi','—');return}
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
 svg.setAttribute('viewBox','0 0 300 48')
 svg.setAttribute('preserveAspectRatio','none')
 svg.setAttribute('aria-hidden','true')
 const max=Math.max(.001,...valid)
 let d='',pen=false
 values.forEach((v,i)=>{
  if(!Number.isFinite(v)){pen=false;return}
  const x=i*297/Math.max(1,values.length-1)+1
  d+=(pen?'L':'M')+x+' '+(45-42*v/max)+'h1'
  pen=true
 })
 const path=document.createElementNS(svg.namespaceURI,'path')
 path.setAttribute('d',d)
 svg.append(path)
 wrap.append(svg)
}
function createDashboard(){
 const root=sections.dashboard
 const totals=box(root,'overview-totals')
 const counters={}
 for(const key of ['servers','tunnels','accounts','dns']){
  const link=add(totals,'a','')
  link.href='#'+key
  add(link,'span',({accounts:t('Cloud accounts','حساب‌های ابری'),dns:t('CDN accounts','حساب‌های CDN')})[key]||pages[key])
  counters[key]=add(link,'strong','—')
 }
 const grid=box(root,'overview-grid')
 function panel(title,key){
  const card=box(grid,'overview-panel')
  const heading=add(card,'h2',title)
  const link=add(heading,'a',pages[key])
  link.href='#'+key
  return card
 }
 function breakdown(title,key,groups){
  const card=panel(title,key==='tunnels'?'topology':key)
  const bar=box(card,'overview-bar')
  bar.setAttribute('aria-hidden','true')
  const list=box(card,'overview-list')
  const stats=groups.map(([label,color,status])=>{
   const segment=box(bar,color)
   const row=add(list,status?'a':'div','')
   row.className='overview-row'
   if(status)row.href='#'+key+'?status='+status
   add(row,'i','').className=color
   add(row,'span',label)
   const number=add(row,'bdi','')
   return {segment,number}
  })
  return (items,classify)=>{
   const counts=groups.map(()=>0)
   const members=new Map()
   items.forEach(([id,v])=>{
    const index=classify(id,v)
    counts[index]++
    const status=groups[index][2]
    if(status)members.set(id,status)
   })
   const previous=statusMembers[key]
   statusMembers[key]=members
   if(statusSelection(key)&&(members.size!==previous.size||Array.from(members).some(([id,status])=>previous.get(id)!==status))){
    sections[key].dispatchEvent(new Event('membershipchange'))
   }
   stats.forEach(({segment,number},i)=>{
    number.textContent=fmt(counts[i])
    segment.style.flexGrow=counts[i]
   })
  }
 }
 const connecting=t('Connecting','در حال اتصال'),unknown=t('Unknown','نامشخص')
 const health=breakdown(t('Server status · SSH / Agent','وضعیت سرورها · SSH / Agent'),'servers',[
  [statusFilters.servers.online,'up','online'],[statusFilters.servers.offline,'down','offline'],[connecting,'waiting'],
  [t('Not monitored','بدون پایش'),'idle'],[t('Check failed','خطا در بررسی'),'issue']
 ])
 const links=breakdown(t('Tunnel status','وضعیت تونل‌ها'),'tunnels',[
  [statusFilters.tunnels.running,'up','running'],[statusFilters.tunnels.disconnected,'down','disconnected'],[connecting,'waiting'],
  [t('Stopped','متوقف'),'idle'],[unknown,'issue']
 ])
 const countries=box(panel(t('Servers by country','سرورها به تفکیک کشور'),'servers'),'overview-list')
 const recent=box(panel(t('Recent activity','آخرین فعالیت‌ها'),'audit'),'overview-list')
 let servers=[],tunnels=[]
 function metrics(frame){
  health(servers,(id,v)=>{
   if(!v.agentBinding&&(!v.sshChecked||!v.sshSaved))return 3
   const status=frame?.[id]?.status
   return ({online:0,offline:1,pending:2,disabled:3,unverified:3})[status]??4
  })
 }
 const trafficCard=box(panel(rateLabel,'monitoring'),'traffic-overview')
 const alerts=box(panel(t('Recent tunnel outages','آخرین قطعی‌های تونل'),'monitoring'),'overview-list')
 function topology(frame){
  const displayed=new Set(tunnels.map(([id])=>id))
  const rates=entries(frame?.links||{}).filter(([id,v])=>v.status==='running'&&v.rate&&displayed.has(id))
  alerts.replaceChildren()
  const lookup=new Map(servers)
  for(const [id,v] of tunnels.filter(([id])=>frame?.links?.[id]?.lastDown).sort(([a],[b])=>frame.links[b].lastDown-frame.links[a].lastDown).slice(0,4)){
   const row=box(alerts,'overview-row'),sample=frame.links[id]
   add(row,'bdi',serverName(lookup.get(v.source))+' → '+serverName(lookup.get(v.destination))+' · '+v.port)
   add(row,'small',date(sample.lastDown))
   add(row,'bdi',sample.status==='partial'?t('Down','قطع'):quantity(sample.duration,'s'))
  }
  if(!alerts.children.length)add(alerts,'small',t('No recorded outages','قطعی ثبت نشده است'))
  const sum=i=>rates.reduce((n,[,v])=>n+v.rate[i],0)
  trafficCard.replaceChildren()
  add(trafficCard,'bdi',rates.length?traffic({rate:[sum(0),sum(1)]}):'—')
  add(trafficCard,'small',t('Measured tunnels','تونل‌های دارای داده')+' · '+rates.length)
  const samples=entries(frame?.links||{}).filter(([id,v])=>displayed.has(id)&&v.observations&&Number.isFinite(v.availability))
  const checks=samples.reduce((n,[,v])=>n+v.observations,0)
  if(checks)add(trafficCard,'small',t('Availability · 24h','پایداری · ۲۴ ساعت')+' · '+quantity(samples.reduce((n,[,v])=>n+v.observations*v.availability,0)/checks,'%'))
  const totals=new Map()
  for(const [,v] of rates)for(const [ts,,rx,tx] of v.trend||[]){
   if(rx!=null&&tx!=null){
    const tick=Math.round(ts/10)
    totals.set(tick,(totals.get(tick)||0)+rx+tx)
   }
  }
  if(totals.size)spark(trafficCard,[...totals].sort((a,b)=>a[0]-b[0]).slice(-30),1,t('Recent combined rate','مجموع سرعت اخیر'))

  links(tunnels,(id,v)=>{
   if(v.status==='stopped')return 3
   if(!v.managed)return 4
   const status=frame?.links?.[id]?.status
   return ({running:0,partial:1,failed:1,disconnected:1,changing:2,connecting:2,stopped:3})[status]??4
  })
 }
 function audit(rows){
  recent.replaceChildren()
  const actions={lightnetAgent:'Lightnet Agent',paired:t('Agent paired','اتصال Agent'),ssh:'SSH',terminal:t('Terminal','ترمینال'),removeServer:t('Remove server','حذف سرور'),
   refresh:t('Refresh inventory','به‌روزرسانی سرورها'),removeTunnel:t('Remove tunnel','حذف تونل'),link:pages.tunnels,
   reboot:t('Reboot','راه‌اندازی مجدد'),test:t('Connection test','آزمون اتصال'),dns:'DNS',logout:t('Sign out','خروج')}
  for(const [ts,,op,,result] of rows.filter(r=>!['zones','records'].includes(r[2])).slice(0,6)){
   const row=box(recent,'overview-row')
   add(row,'span',actions[op]||labels[op]||op)
   const outcome=add(row,'small',labels[result]||t('Error','خطا'))
   if(!['ok','preview','queued','skipped'].includes(result))outcome.className='error'
   add(row,'time',date(ts))
  }
  if(!recent.children.length)add(recent,'small',empty)
 }
 function update(s,resetServers,resetTunnels){
  servers=entries(s.servers).filter(([,v])=>!v.sample)
  tunnels=entries(s.tunnels).filter(([,v])=>v.kind!=='WireGuard'&&!s.servers[v.source]?.sample&&!s.servers[v.destination]?.sample)
  const accounts=entries(s.accounts).filter(([,a])=>!a.fixture)
  counters.servers.textContent=fmt(servers.length)
  counters.tunnels.textContent=fmt(tunnels.length)
  counters.accounts.textContent=fmt(accounts.filter(([,a])=>s.providers.includes(a.provider)).length)
  counters.dns.textContent=fmt(accounts.filter(([,a])=>a.cdnLive).length)
  const counts=new Map()
  for(const [,v] of servers){
   const code=v.sshCountry||v.country||''
   counts.set(code,(counts.get(code)||0)+1)
  }
  countries.replaceChildren()
  for(const [code,n] of [...counts].sort((a,b)=>b[1]-a[1])){
   const known=/^[A-Z]{2}$/.test(code)
   const row=add(countries,known?'a':'div','')
   row.className='overview-row'
   if(known)row.href='#servers?country='+code
   const label=add(row,'span','')
   flag(label,code)
   if(known)label.firstChild.alt=''
   label.append(known?countryNames.of(code):unknown)
   const meter=add(row,'progress','')
   meter.setAttribute('aria-label',label.textContent)
   meter.max=servers.length
   meter.value=n
   add(row,'bdi',fmt(n))
  }
  if(!counts.size)add(countries,'small',t('No servers yet','هنوز سروری ثبت نشده است'))
  if(resetServers)health(servers,(_,v)=>v.agentBinding||s.sshEnabled&&v.sshChecked&&v.sshSaved?2:3)
  if(resetTunnels)links(tunnels,(_,v)=>v.status==='stopped'?3:s.sshEnabled&&v.managed?2:4)
 }
 return {update,metrics,topology,audit}
}

function subscribeStatus(display,initial){
 let stream,timer,last=initial,received=Date.now()
 function receive(frame){
  last=frame
  received=Date.now()
  display(frame)
 }
 async function fallback(){
  if(document.hidden)return
  try{
   const response=await fetch('/api/live?once=1',{signal:AbortSignal.timeout(6000)})
   if(response.status===401)return location.reload()
   if(response.ok)receive(await response.json())
  }catch{}
  if(!document.hidden&&!stream)timer=setTimeout(open,5000)
 }
 function open(){
  clearTimeout(timer)
  stream?.close()
  stream=null
  if(document.hidden)return
  if(!window.EventSource)return fallback()
  const current=stream=new EventSource('/api/live')
  current.onmessage=e=>{if(current===stream)receive(JSON.parse(e.data))}
  current.onerror=()=>{
   if(current!==stream)return
   current.close()
   stream=null
   fallback()
  }
 }
 setInterval(()=>{
  if(Date.now()-received<35000)return
  const stale=rows=>Object.fromEntries(entries(rows).map(([id,v])=>[id,
   v.checked&&!['stopped','changing'].includes(v.status)?{status:'stale',checked:v.checked}:v]))
  display({servers:stale(last.servers),links:stale(last.links)})
 },5000)
 document.addEventListener('visibilitychange',open)
 window.addEventListener('online',open)
 open()
}

let syncPanel,agentRelease,qualityScript
function workspace(s){
 qualityScript=s.agentProbe
 agentRelease=s.agentRelease
 for(const id of ['notes','note','backup']){
  const el=$('#'+id)
  sections[id==='note'?'notes':id].append(el)
  el.hidden=false
 }
 let dashboard=createDashboard()
 const monitor=monitorInventory(sections.servers,sync,(...args)=>dashboard.metrics(...args),!!s.liveFrame)
 let showLinks
 function display(frame){
  monitor.receive(frame.servers)
  showLinks?.(frame)
  dashboard.topology(frame)
 }
 const controllers={}
 let checkingSSH=false
 async function checkImported(){
  if(checkingSSH||!s.sshEnabled||!sessionStorage.pendingSSH||paused())return
  const queue=JSON.parse(sessionStorage.pendingSSH).filter(id=>{
   const server=s.servers[id]
   return server&&!server.sample&&!server.deletingSince&&!server.sshChecked
  })
  const id=queue.find(id=>!s.servers[id].pendingSince)
  delete sessionStorage.pendingSSH
  queueSSH(queue.filter(other=>other!==id))
  if(!id)return
  checkingSSH=true
  try{
   if(s.servers[id].sshSaved)await monitor.reconnect(id)
   else notify(t('Add SSH credentials in Servers → Edit to start monitoring.','برای شروع پایش، دسترسی SSH را از ویرایش سرور وارد کنید.'),'info')
  }finally{
   checkingSSH=false
   setTimeout(checkImported,500)
  }
 }
 const providerCache={catalog:new Map(),poll:new Map()}
 let pendingImport=null
 function imported(result){
  pendingImport=result
  modal.close()
  location.hash='servers'
  syncAfterChange()
 }
 function replace(key,draw){
  controllers[key]?.abort()
  const controller=controllers[key]=new AbortController()
  sections[key].replaceChildren()
  draw(controller.signal)
 }
 function update(next,old,themeDraft){
  const changed=key=>!old||JSON.stringify(next[key])!==JSON.stringify(old[key])
  const servers=changed('servers')||!!pendingImport
  if(pendingImport){
   queueSSH(pendingImport.sshSaved)
   serverFilters.country=serverFilters.query=serverFilters.provider=serverFilters.region=''
   notify(t('Servers imported','سرورهای واردشده')+' · '+fmt(pendingImport.updated))
   if(!pendingImport.sshSaved?.length&&!pendingImport.sshMissing?.length)
    notify(t('Servers without SSH access need credentials in Edit for monitoring.','برای پایش سرورهای بدون دسترسی SSH، اطلاعات ورود را در ویرایش وارد کنید.'),'info')
   pendingImport=null
  }
  const providers=changed('accounts')||changed('connected')
  const scroll=window.scrollY
  if(changed('audit')){
   replace('audit',()=>activity(sections.audit,next.audit))
   dashboard.audit(next.audit)
  }
  if(servers||providers||changed('tunnels'))dashboard.update(next,servers,servers||changed('tunnels'))

  if(servers||changed('sshIdentities')){
   const search=sections.servers.querySelector('input[type=search]')
   const selection=search===document.activeElement?[search.selectionStart,search.selectionEnd]:null
   replace('servers',signal=>serverPage(next,monitor,signal,serverFilters))
   if(selection){
    const input=sections.servers.querySelector('input[type=search]')
    input.focus({preventScroll:true})
    input.setSelectionRange(...selection)
   }
  }
  if(servers||providers){
   if(providers){
    for(const id of providerCache.catalog.keys()){
     if(!next.connected.includes(id)||JSON.stringify(next.accounts[id])!==JSON.stringify(old?.accounts[id]))providerCache.catalog.delete(id)
    }
   }
   replace('accounts',signal=>providersPage(next,imported,signal,syncAfterChange,providerCache))
  }
  if(servers||changed('tunnels')){
   const map=sections.topology
   const focused=map.querySelector('select')?.value
   const running=map.querySelector('input')?.checked
   map.replaceChildren()
   replace('tunnels',signal=>{showLinks=tunnelsPage(next,signal,focused,running,dashboard.topology,syncAfterChange)})
  }
  if(next.liveFrame)display(next.liveFrame)
  if(providers){
   const view=sections.dns
   const account={id:view.querySelector('.cdn-content')?.dataset.account,
    zone:view.querySelector('.cdn-domains select')?.value,
    query:view.querySelector('.cdn-filters input')?.value,
    type:view.querySelector('.cdn-filters select')?.value}
   replace('dns',signal=>cdn(sections.dns,next,signal,account,syncAfterChange))
  }
  if(changed('adminName'))replace('security',()=>securityPage(sections.security,next))
  if(changed('settings')||changed('telegram')){
   $('nav b').textContent=next.settings.title||'Lightnet'
   document.title=$('h1').textContent+' · '+$('nav b').textContent
   const previous=sections.settings.querySelector('.appearance')
   const keep=old&&previous&&JSON.stringify(activeColors)===JSON.stringify(next.settings.appearance)
   activeColors=next.settings.appearance
   applyAppearance(activeColors)
   replace('settings',()=>panelSettings(next,sync,keep?previous:null,themeDraft))
  }
  if(servers||changed('notes'))renderNotes(next,sync)
  if(old)window.scrollTo(0,scroll)
 }
 const serverFilters={}
 update(s)
 resumeTerminals()
 if(s.liveFrame)subscribeStatus(display,s.liveFrame)
 setTimeout(checkImported,0)
 let timer,busy=false,queued=false,delay=1500
 let mutationRevision=0,fullRead=false,restoring=false
 syncPanel=({restore=false}={})=>{
  fullRead=true
  if(restore){
   restoring=true
   providerCache.catalog.clear()
   providerCache.poll.clear()
  }
  return syncAfterChange()
 }
 function syncAfterChange(){
  mutationRevision++
  return sync()
 }
 document.addEventListener('panel-language',()=>{
  const scroll=window.scrollY
  for(const [key,a] of entries(anchors))a.querySelector('span').textContent=pages[key]
  for(const a of [...tunnelTabs.children,...results.children])a.textContent=pages[a.hash.slice(1)]
  tunnelTabs.setAttribute('aria-label',pages.tunnels)
  drawer.setAttribute('aria-label',t('Navigation','منوی صفحات'))
  closeMenu.setAttribute('aria-label',t('Close menu','بستن منو'))
  jump.querySelector('h2').textContent=input.placeholder=jumpTitle
  input.setAttribute('aria-label',jumpTitle)
  jump.querySelector('button').textContent=t('Close','بستن')
  finder.firstChild.data=jumpTitle
  finder.title=jumpTitle+' · Ctrl K'
  finder.setAttribute('aria-label',jumpTitle)
  organizeNav()
  syncRail()
  const draft=sections.settings.querySelector(".appearance")?.themeDraft
  sections.dashboard.replaceChildren()
  dashboard=createDashboard()
  sections.backup.querySelector('.auto-backups')?.remove()
  update(s,null,draft)
  route()
  status(!liveStatus.classList.contains('retrying'))
  window.scrollTo(0,scroll)
 })
 function status(ok){
  liveStatus.classList.toggle('retrying',!ok)
  liveStatus.textContent=ok?t('Live','زنده'):t('Retrying…','تلاش مجدد…')
  liveStatus.title=ok?t('Panel synced · ','همگام‌سازی پنل · ')+new Date().toLocaleTimeString(fa?'fa-IR':'en-GB'):t('Sync interrupted','ارتباط پنل قطع شده است')
 }
 function paused(){
  return document.hidden||document.querySelector('dialog[open],.tunnel-feedback:not([hidden]):not([data-live]),.server-menu:not([popover]):not([hidden])')||
   (CSS.supports('selector(:popover-open)')&&document.querySelector('.server-menu:popover-open'))
 }
 async function sync(){
  clearTimeout(timer)
  if(document.hidden)return
  if(busy){queued=true;return}
  if(paused()){
   liveStatus.classList.add('retrying')
   liveStatus.textContent=t('Paused','مکث')
   liveStatus.title=t('Sync resumes when you close the dialog or menu.','پس از بستن پنجره یا منو، همگام‌سازی ادامه می‌یابد.')
   timer=setTimeout(sync,delay)
   return
  }
  busy=true
  const request=new AbortController()
  const timeout=setTimeout(()=>request.abort(),8000)
  try{
   const before=mutationRevision
   const next=await api('state',fullRead||pendingImport?{}:{revision:s.revision,auditRevision:s.auditRevision},false,true,request.signal)
   if(!next)throw new Error()
   if(before!==mutationRevision||paused())return
   if(next.unchanged){
    if(next.audit){
     replace('audit',()=>activity(sections.audit,next.audit))
     dashboard.audit(next.audit)
     s.audit=next.audit
     s.auditRevision=next.auditRevision
    }
   }else{
    update(next,restoring?null:s)
    s=next
    if(restoring)$('#note').notesUI?.reset()
    restoring=fullRead=false
   }
   checkImported()
   status(true)
   delay=1500
  }catch{
   status(false)
   delay=Math.min(15000,delay*2)
  }finally{
   clearTimeout(timeout)
   busy=false
   if(!document.hidden)timer=setTimeout(sync,queued?0:delay)
   queued=false
  }
 }
 status(true)
 document.addEventListener('visibilitychange',sync)
 window.addEventListener('online',sync)
 // Server saves and confirmed deletions close their dialog after the database commit.
 document.addEventListener('close',sync,true)
 timer=setTimeout(sync,delay)
}
let nameLabel,tokenLabel
localize(()=>{
nameLabel=t('Label','نام نمایشی'),tokenLabel=t('Scoped token · leave blank to keep','توکن محدود · برای حفظ توکن خالی بگذارید')
})
function serverConfirmation(kind,info,accept){
 const deleting=kind==='removeServer',saved=kind==='saved'
 modal.replaceChildren()
 const card=box(modal,'server-confirm')
 const title=deleting?t('Remove from Servers?','از فهرست سرورها حذف شود؟'):saved?t('Server saved','سرور ذخیره شد'):t('Verify SSH connection','تأیید اتصال SSH')
 add(card,'h2',title)
 const hint=deleting?t('Only the entry and its saved access will be removed. The server will keep running.','فقط اطلاعات سرور و دسترسی ذخیره‌شده از پنل حذف می‌شود. خود سرور به کارش ادامه می‌دهد.'):
  saved?t('Connect now to detect the server’s country?','برای تشخیص کشور سرور، اکنون متصل شوید؟'):
  t('Compare the fingerprint below with the one in your provider console. Connect only if they match.','اثر انگشت زیر را با اثر انگشت سرور در کنسول ارائه‌دهنده مقایسه کنید. فقط اگر یکسان هستند متصل شوید.')
 add(card,'p',hint)
 const details=add(card,'dl','')
 function field(label,value){
  if(!value)return
  add(details,'dt',label)
  add(add(details,'dd',''),'bdi',value)
 }
 field(t('Server','سرور'),info.name)
 field(t('Address','نشانی'),info.address||info.host)
 if(deleting){
  if(info.notes)add(card,'p',t('Linked notes will be kept and unlinked','یادداشت‌ها حفظ می‌شوند و فقط پیوندشان حذف می‌شود')+' ('+fmt(info.notes)+')')
 }else if(!saved){
  if(info.ip!==info.host)field('IP',info.ip)
  field(t('Connection','روش اتصال'),info.route==='agent'?'Agent':'SSH')
  field(t('SSH port','پورت SSH'),info.port)
  field(t('Username','نام کاربری'),info.username)
  const pin=box(card,'host-pin')
  add(pin,'strong',t('Host fingerprint','اثر انگشت سرور'))
  add(pin,'code',info.fingerprint).dir='ltr'
 }
 box(card,'error').hidden=true
 const footer=box(card,'confirm-actions')
 const cancel=action(footer,saved?t('Later','بعداً'):t('Cancel','انصراف'),()=>modal.close())
 const apply=action(footer,deleting?t('Remove from list','حذف از فهرست'):saved?t('Connect now','اتصال اکنون'):t('Trust and connect','تأیید و اتصال'),async()=>{
  apply.disabled=true
  cancel.disabled=true
  try{await accept()}finally{apply.disabled=cancel.disabled=false}
 })
 apply.className=deleting?'remove-entry':'primary'
 openWindow(modal)
 cancel.focus()
}
async function commit(op,data,done=()=>syncPanel()){
 const editor=modal.querySelector('form')
 const result=await api(op,data,true)
 if(!result)return
 if(result.confirm){
  if(op==='tunnel'&&data.apply){
   if(!modal.open||!editor?.isConnected)return
   const restarting=result.data.action==='restart'
   if(data.id&&!await askPanel(t('Apply tunnel changes?','تغییرات تونل اعمال شود؟'),
      restarting?t('Restarting briefly interrupts traffic on this tunnel.','راه‌اندازی مجدد، ترافیک همین تونل را موقتاً قطع می‌کند.'):
       t('This will save the changes and start the tunnel.','تغییرات ذخیره و تونل شروع می‌شود.'),
      restarting?t('Save and restart','ذخیره و راه‌اندازی مجدد'):t('Save and start','ذخیره و شروع')))return
   if(!modal.open||!editor.isConnected)return
   if(!await editor.ensureEngines(data)||!modal.open||!editor.isConnected)return
   modal.close()
   const pending=box(sections.tunnels,'tunnel-starting')
   pending.setAttribute('role','status')
   add(pending,'span','').className='tunnel-light connecting'
   add(pending,'bdi',data.name||result.data.transport)
   add(pending,'span',t('Connecting…','در حال اتصال…'))
   sections.tunnels.prepend(pending)
   // The server commits the changing state before starting remote work.
   const refresh=setTimeout(()=>syncPanel(),250)
   try{
    await api(op,{...data,confirm:result.confirm})
   }finally{
    clearTimeout(refresh)
    pending.remove()
    await done()
   }
   return
  }
  if(['ssh','terminal','removeServer'].includes(op)){
   return serverConfirmation(op,result.data,async()=>{
    const response=await api(op,{...data,confirm:result.confirm})
    if(response){modal.close();done(response)}
   })
  }
  const info=result.data
  const remove=op==='removeProvider'||op==='removeCDN'
  if(remove||op==='reboot'){
   const reboot=op==='reboot',cdn=op==='removeCDN'
   const title=reboot?t('Reboot server?','سرور ریبوت شود؟'):cdn?t('Disconnect CDN account?','حساب CDN قطع شود؟'):t('Remove provider account?','حساب ارائه‌دهنده حذف شود؟')
   const hint=reboot?t('Connections will be interrupted. Confirm within 60 seconds.','اتصال‌ها موقتاً قطع می‌شوند. تا ۶۰ ثانیه فرصت تأیید دارید.'):
    cdn?t('The saved credential will be removed. DNS records will stay unchanged.','دسترسی ذخیره‌شده حذف می‌شود. رکوردهای DNS تغییری نمی‌کنند.'):
    t('The saved token will be removed. Imported servers will remain as manual entries.','توکن ذخیره‌شده حذف می‌شود. سرورهای واردشده به‌صورت دستی در فهرست باقی می‌مانند.')
   const fields=reboot?[[t('Server','سرور'),info.name],[t('Address','نشانی'),info.address]]:
    [[t('Account','حساب'),info.label],[t('Provider','ارائه‌دهنده'),info.provider],[t('Servers kept','سرورهای باقی‌مانده'),info.serversKept]]
   const label=reboot?t('Confirm reboot','تأیید ریبوت'):cdn?t('Disconnect','قطع اتصال'):t('Remove account','حذف حساب')
   if(!await askPanel(title,hint,label,fields,true))return
   const response=await api(op,{...data,confirm:result.confirm})
   if(response)done(response)
   return
  }
  if(op!=='dns')return askPanel(t('Review unavailable','بررسی امکان‌پذیر نیست'),t('No changes were made.','تغییری انجام نشد.'))
  modal.replaceChildren()
  const card=box(modal,'server-confirm')
  add(card,'h2',info.live?t('Confirm live DNS change','تأیید تغییر DNS واقعی'):t('Confirm DNS change','تأیید تغییر DNS'))
  add(card,'p',[info.provider,info.domain].filter(Boolean).join(' · '))
  if(!info.new)add(card,'p',t('Delete this record?','این رکورد حذف شود؟'))
  for(const [label,r] of [[t('Current','فعلی'),info.old],[t('New','جدید'),info.new]]){
   if(!r)continue
   add(card,'strong',label)
   const list=add(card,'dl','')
   const value=r.content??r.value
   const content=typeof value==='object'&&value?Object.values(value).filter(v=>typeof v==='string').join(' · '):value
   for(const [key,val] of [[t('Name','نام'),r.name],[t('Type','نوع'),r.type],[t('Value','مقدار'),content],['TTL',r.ttl],[t('Proxy','پروکسی'),(r.proxied??r.cloud)?t('On','روشن'):t('Off','خاموش')]]){
    add(list,'dt',key)
    add(add(list,'dd',''),'bdi',val??'—')
   }
  }
  box(card,'error').hidden=true
  const footer=box(card,'confirm-actions')
  const cancel=action(footer,t('Cancel','انصراف'),()=>modal.close())
  const apply=action(footer,data.record?t('Confirm changes','تأیید تغییرات'):t('Confirm deletion','تأیید حذف'),async()=>{
   apply.disabled=cancel.disabled=true
   const response=await api(op,{...data,confirm:result.confirm})
   if(response){modal.close();done(response)}
   apply.disabled=cancel.disabled=false
  })
  apply.className=data.record?'primary':'remove-entry'
  openWindow(modal)
  cancel.focus()
 }else{modal.close();done(result.data)}
}
function form(op,title,fields,base={},prepare=d=>d,done){
 modal.replaceChildren()

 const f=add(modal,'form','')
 add(f,'h2',title);box(f,'error').hidden=true
 for(const [key,[title,value='',type='text',optional=false]] of entries(fields)){
  const label=add(f,'label',title)
  const el=typeof type==='object'?select(label,type):add(label,type==='textarea'?'textarea':'input','')
  el.name=key
  if(typeof type==='string' && type!=='textarea')el.type=type
  if(type==='checkbox')el.checked=!!value
  else{
   el.required=!optional
   if(value!=='')el.value=value
  }
  if(type==='password')el.autocomplete='new-password'
 }
 const saveButton=add(f,'button',op==='dns'?labels.preview:save)
 saveButton.className='primary'
 const cancelButton=action(f,t('Cancel','انصراف'),()=>dismissWindow(modal))
 dialogFooter(f,[saveButton,cancelButton])
 f.onsubmit=e=>{
  e.preventDefault()
  const data={...base}
  for(const el of f.elements)if(el.name&&(el.type!=='radio'||el.checked))data[el.name]=el.type==='checkbox'?el.checked:el.type==='number'?Number(el.value):el.value
  const submit=f.querySelector('button:not([type=button])');submit.disabled=true
  busyAction(submit,()=>commit(op,prepare(data),done)).finally(()=>submit.disabled=false)
 }
 openWindow(modal)
 return f
}
function securityPage(root,s){
 const card=box(root,'sheet')
 add(card,'h2',t('Administrator account','حساب مدیر'))
 add(card,'bdi',s.adminName||'admin')
 add(card,'p',t('Changing your credentials signs out other sessions. Leave the new password blank to keep your password.','با تغییر اطلاعات ورود، نشست‌های دیگر بسته می‌شوند. برای حفظ رمز فعلی، رمز جدید را خالی بگذارید.'))
 action(card,t('Edit sign-in details','ویرایش اطلاعات ورود'),()=>{
  const f=form('security',pages.security,{
   username:[t('Username · 3–48 letters (A–Z), digits, dot, dash or underscore','نام کاربری · ۳ تا ۴۸ حرف انگلیسی، عدد، نقطه، خط تیره یا زیرخط'),s.adminName||'admin'],
   password:[t('Current password','رمز فعلی'),'','password'],
   newPassword:[t('New password · 14–256 characters','رمز جدید · ۱۴ تا ۲۵۶ نویسه'),'','password',true],
   repeat:[t('Repeat new password','تکرار رمز جدید'),'','password',true]
  },{},({repeat,...data})=>data,()=>{modal.replaceChildren();syncPanel()})
  const {username,password,newPassword,repeat}=f.elements
  username.pattern='[a-zA-Z0-9_.\\-]{3,48}'
  username.autocomplete='username'
  password.autocomplete='current-password'
  newPassword.minLength=14
  newPassword.maxLength=256
  newPassword.oninput=repeat.oninput=()=>repeat.setCustomValidity(newPassword.value===repeat.value?'':t('Passwords do not match','رمزها یکسان نیستند'))
 }).className='primary'
}
function showSettingsTab(){
 const themes=location.hash==='#settings?tab=themes'
 const root=sections.settings
 for(const el of root.querySelectorAll('[data-settings-tab]')){
  const current=(el.dataset.settingsTab==='themes')===themes
  if(el.tagName==='A')el.setAttribute('aria-current',current?'page':'false')
  else el.hidden=!current
 }
}
function panelSettings(s,sync,previous,themeDraft){
 const root=sections.settings
 const tabs=box(root,'settings-tabs')
 for(const [key,name] of [['general',t('General','عمومی')],['themes',t('Themes','تم‌ها')]]){
  const link=add(tabs,'a',name)
  link.href=key==='general'?'#settings':'#settings?tab=themes'
  link.dataset.settingsTab=key
 }
 const settings=box(root,'settings-general')
 settings.dataset.settingsTab='general'
 const themes=box(root,'settings-themes')
 themes.dataset.settingsTab='themes'
 showSettingsTab()
 action(settings,t('Recovery defaults','پیش‌فرض بازیابی'),()=>retryForm(s,null,null,()=>notify(t('Defaults saved','پیش‌فرض‌ها ذخیره شد'))))
 action(settings,t('Edit panel title & language','ویرایش عنوان و زبان پنل'),()=>form('settings',pages.settings,{
  title:[nameLabel,s.settings.title||'Lightnet'],language:[t('Language','زبان'),fa?'fa':'en',{fa:'فارسی',en:'English'}]
 },{},d=>d,()=>{
  changeLanguage($('#modal [name=language]').value)
  syncPanel()
 }))
 if(previous)themes.append(previous)
 else appearanceCard(themes,themeDraft||s.settings.appearance,sync)
 const cfg=s.telegram||{}
 const card=box(settings,'overview-panel telegram-card')
 const heading=add(card,'h2',t('Telegram Alerts','اعلان‌های تلگرام'))
 add(heading,'small',cfg.enabled?t('Enabled','فعال'):t('Off','خاموش')).className=cfg.enabled?'good':''
 if(!s.telegramAvailable)add(card,'p',messages.telegramOffline)
 else add(card,'p',t('Get server and tunnel status changes and recovery attempts, even with the browser closed.',
  'اعلان تغییر وضعیت سرورها، تونل‌ها و تلاش‌های بازیابی را حتی با مرورگر بسته دریافت کنید.'))
 if(cfg.configured)add(card,'bdi',cfg.chat)
 const buttons=box(card,'tools')
 action(buttons,cfg.configured?edit:t('Set up Telegram','تنظیم تلگرام'),()=>{
  const f=form('telegram',t('Telegram Alerts','اعلان‌های تلگرام'),{
   botToken:[cfg.configured?t('Bot token · leave blank to keep','توکن ربات · برای حفظ آن خالی بگذارید'):t('Bot token','توکن ربات'),'','password',cfg.configured],
   chat:[t('Chat ID or @channel','شناسه گفتگو یا @channel'),cfg.chat||''],
   enabled:[t('Enable alerts','فعال‌سازی اعلان‌ها'),cfg.configured?cfg.enabled:true,'checkbox'],
   servers:[t('Servers · offline and back online','سرورها · قطع و اتصال مجدد'),cfg.servers!==false,'checkbox'],
   tunnels:[t('Tunnels · down and connected','تونل‌ها · قطع و اتصال مجدد'),cfg.tunnels!==false,'checkbox'],
   recovery:[t('Auto Recovery · start requested or failed','بازیابی خودکار · درخواست شروع یا خطا'),cfg.recovery!==false,'checkbox']
  },{},d=>d,()=>notify(t('Telegram settings saved','تنظیمات تلگرام ذخیره شد')))
  f.elements.chat.dir=f.elements.botToken.dir='ltr'
  f.elements.chat.placeholder='-100…'
  const help=add(f,'small',t('Use a token from @BotFather. Start a chat with the bot or give it permission to post. Save first, then send a test message.',
   'توکن را از @BotFather بگیرید. ربات را در گفتگو Start کنید یا مجوز ارسال بدهید. بعد از ذخیره، پیام آزمایشی بفرستید.'))
  f.querySelector('.window-actions').before(help)
  modal.addEventListener('close',()=>{f.elements.botToken.value=''},{once:true})
 }).disabled=!s.telegramAvailable
 if(cfg.configured){
  const test=action(buttons,t('Send test message','ارسال پیام آزمایشی'),async()=>{
   test.disabled=true
   if(await api('telegramTest'))notify(t('Test message sent','پیام آزمایشی ارسال شد'))
   test.disabled=false
  })
  test.disabled=!s.telegramAvailable
  action(buttons,t('Disconnect','قطع اتصال'),async()=>{
   if(await askPanel(t('Disconnect Telegram?','اتصال تلگرام قطع شود؟'),t('Remove the saved token and pending messages.','توکن ذخیره‌شده و پیام‌های در صف حذف می‌شوند.'),t('Disconnect','قطع اتصال'),[],true))
    await api('telegram',{disconnect:true})
  }).className='danger'
 }

}
let networks
localize(()=>{
networks={Cloudflare:'Cloudflare',ArvanCloud:t('ArvanCloud','ابر آروان')}
})
function cdn(root,s,signal,previousAccount,syncAfterChange){
 const top=box(root,'cdn-top')
 const home=action(top,'CDN',()=>show(''))
 home.className='provider-home'
 const tabs=box(top,'cdn-switch')
 tabs.setAttribute('role','group')
 tabs.setAttribute('aria-label',t('CDN provider','ارائه‌دهنده CDN'))
 const content=box(root,'cdn-content')
 const initial=root.dataset.network
 const buttons=new Map()
 const counts=new Map()
 const linked=entries(s.accounts).filter(([,a])=>Object.hasOwn(networks,a.provider)&&(!s.offline||a.cdnLive))
 function updateCount(id,rows){
  if(id)counts.set(id,rows)
  for(const [key,button] of buttons){
   const sources=linked.filter(([,a])=>a.provider===key)
   const ready=sources.every(([id])=>Array.isArray(counts.get(id)))
   const names=new Set(sources.flatMap(([id])=>counts.get(id)||[]).map(z=>z.name.toLowerCase().replace(/\.$/,'')))
   button.lastChild.textContent=ready?fmt(names.size):'—'
   button.title=ready?networks[key]+' · '+fmt(names.size)+' '+t('domains','دامنه'):t('Domain count unavailable','تعداد دامنه‌ها در دسترس نیست')
  }
 }
 let controller
 function show(network){
  controller?.abort()
  controller=new AbortController()
  root.dataset.network=network
  for(const [key,button] of buttons)button.setAttribute('aria-pressed',String(key===network))
  content.replaceChildren()
  home.setAttribute('aria-pressed',String(!network))
  delete content.dataset.account
  const current=controller.signal
  if(network)cdnProvider(content,s,current,previousAccount,network,updateCount)
  else cdnAccounts(content,s,current,updateCount,syncAfterChange)
  previousAccount=null
  let busy=false
  async function otherCounts(){
   if(busy||root.hidden||document.hidden||modal.open)return
   busy=true
   try{
    for(const [id] of linked){
     if(current.aborted||root.hidden||document.hidden)return
     if(s.accounts[id].provider===network||!s.connected.includes(id))continue
     const rows=await api('zones',{id},false,true,current)
     if(!current.aborted&&id!==content.dataset.account)updateCount(id,rows)
    }
   }finally{busy=false}
  }
  const timer=setInterval(otherCounts,30000)
  current.addEventListener('abort',()=>clearInterval(timer),{once:true})
  window.addEventListener('hashchange',otherCounts,{signal:current})
  document.addEventListener('visibilitychange',otherCounts,{signal:current})
  otherCounts()
 }
 for(const [key,title] of entries(networks)){
  const button=action(tabs,title,()=>{if(root.dataset.network!==key)show(key)})
  button.setAttribute('aria-label',title)
  const logo=add(button,'img','')
  logo.src=key==='Cloudflare'?'/static/cloudflare.png':'/static/arvan.png'
  logo.alt=''
  button.prepend(logo)
  add(button,'bdi','').setAttribute('aria-hidden','true')
  buttons.set(key,button)
 }
 signal.addEventListener('abort',()=>controller?.abort(),{once:true})
 updateCount()
 show(buttons.has(initial)?initial:'')
}
function cdnAccounts(root,s,signal,updateCount,syncAfterChange){
 const accounts=entries(s.accounts).filter(([,a])=>Object.hasOwn(networks,a.provider))
 function cloudAccount(id='',a={}){
  const live=id?!!a.cdnLive:s.cdnEnabled
  const fields={provider:[provider,a.provider||'Cloudflare',id?{[a.provider]:networks[a.provider]}:networks],label:[nameLabel,a.label]}
  if(live||!s.offline)fields.token=[tokenLabel,'','password',!!id&&s.connected.includes(id)]
  const f=form('account','CDN',fields,{id,cdnLive:live},d=>d,syncAfterChange)
  if(f.elements.token){
   const hint=add(f.elements.token.parentElement,'small','')
   const update=()=>hint.textContent=(f.elements.provider.value==='Cloudflare'
    ?t('Cloudflare API token · Zone Read and DNS Edit for selected zones.','توکن Cloudflare با دسترسی Zone Read و DNS Edit برای دامنه‌های انتخابی.')
    :t('ArvanCloud API key · allow domain listing and DNS record access.','کلید API ابر آروان با دسترسی فهرست دامنه‌ها و رکوردهای DNS.'))+
    (id&&s.connected.includes(id)?t(' Leave blank to keep the current credential.',' برای حفظ کلید قبلی خالی بگذارید.'):'')
   f.elements.provider.onchange=update
   update()
  }
 }
 action(root,s.offline&&!s.cdnEnabled?t('Add local account','افزودن حساب محلی'):t('Add account','افزودن حساب'),()=>cloudAccount()).className='primary'
 add(root,'aside',t('Manage connections here. Select a provider above to view domains and records.','اتصال‌ها را اینجا مدیریت کنید. برای مشاهدهٔ دامنه‌ها و رکوردها، ارائه‌دهنده را از بالا انتخاب کنید.'))
 table(root,[nameLabel,provider,statusLabel,''],accounts.map(([id,a])=>{
  const local=s.offline&&!a.cdnLive
  let status
  return [a.label,networks[a.provider],cell=>{
   status=add(cell,'span',local?t('Local','محلی'):s.connected.includes(id)?t('Not checked','بررسی نشده'):messages.missing)
   status.setAttribute('role','status')
  },cell=>{
   const tools=box(cell,'server-actions')
   action(tools,edit,()=>cloudAccount(id,a))
   if(a.cdnLive)action(tools,t('Disconnect','قطع اتصال'),()=>commit('removeCDN',{id},syncAfterChange)).className='danger'
   if(!local){
    const test=action(tools,t('Test connection','آزمون اتصال'),async()=>{
     test.disabled=true
     status.textContent=t('Checking…','در حال بررسی…')
     const rows=await api('zones',{id},false,false,signal)
     if(signal.aborted)return
     if(rows)notify(t('CDN connected','اتصال CDN برقرار شد'))
     updateCount(id,rows)
     status.textContent=rows?t('Connected','متصل')+' · '+fmt(rows.length)+' '+t('domains','دامنه'):t('Connection failed','اتصال ناموفق')
     test.disabled=false
    })
   }
  }]
 }))
}
function cdnProvider(root,s,signal,saved,network,updateCount){
 const accounts=entries(s.accounts).filter(([,v])=>v.provider===network)
 const local=a=>s.offline&&!a.cdnLive
 if(!accounts.length){
  add(root,'aside',t('Add an account under CDN.','در بخش CDN حساب اضافه کنید.'))
  return
 }
 const domains=box(root,'cdn-domains')
 const zones=select(domains,{})
 zones.setAttribute('aria-label',t('Domain','دامنه'))
 const refresh=action(domains,t('Refresh','به‌روزرسانی'),()=>sync(true,true))
 const addRecord=action(domains,t('＋ Add record','＋ رکورد جدید'),()=>{})
 addRecord.className='primary'
 const filters=box(domains,'cdn-filters')
 const query=search(filters,t('Search by name or IP','جستجو با نام یا IP'))
 query.dir='auto'
 query.setAttribute('aria-label',query.placeholder)
 const kind=select(filters,{'':t('All types','همه انواع')})
 kind.setAttribute('aria-label',t('Record type','نوع رکورد'))
 addRecord.disabled=true
 const status=add(root,'small','')
 status.setAttribute('role','status')
 const list=box(root,'list')
 let version=0,timer,zoneData='',recordData='',lastSuccess='',failures=0,partial=false
 const active=()=>!signal.aborted&&!sections.dns.hidden&&!document.hidden&&!modal.open
 function clearRecords(){
  addRecord.disabled=true
  query.oninput=kind.onchange=null
  query.value=''
  kind.length=1
  recordData=lastSuccess=''
  list.replaceChildren()
 }
 // Providers may serve a stale snapshot immediately after a successful write.
 let reconcileUntil=0
 function schedule(){
  clearTimeout(timer)
  if(!active()||!accounts.some(([,a])=>!local(a)))return
  const followUp=!failures&&Date.now()<reconcileUntil
  timer=setTimeout(()=>sync(!followUp),followUp?3000:Math.min(120000,15000*2**failures))
 }
 function resume(){
  clearTimeout(timer)
  if(active())sync()
 }
 zones.onchange=()=>{reconcileUntil=0;clearRecords();sync(false,true)}
 window.addEventListener('hashchange',resume,{signal})
 document.addEventListener('visibilitychange',resume,{signal})
 modal.addEventListener('close',schedule,{signal})
 signal.addEventListener('abort',()=>{version++;clearTimeout(timer)})
 resume()
 function load(){
  reconcileUntil=Date.now()+15000
  return sync(false,true)
 }
 async function sync(includeZones=true,manual=false){
  clearTimeout(timer)
  if(!active())return
  const current=++version
  const valid=()=>current===version&&active()
  const failed=()=>{
   failures++
   status.textContent=t('Refresh failed. Retrying…','به‌روزرسانی ناموفق بود. تلاش مجدد…')+(lastSuccess?' · '+t('Last updated ','آخرین دریافت ')+lastSuccess:'')
  }
  if(manual||!lastSuccess)status.textContent=t('Checking…','در حال بررسی…')
  refresh.disabled=true
  try{
   if(includeZones){
    const groups=[]
    for(const [id,a] of accounts){
     const rows=local(a)||s.connected.includes(id)?await api('zones',{id},false,!manual,signal):null
     if(!valid())return
     if(!local(a))updateCount(id,rows)
     if(rows)groups.push([id,a,rows])
    }
    partial=groups.length!==accounts.length
    if(!groups.length){failed();return}
    const snapshot=JSON.stringify(groups)
    if(zoneData!==snapshot){
     const owner=zones.selectedOptions[0]?.dataset.account||saved?.id
     const previous=zones.value||saved?.zone
     if(saved?.zone){
      query.value=saved.query||''
      if(saved.type)kind.add(new Option(saved.type,saved.type,false,true))
     }
     saved=null
     zones.replaceChildren()
     for(const [id,a,rows] of groups){
      const group=accounts.length>1?add(zones,'optgroup',''):zones
      if(group!==zones)group.label=a.label
      for(const z of rows){
       const option=new Option(z.name,z.id)
       option.dataset.account=id
       group.append(option)
       if(owner===id&&previous===String(z.id))option.selected=true
      }
     }
     if(previous!==zones.value||owner!==zones.selectedOptions[0]?.dataset.account)clearRecords()
     zoneData=snapshot
    }
   }
   const zone=zones.value
   const id=zones.selectedOptions[0]?.dataset.account
   if(!zone||!id){
    if(partial){failed();return}
    failures=0
    status.textContent=t('No accessible domains','دامنه‌ای در دسترس نیست')
    return
   }
   root.dataset.account=id
   const rows=await api('records',{id,zone},false,!manual&&!!lastSuccess,signal)
   if(!valid())return
   if(!rows){failed();return}
   if(manual&&includeZones)notify(t('DNS records refreshed','رکوردهای DNS به‌روز شدند'))
   failures=0
   lastSuccess=new Date().toLocaleTimeString(fa?'fa-IR':'en-GB')
   status.textContent=(local(s.accounts[id])?t('Local · ','محلی · '):t('Connected · ','متصل · '))+fmt(zones.length)+t(zones.length===1?' domain':' domains',' دامنه')+' · '+fmt(rows.length)+t(rows.length===1?' record':' records',' رکورد')+' · '+lastSuccess
   if(accounts.length>1)status.textContent+=' · '+s.accounts[id].label
   if(partial)status.textContent+=t(' · Some accounts unavailable',' · بعضی حساب‌ها در دسترس نیستند')
   const snapshot=JSON.stringify(rows)
   if(recordData!==snapshot){
    list.replaceChildren()
    renderRecords(id,zone,rows)
    recordData=snapshot
   }
  }finally{
   if(current===version){
    refresh.disabled=false
    schedule()
   }
  }
 }
 function renderRecords(id,zone,rows){
  const arvan=!local(s.accounts[id])&&s.accounts[id].provider==='ArvanCloud'
  function recordValue(r){
   if(!['A','AAAA'].includes(r.type)||!r.content)return r.content
   const addresses=r.content.split(',').map(ip=>ip.trim())
   if(!addresses.every(ip=>/^[0-9a-f:.]+$/i.test(ip)))return r.content
   return cell=>{
    const group=box(cell,'cdn-addresses')
    for(const ip of addresses)addressWithCopy(group,ip)
   }
  }
  const types={A:'A',AAAA:'AAAA',CNAME:'CNAME',TXT:'TXT'}
  if(arvan)types.ANAME='ANAME'
  function record(r={}){
   const domain=zones.selectedOptions[0].text
   const f=form('dns','DNS · '+domain,{type:[t('Type','نوع'),r.type,arvan&&r.id?{[r.type]:r.type}:types],name:[t('Name or @','نام یا @'),r.name],
    content:[t('Value','مقدار'),r.content],ttl:[arvan?'TTL (60–86400)':'TTL (1 = Auto)',r.ttl||(arvan?120:1),'number'],proxied:[t('Proxy','پروکسی'),r.proxied,'checkbox']},
    {},record=>{
     const n=record.name.trim().replace(/\.$/,'').toLowerCase()
     record.name=n==='@'?domain:n===domain||n.endsWith('.'+domain)?n:n+'.'+domain
     return {id,zone,rid:r.id||'',record}
    },load)
   const {type,proxied,ttl}=f.elements
   type.onchange=proxied.onchange=()=>{
    proxied.disabled=type.value==='TXT'
    if(proxied.disabled)proxied.checked=false
    ttl.readOnly=proxied.checked&&!arvan
    if(ttl.readOnly)ttl.value=1
   }
   type.onchange()
  }
  addRecord.onclick=()=>record()
  addRecord.disabled=false
  const selected=kind.value
  kind.length=1
  for(const type of [...new Set(rows.map(r=>r.type))].sort())kind.add(new Option(type,type))
  if(selected&&![...kind.options].some(o=>o.value===selected))kind.add(new Option(selected,selected))
  kind.value=selected
  query.oninput=kind.onchange=draw
  draw()
  function draw(){
   const term=query.value.trim().toLowerCase()
   const visible=rows.filter(r=>(!kind.value||r.type===kind.value)&&
    (!term||[r.name,r.content].some(value=>String(value??'').toLowerCase().includes(term))))
   list.replaceChildren()
   if(rows.length&&!visible.length){
    add(list,'p',t('No matching records','رکوردی با این مشخصات پیدا نشد'))
    return
   }
   table(list,['DNS',nameLabel,t('Value','مقدار'),'TTL','Proxy',''],visible.map(r=>[r.type,r.name,recordValue(r),r.ttl,cell=>{
    if(r.readonly||!s.accounts[id].cdnLive||!Object.hasOwn(types,r.type)||r.type==='TXT'){
     cell.textContent=r.proxied?'✓':'—'
     return
    }
    const toggle=action(cell,'',()=>{
     const updated={type:r.type,name:r.name,content:r.content,ttl:!arvan&&!r.proxied?1:r.ttl,proxied:!r.proxied}
     return commit('dns',{id,zone,rid:r.id,record:updated},load)
    })
    toggle.className='proxy-switch'
    toggle.setAttribute('role','switch')
    toggle.setAttribute('aria-checked',String(!!r.proxied))
    toggle.setAttribute('aria-label',t('Proxy','پروکسی')+' · '+r.name)
    toggle.title=r.proxied?t('Disable proxy','خاموش کردن پروکسی'):t('Enable proxy','روشن کردن پروکسی')
   },cell=>{
    if(r.readonly){badge(cell,t('Read only','فقط خواندنی'));return}
    cell=box(cell,'server-actions')
    if(Object.hasOwn(types,r.type))action(cell,edit,()=>record(r))
    action(cell,t('Delete','حذف'),()=>commit('dns',{id,zone,rid:r.id,record:null},load)).className='danger'
   }]))
  }
 }
}

let manual,sample,provider,country,region,statusLabel,address,addServer
localize(()=>{
manual=t('Manual','دستی'), sample=t('Sample','نمونه'), provider=t('Provider','ارائه‌دهنده')
country=t('Country','کشور'),region=t('Region','منطقه'),statusLabel=t('Status','وضعیت')
address=t('IP or hostname','IP یا نام میزبان'),addServer=t('Add server','افزودن سرور')
})
const options=values=>Object.fromEntries(values.map(v=>[v,v]))
let countryNames
localize(()=>{
countryNames=new Intl.DisplayNames([fa?'fa':'en'],{type:'region'})
})
function countryName(code){
 if(!/^[A-Z]{2}$/.test(code))return '—'
 return String.fromCodePoint(...Array.from(code,c=>127397+c.charCodeAt(0)))+' '+countryNames.of(code)
}
function flag(parent,code){
 if(!/^[A-Z]{2}$/.test(code))return
 const image=add(parent,'img','')
 image.className='country-flag'
 image.alt=image.title=countryNames.of(code)
 image.onerror=()=>image.replaceWith(document.createTextNode(code+' '))
 image.src='/static/flags/'+code.toLowerCase()+'.svg'
}
function regionLabel(parent,id,code,title=id){
 const line=add(parent,'span','')
 line.className='region-label'
 if(/^[A-Z]{2}$/.test(code)){
  flag(line,code)
  line.firstChild.alt=''
  add(line,'span',countryNames.of(code))
 }
 if(title&&title!==id)add(line,'bdi',title)
 if(id)add(line,'bdi',id)
 return line
}
function serverName(v){
 return v ? (v.sample?sample+' · ':'')+(v.label||v.name) : '—'
}
function badge(parent,text){
 add(parent,'span',text).className='badge'
}
const copyIcon='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V3H3v12h2"/></svg>'
function addressWithCopy(cell,value){
 if(!value||value==='—'){add(cell,'bdi','—');return}
 const line=add(cell,'span','')
 line.className='copy-address'
 line.dir='ltr'
 const text=add(line,'bdi',value)
 const label=t('Copy IP','کپی IP')
 let timer
 const button=action(line,'',async()=>{
  clearTimeout(timer)
  try{
   await navigator.clipboard.writeText(value)
   button.textContent='✓'
   button.title=t('Copied','کپی شد')
  }catch{
   const range=document.createRange()
   range.selectNodeContents(text)
   const selection=window.getSelection()
   selection.removeAllRanges()
   selection.addRange(range)
   button.textContent='!'
   button.title=t('Copy the selected address manually','نشانی انتخاب‌شده را دستی کپی کنید')
  }
  button.setAttribute('aria-label',button.title)
  timer=setTimeout(reset,1800)
 })
 text.title=label
 text.addEventListener('click',()=>button.click())
 function reset(){
  button.innerHTML=copyIcon
  button.title=label
  button.setAttribute('aria-label',label)
 }
 reset()
}
function identityPicker(f,items,onChange){
 const section=box(f,'ssh-identities')
 f.elements.sshUser.parentElement.before(section)
 const label=add(section,'label',t('Saved SSH logins','دسترسی‌های ذخیره‌شده SSH'))
 const picker=select(label,{})
 picker.name='sshIdentity'
 const tools=box(section,'identity-actions')
 action(tools,t('+ New login','+ دسترسی جدید'),()=>editor(''))
 const change=action(tools,edit,()=>editor(picker.value))
 const remove=action(tools,t('Delete','حذف'),async()=>{
  const id=picker.value
  if(!id||!await askPanel(t('Delete saved login?','دسترسی ذخیره‌شده حذف شود؟'),
   t('Servers already using it keep their credentials.','اطلاعات ورود سرورهای قبلی حفظ می‌شود.'),
   t('Delete','حذف'),[[t('Login','دسترسی'),items[id].label]],true))return
  const result=await api('sshIdentity',{action:'delete',id,confirm:true})
  if(result){render(result.items,'');picker.onchange();notify(t('Login deleted','دسترسی حذف شد'))}
 })
 remove.className='danger'
 function render(next,id){
  if(items!==next){
   for(const id of keys(items))delete items[id]
   Object.assign(items,next)
  }
  picker.replaceChildren(new Option(t('Enter manually','ورود دستی'),''))
  for(const [key,v] of entries(items))picker.add(new Option(v.label+' · '+v.user,key))
  picker.value=id
  change.hidden=remove.hidden=!id
 }
 picker.onchange=()=>{
  change.hidden=remove.hidden=!picker.value
  onChange(items[picker.value])
 }
 function editor(id){
  const current=items[id]
  const dialog=add(document.body,'dialog','')
  dialog.className='identity-editor'
  const form=add(dialog,'form','')
  add(form,'h2',current?t('Edit SSH login','ویرایش دسترسی SSH'):t('New SSH login','دسترسی SSH جدید'))
  add(form,'small',t('Saved encrypted. Changes apply only when you select this login and save a server.','رمزنگاری می‌شود. تغییرات فقط هنگام انتخاب این دسترسی و ذخیرهٔ سرور اعمال می‌شوند.'))
  function field(title,value,max){
   const el=add(add(form,'label',title),'input','')
   el.value=value
   el.maxLength=max
   el.required=true
   return el
  }
  const name=field(t('Login name','نام دسترسی'),current?.label||'',64)
  const user=field(t('SSH username','نام کاربری SSH'),current?.user||f.elements.sshUser.value,128)
  const password=field(t('SSH password','رمز SSH'),'',2048)
  user.dir=password.dir='ltr'
  password.type='password'
  password.autocomplete='new-password'
  if(current){
   password.required=false
   password.placeholder=t('Leave blank to keep password','برای حفظ رمز قبلی خالی بگذارید')
  }else if(!picker.value&&f.elements.sshPassword.type==='password'){
   password.value=f.elements.sshPassword.value
  }
  const feedback=box(form,'identity-error')
  feedback.setAttribute('role','alert')
  const footer=box(form,'identity-actions')
  const cancel=action(footer,t('Cancel','انصراف'),()=>dismissWindow(dialog))
  const submit=add(footer,'button',t('Save login','ذخیره دسترسی'))
  submit.className='primary'
  form.onsubmit=async e=>{
   e.preventDefault()
   submit.disabled=cancel.disabled=true
   const result=await api('sshIdentity',{action:'save',id,label:name.value,user:user.value,password:password.value})
   submit.disabled=cancel.disabled=false
   if(!result){feedback.textContent=f.querySelector('.error').textContent;return}
   render(result.items,result.id)
   picker.onchange()
   dialog.close()
   notify(t('Login saved','دسترسی ذخیره شد'))
  }
  const saveIdentity=form.onsubmit
  form.onsubmit=e=>{e.preventDefault();busyAction(submit,saveIdentity,e)}
  dialog.onclose=()=>{password.value='';dialog.remove()}
  openWindow(dialog)
 }
 render(items,'')
 return picker
}
function agentBootstrap(options,code=''){
 const base=agentRelease?.base
 const url=base?base+'/github-install.sh':location.origin+'/agent/install'
 const pin=base?`printf '%s  %s\\n' '${agentRelease.sha}' "$f" | sha256sum -c - && `:''
 const input=code?`printf '%s\\n' '${code}' | `:''
 const mode=code?'':'--check-download '
 return `( f=$(mktemp) || exit 1; trap 'unlink "$f"' EXIT; curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 8 --max-time 25 --retry 1 '${url}' -o "$f" && ${pin}${input}bash "$f" ${mode}'${location.origin}'${options} )`
}

function panelProbe(mode){
 if(!['https','tls','wss'].includes(mode)||!qualityScript||location.origin.includes("'"))return ''
 return "python3 - '"+location.origin+"/agent/check' "+mode+" <<'LIGHTNET_CHECK'\n"+qualityScript.trim()+"\nLIGHTNET_CHECK\n"
}

function agentDiagnostics(card){
 const diagnostics=add(card,'details','')
 add(diagnostics,'summary',t('Connection diagnostics','تشخیص اتصال'))
 add(diagnostics,'p',t('Run on the target server. Neither check uses a join code or installs anything.','روی سرور مقصد اجرا کنید. هیچ‌کدام از تست‌ها کد عضویت مصرف نمی‌کنند و چیزی نصب نمی‌کنند.'))
 function probe(label,line,description){
  add(diagnostics,'strong',label)
  add(diagnostics,'small',description)
  const field=add(diagnostics,'textarea','')
  Object.assign(field,{readOnly:true,dir:'ltr',rows:3,value:line})
  field.setAttribute('aria-label',label)
  action(diagnostics,t('Copy test','کپی تست'),async()=>{
   try{await navigator.clipboard.writeText(field.value);notify(t('Copied','کپی شد'))}
   catch{field.select()}
  })
  return field
 }
 if(location.protocol==='https:'){
  if(agentRelease)probe(t('GitHub download','دانلود گیت‌هاب'),agentBootstrap(' --tunnels'),t('Verifies both downloads with SHA-256 without contacting the panel.','هر دو فایل را بدون اتصال به پنل دانلود می‌کند و SHA-256 را می‌سنجد.'))
  const protocol=select(add(diagnostics,'label',t('Quality test protocol','پروتکل تست کیفیت')),{https:'HTTPS',tls:'Native TLS · TLS 1.3',wss:'WSS · WebSocket'})
  const output=probe(t('Panel quality','کیفیت اتصال به پنل'),panelProbe(protocol.value),t('Python 3.8+ · Five attempts. TLS checks the certificate and handshake only. This does not change Agent transport.','پایتون ۳.۸ به بالا · پنج تلاش. TLS فقط گواهی و مذاکره را می‌سنجد. روش ارتباط Agent تغییر نمی‌کند.'))
  protocol.onchange=()=>{output.value=panelProbe(protocol.value)}
  add(diagnostics,'small',t('TCP Mux and QUIC have no test listener.','برای TCP Mux و QUIC سرویس تست در دسترس نیست.'))
 }
 return diagnostics
}

function agentWindow(id,v,invite){
 const modal=add(document.body,'dialog','')
 add(modal,'h2','Lightnet Agent · '+serverName(v))
 const card=box(modal,'agent-panel')
 const status=add(card,'strong','')
 status.setAttribute('role','status')
 add(card,'p',t('Enable tunnel management in Edit. Only terminal and reboot need local SSH.','مدیریت تونل را در ویرایش فعال کنید. فقط ترمینال و ریبوت به SSH محلی نیاز دارند.'))
 const command=add(card,'textarea','')
 command.readOnly=true
 command.dir='ltr'
 command.rows=4
 command.setAttribute('aria-label',t('Installation command','دستور نصب'))
 const help=add(card,'small',t('Run once as root in Bash on the target server. Requires Linux x86_64, curl, systemd 247+ and HTTPS access to this panel. Keep the command private.','دستور را یک بار در Bash با دسترسی root روی سرور مقصد اجرا کنید. به لینوکس x86_64، ابزار curl، نسخهٔ ۲۴۷ یا بالاتر systemd و دسترسی HTTPS به پنل نیاز دارید. دستور را محرمانه نگه دارید.'))
 const copy=action(card,t('Copy command','کپی دستور'),async()=>{
  try{await navigator.clipboard.writeText(command.value);notify(t('Copied','کپی شد'))}
  catch{command.select()}
 })
 copy.className='primary'
 const issue=action(card,t('Generate command','ساخت دستور نصب'),async()=>{
  if(v.agentBinding&&!await askPanel(t('Replace Agent access?','دسترسی Agent جایگزین شود؟'),t('The old code and connection will stop working immediately.','کد و اتصال قبلی بلافاصله باطل می‌شوند.'),t('Replace','جایگزینی'),[[address,v.address]],true))return
  const result=await api('lightnetAgent',{id,action:'issue'})
  if(result){v={...v,agentBinding:true,agentPaired:false};display(result)}
 })
 const revoke=action(card,t('Revoke access','لغو دسترسی'),async()=>{
  if(!await askPanel(t('Revoke Agent access?','دسترسی Agent لغو شود؟'),t('Reporting will stop. The server and SSH credentials stay in inventory.','ارسال آمار متوقف می‌شود. سرور و اطلاعات SSH در پنل باقی می‌مانند.'),t('Revoke','لغو دسترسی'),[[address,v.address]],true))return
  if(await api('lightnetAgent',{id,action:'revoke'})){modal.close();notify(t('Agent revoked','دسترسی Agent لغو شد'))}
 })
 revoke.className='danger'
 agentDiagnostics(card)
 let timer
 function display(data){
  clearInterval(timer)
  const secure=location.protocol==='https:'
  issue.disabled=!secure
  revoke.hidden=!v.agentBinding
  command.value=''
  command.hidden=help.hidden=copy.hidden=!data||!secure
  issue.textContent=v.agentBinding?t('New command','دستور جدید'):t('Generate command','ساخت دستور نصب')
  status.textContent=!secure?t('Open this panel over HTTPS.','پنل را با HTTPS باز کنید.'):v.agentPaired?t('Paired','جفت‌سازی شده'):t('Waiting for pairing','در انتظار اتصال')
  if(!data||!secure)return
  let options=''
  if(data.tunnels)help.textContent+=t(' Tunnel management uses a local controller and Python 3. No SSH required for tunnels.',' مدیریت تونل با کنترل‌کنندهٔ محلی و پایتون ۳ انجام می‌شود و به SSH نیاز ندارد.')
  if(data.localSSH){
   options+=' --local-ssh '+data.localSSH
   help.textContent=t('Run as root on Linux x86_64 with curl and systemd 247+. Allows authenticated access only to local SSH on port ','روی لینوکس x86_64 با curl و systemd نسخه ۲۴۷ به بالا با root اجرا کنید. دسترسی با احراز هویت فقط به SSH محلی پورت ')+data.localSSH+t('. After pairing, press Reconnect and verify the host fingerprint. Keep this command private.',' فعال می‌شود. بعد از اتصال، اتصال مجدد را بزنید و اثر انگشت میزبان را تأیید کنید. دستور محرمانه است.')
  }
  if(data.tunnels)options+=' --tunnels'
  command.value=agentBootstrap(options,data.code)
  status.textContent=t('One-time command · expires at ','دستور یک‌بارمصرف · انقضا ')+new Date(data.expires*1000).toLocaleTimeString()
  timer=setInterval(async()=>{
   if(!card.isConnected||!modal.open)return clearInterval(timer)
   const frame=await api('metrics',{},false,true)
   if(!card.isConnected||!modal.open||command.hidden)return
   if(frame?.[id]?.agent&&frame[id].status==='online'&&frame[id].binding===data.binding){
    v={...v,agentPaired:true}
    display()
    status.textContent=t('Connected · Live monitoring','متصل · پایش زنده')
   }else if(Date.now()>=data.expires*1000){
    display()
    status.textContent=t('Expired. Generate a new command.','کد منقضی شد. دستور جدید بسازید.')
   }
  },4000)
 }
 dialogFooter(modal,[copy,issue,revoke,action(card,t('Close','بستن'),()=>modal.close())])
 modal.addEventListener('close',()=>{clearInterval(timer);command.value='';modal.remove();syncPanel()},{once:true})
 display(invite)
 openWindow(modal)
}
function serverForm(monitor,identities,id='',s={}){
 let method=s.accessMode||(s.agentBinding?'auto':'ssh')
 const grants=new Map()
 const fields={label:[t('Server name','نام سرور'),s.label||s.name]}
 if(!s.account)Object.assign(fields,{
  address:[address,s.address],country:[t('Country code (DE, NL, …)','کد دوحرفی کشور (DE، NL و …)'),s.country,'text',true],
  region:[region,s.region,'text',true],provider:[t('Hosting provider (optional)','ارائه‌دهنده میزبانی (اختیاری)'),s.provider==='Manual'?'':s.provider,'text',true]
 })
 if(!s.sample){
  fields.sshPort=[t('SSH port','پورت SSH'),s.sshPort||22,'number']
  fields.sshUser=[t('SSH username','نام کاربری SSH'),s.sshUser,'text',true]
  fields.sshPassword=[s.sshSaved?t('Password · blank keeps existing','رمز · خالی بگذارید تا رمز قبلی حفظ شود'):t('SSH password (optional)','رمز SSH (اختیاری)'),'','password',true]
  fields.savePassword=[t('Save SSH password encrypted','ذخیرهٔ رمز SSH به‌صورت رمزنگاری‌شده'),true,'checkbox']
  if(s.sshSaved)fields.forget=[t('Forget SSH credentials and host key','پاک کردن اطلاعات دسترسی و کلید میزبان'),false,'checkbox']
 }
 fields.notes=[pages.notes,s.notes,'textarea',true]
 let showingSaved=false
 const f=form('server',id?edit+' · '+serverName(s):addServer,fields,{id},d=>{
  if(!s.sample){
   d.connection=method
   d.agentPermissions=method==='ssh'?[]:[...grants].filter(([,el])=>el.checked).map(([k])=>k)
  }
  if(method==='agent'&&!d.agentPermissions.some(k=>k!=='tunnels')){
   for(const k of keys(d))if(k.startsWith('ssh')||k==='savePassword'||k==='adminPassword'||k==='forget')delete d[k]
   return {...d,connection:'agent'}
  }
  if(!d.savePassword||d.forget||!d.sshIdentity)delete d.sshIdentity
  if(d.sshIdentity)delete d.sshUser
  if(showingSaved||d.sshIdentity)delete d.sshPassword
  if(d.savePassword===false){
   delete d.sshPassword
   delete d.sshUser
  }
  if(s.sshSaved&&(d.sshPassword||d.sshIdentity)&&!d.forget)d.confirmPasswordChange=true
  delete d.savePassword
  return d
 },r=>{
  if(r.code||r.needsPair){
   agentWindow(r.id,{...s,label:f.elements.label.value,address:f.elements.address?.value||s.address,agentBinding:true},r.code?r:null)
   if(r.needsPair)notify(t('Generate and run a new command to apply Agent capabilities.','برای فعال‌کردن قابلیت‌های جدید، دستور جدید Agent را بسازید و اجرا کنید.'),'info')
   return
  }
  if((method!=='agent'||grants.get('terminal')?.checked||grants.get('reboot')?.checked)&&f.elements.savePassword?.checked&&!showingSaved&&(f.elements.sshPassword?.value||f.elements.sshIdentity?.value)&&!f.elements.forget?.checked){
   f.elements.sshPassword.value=''
   if(!s.sshSaved){
    notify(id?t('SSH access saved','دسترسی SSH ذخیره شد'):t('Server added','سرور اضافه شد'))
    return monitor.reconnect(r.id)
   }
   return serverConfirmation('saved',{name:f.elements.label.value,address:f.elements.address?.value||s.address},()=>{
    modal.close()
    return monitor.reconnect(r.id)
   })
  }
  if(!id)return notify(t('Server added. Enter SSH credentials in Edit to start monitoring.','سرور اضافه شد. برای شروع پایش، دسترسی SSH را در ویرایش وارد کنید.'),'info')
  notify(t('Server updated','سرور به‌روز شد'))
 })
 if(f.elements.address)f.elements.address.dir='ltr'
 const code=f.elements.country
 if(code){
  code.dir='ltr'
  code.autocapitalize='characters'
  code.spellcheck=false
  const uppercase=()=>{
   const value=code.value.replace(/[a-z]/g,c=>c.toUpperCase())
   if(code.value===value)return
   const {selectionStart,selectionEnd,selectionDirection}=code
   code.value=value
   code.setSelectionRange(selectionStart,selectionEnd,selectionDirection)
  }
  code.addEventListener('input',e=>{if(!e.isComposing)uppercase()})
  code.addEventListener('compositionend',uppercase)
  uppercase()
 }
 const {sshPassword:pass,sshUser,savePassword,forget}=f.elements
 if(!pass)return
 const initialUser=sshUser.value
 const picker=identityPicker(f,identities,item=>{
  pass.value=''
  sshUser.value=item?.user??initialUser
  if(item){savePassword.checked=true;if(forget)forget.checked=false}
  update()
 })
 let approved=false
 f.addEventListener('submit',async e=>{
  if((method==='agent'&&!grants.get('terminal')?.checked&&!grants.get('reboot')?.checked)||approved||!s.sshSaved||(!picker.value&&(!pass.value||pass.disabled))||showingSaved||forget?.checked)return
  e.preventDefault()
  e.stopImmediatePropagation()
  const pending=pass.value,selected=picker.value
  visible(false)
  const ok=await askPanel(t('Replace saved password?','رمز ذخیره‌شده تغییر کند؟'),
   t('Only the password saved in Lightnet will change. The server password stays the same.','فقط رمز ذخیره‌شده در پنل تغییر می‌کند. رمز روی سرور تغییری نمی‌کند.'),
   t('Save password','ذخیره رمز'),[[t('Server','سرور'),f.elements.label.value],[address,f.elements.address?.value||s.address]])
  if(!ok||!modal.open||!f.isConnected||pending!==pass.value||selected!==picker.value)return
  approved=true
  try{f.requestSubmit()}finally{approved=false}
 },true)
 const label=pass.parentElement
 const passwordTitle=label.firstChild.textContent
 pass.id='server-password'
 pass.dir='ltr'
 label.htmlFor=pass.id
 const wrap=box(f,'password-input')
 label.after(wrap)
 wrap.append(pass)
 const approval=add(f,'label',t('Confirm administrator password to remove saved access','برای حذف دسترسی ذخیره‌شده، رمز مدیر را وارد کنید'))
 wrap.after(approval)
 const admin=add(approval,'input','')
 admin.name='adminPassword'
 admin.type='password'
 admin.autocomplete='off'
 admin.dir='ltr'
 const feedback=add(f,'small','')
 wrap.after(feedback)
 feedback.setAttribute('role','status')
 let expiry,revision=0
 const eye=action(wrap,'',async()=>{
  if(pass.type==='text')return visible(false)
  if(pass.value||!s.sshSaved)return visible(true)
  const current=++revision
  const result=await api('revealSSH',{id})
  if(!result||current!==revision||!modal.open||!wrap.isConnected)return
  showingSaved=true
  pass.value=result.password
  visible(true)
 })
 eye.className='ssh-eye'
 eye.append($('#eye-icon').content.cloneNode(true))
 const copy=action(wrap,'',async()=>{
  if(copy.hidden||!pass.value)return
  const current=revision
  try{
   await navigator.clipboard.writeText(pass.value)
   if(current===revision)feedback.textContent=t('Copied','کپی شد')
  }catch{
   if(current!==revision)return
   pass.select()
   feedback.textContent=t('Copy the selected password manually','رمز انتخاب‌شده را دستی کپی کنید')
  }
 })
 copy.className='ssh-copy'
 copy.title=t('Copy password','کپی رمز')
 copy.setAttribute('aria-label',copy.title)
 copy.innerHTML=copyIcon
 function visible(on){
  revision++
  clearTimeout(expiry)
  feedback.textContent=''
  if(!on&&showingSaved){pass.value='';showingSaved=false}
  pass.type=on?'text':'password'
  copy.hidden=!on||!pass.value
  wrap.classList.toggle('can-copy',!copy.hidden)
  eye.title=on?t('Hide password','پنهان کردن رمز'):s.sshSaved&&!pass.value?t('Show saved password','نمایش رمز ذخیره‌شده'):t('Show password','نمایش رمز')
  eye.setAttribute('aria-label',eye.title)
  const changing=!!forget?.checked
  approval.hidden=admin.disabled=!changing
  admin.required=changing
  if(!changing)admin.value=''
  if(on)expiry=setTimeout(()=>visible(false),30000)
 }
 pass.onfocus=()=>{if(showingSaved)pass.select()}
 pass.oninput=()=>{
  const keepVisible=!showingSaved&&!!pass.value&&pass.type==='text'
  showingSaved=false
  visible(keepVisible)
 }
 function update(){
  savePassword.disabled=!!forget?.checked
  const usingLogin=!!picker.value
  savePassword.parentElement.hidden=usingLogin
  label.firstChild.textContent=usingLogin?t('Password from saved login','رمز از دسترسی ذخیره‌شده'):passwordTitle
  pass.placeholder=usingLogin?'••••••••':''
  pass.disabled=sshUser.disabled=eye.disabled=usingLogin||!savePassword.checked||savePassword.disabled
  if(pass.disabled)pass.value=''
  visible(false)
 }
 savePassword.onchange=update
 if(forget)forget.onchange=()=>{
  if(forget.checked&&picker.value){picker.value='';picker.onchange()}
  update()
 }
 update()
 {
  const switches=box(f,'agent-switch')
  f.elements.label.parentElement.before(switches)
  const choices=new Map()
  for(const [key,text] of [['auto','Auto'],['ssh','SSH'],['agent','Agent']]){
   const btn=action(switches,text,()=>choose(key))
   btn.dataset.route=key
   choices.set(key,btn)
   if(key!=='ssh'&&location.protocol!=='https:'){
    btn.disabled=true
    btn.title=t('HTTPS required','اتصال HTTPS لازم است')
   }
  }
  const connection=box(f,'agent-panel agent-connection')
  const route=select(add(connection,'label',t('Agent connection','روش اتصال Agent')),{
   agent:t('HTTPS · Agent only','HTTPS · فقط Agent'),
   auto:t('HTTPS · Agent with direct SSH fallback','HTTPS · Agent با SSH مستقیم به‌عنوان پشتیبان')
  })
  route.onchange=()=>choose(route.value)
  const guide=add(connection,'small','')
  const diagnostics=agentDiagnostics(connection)
  const scopes=box(f,'agent-scopes')
  add(scopes,'strong',t('Agent permissions','مجوزهای Agent'))
  add(scopes,'small',t('Live monitoring included','پایش زنده فعال است'))
  for(const [key,title] of [['tunnels',t('Tunnels & engines','تونل و هسته‌ها')],['terminal',t('Terminal','ترمینال')],['reboot',t('Reboot','ریبوت')]]){
   const label=add(scopes,'label',title)
   const input=add(label,'input','')
   input.type='checkbox'
   input.checked=(s.agentPermissions||[]).includes(key)
   input.dataset.grant=key
   input.onchange=()=>choose(method)
   label.prepend(input)
   grants.set(key,input)
  }
  const localHint=add(scopes,'small',t('Tunnels use the local controller. Terminal and reboot require SSH credentials. Terminal access has all rights of that user. Auto may use direct SSH for operations outside the Agent permissions.','تونل‌ها با کنترل‌کنندهٔ محلی مدیریت می‌شوند. ترمینال و ریبوت نیاز به اطلاعات ورود SSH دارند. ترمینال تمام اختیارات آن کاربر را دارد. Auto برای عملیات خارج از مجوز Agent می‌تواند از SSH مستقیم استفاده کند.'))
  switches.after(connection,scopes)
  const start=f.elements.sshPort.parentElement
  const end=f.elements.notes.parentElement
  const inputs=[]
  for(let el=start;el&&el!==end;el=el.nextElementSibling)inputs.push(el)
  const sshFields=add(f,'fieldset','')
  sshFields.className='ssh-fields'
  start.before(sshFields)
  const local=add(f,'details','')
  local.className='agent-local-ssh'
  add(local,'summary',t('Local SSH · Terminal and reboot','SSH محلی · ترمینال و ریبوت'))
  sshFields.before(local)
  sshFields.append(...inputs)
  function choose(key){
   method=key
   for(const [name,btn] of choices)btn.setAttribute('aria-pressed',String(name===method))
   const management=[...grants.values()].some(el=>el.checked)
   localHint.hidden=!management
   sshFields.hidden=sshFields.disabled=method==='agent'&&!grants.get('terminal').checked&&!grants.get('reboot').checked
   scopes.hidden=connection.hidden=method==='ssh'
   if(connection.hidden)diagnostics.open=false
   else route.value=method
   local.hidden=method!=='agent'||sshFields.hidden
   if(local.hidden){
    local.open=false
    local.after(sshFields)
   }else{
    local.append(sshFields)
    local.open=!s.sshSaved
   }
   guide.textContent=method==='auto'?t('Agent first. If unavailable, use verified SSH.','اول Agent و در صورت عدم دسترسی، SSH تأییدشده.'):t('Agent only · no direct SSH connection','فقط Agent · بدون اتصال مستقیم SSH')
   f.querySelector('.window-actions .primary').textContent=method!=='ssh'&&!s.agentBinding?t('Save and get command','ذخیره و دریافت دستور'):save
  }
  choose(method)
 }
 modal.addEventListener('close',()=>{pass.value=admin.value='';visible(false)},{once:true})
}
function moreMenu(cell){
 const more=action(cell,'•••',()=>{})
 more.className='server-more'
 more.title=t('More','بیشتر')
 more.setAttribute('aria-label',more.title)
 const menu=box(cell,'server-menu')
 if('popover' in menu){
  menu.popover='auto'
  more.popoverTargetElement=menu
  menu.addEventListener('beforetoggle',e=>{
   if(e.newState!=='open')return
   const rect=more.getBoundingClientRect()
   menu.style.left=Math.max(8,Math.min(innerWidth-168,fa?rect.left:rect.right-160))+'px'
   const below=innerHeight-rect.bottom
   const above=below<Math.min(innerHeight*.45,menu.childElementCount*44+10)&&rect.top>below
   menu.style.maxHeight=Math.min(innerHeight*.45,Math.max(48,(above?rect.top:below)-12))+'px'
   menu.style.top=above?'auto':rect.bottom+4+'px'
   menu.style.bottom=above?innerHeight-rect.top+4+'px':'auto'
  })
  menu.onclick=()=>{if(menu.matches(':popover-open'))menu.hidePopover()}
 }else{
  menu.hidden=true
  more.onclick=()=>{menu.hidden=!menu.hidden}
  menu.onclick=()=>{menu.hidden=true}
 }
 return menu
}
function engineMeter(parent){
 const root=box(parent,'update-report engine-meter')
 const head=box(root,'update-head')
 const label=add(head,'span','')
 label.setAttribute('role','status')
 const percent=add(head,'bdi','')
 const bar=add(root,'progress','')
 bar.max=100
 const detail=add(root,'small','')
 const error=box(root,'error')
 const stages={
  ssh:[2,t('Connecting via SSH','اتصال SSH')],inspect:[8,t('Checking engine','بررسی هسته')],
  download:[12,t('Downloading','دانلود فایل')],upload:[12,t('Transferring via SSH','انتقال با SSH')],
  verify:[85,t('Verifying checksum','بررسی صحت فایل')],install:[92,t('Installing','نصب هسته')],
  check:[97,t('Checking installation','بررسی نصب')],done:[100,t('Installed and verified','نصب و تأیید شد')]
 }
 const bytes=n=>n<1048576?Math.ceil(n/1024)+' KiB':(n/1048576).toFixed(1)+' MiB'
 function show({stage,count=0,total=0}){
  if(!Object.hasOwn(stages,stage))return
  const [base,text]=stages[stage]
  label.textContent=text
  bar.setAttribute('aria-label',text)
  bar.value=base+(total?Math.floor(70*Math.min(1,count/total)):0)
  percent.textContent=bar.value+'%'
  detail.hidden=!count
  detail.dir='ltr'
  detail.textContent=count?bytes(count)+(total?' / '+bytes(total):''):''
 }
 root.hidden=true
 async function run(data){
  root.hidden=false
  error.hidden=true
  error.textContent=''
  root.classList.remove('failed')
  show({stage:'ssh'})
  const result=await api('installEngine',data,false,false,undefined,error,show)
  if(result)show({stage:'done'})
  else{
   root.classList.add('failed')
   error.hidden=false
   if(!error.textContent)error.textContent=messages.installFailed
  }
  return result
 }
 return {root,run}
}

// One preflight per user operation, even for an Auto queue with many trials.
async function ensureEngines(state,pair,profiles){
 const engines=new Set()
 for(const v of profiles){
  if(!v||v.kind==='Lightnet'&&v.transport==='tun'&&['gre','ipip'].includes(v.ipxProfile))continue
  if(v.kind==='Lightnet')engines.add('lightnet-link')
  if(v.kind==='Backpack')engines.add('backpack')
 }
 if(!engines.size)return true
 const dialog=add(document.body,'dialog','')
 dialog.className='engine-preflight'
 add(dialog,'h2',t('Tunnel engines','هسته‌های تونل'))
 const status=add(dialog,'p',t('Checking both servers…','در حال بررسی هر دو سرور…'))
 status.setAttribute('role','status')
 const error=box(dialog,'error')
 error.hidden=true
 const form=add(dialog,'form','')
 form.className='engine-form'
 const list=box(form,'engine-needs')
 const apply=add(form,'button',t('Install and continue','نصب و ادامه'))
 apply.className='primary'
 apply.hidden=true
 const cancel=action(form,t('Cancel','انصراف'),()=>dialog.close())
 dialogFooter(form,[cancel,apply])
 const stop=new AbortController()
 let ready=false
 const closed=new Promise(resolve=>{
  dialog.onclose=()=>{stop.abort();dialog.remove();resolve(ready)}
 })
 openWindow(dialog)
 const ids=[...new Set([pair.source,pair.destination])]
 const host=id=>[state.servers[id]?.label||state.servers[id]?.name,state.servers[id]?.address].filter(Boolean).join(' · ')
 const name=key=>key==='backpack'?'Backpack':'Backhaul'
 let installing=false
 dialog.oncancel=e=>{if(installing)e.preventDefault()}
 async function inspect(){
  apply.hidden=true
  error.hidden=true
  const failures=[]
  const reports=await Promise.all(ids.map(async id=>{
   const detail=document.createElement('span')
   const report=await api('engineStatus',{id},false,false,stop.signal,detail)
   if(!report)failures.push(detail.textContent||host(id)+' · '+messages.engineInspect)
   return report
  }))
  if(!dialog.open)return
  const needs=[]
  ids.forEach((id,i)=>{
   if(!reports[i])return
   for(const engine of engines){
    const item=reports[i][engine]
    if(item?.status==='current')continue
    if(!item||item.status==='unknown'){
     failures.push(host(id)+' · '+name(engine)+' · '+t('Unknown engine. Check Manage engines.','هسته ناشناخته است. مدیریت هسته‌ها را بررسی کنید.'))
     continue
    }
    needs.push({id,engine,item})
   }
  })
  if(failures.length){
   status.textContent=t('Could not verify the engines','بررسی هسته‌ها کامل نشد')
   error.textContent=failures.join('\n')
   error.hidden=false
   retry.hidden=false
   return
  }
  if(!needs.length){ready=true;dialog.close();return}
  list.replaceChildren()
  status.textContent=t('Choose how to install the required engines. Only the listed servers will be changed.','روش نصب هسته‌های مورد نیاز را انتخاب کنید. فقط سرورهای زیر تغییر می‌کنند.')
  for(const entry of needs){
   const {id,engine,item}=entry
   const row=box(list,'engine-need')
   const reason=({missing:t('Not installed','نصب نشده'),update:t('Update required','نیازمند آپدیت'),repair:t('Repair required','نیازمند تعمیر'),alternate:t('Install in managed path','نصب در مسیر پنل')})[item.status]
   entry.title=add(row,'strong',name(engine)+' · '+reason)
   add(row,'bdi',host(id))
   const source=entry.source=select(add(row,'label',t('Install from','روش نصب')),{
    panel:t('Panel via SSH','انتقال از پنل با SSH'),github:t('GitHub · direct download','دانلود مستقیم از GitHub'),url:t('Custom HTTPS link','لینک مستقیم HTTPS')
   })
   if(state.servers[id]?.agentTunnelReady){
    source.replaceChildren(new Option('Lightnet Agent','panel'))
    if(engine==='backpack')source.add(new Option('GitHub','github'))
   }
   const url=entry.url=add(add(row,'label',t('Engine file URL','لینک فایل هسته')),'input','')
   Object.assign(url,{type:'url',pattern:'https://.+',maxLength:2048,dir:'ltr',required:true,autocomplete:'off'})
   source.onchange=()=>{url.disabled=url.parentElement.hidden=source.value!=='url'}
   source.onchange()
   entry.meter=engineMeter(row)
   entry.button=action(row,t('Install','نصب'),()=>install([entry]))
   entry.button.className='engine-single'
  }
  apply.hidden=false
  form.onsubmit=event=>{event.preventDefault();install(needs)}
  async function install(batch){
   if(installing||apply.hidden)return
   for(const entry of batch)if(!entry.url.reportValidity())return
   installing=true
   form.inert=true
   error.hidden=true
   apply.setAttribute('aria-busy','true')
   try{
    for(const entry of batch){
     const {id,engine,source,url,meter,button}=entry
     if(entry.installed)continue
     status.textContent=t('Installing','در حال نصب')+' · '+name(engine)+' · '+host(id)
     const data={id,engine,source:source.value,confirm:true}
     if(data.source==='url')data.url=url.value.trim()
     button.hidden=true
     const task=meter.run(data)
     meter.root.scrollIntoView({block:'nearest'})
     const result=await task
     if(!result){
      button.textContent=t('Retry','تلاش دوباره')
      button.hidden=false
      entry.failed=true
      continue
     }
     entry.installed=true
     entry.title.textContent=name(engine)+' · '+t('Installed','نصب شد')
     source.disabled=url.disabled=true
     source.parentElement.hidden=url.parentElement.hidden=true
    }
    const pending=needs.filter(x=>!x.installed)
    if(pending.length){
     status.textContent=pending.some(x=>x.failed)?
      t('Choose another method or retry the failed installation.','روش نصب را تغییر دهید یا نصب ناموفق را دوباره امتحان کنید.'):
      t('Install the remaining engines to continue.','برای ادامه، هسته‌های باقی‌مانده را نصب کنید.')
     apply.textContent=t('Install remaining and continue','نصب باقی‌مانده و ادامه')
     return
    }
    status.textContent=t('Verifying installation…','در حال تأیید نصب…')
    await inspect()
   }finally{
    installing=false
    form.inert=false
    apply.removeAttribute('aria-busy')
   }
  }
 }
 const retry=action(form,t('Check again','بررسی دوباره'),async()=>{
  retry.hidden=true
  status.textContent=t('Checking engines…','در حال بررسی هسته‌ها…')
  await inspect()
 })
 retry.hidden=true
 apply.before(retry)
 await inspect()
 return closed
}

function manageEngines(id,v){
 modal.replaceChildren()
 add(modal,'h2',t('Manage tunnel engines','مدیریت هسته‌های تونل'))
 add(modal,'p',serverName(v)+' · '+v.address)
 const form=add(modal,'form','')
 const feedback=add(form,'small','')
 feedback.setAttribute('role','status')
 const cards=box(form,'direction-cards engine-cards')
 const usage=box(form,'engine-usage')
 const statuses={active:t('Active','فعال'),changing:t('Changing','در حال تغییر'),stopped:t('Inactive','غیرفعال'),unknown:t('Unknown','نامشخص')}
 function renderUsage(item){
  usage.replaceChildren()
  if(!item)return
  add(usage,'strong',t('Related tunnels on this server','تونل‌های مرتبط روی این سرور'))
  const list=box(usage,'engine-links')
  for(const row of item.tunnels){
   const line=box(list,'engine-row')
   const text=box(line,'')
   if(row.source){
    const pair=add(text,'div','')
    pair.dir='ltr'
    add(pair,'bdi',row.source)
    pair.append(' → ')
    add(pair,'bdi',row.destination)
    add(text,'small',[row.mode,row.port,'#'+row.id.slice(-6)].filter(Boolean).join(' · ')).dir='ltr'
   }else add(text,'bdi',t('Server service','سرویس سرور')+' · '+row.id)
   add(line,'span',statuses[row.status]).className='usage-'+row.status
  }
  if(!item.usageKnown)add(usage,'small',t('Service status unavailable. Removal is disabled.','وضعیت سرویس‌ها مشخص نیست. حذف غیرفعال است.'))
  else if(item.busy)add(usage,'small',t('Removal becomes available when the tunnels stop.','پس از توقف تونل‌ها، حذف خودکار فعال می‌شود.'))
  else if(!item.tunnels.length)add(usage,'small',t('No related tunnels','تونل مرتبطی وجود ندارد.'))
 }
 const engine={value:'lightnet-link'}
 const meters={}
 let info
 const labels={current:t('Up to date','به‌روز است'),missing:t('Not installed','نصب نشده'),update:t('Update available','به‌روزرسانی موجود است'),unknown:t('Unknown version','نسخه ناشناخته'),repair:t('Needs repair','نیاز به ترمیم'),alternate:t('Outside service path','خارج از مسیر سرویس')}
 const actions={missing:t('Install','نصب'),update:t('Update','به‌روزرسانی'),current:labels.current,repair:t('Repair','ترمیم'),unknown:t('Replace with panel version','جایگزینی با نسخه پنل'),alternate:t('Install for services','نصب برای سرویس‌ها')}
 let timer,request
 const lifetime=new AbortController()
 const counts={}
 function pause(){
  clearTimeout(timer)
  request?.abort()
  request=null
 }
 function schedule(){
  clearTimeout(timer)
  if(form.isConnected&&modal.open&&!document.hidden&&!form.inert)
   timer=setTimeout(()=>info?poll():refresh(),3000)
 }
 function updateUsage(data){
  for(const [key,item] of entries(info)){
   const next=data?.[key]
   const known=next?.usageKnown===true
   const rows=known?next.tunnels:item.tunnels.map(row=>({...row,status:'unknown'}))
   const changed=known!==item.usageKnown||JSON.stringify(rows)!==JSON.stringify(item.tunnels)
   item.tunnels=rows
   item.usageKnown=known
   item.busy=!known||next.busy
   const active=rows.filter(row=>row.status==='active').length
   counts[key].textContent=known?t('Active tunnels','تونل فعال')+' · '+active:statuses.unknown
   if(key===engine.value){
    remove.disabled=!known||item.busy
    if(changed){
     const top=usage.querySelector('.engine-links')?.scrollTop||0
     renderUsage(item)
     usage.querySelector('.engine-links').scrollTop=top
    }
   }
  }
 }
 async function poll(){
  if(request||form.inert||!form.isConnected||!modal.open||document.hidden)return
  const current=request=new AbortController()
  const timeout=setTimeout(()=>current.abort(),12000)
  const data=await api('engineStatus',{id,usageOnly:true},false,true,current.signal)
  clearTimeout(timeout)
  if(request!==current)return
  request=null
  if(!form.isConnected||!modal.open)return
  updateUsage(data)
  schedule()
 }
 function resume(){
  pause()
  if(info)updateUsage(null)
  if(!document.hidden&&modal.open&&form.isConnected&&!form.inert)info?poll():refresh()
 }
 modal.addEventListener('close',()=>{pause();lifetime.abort()},{once:true})
 document.addEventListener('visibilitychange',resume,{signal:lifetime.signal})
 window.addEventListener('online',resume,{signal:lifetime.signal})
 window.addEventListener('offline',()=>{pause();if(info)updateUsage(null);schedule()},{signal:lifetime.signal})
 function sync(){
  const item=info?.[engine.value]
  for(const [key,meter] of entries(meters))meter.root.hidden=key!==engine.value
  renderUsage(item)
  remove.disabled=!item?.usageKnown||item.busy
  remove.hidden=!item?.removal
  submit.disabled=!item||item.status==='current'
  submit.textContent=meters[engine.value]?.root.classList.contains('failed')&&!submit.disabled?t('Retry','تلاش دوباره'):item?actions[item.status]:t('Install','نصب')
  source.parentElement.hidden=hint.hidden=submit.disabled
  source.onchange()
 }
 async function refresh(){
  pause()
  const current=request=new AbortController()
  info=null
  cards.replaceChildren()
  feedback.textContent=t('Checking installed engines…','در حال بررسی هسته‌ها…')
  retry.disabled=true
  sync()
  const data=await api('engineStatus',{id},false,true,current.signal)
  if(request!==current||!form.isConnected||!modal.open)return
  request=null
  schedule()
  retry.disabled=false
  if(!data){feedback.textContent=messages.engineInspect;return}
  feedback.textContent=t('Available versions are bundled with this panel.','نسخه‌های در دسترس همراه پنل ارائه می‌شوند.')
  info=data
  for(const [key,title] of entries({'lightnet-link':'Backhaul',backpack:'Backpack'})){
   const item=data[key],label=add(cards,'label','')
   const radio=add(label,'input','')
   Object.assign(radio,{type:'radio',name:'engine',value:key,checked:key===engine.value})
   radio.onchange=()=>{engine.value=key;sync()}
   add(label,'strong',title)
   add(label,'span',labels[item.status]).className='engine-'+item.status
   const active=item.tunnels.filter(row=>row.status==='active').length
   counts[key]=add(label,'span',item.usageKnown?t('Active tunnels','تونل فعال')+' · '+active:statuses.unknown)
   if(item.installed)add(label,'span',t('Installed','نصب‌شده')+' · '+item.installed).dir='auto'
   add(label,'span',t('Available','در دسترس')+' · '+item.target).dir='auto'
   if(item.cached)add(label,'span',t('Test cache','ذخیرهٔ تست')+' · '+item.cached)
  }
  sync()
 }
 const source=select(add(form,'label',t('Install from','روش نصب')),{
  panel:t('Panel via SSH','انتقال مستقیم از پنل با SSH'),
  github:t('GitHub · direct download','دانلود مستقیم از GitHub'),
  url:t('Custom HTTPS link','لینک مستقیم دلخواه')
 })
 if(v.agentTunnelReady)source.replaceChildren(new Option('Lightnet Agent','panel'))
 const link=add(add(form,'label',t('Direct HTTPS link','لینک مستقیم HTTPS')),'input','')
 Object.assign(link,{type:'url',dir:'ltr',placeholder:'https://…',pattern:'https://.+',maxLength:2048,autocomplete:'off'})
 const hint=add(form,'small','')
 source.onchange=()=>{
  link.disabled=link.parentElement.hidden=source.parentElement.hidden||source.value!=='url'
  link.required=!link.disabled
  hint.textContent=v.agentTunnelReady?t('Transfer via Agent without SSH','انتقال از طریق Agent بدون SSH'):source.value==='panel'?t('Transfer over verified SSH. No GitHub access needed on the server.','فایل با SSH تأییدشده منتقل می‌شود. سرور نیازی به دسترسی به گیت‌هاب ندارد.'):
   source.value==='github'?t('The server downloads the pinned release directly from GitHub.','سرور نسخهٔ تأییدشده را مستقیماً از گیت‌هاب می‌گیرد.'):
   t('Public HTTPS file on port 443, not a script. Only the matching file is accepted.','لینک عمومی HTTPS روی پورت ۴۴۳ به فایل منطبق با نسخهٔ پنل بدهید. اسکریپت پذیرفته نمی‌شود.')+' '+(engine.value==='backpack'?'backpack / backpack_linux_amd64.tar.gz':'lightnet-link')
 }
 source.onchange()
 add(form,'p',t('Requires Agent or root SSH, systemd and Linux x86-64. Installs the engine only. No tunnel is started or restarted.','نیازمند Agent یا SSH روت، systemd و لینوکس x86-64 است. فقط هسته نصب می‌شود و هیچ تونلی اجرا یا ری‌استارت نمی‌شود.'))
 const meterSlot=box(form,'engine-meter-slot')
 const submit=add(form,'button','')
 const retry=action(form,t('Refresh','به‌روزرسانی وضعیت'),refresh)
 const remove=action(form,t('Remove engine','حذف هسته'),async()=>{
  const key=engine.value,item=info?.[key]
  if(!item?.removal||remove.disabled||form.inert)return
  const name=key==='backpack'?'Backpack':'Backhaul'
  const accepted=await askPanel(t('Remove tunnel engine?','هسته تونل حذف شود؟'),
   t('Only the selected executable will be removed. Profiles and test caches stay in place. Starting a tunnel may reinstall the engine.','فقط فایل اجرایی انتخاب‌شده حذف می‌شود. پروفایل‌ها و فایل‌های تست باقی می‌مانند. شروع دوبارهٔ تونل ممکن است هسته را مجدداً نصب کند.'),
   t('Confirm removal','تأیید حذف'),[[t('Server','سرور'),serverName(v)],[t('Address','نشانی'),v.address],[t('Engine','هسته'),name+' · '+item.installed]],true)
  if(!accepted||!form.isConnected||remove.disabled||info?.[key]!==item)return
  pause()
  form.inert=true
  feedback.textContent=t('Checking active tunnels…','در حال بررسی تونل‌های فعال…')
  const result=await api('removeEngine',{id,engine:key,...item.removal,confirm:true})
  form.inert=false
  if(result){meters[key]?.root.remove();delete meters[key]}
  if(result)notify(serverName(v)+' · '+name+' · '+t('Engine removed','هسته حذف شد'))
  if(form.isConnected)refresh()
 })
 remove.className='danger'
 submit.type='submit'
 form.className='engine-form'
 dialogFooter(form,[submit,retry,remove,action(form,t('Cancel','انصراف'),()=>dismissWindow(modal))])
 form.onsubmit=async e=>{
  e.preventDefault()
  if(submit.disabled||form.inert)return
  const data={id,engine:engine.value,source:source.value,confirm:true}
  if(!link.disabled)data.url=link.value.trim()
  pause()
  form.inert=true
  submit.textContent=t('Installing…','در حال نصب…')
  const meter=meters[engine.value]??=engineMeter(meterSlot)
  const pending=meter.run(data)
  meter.root.scrollIntoView({block:'nearest'})
  const result=await pending
  form.inert=false
  if(!result){sync();resume();return}
  if(form.isConnected)refresh()
  notify(serverName(v)+' · '+(result.status==='current'?t('Already up to date','هسته به‌روز است'):t('Engine installed','هسته نصب شد')))
 }
 const install=form.onsubmit
 form.onsubmit=e=>{e.preventDefault();busyAction(submit,install,e)}
 openWindow(modal)
 refresh()
}
function serverPage(s,monitor,signal,filtersState){
 const root=sections.servers
 terminalHosts=s.servers
 const tools=box(root,'tools')
 action(tools,addServer,()=>serverForm(monitor,s.sshIdentities||{})).className='primary'
 action(tools,t('Import servers','ورود از سرویس ابری'),()=>location.hash='accounts')
 const rows=entries(s.servers).map(([id,v])=>[id,{...v,country:v.sshCountry||v.country}])
 const waiting=rows.filter(([,v])=>(v.pendingSince||v.deletingSince)&&Date.now()/1000-(v.deletingSince||v.pendingSince)<900).map(([id])=>id)
 let selectedCountry=''
 const counts=new Map()
 for(const [,v] of rows){
  if(/^[A-Z]{2}$/.test(v.country))counts.set(v.country,(counts.get(v.country)||0)+1)
 }
 const countries=[...counts.keys()]
 countries.sort((a,b)=>countryNames.of(a).localeCompare(countryNames.of(b),fa?'fa':'en'))
 if(rows.length){
  const flags=box(tools,'country-filters')
  flags.setAttribute('role','group')
  flags.setAttribute('aria-label',t('Filter by country','فیلتر بر اساس کشور'))
  for(const code of ['',...countries]){
   const label=code?countryNames.of(code):t('All','همه')
   const button=action(flags,code?'':label,()=>{
    if(!code){
     if(statusSelection('servers'))location.hash='servers'
     query.value=''
     selects[0].value=''
    }
    if(linkedCountry){
     history.replaceState(history.state,'','#servers')
     linkedCountry=''
    }
    selectCountry(selectedCountry===code?'':code)
    renderRows()
   })
   button.dataset.country=code
   button.setAttribute('aria-pressed',String(!code))
   const count=fmt(code?counts.get(code):rows.length)
   button.title=label+' · '+count
   button.setAttribute('aria-label',button.title)
   if(code){
    flag(button,code)
    button.firstChild.alt=button.firstChild.title=''
   }else button.className='country-all'
   add(button,'span',count).className='country-count'
  }
 }
 const total=add(tools,'small','')
 add(root,'small',t('Live · SSH / Agent · Uptime','زنده · SSH و Agent · آپ‌تایم'))
 const filters=box(root,'tools')
 const query=search(filters,t('Search name, address or notes','جستجوی نام، آدرس یا یادداشت'))
 const selects=['provider','region'].map((key,i)=>{
  const values=Array.from(new Set(rows.map(([,v])=>v[key]).filter(Boolean))).sort()
  const labels=values.map(v=>{
   if(key==='provider')return [v,v==='Manual'?manual:v]
   const codes=new Set(rows.filter(([,s])=>s.region===v).map(([,s])=>s.country))
   const code=codes.values().next().value
   return [v,codes.size===1&&code?countryName(code)+' · '+v:v]
  })
  const el=select(filters,{})
  el.add(new Option([provider,region][i],''))
  for(const [value,label] of labels)el.add(new Option(label,value))
  el.setAttribute('aria-label',[provider,region][i])
  return el
 })
 const groupBy=select(filters,{country:t('Group by country','گروه‌بندی بر اساس کشور'),provider:t('Group by provider','گروه‌بندی بر اساس ارائه‌دهنده')})
 groupBy.setAttribute('aria-label',t('Group by','گروه‌بندی'))
 groupBy.onchange=renderRows
 function countryFromRoute(){
  const [page,query]=location.hash.slice(1).split('?')
  const code=new URLSearchParams(query).get('country')
  return page==='servers'&&!statusSelection('servers')&&/^[A-Z]{2}$/.test(code)?code:''
 }
 let linkedCountry=countryFromRoute()
 function selectCountry(code){
  selectedCountry=code
  for(const item of tools.querySelectorAll('[data-country]'))item.setAttribute('aria-pressed',String(item.dataset.country===code))
  const regions=selects[1]
  regions.value=''
  const available=new Set(rows.filter(([,v])=>v.country===selectedCountry).map(([,v])=>v.region))
  for(const option of regions.options){
   option.hidden=option.disabled=!!(selectedCountry&&option.value&&!available.has(option.value))
  }
 }
 window.addEventListener('hashchange',()=>{
  const code=countryFromRoute()
  if(!code&&!linkedCountry)return
  linkedCountry=code
  query.value=''
  selects[0].value=''
  selectCountry(code)
  renderRows()
 },{signal})
 let currentStatus=''
 let list
 watchStatus('servers',signal,(selected,entering)=>{
  currentStatus=selected
  if(!list)return
  if(entering){
   query.value=''
   selects[0].value=''
   selectCountry('')
  }
  renderRows()
 })
 list=box(root,'list')
 const credit=add(root,'a',t('Approximate IP country · DB-IP','کشور تقریبی بر اساس IP · DB-IP'))
 credit.href='https://db-ip.com/';credit.className='credit';credit.rel='noreferrer'
 function renderRows(){
  Object.assign(filtersState,{country:selectedCountry,query:query.value,provider:selects[0].value,region:selects[1].value,group:groupBy.value})
  monitor.reset()
  const groups=new Map()
  let shown=0
  for(const [id,v] of rows){
   if(currentStatus&&statusMembers.servers.get(id)!==currentStatus)continue
   if(linkedCountry&&v.sample)continue
   if(selectedCountry&&v.country!==selectedCountry)continue
   if(![v.provider,v.region].every((x,i)=>!selects[i].value||selects[i].value===x))continue
   if(![v.name,v.label,v.address,v.notes,v.region,v.provider,v.country,countryName(v.country)].join(' ').toLowerCase().includes(query.value.toLowerCase().trim()))continue
   const key=v[groupBy.value]||''
   if(!groups.has(key))groups.set(key,[])
   const signal=document.createElement('span')
   const cells=[cell=>{
    const row=box(cell,'server-identity')
    row.append(signal)
    flag(box(row,'server-flag'),v.country)
    const name=box(row,'server-label')
    add(name,'strong',v.label||v.name).dir='auto'
    if(v.agentTunnelReady)badge(name,t('Agent · Tunnels','Agent · تونل‌ها'))
    else if(v.agentBinding||v.accessMode==='agent')badge(name,({auto:'Auto',agent:'Agent',ssh:'SSH'})[v.accessMode||'auto'])
    if(v.manual)badge(name,manual)
    if(v.sample)badge(name,sample)
   },cell=>{
    addressWithCopy(cell,v.address)
    if(v.deletingSince)add(cell,'small',waiting.includes(id)?t('Confirming provider deletion…','در انتظار تأیید حذف از ارائه‌دهنده…'):t('Deletion unconfirmed. Refresh imported servers in Providers.','حذف تأیید نشد. در ارائه‌دهندگان، سرورهای واردشده را به‌روز کنید.'))
    else if(v.pendingSince)add(cell,'small',waiting.includes(id)?t('Waiting for public IP…','در انتظار IP عمومی…'):t('IP unavailable. Refresh imported servers in Providers.','IP دریافت نشد. در ارائه‌دهندگان، سرورهای واردشده را به‌روز کنید.'))
   },cell=>{
    monitor.attach(id,signal,cell)
   },cell=>{
    add(cell,'div',groupBy.value==='country'?(v.provider==='Manual'?manual:v.provider):countryName(v.country))
    add(cell,'small',v.region)
    if(hardware(v))add(cell,'small',hardware(v))
   },cell=>{
     cell=box(cell,'server-actions')
     const agentOnly=v.accessMode==='agent'&&(!v.agentBinding||!v.agentPermissions?.some(k=>k!=='tunnels'))||v.agentBinding&&!v.sshSaved&&v.accessMode!=='ssh'
     const allowed=key=>v.accessMode!=='agent'||v.agentPermissions?.includes(key)
     if(agentOnly)action(cell,'Agent',()=>agentWindow(id,v))
     else{
      action(cell,t('Terminal','ترمینال'),()=>openTerminal(id)).disabled=v.sample||!!v.pendingSince||!allowed('terminal')
      action(cell,t('Reconnect','اتصال مجدد'),()=>monitor.reconnect(id)).disabled=v.sample||!!v.pendingSince
     }
     const menu=moreMenu(cell)
     action(menu,t('Details','جزئیات'),()=>monitor.details(id,v)).className='details-button'
     action(menu,edit,()=>serverForm(monitor,s.sshIdentities||{},id,v)).disabled=!!v.pendingSince
     if(!v.sample&&!v.pendingSince&&!v.deletingSince)action(menu,'Lightnet Agent',()=>agentWindow(id,v))
     const reboot=action(menu,t('Reboot','ریبوت'),()=>commit('reboot',{id},()=>notify(t('Reboot requested. Check live status and uptime to verify recovery.','درخواست ریبوت پذیرفته شد. وضعیت و آپ‌تایم را برای بررسی بازگشت سرور ببینید.'))))
     const verified=s.sshEnabled&&!v.sample&&v.sshSaved&&v.sshChecked
     reboot.disabled=!verified||!allowed('reboot')
     const installer=action(menu,t('Manage tunnel engines','مدیریت هسته‌های تونل'),()=>manageEngines(id,v))
     installer.disabled=(!verified&&!v.agentTunnelReady)||!allowed('tunnels')||!!v.pendingSince
     if(installer.disabled)installer.title=allowed('tunnels')?t('Verify SSH first','ابتدا SSH را تأیید کنید'):messages.agentDenied
     if(reboot.disabled)reboot.title=!allowed('reboot')?messages.agentDenied:t('Requires verified SSH on a real server','نیازمند SSH تأییدشده روی سرور واقعی')
     action(menu,t('Delete','حذف'),()=>commit('removeServer',{id},()=>notify(t('Removed from inventory','از فهرست سرورها حذف شد')))).className='danger'
    }]
   groups.get(key).push(cells)
   shown++
  }
  list.replaceChildren()
  total.textContent=fmt(shown)+' / '+fmt(rows.length)
  const byCountry=groupBy.value==='country'
  const title=k=>byCountry?(/^[A-Z]{2}$/.test(k)?countryNames.of(k):t('Unknown country','کشور نامشخص')):(k==='Manual'?manual:k)
  for(const [name,group] of [...groups].sort(([a],[b])=>Number(!a)-Number(!b)||title(a).localeCompare(title(b),fa?'fa':'en'))){
   const heading=add(list,'h3','')
   if(byCountry)flag(heading,name)
   add(heading,'span',title(name)+' · '+fmt(group.length))
   table(list,[t('Name','نام'),address,t('Uptime','آپ‌تایم'),byCountry?provider:country,t('Actions','عملیات')],group)
  }
  if(!shown)add(list,'aside',rows.length?empty:t('Add a server or import inventory from a provider.','سرور اضافه کنید یا فهرست سرورها را از ارائه‌دهنده دریافت کنید.'))
 }
 query.oninput=renderRows
 selects.forEach(el=>el.onchange=renderRows)
 const saved={...filtersState}
 selectCountry(linkedCountry||(counts.has(saved.country)?saved.country:''))
 query.value=saved.query||''
 for(const [el,val] of [[selects[0],saved.provider],[selects[1],saved.region],[groupBy,saved.group]]){
  if(val&&Array.from(el.options).some(o=>!o.disabled&&o.value===val))el.value=val
 }
 renderRows()
 monitor.refresh()
}

function hardware(v){
 return [v.vcpus?fmt(v.vcpus)+' vCPU':'',v.ramGB?fmt(v.ramGB)+' GB RAM':'',v.diskGB?fmt(v.diskGB)+' GB '+t('disk','دیسک'):''].filter(Boolean).join(' · ')
}
function providersPage(s,onImported,signal,syncAfterChange,cache){
 const root=sections.accounts
 function account(id='',a={}){
  const fields={provider:[provider,a.provider||root.dataset.provider,options(a.provider?[a.provider]:s.providers)],label:[nameLabel,a.label]}
  if(s.providersEnabled&&!a.fixture)fields.token=[t('API token','توکن API'),'','password',!!id]
  if(s.providersEnabled&&!a.fixture)fields.manage=[t('Allow cloud management and billable operations','اجازهٔ مدیریت ابری و عملیات هزینه‌دار'),!!a.manage,'checkbox']
  if(!id&&s.providersEnabled)fields.fixture=[t('Use offline sample inventory','استفاده از نمونه آفلاین'),false,'checkbox']
  const f=form('account',pages.accounts,fields,{id,fixture:a.fixture??!s.providersEnabled},d=>d,r=>{
   cache.catalog.delete(r.id)
   syncAfterChange()
  })
  if(f.elements.token){
   f.elements.token.autocomplete='new-password'
   f.elements.token.required=!s.connected.includes(id)
   const hint=add(f.elements.token.parentElement,'small','')
   const hints={
    ManageIt:t('ManageIt · Profile → Tokens · API token','ManageIt · توکن API از Profile → Tokens'),
    Doprax:t('Doprax · Full access API key. Keep management off for inventory only.','Doprax · کلید API با دسترسی کامل. برای مشاهدهٔ موجودی، مدیریت را خاموش بگذارید.'),
    Hetzner:'Hetzner Cloud · Read & Write',DigitalOcean:'Droplets, images, regions, sizes, SSH keys · read/write/delete',Linode:'Linodes · Read/Write, Account SSH keys'}
   f.elements.manage.onchange=f.elements.provider.onchange=()=>hint.textContent=(f.elements.manage.checked||['ManageIt','Doprax'].includes(f.elements.provider.value))?hints[f.elements.provider.value]:t('Read access for inventory','دسترسی خواندن برای فهرست سرورها')
   f.elements.provider.onchange()
  }
  if(f.elements.fixture){
   f.elements.fixture.onchange=()=>{
    const input=f.elements.token
    f.elements.manage.parentElement.hidden=f.elements.fixture.checked
    input.value=''
    input.required=!f.elements.fixture.checked
    input.parentElement.hidden=f.elements.fixture.checked
   }
  }
 }
 const toolbar=box(root,'cdn-top provider-top')
 const home=action(toolbar,pages.accounts,()=>chooseProvider(''))
 home.className='provider-home'
 const switches=box(toolbar,'cdn-switch provider-switch')
 const accounts=entries(s.accounts).filter(([,a])=>!Object.hasOwn(networks,a.provider))
 const {catalog,poll}=cache
 const importedByAccount=new Map()
 const consoles=new Map()
 const buttons=new Map()
 function draw(){
  const selected=root.dataset.provider
  for(const [key,button] of buttons){
   const group=accounts.filter(([,a])=>a.provider===key&&!a.fixture)
   const ready=group.every(([id])=>catalog.has(id))
   const total=group.reduce((n,[id])=>n+(catalog.get(id)?.length||0),0)
   button.lastChild.textContent=ready?fmt(total):'—'
   button.setAttribute('aria-pressed',String(selected===key))
   button.title=ready?key+' · '+fmt(total)+' '+pages.servers:t('Inventory unavailable or loading','در حال دریافت یا خارج از دسترس')
  }
  const opened='popover' in listing&&listing.querySelector('.server-menu:popover-open')
  if(opened){
   opened.ontoggle=e=>{if(e.newState==='closed'&&!signal.aborted)draw()}
   return
  }
  listing.replaceChildren()
  if(!selected)return
  const group=accounts.filter(([,a])=>a.provider===selected&&!a.fixture)
  const tools=box(listing,'tools')
  add(tools,'strong',selected+' · '+pages.servers)
  if(!group.length){
   add(listing,'aside',t('No connected accounts','حساب متصل وجود ندارد'))
   return
  }
  refreshList.disabled=group.some(([id])=>pending.has(id))
  const rows=[]
  for(const [id,a] of group){
   if(!catalog.has(id)){
    add(listing,'aside',a.label+' · '+(pending.has(id)?t('Loading…','در حال دریافت…'):t('Check credentials and retry','اطلاعات اتصال را بررسی و دوباره تلاش کنید')))
    continue
   }
   for(const v of catalog.get(id))rows.push([cell=>{
    add(cell,'strong',v.name)
    if(v.project)add(cell,'small',v.project)
    if(hardware(v))add(cell,'small',hardware(v))
   },cell=>addressWithCopy(cell,v.address),cell=>regionLabel(cell,v.region,v.country),v.status,a.label,cell=>{
    const rid=String(v.id)
    cell=box(cell,'server-actions provider-machine')
    if(importedByAccount.get(id)?.has(rid))badge(cell,t('Imported','واردشده'))
    else{
     const button=action(cell,t('Import','وارد کردن'),async()=>{
      button.disabled=true
      try{
       const data=await api('import',{id},true)
       if(!data)return
       const fresh=data.data[rid]
       if(!fresh||fresh.name!==v.name||fresh.address!==v.address){
        notify(messages.cloudChanged,'failure')
        return
       }
       const result=await api('import',{id,selected:[rid],confirm:data.confirm})
       if(result){
        if(result.sshSaved?.length){
         onImported(result)
         return
        }
        notify(t('Server imported. Add SSH credentials in Edit to start monitoring.','سرور وارد شد. برای شروع پایش، دسترسی SSH را در ویرایش وارد کنید.'),'info')
        importedByAccount.get(id).add(rid)
        if(!signal.aborted)draw()
        syncAfterChange()
       }
      }finally{button.disabled=false}
     })
    }
    const controls=consoles.get(id)
    if(controls)controls.machineMenu(moreMenu(cell),v)
   }])
  }
  if(rows.length)table(listing,[nameLabel,address,region,statusLabel,t('Account','حساب'),''],rows)
  else if(group.every(([id])=>catalog.has(id)))add(listing,'aside',empty)
 }
 const pending=new Set()
 let last=0
 async function refresh(key,quiet=false,onlyId){
  let refreshed=false,failed=false
  if(signal.aborted||root.hidden||document.hidden)return
  for(const [id,a] of accounts){
   if(onlyId&&id!==onlyId)continue
   if(signal.aborted||root.hidden||document.hidden)return
   if(a.fixture||!buttons.has(a.provider)||!s.connected.includes(id)||key&&a.provider!==key||pending.has(id))continue
   pending.add(id)
   const silent=quiet&&catalog.has(id)
   let redraw=!silent
   if(!silent)draw()
   try{
    const rows=await api('providerServers',{id},false,true,signal)
    if(signal.aborted)return
    if(Array.isArray(rows)){
     redraw=redraw||JSON.stringify(catalog.get(id))!==JSON.stringify(rows)
     catalog.set(id,rows)
     refreshed=true
    }else{catalog.delete(id);failed=redraw=true}
   }finally{
    pending.delete(id)
    if(!signal.aborted){
     if(redraw)draw()
     else refreshList.disabled=accounts.some(([aid,acc])=>acc.provider===root.dataset.provider&&pending.has(aid))
    }
   }
  }
  if(!key)last=Date.now()
  else if(quiet)return
  else if(failed)notify(t('Could not refresh all accounts','دریافت اطلاعات بعضی حساب‌ها ناموفق بود'),'failure')
  else if(refreshed)notify(t('Server list refreshed','فهرست سرورها به‌روز شد'))
 }
 function chooseProvider(key){
  root.dataset.provider=key
  result.textContent=''
  filterAccounts()
  draw()
  if(key&&accounts.some(([id,a])=>a.provider===key&&!catalog.has(id)&&!pending.has(id)))refresh(key)
 }
 for(const key of s.providers){
  const button=action(switches,key,()=>chooseProvider(key))
  button.setAttribute('aria-label',key)
  const icon=add(button,'img','')
  icon.alt=''
  icon.src='/static/providers/'+key+'.ico'
  button.prepend(icon)
  add(button,'bdi','').setAttribute('aria-hidden','true')
  buttons.set(key,button)
 }
 const connectionTools=box(root,'connection-tools')
 action(connectionTools,!s.providersEnabled?t('Add sample account','افزودن حساب نمونه'):t('Add account','افزودن حساب'),()=>account()).className='primary'
 const actionRows=box(root,'provider-rows')
 const groups=[]
 const refreshList=action(actionRows,t('Refresh','به‌روزرسانی'),()=>refresh(root.dataset.provider))
 add(connectionTools,'aside',!s.providersEnabled?t('Offline samples only. No provider connection.','فقط داده نمونه آفلاین است. ارتباطی با ارائه‌دهنده برقرار نمی‌شود.'):
 t('Enable management in Edit and provide a token with the required permissions. Leave blank to keep the saved token.','برای مدیریت سرورها در ویرایش حساب، مدیریت ابری را فعال و توکن دارای مجوز لازم را وارد کنید. فیلد خالی توکن قبلی را حفظ می‌کند.'))
 const result=box(root,'result')
 const accountTable=table(root,[nameLabel,provider,statusLabel,t('Last check','آخرین بررسی'),''],accounts.map(([id,a])=>{
  let dot,caption,checked
  const imported=new Set(entries(s.servers)
   .filter(([,v])=>v.account===id)
   .map(([sid,v])=>String(v.providerId??(sid.startsWith(id+'-')?sid.slice(id.length+1):sid))))
  importedByAccount.set(id,imported)
  function status(color,text,updated=true){
   dot.className='signal '+color
   caption.textContent=text
   if(updated)checked.textContent=date(Math.floor(Date.now()/1000))
  }
  async function load(op){
   status('pending',t('Checking…','در حال بررسی…'),false)
   const r=await api(op,{id},op==='import')
   if(!r){status('offline',t('Connection failed','اتصال ناموفق'));return}
   const total=op==='import'?count(r.data):r.count
   status('online',a.fixture?sample:t('Connected','متصل'))
   result.textContent=a.label+' · '+caption.textContent+' · '+fmt(total)+' '+pages.servers
   if(op==='import'&&!root.hidden)showSelection(id,a,r,s.sshEnabled,onImported)
  }
  return [cell=>{add(cell,'strong',a.label);add(cell,'small',t('Imported','واردشده')+' · '+fmt(imported.size))},a.provider,cell=>{
   dot=add(cell,'span','');caption=add(cell,'span','')
   const saved=s.connected.includes(id)
   status(a.error?'offline':a.checked&&(saved||a.fixture)?'online':'',messages[a.error]||(a.fixture?sample:!saved?messages.missing:a.checked?t('Connected','متصل'):t('Not checked','بررسی نشده')),false)
  },cell=>{checked=add(cell,'span',date(a.checked))},cell=>{
   if(!s.providers.includes(a.provider)){badge(cell,t('Unsupported','پشتیبانی نمی‌شود'));return}
   cell=box(cell,'server-actions')
   const line=box(actionRows,'provider-line')
   line.dataset.account=id
   line.hidden=true
   groups.push({a,line})
   if(!a.fixture&&s.providersEnabled){
    const controls=box(line,'provider-controls')
    const consoleActions=cloudConsole(id,a,s.sshEnabled,onImported,()=>{
     if(signal.aborted)return
     poll.set(id,Date.now()+45000)
     refresh(a.provider,true,id)
     syncAfterChange()
    })
    consoles.set(id,consoleActions)
    action(controls,t('Create Server','ساخت سرور'),()=>consoleActions.plans()).className='primary'
    if(!['ManageIt','Doprax'].includes(a.provider))action(controls,t('SSH keys','کلیدهای SSH'),consoleActions.keysPage)
   }
   action(cell,a.fixture?t('Test sample','تست نمونه'):t('Test connection','آزمون اتصال'),()=>load('test'))
   if(a.fixture)action(cell,t('Sample inventory','سرورهای نمونه'),()=>load('import'))
   action(cell,t('Refresh imported','به‌روزرسانی واردشده‌ها'),()=>commit('refresh',{id},syncAfterChange)).disabled=!imported.size
   const menu=moreMenu(cell)
   action(menu,edit,()=>account(id,a))
   action(menu,t('Delete','حذف'),()=>commit('removeProvider',{id},syncAfterChange)).className='danger'
  }]
 }))
 const listing=box(root,'provider-list')
 function filterAccounts(){
  const key=root.dataset.provider
  home.setAttribute('aria-pressed',String(!key))
  connectionTools.hidden=accountTable.hidden=!!key
  actionRows.hidden=!key
  const matching=groups.filter(({a})=>a.provider===key&&!a.fixture)
  refreshList.hidden=!matching.length
  if(matching.length)matching[0].line.append(refreshList)
  for(const group of groups){
   const {line,a}=group
   line.hidden=!matching.includes(group)
   if(!line.hidden&&matching.length>1&&!line.querySelector('strong')){
    const name=add(line,'strong',a.label)
    line.prepend(name)
   }
  }
 }
 filterAccounts()
 draw()
 const resume=()=>{
  if(signal.aborted||root.hidden||document.hidden)return
  const now=Date.now()
  if(now-last>=60000){last=now;refresh('',true);return}
  for(const [id,until] of poll){
   if(until<=now||!s.accounts[id])poll.delete(id)
   else refresh(s.accounts[id].provider,true,id)
  }
 }
 const timer=setInterval(resume,5000)
 signal.addEventListener('abort',()=>clearInterval(timer),{once:true})
 window.addEventListener('hashchange',resume,{signal})
 document.addEventListener('visibilitychange',resume,{signal})
 resume()
}
function manageSSHChoice(parent){
 const line=add(parent,'label','')
 const input=add(line,'input','')
 input.type='checkbox'
 input.checked=true
 add(line,'span',t('Save available ManageIt SSH credentials encrypted and check SSH in Servers','ذخیرهٔ رمزنگاری‌شدهٔ اطلاعات SSH منجیت و بررسی اتصال در سرورها'))
 add(parent,'small',t('Existing credentials and tunnel endpoints are skipped. Verify the host fingerprint before first login.','دسترسی‌های موجود و سرورهای مرتبط با تونل تغییر نمی‌کنند. پیش از اولین ورود، اثر انگشت میزبان را تأیید کنید.'))
 return input
}
function queueSSH(ids){
 if(!ids?.length)return
 const queue=JSON.parse(sessionStorage.pendingSSH||'[]')
 sessionStorage.pendingSSH=JSON.stringify([...new Set([...queue,...ids])])
}
function showSelection(id,a,preview,sshEnabled,onImported,selectedId){
 modal.replaceChildren()
 add(modal,'h2',a.label+' · '+t('Import','وارد کردن'))
 box(modal,'error').hidden=true
 importSelection(modal,id,a,preview,sshEnabled,onImported,()=>modal.close(),selectedId)
 openWindow(modal)
}
function importSelection(parent,id,a,preview,sshEnabled,onImported,cancel,selectedId){
 const rows=entries(preview.data)
 table(parent,[t('Select','انتخاب'),nameLabel,address,region],rows.map(([rid,v])=>[cell=>{
  const input=add(cell,'input','')
  input.type='checkbox';input.value=rid;input.checked=rid===selectedId;input.setAttribute('aria-label',v.name)
 },cell=>{add(cell,'strong',serverName(v));if(v.project)add(cell,'small',v.project);add(cell,'small',hardware(v))},cell=>addressWithCopy(cell,v.address),cell=>regionLabel(cell,v.region,v.country)]))
 if(sshEnabled&&['ManageIt','Doprax'].includes(a.provider)&&!a.fixture)
  add(parent,'small',t('Available SSH credentials are saved encrypted. Existing passwords are kept.','اطلاعات SSH دریافتی به‌صورت رمزنگاری‌شده ذخیره می‌شود. رمزهای قبلی حفظ می‌شوند.'))
 const apply=action(parent,t('Import selected','ورود موارد انتخاب‌شده'),async()=>{
  const selected=Array.from(parent.querySelectorAll('table input:checked'),el=>el.value)
  apply.disabled=true
  const inputs=parent.querySelectorAll('input')
  for(const input of inputs)input.disabled=true
  const result=await api('import',{id,selected,confirm:preview.confirm})
  if(!apply.isConnected||!modal.open)return
  for(const input of inputs)input.disabled=false
  if(result){
   if(result.sshMissing?.length)notify(t('SSH unavailable. Enter credentials manually via More → Edit.','اطلاعات SSH دریافت نشد. از سه‌نقطه ← ویرایش، دسترسی را دستی وارد کنید.')+' ('+result.sshMissing.length+')','info')
   onImported(result)
  }
  validate()
 })
 apply.className='primary'
 const validate=()=>apply.disabled=!parent.querySelector('table input:checked')
 for(const input of parent.querySelectorAll('table input'))input.onchange=validate
 validate()
 dialogFooter(parent,[apply,action(parent,t('Cancel','انصراف'),cancel)])
}

// A test owns its dialog and queue for the lifetime of this tab. The shared
// editor can be replaced by live updates without losing a running measurement.
let latestTest=null
function drawTestStatus(){
 const badge=sections.tunnels.querySelector('.test-progress')
 if(!badge)return
 badge.hidden=!latestTest
 if(!latestTest)return
 badge.textContent=latestTest.running?latestTest.label:t('Last test results','نتایج آخرین تست')
 badge.classList.toggle('running',latestTest.running)
}
function testWindow(){
 if(!modal.open)modal.replaceChildren()
 const dialog=add(document.body,'dialog','')
 dialog.id='test-window'
 dialog.onclose=()=>{if(!dialog.open)dialog.remove()}
 return dialog
}
function resumeTest(){
 latestTest.unread=false
 const {dialog}=latestTest
 document.body.append(dialog)
 openWindow(dialog)
 dialog.querySelector('.results')?.scrollIntoView({block:'start'})
}
function testSession(footer,key=''){
 const dialog=footer.closest('dialog')
 const error=dialog.querySelector('.error')
 const state=latestTest={dialog,key,running:true,stopping:false}
 const hide=footer.querySelector('.hide-test')
 hide.textContent=t('Run in background','ادامه در پس‌زمینه')
 hide.title=t('Keep this browser tab open','این تب مرورگر را باز نگه دارید')
 const status=add(footer,'small',t('Testing…','در حال تست…'))
 state.progress=text=>{
  status.textContent=state.label=text
  drawTestStatus()
 }
 state.progress(status.textContent)
 footer.classList.add('testing')
 status.setAttribute('role','status')
 const stop=action(footer,t('Stop test','توقف تست'),async()=>{
  state.stopping=true
  stop.disabled=true
  state.progress(t('Stopping and cleaning up…','در حال توقف و پاک‌سازی…'))
  const id=state.id
  // A fast click can reach the worker before the measurement registers.
  for(let n=0;id&&state.id===id&&n<5;n++){
   const reply=await api('stopPathTest',{requestId:id},false,true)
   if(reply?.accepted||state.id!==id)return
   await new Promise(resolve=>setTimeout(resolve,250))
  }
  if(id&&state.id===id){
   status.textContent=t('Queue stopped. Waiting for current test…','صف متوقف شد. در انتظار پایان تست فعلی…')
   stop.disabled=false
  }
 })
 stop.className='danger'

 state.measure=async data=>{
  state.id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
  try{
   const result=await api('pathTest',{...data,requestId:state.id},false,false,undefined,error)
   if(result?.stopped)state.stopping=true
   state.failed=!result
   return result
  }finally{state.id=null}
 }
 state.finish=()=>{
  footer.classList.remove('testing')
  state.running=false
  state.unread=!dialog.open
  hide.textContent=t('Close','بستن')
  hide.removeAttribute('title')
  drawTestStatus()
  stop.remove()
  status.remove()
  dialog.querySelectorAll('.ranking button').forEach(button=>button.disabled=false)
  if(state.stopping)notify(state.failed?t('Queue stopped. Check the last test error.','صف متوقف شد. خطای آخرین تست را بررسی کنید.'):t('Tests stopped','تست‌ها متوقف شدند'),state.failed?'failure':'info')
 }
 return state
}

function conflictLine(item){
 const ranges=[]
 for(const n of item.ports){
  const prev=ranges.at(-1)
  if(prev&&prev[1]+1===n)prev[1]=n
  else ranges.push([n,n])
 }
 const ports=ranges.map(([a,b])=>a===b?a:a+'–'+b).join(', ')
 const owner=[item.name,item.engine,item.mode].filter(Boolean).join(' · ')
 return [item.protocol+' '+ports,item.address,owner,item.endpoints.join(' → '),'#'+item.id.slice(0,8)].join(' · ')
}
function showPortConflicts(target,items){
 target.replaceChildren()
 target.hidden=!items.length
 for(const stopped of [false,true]){
  const group=items.filter(item=>item.stopped===stopped)
  if(!group.length)continue
  const section=box(target,stopped?'port-advisory':'port-blocked')
  add(section,'strong',stopped?t('Also saved in stopped tunnels','این پورت‌ها در تونل‌های متوقف هم ذخیره شده‌اند'):
   t('Port conflict · Change the overlapping ports','تداخل پورت · پورت‌های مشترک را تغییر دهید'))
  for(const item of group)add(section,'bdi',conflictLine(item)).dir='ltr'
 }
}
function cleanupMessage(v){
 const roles={source:t('Source','مبدأ'),destination:t('Destination','مقصد'),previous:t('Previous host','سرور قبلی')}
 const reasons={
  active:t('Active service without verified metadata','سرویس فعال بدون مشخصات تأییدشده'),
  unitState:t('Unexpected service state','وضعیت غیرمنتظرهٔ سرویس'),
  pathType:t('Unexpected file type or symbolic link','نوع فایل غیرمنتظره یا پیوند نمادین'),
  owner:t('Unexpected file or directory owner','مالک فایل یا پوشه معتبر نیست'),
  permissions:t('Group or others have write access','گروه یا سایر کاربران اجازهٔ نوشتن دارند'),
  unexpectedFile:t('Unexpected file in tunnel directory','فایل ناشناس در پوشهٔ تونل'),
  missingConfig:t('Missing config.json','فایل config.json وجود ندارد'),
  invalidConfig:t('Invalid config.json','فایل config.json نامعتبر است'),
  peerMismatch:t('Peer address mismatch','آدرس سرور مقابل مطابقت ندارد'),
  notRoot:t('Remote check requires root','بررسی روی سرور به root نیاز دارد'),
  timeout:t('Operation timed out','مهلت عملیات تمام شد'),
  systemctl:t('systemctl failed','اجرای systemctl ناموفق بود'),
  accessDenied:t('File access denied','دسترسی به فایل رد شد'),
  incomplete:t('Instance still present','نمونهٔ سرویس هنوز موجود است'),
  noReply:t('No response from Python helper','اسکریپت پایتون پاسخی نداد'),
  badReply:t('Invalid helper response','پاسخ اسکریپت نامعتبر است'),
  offline:t('SSH connection refused or timed out','اتصال SSH رد شد یا مهلت آن پایان یافت'),
  unclassified:t('Cause unavailable','علت دقیق در دسترس نیست')
 }
 const detail=(v.cleanupIssues||[]).map(x=>[roles[x.side],x.address,reasons[x.reason]||messages[x.reason]||reasons.unclassified].join(' · '))
 return [messages[v.error]||v.error||'—',...detail].join(' — ')
}

function tunnelsPage(s,signal,focused,runningOnly,onTopology,syncAfterChange){
 const root=sections.tunnels
 const catalog=Object.fromEntries(s.tunnelCatalog.map(f=>[f.kind,{...f,modes:Object.fromEntries(f.modes),ipx:Object.fromEntries(f.ipx)}]))
 const directionLabel=t('Connection direction','جهت اتصال')
 const directionNames={direct:'Direct',reverse:'Reverse'}
 function directionCards(parent,value,change){
  const group=box(parent,'direction-cards')
  group.setAttribute('role','radiogroup')
  group.setAttribute('aria-label',directionLabel)
  for(const [key,title] of entries(directionNames)){
   const card=add(group,'label','')
   const radio=add(card,'input','')
   Object.assign(radio,{type:'radio',name:'direction',value:key,checked:key===value,onchange:()=>change(key)})
   add(card,'strong',title)
   add(card,'span',key==='direct'?t('Source to destination','مبدأ به مقصد'):t('Destination to source','مقصد به مبدأ'))
  }
  return group
 }
 const directionOf=v=>v.direction||catalog[v.kind]?.directions[0]
 const directionText=(dir,a,b)=>{
  const [initiator,listener]=dir==='reverse'?[b,a]:[a,b]
  return t('Connects from ','اتصال از ')+serverName(s.servers[initiator])+t(' to ',' به ')+serverName(s.servers[listener])
 }
 const transport=t('Transport','نوع انتقال')
 const families=Object.fromEntries(entries(catalog).map(([k,v])=>[k,v.title]))
 function engineSwitch(parent,current,change){
  const group=box(parent,'engine-switch')
  group.setAttribute('role','group')
  group.setAttribute('aria-label',t('Tunnel engine','موتور تونل'))
  for(const key of ['Lightnet','Backpack']){
   const button=action(group,key==='Lightnet'?'Backhaul':families[key],()=>{
    if(key===current)return
    current=key
    for(const item of group.children)item.setAttribute('aria-pressed',String(item.dataset.engine===key))
    change(key)
   })
   button.dataset.engine=key
   button.setAttribute('aria-pressed',String(key===current))
  }
  return group
 }
 const trials=new Map()
 for(const [kind,family] of entries(catalog)){
  for(const [ipxProfile,label] of entries(family.ipx)){
   trials.set(family.engine+':tun/'+ipxProfile,{kind,transport:'tun',ipxProfile,name:family.title+' · TUN · '+label})
  }
  for(const [key,label] of entries(family.modes)){
   if(key!=='tun'&&!family.activeOnly?.includes(key))trials.set(family.engine+':'+key,{kind,transport:key,name:family.title+' · '+label})
  }
 }
 const mode=v=>{
  const family=catalog[v.kind]
  const label=family?.modes[v.transport]||s.backhaul[v.transport]||v.transport||''
  return (family?.title||'backhaul')+(label?' · '+label:'')+(v.transport==='tun'?' / '+(v.ipxProfile||'tcp').toUpperCase():'')+(v.managed&&!['gre','ip6gre','xgre','ipip','sit'].includes(v.ipxProfile)?' · '+directionNames[directionOf(v)]:'')
 }
 function endpointPicker(el,title){
  const wrapper=document.createElement('div')
  wrapper.className='endpoint-picker'
  el.parentElement.replaceWith(wrapper)
  add(wrapper,'span',title)
  wrapper.append(el)
  el.hidden=true
  const picker=add(wrapper,'details',''),summary=add(picker,'summary','')
  const menu=box(picker,'endpoint-menu')
  const code=v=>v.sshCountry||v.country||''
  const country=k=>/^[A-Z]{2}$/.test(k)?countryNames.of(k):t('Unknown country','کشور نامشخص')
  const groups=new Map()
  for(const option of el.options){
   const id=option.value,v=s.servers[id]
   const k=code(v)
   if(!groups.has(k))groups.set(k,[])
   groups.get(k).push(id)
  }
  function render(row,id){
   const v=s.servers[id]
   row.replaceChildren()
   if(!v)return
   flag(row,code(v))
   add(row,'bdi',serverName(v))
   add(row,'small',v.address).dir='ltr'
  }
  for(const [k,ids] of [...groups].sort(([a],[b])=>Number(!a)-Number(!b)||country(a).localeCompare(country(b),fa?'fa':'en'))){
   add(menu,'strong',country(k))
   for(const id of ids){
    const button=action(menu,'',()=>{
     el.value=id
     el.dispatchEvent(new Event('change'))
     picker.open=false
     summary.focus()
    })
    render(button,id)
   }
  }
  picker.ontoggle=()=>{
   if(!picker.open)return
   const dialog=wrapper.closest('dialog')
   for(const other of dialog.querySelectorAll('.endpoint-picker details[open]'))if(other!==picker)other.open=false
   const close=e=>{if(!wrapper.contains(e.target))picker.open=false}
   dialog.addEventListener('pointerdown',close)
   picker.addEventListener('toggle',()=>dialog.removeEventListener('pointerdown',close),{once:true})
  }
  picker.onkeydown=e=>{
   if(e.key==='Escape'&&picker.open){e.preventDefault();picker.open=false;summary.focus()}
  }
  el.addEventListener('change',()=>render(summary,el.value))
  render(summary,el.value)
 }
 const endpoints=Object.fromEntries(entries(s.servers).map(([id,v])=>[id,serverName(v)+' · '+v.address]))
 function tunnelEnds(v={}){
  const country=id=>(s.servers[id].sshCountry||s.servers[id].country||'').toUpperCase()
  const iran=keys(endpoints).filter(id=>country(id)==='IR')
  const abroad=keys(endpoints).filter(id=>country(id)!=='IR'&&/^[A-Z]{2}$/.test(country(id)))
  // Keep old profiles editable and allow local pairs if a region is absent.
  if(!iran.length||!abroad.length)return [endpoints,endpoints]
  const subset=(ids,current)=>Object.fromEntries([...new Set([...ids,current])].filter(id=>Object.hasOwn(endpoints,id)).map(id=>[id,endpoints[id]]))
  return [subset(iran,v.source),subset(abroad,v.destination)]
 }
 const source=t('Source','مبدأ'),destination=t('Destination','مقصد'),kind=t('Type','نوع')
 const forwarding=v=>v.portForward||(v.forward&&v.target&&v.forward!==v.target?v.forward+'='+v.target:String(v.forward||8080))
 const port=t('Tunnel port','پورت تونل'),forward=t('Port Forward','Port Forward · انتقال پورت'),lastError=t('Last error','آخرین خطا')
 function usesPreset(v){
  if(v.transport!=='tun')return true
  return v.kind==='Backpack'?['xdi','sni','masque','gre','ip6gre'].includes(v.ipxProfile):!['gre','ipip'].includes(v.ipxProfile)
 }
 function performanceCards(parent,value,compare=false){
  const presets=box(parent,'performance-cards')
  const options=[['balance','Balance',t('Light load','کم‌مصرف')],['turbo','Turbo',t('Recommended','پیشنهادی')],['aggressive','Aggressive',t('More resources','مصرف بیشتر')],['auto',t('Engine default','پیش‌فرض موتور'),t('Automatic','خودکار')]]
  if(compare)options.unshift(['compare','Auto',t('Compare all three','مقایسهٔ هر سه')])
  for(const [key,title,description] of options){
   const label=add(presets,'label','')
   Object.assign(add(label,'input',''),{type:'radio',name:'performance',value:key,checked:key===value})
   add(label,'strong',title)
   add(label,'small',description)
  }
  add(parent,'p',t('Backpack tunes connections, buffers or queues by protocol. AWG and kernel tunnels keep their defaults. Backhaul tunes TCP/WSS chunks, mux buffers, QUIC windows and TUN queues. Higher settings can use more memory without improving speed.','Backpack بسته به پروتکل، اتصال‌ها، بافرها یا صف‌ها را تنظیم می‌کند. AWG و تونل‌های کرنلی با پیش‌فرض خود اجرا می‌شوند. در Backhaul اندازهٔ بلوک TCP/WSS، بافرهای Mux، پنجره‌های QUIC و صف TUN تنظیم می‌شوند. مصرف بیشتر لزوماً سرعت را افزایش نمی‌دهد.'))
  return options
 }
 function profile(id='',v={},fromResult=false){
  if(count(endpoints)<2){notify(messages.endpoints,'failure');return}
  const family=v.kind==='Backpack'?'Backpack':'Lightnet'
  const legacy=id&&!v.managed
  const initial=legacy?'':(v.transport||'tcp')
  const choices={...catalog[family].modes}
  if(legacy)choices['']=t('Select a replacement','انتقال جدید انتخاب کنید')
  const [sources,destinations]=tunnelEnds(v)
  const f=form('tunnel',id?t('Edit tunnel','ویرایش تونل'):pages.tunnels,{
   source:[source,v.source,sources],destination:[destination,v.destination||keys(destinations)[sources===destinations?1:0],destinations],
   name:[t('Tunnel name (optional)','نام تونل (اختیاری)'),id?v.name||'':'','text',true],
   kind:[kind,family,families],
   transport:[transport,initial,choices],
   tunLocal:[t('Source TUN IPv4','آدرس داخلی TUN مبدأ'),v.tunLocal||'10.77.1.1'],
   tunRemote:[t('Destination TUN IPv4','آدرس داخلی TUN مقصد'),v.tunRemote||'10.77.1.2'],
   mtu:['MTU',v.mtu||1400,'number'],
   ipxProfile:['IPX',v.ipxProfile||keys(catalog[family].ipx)[0],catalog[family].ipx],
   port:[port,v.port||51820,'number'],
   visionDomain:[t('Your HTTPS domain','دامنه HTTPS متعلق به شما'),v.visionDomain||'','text',true],
   portForward:[forward,forwarding(v)]
  },{id,save:true},data=>({...data,performance:kernel?'auto':data.performance,apply:canApply()}),syncAfterChange)
  f.ensureEngines=data=>ensureEngines(s,data,[data])
  const restarting=!!id&&v.status!=='stopped'
  function unverifiedHosts(){
   return ['source','destination'].map(k=>s.servers[f.elements[k].value]).filter(host=>(!host?.sshChecked&&!host?.agentTunnelReady)||host.sample)
  }
  function canApply(){
   return restarting||s.sshEnabled&&!unverifiedHosts().length
  }
  const submit=f.querySelector('.window-actions .primary')
  const activation=add(f,'small','')
  f.querySelector('.window-actions').before(activation)
  endpointPicker(f.elements.source,source)
  endpointPicker(f.elements.destination,destination)
  const ports=f.elements.portForward
  ports.dir='ltr'
  ports.placeholder='8080,8081,9000=9010,9100-9110'
  add(ports.parentElement,'small',t('Source = destination · Up to 256 ports (1024–65535)','مبدأ = مقصد · حداکثر ۲۵۶ پورت (۱۰۲۴ تا ۶۵۵۳۵)'))
  add(ports.parentElement,'small',ports.placeholder).dir='ltr'
  const bindHint=add(ports.parentElement,'small','')
  bindHint.className='warn'
  const protocol=f.elements.kind,method=f.elements.transport
  // Preserve the exact mode of an existing profile or a selected test result.
  const originalDir=v.direction||(initial==='tun'||initial==='pck-direct'?'direct':id?catalog[family].directions[0]:'reverse')
  const cards=directionCards(f,originalDir,()=>filterModes())
  const dir=f.elements.direction
  const route=add(f,'small','')
  const hint=add(f,'small','')
  const footer=f.querySelector('.window-actions')
  f.classList.add('tunnel-wizard')
  const progress=box(f,'wizard-progress')
  const titles=[t('Servers','سرورها'),t('Tunnel','تونل'),t('Performance','عملکرد'),t('Review','بررسی')]
  const steps=titles.map((title,i)=>{
   const item=id?action(progress,title,()=>showStep(i)):add(progress,'span',title)
   if(id)item.setAttribute('aria-label',title)
   item.dataset.step=fmt(i+1)
   return box(f,'wizard-step')
  })
  const field=k=>f.elements[k].parentElement
  box(steps[0],'endpoint-pair').append(field('source'),field('destination'))
  steps[0].append(cards,route)
  steps[1].classList.add('protocol-step')
  field('kind').hidden=true
  const previousModes=new Map()
  engineSwitch(steps[1],protocol.value,key=>{
   previousModes.set(protocol.value,[method.value,f.elements.ipxProfile.value])
   protocol.value=key
   protocol.dispatchEvent(new Event('input',{bubbles:true}))
   protocol.onchange()
  })
  const modes=box(steps[1],'wizard-modes')
  modes.append(field('kind'),field('ipxProfile'),field('transport'))
  const transports=box(steps[1],'transport-options')
  transports.setAttribute('role','group')
  transports.setAttribute('aria-label',transport)
  for(const key of ['port','portForward']){
   const input=f.elements[key]
   const random=action(input.parentElement,t('Random','تصادفی'),()=>{
    input.value=String(1024+Math.floor(Math.random()*64512))
    input.dispatchEvent(new Event('input',{bubbles:true}))
   })
   random.className='random-port'
   input.before(random)
  }
  steps[1].append(field('name'),field('port'),field('portForward'),field('visionDomain'),field('tunLocal'),field('tunRemote'),field('mtu'),hint)
  if(legacy)add(steps[1],'small',mode(v)+' · '+t('Choose a supported replacement.','یک روش جایگزین انتخاب کنید.'))
  const options=performanceCards(steps[2],v.performance||(id?'auto':'turbo'))
  const summary=box(steps[3],'wizard-review')
  steps[3].append(activation)
  footer.before(progress,...steps)
  const back=action(footer,t('Back','بازگشت'),()=>{
   if(!fromResult)return showStep(step-1)
   fromResult=false
   steps[3].querySelector('.tun-review-note')?.remove()
   field('visionDomain').before(field('portForward'))
   progress.hidden=false
   back.textContent=t('Back','بازگشت')
   showStep(0)
  })
  back.className='wizard-back'
  const next=action(footer,t('Continue','ادامه'),advance)
  next.className='wizard-next primary'
  footer.append(back,next,submit)
  let step=0,kernel=false
  const warning=box(f,'port-conflicts')
  warning.hidden=true
  warning.setAttribute('role','status')
  let portTimer,portRequest
  function checkPorts(){
   clearTimeout(portTimer)
   portRequest?.abort()
   warning.hidden=true
   if(step!==1&&step!==3)return
   steps[step].prepend(warning)
   portTimer=setTimeout(async()=>{
    if(!modal.open||!f.isConnected)return
    const data=Object.fromEntries(new FormData(f))
    data.id=id
    data.port=Number(data.port)
    data.mtu=Number(data.mtu)
    const request=portRequest=new AbortController()
    const result=await api('tunnelPorts',data,false,true,request.signal)
    if(result&&request===portRequest&&f.isConnected)showPortConflicts(warning,result.conflicts)
   },220)
  }
  f.addEventListener('input',checkPorts)
  f.addEventListener('change',checkPorts)
  const showStep=index=>{
   step=index===2&&kernel?(step===3?1:3):index
   steps.forEach((section,i)=>{
    section.hidden=i!==step
    progress.children[i].setAttribute('aria-current',step===i?'step':'false')
    progress.children[i].hidden=i===2&&kernel
   })
   back.hidden=!step
   next.hidden=step===3
   submit.hidden=step!==3
   if(step===3){
    summary.replaceChildren()
    const rows=[[source,endpoints[f.elements.source.value]],[destination,endpoints[f.elements.destination.value]],
      [directionLabel,directionNames[dir.value]],[transport,mode({kind:protocol.value,transport:method.value,ipxProfile:f.elements.ipxProfile.value})]]
    for(const k of ['name','port','portForward','visionDomain','tunLocal','tunRemote','mtu']){
     if(!field(k).hidden&&f.elements[k].value)rows.push([field(k).firstChild.textContent,f.elements[k].value])
    }
    if(!kernel)rows.push([titles[2],options.find(o=>o[0]===f.elements.performance.value)[1]])
    for(const [key,val] of rows){add(summary,'span',key);add(summary,'bdi',val)}
   }
   checkPorts()
   modal.scrollTop=0
   steps[step].tabIndex=-1
   steps[step].focus({preventScroll:true})
  }
  function validStep(index){
   if(index===0&&f.elements.source.value===f.elements.destination.value){
    showStep(0)
    notify(messages.endpoints,'failure')
    return false
   }
   for(const el of steps[index].querySelectorAll('input,select')){
    if(!el.parentElement.hidden&&!el.validity.valid){
     showStep(index)
     el.reportValidity()
     return false
    }
   }
   return true
  }
  function advance(){
   if(!validStep(step))return
   if(step<3)showStep(step+1)
  }
  f.noValidate=true
  f.elements.name.maxLength=64
  Object.assign(f.elements.port,{min:1024,max:65535})
  const commitProfile=f.onsubmit
  f.onsubmit=e=>{
   e.preventDefault()
   if(step<3)return advance()
   for(let i=0;i<steps.length;i++)if(!(kernel&&i===2)&&!validStep(i))return
   commitProfile(e)
  }
  function filterModes(preferred=method.value){
   const direct=dir.value==='direct'
   const allowed=entries(catalog[protocol.value].modes).filter(([key])=>
    ['tun','pck-direct'].includes(key)===direct||
    (v.transport&&protocol.value===family&&key===initial&&dir.value===originalDir))
   method.replaceChildren(...allowed.map(([key,label])=>new Option(label,key)))
   transports.replaceChildren()
   for(const [key,label] of allowed){
    const button=action(transports,label,()=>{
     method.value=key
     method.dispatchEvent(new Event('input',{bubbles:true}))
     method.onchange()
    })
    button.dataset.transport=key
   }
   if(allowed.some(([key])=>key===preferred))method.value=preferred
   else if(direct)method.value='tun'
   method.onchange()
  }
  protocol.onchange=()=>{
   f.elements.ipxProfile.replaceChildren(...entries(catalog[protocol.value].ipx).map(([key,label])=>new Option(label,key)))
   const [preferred,ipx]=previousModes.get(protocol.value)||[]
   if(ipx)f.elements.ipxProfile.value=ipx
   filterModes(preferred)
  }
  f.elements.source.onchange=f.elements.destination.onchange=method.onchange=f.elements.ipxProfile.onchange=()=>{
   for(const button of transports.children)button.setAttribute('aria-pressed',String(button.dataset.transport===method.value))
   const backpack=protocol.value==='Backpack',tun=method.value==='tun'
   const ipxMode=tun?f.elements.ipxProfile.value:''
   const direct=backpack&&tun, raw=backpack&&catalog.Backpack.activeOnly.includes(method.value)
   const native=direct?['gre','ip6gre','xgre','ipip','sit'].includes(ipxMode):['gre','ipip'].includes(ipxMode)
   if(backpack)dir.value=direct||method.value==='pck-direct'?'direct':'reverse'
   if(direct){
    if(f.elements.mtu.value==='1400')f.elements.mtu.value='1360'
    for(const [name,n] of [['tunLocal',1],['tunRemote',2]]){
     const input=f.elements[name],v4='10.77.1.'+n,v6='fd77::'+n
     if(ipxMode==='sit'&&input.value===v4)input.value=v6
     if(ipxMode!=='sit'&&input.value===v6)input.value=v4
    }
   }
   for(const name of ['tunLocal','tunRemote']){
    const el=f.elements[name]
    el.parentElement.firstChild.textContent=(name==='tunLocal'?source:destination)+' · '+(ipxMode==='sit'?'IPv6':'IPv4')
   }
   kernel=!usesPreset({kind:protocol.value,transport:method.value,ipxProfile:ipxMode})
   progress.children[2].hidden=kernel
   f.elements.mtu.min=direct?1280:576
   f.elements.mtu.max=direct?1380:kernel?1476:1500
   submit.textContent=restarting?t('Save and restart','ذخیره و راه‌اندازی مجدد'):canApply()?t('Save and start','ذخیره و شروع'):save
   activation.textContent=canApply()?'':t('Profile only. Enable Agent tunnel access or verify SSH on both servers to start automatically.','فقط پروفایل ذخیره می‌شود. در هر دو سمت مجوز تونل Agent یا SSH تأییدشده لازم است.')
   activation.hidden=canApply()
   if(!activation.hidden&&s.sshEnabled){
    for(const host of unverifiedHosts()){
     if(host)activation.textContent+=' · '+[host.label||host.name,host.address].filter(Boolean).join(' ')
    }
   }
   bindHint.textContent=t('Start and Restart expose these ports on the public source IP. Restrict access as needed.','پس از شروع یا راه‌اندازی مجدد تونل، این پورت‌ها روی IP عمومی مبدأ در دسترس خواهند بود. در صورت نیاز دسترسی را محدود کنید.')+' · '+(s.servers[f.elements.source.value]?.address||'')
   route.textContent=native?'':directionText(dir.value,f.elements.source.value,f.elements.destination.value)
   for(const [k,visible] of entries({visionDomain:backpack&&(method.value==='vision'||ipxMode==='sni'),port:!native,transport:false,portForward:!tun,tunLocal:tun,tunRemote:tun,mtu:tun,ipxProfile:tun})){
    const el=f.elements[k]
    el.parentElement.hidden=!visible
    el.required=visible
   }
   checkPorts()
   const udp=(direct&&!['xdi','sni'].includes(ipxMode))||['quic','udp','kcp'].includes(method.value)||ipxMode==='udp'
   f.elements.port.parentElement.firstChild.textContent=port+' · '+(dir.value==='reverse'?source:destination)+' · '+(ipxMode==='xdi'||method.value==='xdi'?'ICMP':udp?'UDP':'TCP')
   const version='Backpack '+catalog.Backpack.version+' · '
   hint.textContent=direct?version+(['awg','masque','sni','xdi'].includes(ipxMode)?t('Encrypted point-to-point link.','ارتباط نقطه‌به‌نقطه رمزنگاری‌شده.'):t('Unencrypted. Protected networks only.','بدون رمزنگاری، فقط برای شبکه محافظت‌شده.'))+
     t(' Creates a private host route. MTU 1280–1380. Test after starting.',' مسیر خصوصی تک‌میزبان ایجاد می‌شود. MTU بین ۱۲۸۰ و ۱۳۸۰. تست پس از شروع.')+
     (['xdi','sni'].includes(ipxMode)?t(' Needs raw network access. SNI may manage firewall rules.',' به دسترسی ویژهٔ شبکه نیاز دارد. SNI ممکن است قوانین فایروال را مدیریت کند.'):'')+
     (ipxMode==='sit'?t(' Use private IPv6 addresses.',' از آدرس‌های خصوصی IPv6 استفاده کنید.'):ipxMode==='ip6gre'?t(' Both servers need public IPv6.',' هر دو سرور به IPv6 عمومی نیاز دارند.'):''):
    raw?version+t('Requires privileged networking. PCK manages its own firewall rules. Test after starting with an unused first target port.','نیازمند مجوز ویژهٔ شبکه است. PCK قوانین فایروال خودش را مدیریت می‌کند. پس از شروع، با پورت مقصد اول آزاد تست کنید.'):
    backpack?version+t('Start installs or updates both endpoints. Restrict the listener to the peer.','هنگام شروع، موتور روی دو سرور نصب یا به‌روز می‌شود. دسترسی را به سرور مقابل محدود کنید.')+
     (method.value==='udp'?t(' UDP forwards only.',' فقط انتقال UDP.'):'')+
     (['tcp','tcpmux','ws','wsmux','udp'].includes(method.value)?t(' Payload may be unencrypted.',' ممکن است داده‌ها رمزنگاری نشوند.'):''):
    native?(ipxMode==='gre'?'GRE (47)':'IPIP (4)')+t(' · No encryption or authentication. Protected networks only. Requires kernel support, Agent or verified root SSH and an unused peer /32. MTU up to 1476. No firewall changes.',' · بدون رمزنگاری و احراز هویت، فقط شبکه محافظت‌شده. نیازمند پشتیبانی کرنل، دسترسی root در هر دو سمت و آدرس آزاد /32 است. حداکثر MTU برابر ۱۴۷۶ است. فایروال تغییر نمی‌کند.'):
    tun?(ipxMode==='udp'?'QUIC / UDP · mTLS · ':'TCP · mTLS · ')+t('Point-to-point IPv4 only. Creates a TUN device and a route to the private peer /32. Use unused private addresses. No IP forwarding or default route change.','فقط ارتباط IPv4 نقطه‌به‌نقطه. رابط TUN و مسیر /32 به طرف مقابل ایجاد می‌شود. از آدرس خصوصی آزاد استفاده کنید. مسیر پیش‌فرض و IP forwarding تغییر نمی‌کند.'):
    (udp?'QUIC · ':'TCP · ')+t('Mutual TLS. Requires Agent or verified root SSH and access to the indicated port from the peer. The destination service stays local. No firewall changes.','TLS دوطرفه. مجوز تونل Agent یا SSH روت تأییدشده و دسترسی از سمت مقابل به پورت مشخص‌شده لازم است. سرویس مقصد محلی باقی می‌ماند. فایروال تغییر نمی‌کند.')
  }
  filterModes(initial)
  if(fromResult){
   f.querySelector('h2').textContent=t('Create tunnel from test','ساخت تونل از نتیجهٔ تست')
   progress.hidden=true
   back.textContent=t('Edit settings','ویرایش تنظیمات')
   if(!field('portForward').hidden){
    ports.value=''
    ports.pattern='.*\\S.*'
    summary.after(field('portForward'))
   }else{
    const note=add(steps[3],'small',t('TUN uses private addresses without port forwarding. Check that the addresses are available.','TUN به انتقال پورت نیاز ندارد. آزاد بودن آدرس‌های داخلی را بررسی کنید.'))
    note.className='tun-review-note'
    summary.after(note)
   }
   showStep(3)
   if(!field('portForward').hidden)ports.focus()
  }else showStep(0)
 }
 function compare(){
  if(latestTest?.running||latestTest?.unread)return resumeTest()
  if(count(endpoints)<2){notify(messages.endpoints,'failure');return}
  const modal=testWindow()
  function createFromTest(options,fromResult=false){
   modal.close()
   modal.remove()
   profile('',options,fromResult)
  }
  add(modal,'h2',t('Test tunnels','تست تونل‌ها'))
  modal.classList.add('tunnel-wizard')
  const progressBar=box(modal,'wizard-progress')
  const steps=[t('Servers','سرورها'),t('Tunnels','تونل‌ها'),t('Performance','عملکرد'),t('Results','نتایج')].map((title,i)=>{
   add(progressBar,'span',title).dataset.step=fmt(i+1)
   return box(modal,'wizard-step')
  })
  const [servers,selection,performanceStep,output]=steps
  selection.classList.add('protocol-step')
  const [sources,destinations]=tunnelEnds()
  const from=select(add(servers,'label',source),sources)
  const to=select(add(servers,'label',destination),destinations)
  if(sources===destinations)to.selectedIndex=1
  endpointPicker(from,source)
  endpointPicker(to,destination)
  box(servers,'endpoint-pair').append(from.parentElement,to.parentElement)
  let directionChoice='reverse'
  const cards=directionCards(selection,directionChoice,key=>{
   directionChoice=key
   rebuildChoices()
   filterPaths()
  })
  const quick=box(servers,'quick-paths')
  const targetLabel=add(quick,'strong','')
  const pathBar=box(quick,'path-switch')
  const addresses={}
  let pathMode='4',revision=0,quickRun=false
  for(const [key,title] of [['both',t('Both, sequentially','هر دو به‌ترتیب')],['4','IPv4'],['6','IPv6'],['one',t('One address','یک آدرس')]]){
   const button=action(pathBar,title,()=>{pathMode=key;syncPaths()})
   button.dataset.path=key
  }
  for(const key of ['4','6','one']){
   const label=add(quick,'label',key==='one'?t("This server’s address","آدرس این سرور"):'IPv'+key)
   const input=addresses[key]=add(label,'input','')
   Object.assign(input,{dir:'ltr',placeholder:key==='one'?'IPv4 / IPv6':t('Automatic','خودکار'),maxLength:45})
   input.dataset.address=key
   input.oninput=()=>{input.dataset.manual='yes';input.setCustomValidity('')}
  }
  const quickInfo=add(quick,'small','')
  const pathVersions=()=>pathMode==='both'?[4,6]:[pathMode==='one'?(addresses.one.value.includes(':')?6:4):Number(pathMode)]
  const addressFor=version=>addresses[pathMode==='one'?'one':version].value.trim()
  const ipv6Modes=new Set(['backpack:tun/ip6gre',...['tcp','tcpmux','ws','wsmux','quic','udp','kcp'].map(k=>'backpack:'+k)])
  const supports=(key,version)=>version===6?ipv6Modes.has(key):key!=='backpack:tun/ip6gre'
  function syncPaths(){
   for(const el of pathBar.children)el.setAttribute('aria-pressed',String(el.dataset.path===pathMode))
   for(const [key,input] of entries(addresses))input.parentElement.hidden=key!==pathMode&&!(pathMode==='both'&&key!=='one')
   targetLabel.textContent=t('IP paths to test','مسیرهای IP برای تست')
   if(pathMode==='one'&&!addresses.one.dataset.manual)addresses.one.value=addresses[4].value||addresses[6].value
   quickInfo.textContent=t('Use a public address of the source server. All compatible temporary Reverse and Direct modes run sequentially. Default port 46123.','آدرس عمومی سرور مبدأ را انتخاب کنید. همهٔ حالت‌های موقت سازگار Reverse و Direct به‌ترتیب تست می‌شوند. پورت پیش‌فرض ۴۶۱۲۳ است.')
  }
  function detectPaths(){
   const token=++revision
   for(const input of Object.values(addresses)){input.value='';delete input.dataset.manual;input.setCustomValidity('')}
   const host=s.servers[from.value]
   if(host?.address&&/^[\d.]+$|^[a-f\d:]*:[a-f\d:]+$/i.test(host.address))addresses[host.address.includes(':')?6:4].value=host.address
   syncPaths()
   if(from.value===to.value||!s.sshEnabled||![from,to].every(el=>s.servers[el.value]?.sshChecked))return
   api('pathTest',{source:from.value,destination:to.value,direction:'reverse',discover:true},false,true).then(found=>{
    if(token!==revision||!found||step!==0)return
    for(const key of [4,6])if(!addresses[key].dataset.manual&&found[key])addresses[key].value=found[key]
    syncPaths()
   })
  }
  function validPaths(){
   if(from.value===to.value){notify(messages.endpoints,'failure');return false}
   for(const version of pathVersions()){
    const input=addresses[pathMode==='one'?'one':version],ip=input.value.trim()
    const valid=!ip?pathMode!=='one':version===4?ip.split('.').length===4&&ip.split('.').every(n=>/^\d{1,3}$/.test(n)&&Number(n)<=255):ip.includes(':')&&/^[a-f\d:]+$/i.test(ip)
    input.setCustomValidity(valid?'':messages.testAddress)
    if(!input.reportValidity())return false
   }
   return true
  }
  const testPort=add(add(selection,'label',t('Connection port (optional)','پورت اتصال (اختیاری)')),'input','')
  Object.assign(testPort,{name:'testPort',type:'number',min:1024,max:65535,step:1,placeholder:'46123',dir:'ltr'})
  const notice=add(selection,'small','')
  const presetBox=box(performanceStep,'test-presets')
  const options=performanceCards(presetBox,'turbo',true)
  const autoHint=add(presetBox,'small',t('Auto runs each supported protocol three times. Score: 60% speed, 40% tunnel RTT. Fixed and active tunnels run once.','Auto هر پروتکل قابل تنظیم را سه بار تست می‌کند. امتیاز از ۶۰٪ سرعت و ۴۰٪ تأخیر تونل محاسبه می‌شود. حالت‌های ثابت و تونل‌های فعال یک بار تست می‌شوند.'))
  autoHint.hidden=true
  presetBox.addEventListener('change',()=>autoHint.hidden=chosen()!=='compare')
  quick.append(presetBox)
  const chosen=()=>presetBox.querySelector(':checked').value
  const fixed=box(performanceStep,'fixed-profiles')
  const overview=add(output,'strong','')
  const domain=add(add(selection,'label',t('Your HTTPS domain for Vision','دامنه HTTPS متعلق به شما برای Vision')),'input','')
  domain.dir='ltr'
  domain.parentElement.hidden=true
  const choices=box(selection,'choices'),error=box(output,'error'),results=box(output,'results')
  const available=root=>[...root.querySelectorAll('input[type=checkbox]:enabled')]
  function selectionBar(root){
   const bar=box(root,'test-selection')
   action(bar,'',()=>{
    const inputs=available(root),next=inputs.some(el=>!el.checked)
    for(const input of inputs)input.checked=next
    syncSelection()
   })
   add(bar,'small','')
  }
  function enginePanel(key,title){
   const panel=box(choices,'test-section engine-panel')
   panel.dataset.panel=key
   panel.hidden=key!=='Lightnet'
   panel.setAttribute('aria-label',title)
   const body=box(panel,'test-body')
   selectionBar(body)
   return body
  }
  function section(title){
   const details=add(choices,'details','')
   details.className='test-section'
   const summary=add(details,'summary',title)
   add(summary,'small','')
   const body=box(details,'test-body')
   selectionBar(body)
   return body
  }
  function syncSelection(){
   testPort.parentElement.hidden=!choices.querySelector('input[data-trial]')
   domain.parentElement.hidden=!choices.querySelector('input[value="backpack:vision"]:checked,input[value="backpack:tun/sni"]:checked')
   for(const bar of choices.querySelectorAll('.test-selection')){
    const inputs=available(bar.parentElement),n=inputs.filter(el=>el.checked).length
    bar.hidden=!inputs.length
    const clear=n===inputs.length
    bar.querySelector('button').textContent=clear?t('Clear this group','لغو انتخاب این گروه'):t('Select this group','انتخاب این گروه')
    const count=n+' / '+inputs.length
    bar.querySelector('small').textContent=count
    const panel=bar.closest('.engine-panel')
    if(panel)choices.querySelector('[data-engine="'+panel.dataset.panel+'"] small').textContent=fmt(n)
    const badge=bar.closest('details')?.querySelector('summary small')
    if(badge)badge.textContent=inputs.length?count:''
   }
  }
  choices.onchange=syncSelection
  results.setAttribute('aria-live','polite')
  function askDomain(){
   return new Promise(resolve=>{
    const prompt=add(document.body,'dialog','')
    prompt.className='vision-prompt'
    add(prompt,'h2',t('HTTPS domain for Vision','دامنهٔ HTTPS برای Vision'))
    add(prompt,'p',t('Enter your domain for Vision and SNI, or skip both tests.','دامنهٔ خودتان را برای Vision و SNI وارد کنید یا از هر دو تست رد شوید.'))
    const input=add(add(prompt,'label',t('Domain','دامنه')),'input','')
    Object.assign(input,{dir:'ltr',placeholder:'example.com',required:true,maxLength:253})
    let result=null
    const confirm=action(prompt,t('Confirm','تأیید'),()=>{
     const value=input.value.trim().toLowerCase()
     input.setCustomValidity(/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(value)?'':messages.visionDomain)
     if(!input.reportValidity())return
     result=value
     prompt.close()
    })
    confirm.className='primary'
    input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();confirm.click()}}
    dialogFooter(prompt,[action(prompt,t('Skip','رد شدن'),()=>{result='';prompt.close()}),confirm])
    prompt.onclose=()=>{prompt.remove();resolve(result)}
    openWindow(prompt)
    input.focus()
   })
  }
  const run=action(modal,t('Run selected tests','اجرای تست‌های انتخابی'),async()=>{
   if(step===0){quickRun=true;revision++}
   if(quickRun&&!validPaths())return
   const needsDomain=key=>['backpack:vision','backpack:tun/sni'].includes(key)
   const versions=pathVersions()
   const httpsDomain=quickRun&&versions.includes(4)?await askDomain():quickRun?'':domain.value.trim()
   if(httpsDomain===null)return
   const selected=quickRun?[...trials.keys()].filter(key=>httpsDomain||!needsDomain(key)).map(key=>({key,trial:true})):
    [...choices.querySelectorAll('input:checked')].map(el=>({key:el.value,trial:!!el.dataset.trial,label:el.parentElement.textContent}))
   const trialPreset=chosen()
   const comparing=trialPreset==='compare'&&!presetBox.hidden
   const queue=[]
   for(const version of versions){
    for(const direction of quickRun?['reverse','direct']:[directionChoice]){
     for(const item of selected){
      if(item.trial){
       const direct=trials.get(item.key).transport==='tun'
       if(direct!==(direction==='direct')||!supports(item.key,version))continue
      }else if(version!==versions[0])continue
      const presets=!item.trial?[undefined]:!usesPreset(trials.get(item.key))?['auto']:
       comparing?['balance','turbo','aggressive']:[trialPreset]
      for(const preset of presets)queue.push({...item,preset,direction:item.trial?direction:undefined,version:item.trial?version:null})
     }
    }
   }
   if(!queue.length){notify(messages.testsOff,'failure');return}
   const pair={source:from.value,destination:to.value}
   const needed=queue.map(item=>item.trial?trials.get(item.key):s.tunnels[item.key])
   if(!await ensureEngines(s,pair,needed)||!modal.open)return
   overview.textContent=(quickRun?'Reverse + Direct':directionNames[directionChoice])+' · '+fmt(queue.length)+(presetBox.hidden?'':' · '+options.find(o=>o[0]===trialPreset)[1])
   showStep(3)
   back.hidden=true
   if(!quickRun&&!presetBox.hidden&&testPort.value)pair.testPort=testPort.valueAsNumber
   error.hidden=true
   results.replaceChildren()
   const progress=add(results,'p',t('Measuring ping…','در حال اندازه‌گیری پینگ…'))
   const controls=[from,to,testPort,domain,run,...cards.querySelectorAll("input"),...choices.querySelectorAll("button"),...choices.querySelectorAll('input:not(:disabled)')]
   const pickers=modal.querySelectorAll('.endpoint-picker details')
   pickers.forEach(el=>{el.open=false;el.inert=true})
   controls.forEach(el=>el.disabled=true)
   const session=testSession(footer)
   session.progress(progress.textContent)
   try{
    const ranked=[],failed=[]
    const current=add(results,'p',''),board=box(results,'ranking')
    const paths=new Map()
    progress.textContent=''
    for(const [index,{key,trial,label,direction,version,preset}] of queue.entries()){
     const pathKey=version+'-'+direction
     const path=version?{pathVersion:version,sourceAddress:addressFor(version),direction}:{}
     if(!paths.has(pathKey)){
      const message=add(progress,'span',(version?'IPv'+version:'ICMP')+' · '+t('Measuring ping…','در حال اندازه‌گیری پینگ…'))
      const reply=await session.measure({...pair,...path})
      if(session.stopping){message.textContent=labels.stopped;return}
      paths.set(pathKey,reply)
      const pathLabel=[version?'IPv'+version+' · '+directionNames[direction]:'ICMP',reply?.address||(version?addressFor(version):'')].filter(Boolean).join(' · ')
      const status=reply?(reply.ping!=null?reply.ping+' ms':t('Ping unavailable','پینگ در دسترس نیست')):error.textContent
      message.textContent=pathLabel+' · '+status
      if(!reply){
       message.className='path-failure'
       error.hidden=true
       continue
      }
     }
     if(!paths.get(pathKey))continue
     if(version&&paths.get(pathKey).address)path.pathAddress=paths.get(pathKey).address
     const name=(version?'IPv'+version+' · ':'')+(trial?trials.get(key).name:label)+(direction?' · '+directionNames[direction]:'')+
      (trial?' · '+options.find(o=>o[0]===preset)[1]:'')
     current.textContent=t('Testing','در حال تست')+' · '+name
     session.progress(fmt(index+1)+' / '+fmt(queue.length)+' · '+name)
     error.hidden=true
     const result=await session.measure({...pair,...path,performance:preset,visionDomain:needsDomain(key)?httpsDomain:undefined,[trial?'trial':'id']:key})
     if(session.stopping){current.textContent=session.failed?error.textContent:labels.stopped;return}
     if(result)ranked.push({...result,name,preset,direction,version,address:path.pathAddress,trial:trial?key:''})
     else{
      const noResponse=error.textContent===messages.noPath&&trial
      const hint=noResponse?t('No verified response. Check the source port and peer access.','پاسخ معتبر دریافت نشد. پورت مبدأ و دسترسی سرور مقابل را بررسی کنید.'):error.textContent
      failed.push(['—',name,hint||t('Failed','ناموفق'),'—',''])
     }
     if(comparing&&ranked.length){
      // ICMP measures the underlying path. RTT measures this tunnel and preset.
      const peak=Math.max(Number.EPSILON,...ranked.map(r=>r.mbps))
      const fastest=Math.min(...ranked.map(r=>r.ms))
      for(const r of ranked)r.score=60*r.mbps/peak+40*(1+fastest)/(1+r.ms)
     }
     ranked.sort((a,b)=>(comparing?b.score-a.score:0)||b.mbps-a.mbps||a.ms-b.ms)
     board.replaceChildren()
     table(board,['#',kind,t('Download','دانلود'),'RTT',''],[
      ...ranked.map((r,i)=>[i+1,comparing?r.name+' · '+t('Score','امتیاز')+' '+r.score.toFixed(1)+'/100':r.name,r.mbps+' Mbps',r.ms+' ms'+(r.ping!=null?' · ICMP '+r.ping+' ms':''),cell=>{
       const listener=s.servers[r.direction==='reverse'?from.value:to.value]
       if((r.address&&r.address!==listener.address)||(r.version===6&&r.trial!=='backpack:tun/ip6gre')){
        add(cell,'small',t('Test address only','فقط آدرس تست'))
        return
       }
       if(trials.has(r.trial))action(cell,t('Create tunnel','ساخت تونل'),()=>{
        if(session.running)return
        createFromTest({...pair,...trials.get(r.trial),visionDomain:needsDomain(r.trial)?httpsDomain:'',performance:r.preset,direction:r.direction,port:pair.testPort||46123},true)
       })
      }]),...failed])
     board.querySelectorAll('button').forEach(button=>button.disabled=true)
     const stop=!result&&error.textContent===messages.cleanup
     error.hidden=true
     if(stop){current.textContent=messages.cleanup;return}
    }
    if(ranked.length)notify(t('Tunnel tests complete','آزمون تونل‌ها تمام شد'))
    current.textContent=ranked.length?t('Best measured','بهترین نتیجه')+' · '+ranked[0].name+' · '+ranked[0].mbps+' Mbps · '+ranked[0].ms+' ms':''
   }finally{session.finish();back.hidden=false;controls.forEach(el=>el.disabled=false);pickers.forEach(el=>el.inert=false)}
  })
  run.dataset.testRun='1'
  run.className='primary'
  const footer=dialogFooter(modal,[run,action(modal,t('Close','بستن'),()=>dismissWindow(modal))])
  footer.lastElementChild.className='hide-test'
  let step=0
  const back=action(footer,t('Back','بازگشت'),()=>showStep(quickRun?0:step-1))
  back.className='wizard-back'
  function filterPaths(){
    for(const el of choices.querySelectorAll('input[data-trial]')){
     const allowed=pathVersions().some(v=>supports(el.value,v))
     el.parentElement.hidden=!allowed
     el.disabled=!allowed||!s.trialsEnabled
     if(!allowed)el.checked=false
    }
    const onlyV6=!pathVersions().includes(4)
    const lightnet=choices.querySelector('[data-engine="Lightnet"]')
    if(onlyV6)choices.querySelector('[data-engine="Backpack"]').click()
    lightnet.disabled=onlyV6
    for(const el of choices.querySelectorAll('input[type=checkbox]:not([data-trial])')){
     const family=s.tunnels[el.value]?.ipxProfile==='ip6gre'?6:4
     const visible=pathVersions().includes(family)&&pathMode!=='one'
     el.parentElement.hidden=!visible
     if(!el.dataset.initial)el.dataset.initial=el.disabled?'disabled':'enabled'
     el.disabled=!visible||el.dataset.initial==='disabled'
     if(el.disabled)el.checked=false
    }
    for(const el of choices.querySelectorAll('.active-forward-options,details.test-section'))el.hidden=onlyV6||pathMode==='one'
    syncSelection()
  }
  const next=action(footer,t('Continue','ادامه'),()=>{
   if(!step){
    if(!validPaths())return
    quickRun=false
    filterPaths()
   }
   if(step===1){
    const selected=[...choices.querySelectorAll('input:checked')]
    if(!selected.length){notify(t('Select a tunnel to test.','یک تونل برای تست انتخاب کنید.'),'failure');return}
    presetBox.hidden=!selected.some(el=>el.dataset.trial)
    if(!presetBox.hidden&&!testPort.reportValidity())return
    if(!domain.parentElement.hidden&&!domain.value.trim()){notify(messages.visionDomain,'failure');domain.focus();return}
    fixed.replaceChildren()
    const active=selected.filter(el=>!el.dataset.trial)
    if(active.length){
     add(fixed,'p',t('Running tunnels retain their current settings.','تونل‌های فعال با تنظیمات فعلی خودشان تست می‌شوند.'))
     for(const el of active){
      const v=s.tunnels[el.value]
      const kernel=!usesPreset(v)
      add(fixed,'p',el.parentElement.textContent+' · '+(kernel?t('Engine default','پیش‌فرض موتور'):options.find(o=>o[0]===(v.performance||'auto'))?.[1]))
     }
    }
   }
   showStep(step+1)
  })
  next.className='primary wizard-next'
  footer.append(back,next,run)
  function showStep(index){
   step=index
   progressBar.hidden=step===0
   steps.forEach((section,i)=>{
    section.hidden=step!==i
    progressBar.children[i].setAttribute('aria-current',step===i?'step':'false')
   })
   if(!step){
    quick.append(presetBox)
    presetBox.hidden=false
    for(const el of choices.querySelectorAll('input[data-trial]'))el.disabled=!s.trialsEnabled
   }
   if(step===2)performanceStep.prepend(presetBox)
   back.hidden=!step
   next.hidden=step>=2
   next.textContent=step?t('Continue','ادامه'):t('Advanced','پیشرفته')
   next.classList.toggle('primary',!!step)
   run.hidden=step===1||(!step&&!s.trialsEnabled)
   run.textContent=!step||quickRun?t('Start test','شروع تست'):t('Run selected tests','اجرای تست‌های انتخابی')
   modal.scrollTop=0
  }
  from.onchange=to.onchange=()=>{detectPaths();rebuildChoices()}
  function rebuildChoices(){
   error.hidden=true
   results.replaceChildren()
   choices.replaceChildren()
   domain.parentElement.firstChild.textContent=directionChoice==='direct'?t('Your HTTPS domain for SNI','دامنهٔ HTTPS متعلق به شما برای SNI'):t('Your HTTPS domain for Vision','دامنه HTTPS متعلق به شما برای Vision')
   domain.parentElement.hidden=true
   run.disabled=from.value===to.value
   if(run.disabled){add(choices,'p',messages.endpoints);return}
   const engines=engineSwitch(choices,'Lightnet',key=>{
    for(const panel of choices.querySelectorAll('.engine-panel'))panel.hidden=panel.dataset.panel!==key
   })
   for(const button of engines.children)add(button,'small','')
   const direct=directionChoice==='direct'
   notice.textContent=direct?(s.trialsEnabled?t('Temporary TUNs require root SSH, systemd and iproute2. Port-based modes use the destination port. Raw protocols require existing network access. No profile is saved.','تست موقت TUN به SSH روت، systemd و iproute2 نیاز دارد. حالت‌های پورت‌دار از پورت مقصد استفاده می‌کنند. پروتکل‌های خام به دسترسی شبکهٔ موجود نیاز دارند. پروفایل ذخیره نمی‌شود.'):t('Temporary tests disabled.','تست موقت غیرفعال است.')):
    s.trialsEnabled?t('Temporary engines use the source port (default 46123) for the peer IP only. Rules are removed after testing. Verified engines stay cached.','پورت موقت مبدأ (پیش‌فرض ۴۶۱۲۳) فقط برای IP مقابل باز می‌شود. قوانین پس از تست حذف می‌شوند و موتورهای تأییدشده باقی می‌مانند.'):t('Temporary starts are disabled.','اجرای موقت غیرفعال است.')
   if(!direct){
    const sections={}
    for(const [kind,family] of entries(catalog)){
     const body=sections[kind]=enginePanel(kind,family.title)
     const supported=family.directions.includes(directionChoice)
     if(!supported)continue
     add(body,'p',family.title+' · '+directionText(directionChoice,from.value,to.value))
     add(body,'small',t('Temporary port on ','پورت موقت روی ')+endpoints[directionChoice==='reverse'?from.value:to.value])

     const group=box(body,'trial-options')
     for(const [value,item] of trials){
      if(item.kind!==kind||item.transport==='tun')continue
      const label=add(group,'label',item.name)
      const check=add(label,'input','')
      check.type='checkbox';check.dataset.trial='1';check.value=value;check.disabled=!supported||!s.trialsEnabled
     }
    }
    const bp=box(sections.Backpack,'active-forward-options')
    add(bp,'strong',t('Backpack · test active forwards','Backpack · تست فورواردهای فعال'))
    add(bp,'p',t('The first target port must be unused. No service is stopped.','اولین پورت مقصد باید آزاد باشد. هیچ سرویسی متوقف نمی‌شود.'))
    for(const transport of catalog.Backpack.activeOnly.filter(k=>k!=='pck-direct')){
     action(bp,'Backpack / '+catalog.Backpack.modes[transport]+' · '+t('Create','ساخت'),()=>createFromTest({kind:'Backpack',transport,source:from.value,destination:to.value}))
    }
    for(const [id,v] of entries(s.tunnels)){
     if(v.transport==='pck-direct'||v.kind!=='Backpack'||!catalog.Backpack.activeOnly.includes(v.transport)||v.status!=='running'||v.source!==from.value||v.destination!==to.value)continue
     const input=add(add(bp,'label',mode(v)+' · '+v.forward+' → '+v.target),'input','')
     input.type='checkbox';input.value=id
    }
    const existing=section(t('Existing localhost forwards','مسیرهای لوکال‌هاست موجود'))
    const paths=entries(s.tunnels).filter(([,v])=>v.source===from.value&&v.destination===to.value&&v.transport!=='tun'&&!v.managed&&v.forward&&['Backhaul','Backpack'].includes(v.kind))
    if(!paths.length)add(existing,'p',t('No existing profiles for this pair.','پروفایلی در این جهت نیست.'))
    for(const [id,v] of paths){
     const same=paths.filter(([,x])=>x.forward===v.forward).length>1
     const label=add(existing,'label',mode(v)+' · '+(v.forward||t('No TCP forward','بدون پورت انتقال TCP'))+(same&&v.forward?t(' · Assign distinct ports',' · پورت مجزا انتخاب کنید'):''))
     const check=add(label,'input','')
     check.type='checkbox';check.value=id;check.disabled=!v.forward||same
    }
   }else{
    const tun={}
    for(const kind of ['Lightnet','Backpack']){
     const body=tun[kind]=enginePanel(kind,'TUN · '+catalog[kind].title)
     const group=box(body,'trial-options')
     for(const [value,item] of trials){
      if(item.kind!==kind||item.transport!=='tun')continue
      const input=add(add(group,'label',item.name),'input','')
      Object.assign(input,{type:'checkbox',value,disabled:!s.trialsEnabled})
      input.dataset.trial='1'
     }
    }
    for(const [id,v] of entries(s.tunnels)){
     if(!catalog[v.kind]||v.transport!=='tun'||v.status!=='running'||v.source!==from.value||v.destination!==to.value)continue
     const label=add(tun[v.kind],'label',t('Running','فعال')+' · '+mode(v)+' · '+v.tunLocal+' → '+v.tunRemote)
     const check=add(label,'input','')
     check.type='checkbox';check.value=id
    }
   }
   syncSelection()
  }
  from.onchange()
  showStep(0)
  openWindow(modal)
 }
 action(root,t('New profile','پروفایل جدید'),()=>profile()).className='primary'
 action(root,t('Test tunnels','تست تونل‌ها'),compare)
 action(root,'',resumeTest).className='test-progress'
 drawTestStatus()
 add(root,'aside',t('With verified SSH on both servers, saving starts the tunnel automatically.','با تأیید SSH هر دو سرور، تونل پس از ذخیره خودکار شروع می‌شود.'))
 const profiles=entries(s.tunnels).filter(([,v])=>v.kind!=='WireGuard')
 const stateLabel=v=>v.status==='stale'?t('Stale','قدیمی')+' · '+date(v.checked):!v.managed&&v.status==='stopped'?t('Legacy · edit to convert','قدیمی · ویرایش برای تبدیل'):v.managed&&v.status!=='stopped'?({
   connecting:t('Connecting…','در حال اتصال…'),running:t('Running','فعال'),unknown:t('Unknown','نامشخص'),partial:t('One side unavailable','یک سمت در دسترس نیست'),changing:t('Checking…','در حال بررسی…')
  }[v.status]||v.status):v.status==='stopped'?t('Saved · stopped','ذخیره شده · متوقف'):t('Last known · ','آخرین وضعیت · ')+(labels[v.status]||v.status)
 const map=sections.topology
 const filters=box(map,'tools')
 const focus=select(filters,{'':t('All servers','همهٔ سرورها'),...endpoints})
 focus.setAttribute('aria-label',pages.servers)
 const only=add(filters,'label','')
 const running=add(only,'input','')
 running.type='checkbox'
 running.checked=!!runningOnly
 focus.value=focused&&Object.hasOwn(endpoints,focused)?focused:''
 add(only,'span',t('Running only','فقط فعال‌ها'))
 action(filters,t('Refresh','به‌روزرسانی'),()=>{
  if(!s.liveFrame)pollLinks()
  return syncPanel()
 })
 const help=action(filters,'?',()=>askPanel(pages.topology,
  t('Choose Edit and use the arrows to reorder servers on this device. Select a line for details. TUN uses ICMP, Direct uses TCP connect and Reverse uses socket RTT. A dash means no reading. QUIC, KCP and UDP show service status only.',
    'با ویرایش و فلش‌ها ترتیب سرورها را روی این دستگاه تغییر دهید. برای جزئیات روی خط بزنید. تأخیر TUN با ICMP، مستقیم با اتصال TCP و معکوس با RTT سوکت سنجیده می‌شود. خط تیره یعنی داده‌ای موجود نیست. برای QUIC، KCP و UDP فقط وضعیت سرویس نمایش داده می‌شود.')))
 help.title=t('Map guide','راهنمای نقشه')
 help.setAttribute('aria-label',help.title)
 const graphProfiles=profiles.map(([id,v])=>[id,{...v}])
 const monitoring=sections.monitoring,automation=sections.automation
 monitoring.replaceChildren()
 automation.replaceChildren()
 const managed=graphProfiles.filter(([,v])=>v.managed)
 const names=v=>endpoints[v.source]+' → '+endpoints[v.destination]+' · '+mode(v)+' · '+v.port
 const quality=t('Connection quality','کیفیت اتصال')
 const availability=t('Availability · 24h','پایداری · ۲۴ ساعت')
 const recoveryState=v=>!v.recovery?.enabled?t('Off','خاموش'):v.recovering?t('Recovering','در حال بازیابی'):
  !v.armed?t('Paused until Start','معلق تا شروع'):v.attempts>=v.recovery.limit?t('Limit reached','پایان تلاش‌ها'):t('On','روشن')
 const views=new Map()
 const cells=id=>{if(!views.has(id))views.set(id,{});return views.get(id)}
 const bind=(id,k)=>cell=>{cells(id)[k]=add(cell,'bdi','—')}
 let detail
 function configure(id,v){
  retryForm(s,id,v,()=>{notify(t('Recovery settings saved','تنظیمات بازیابی ذخیره شد'))})
 }
 function detailBody(el,v){
  el.replaceChildren()
  const rows=[
   [statusLabel,stateLabel(v)],[t('Last check','آخرین بررسی'),date(v.checked)],
   [v.measurement||t('Latency','تأخیر'),quantity(v.ping,'ms')],
   [t('Jitter','نوسان تأخیر'),quantity(v.jitter,'ms')],[t('ICMP loss','اتلاف ICMP'),quantity(v.loss,'%')],
   [availability,quantity(v.availability,'%')+' · '+(v.observations||0)+' '+t('checks','بررسی')],
   [t('Last outage','آخرین قطعی'),date(v.lastDown)],[t('Outage duration','مدت قطعی'),quantity(v.duration,'s')],
   [t('Received / sent','دریافت / ارسال'),v.totals?v.totals.map(n=>quantity(n/1048576,'MiB')).join(' / '):'—'],
   [recoveryTitle,recoveryState(v)],[t('Last attempt','آخرین تلاش'),date(v.lastAttempt)]
  ]
  const dl=add(el,'dl','')
  for(const [key,val] of rows){add(dl,'dt',key);add(add(dl,'dd',''),'bdi',val)}
  const data=v.trend||[]
  spark(el,data,1,t('Latency','تأخیر')+' · '+quantity(v.ping,'ms'))
  spark(el,data,2,'↓ '+quantity(v.rate?.[0],'Mbps'))
  spark(el,data,3,'↑ '+quantity(v.rate?.[1],'Mbps'))
 }
 function details(id,v){
  modal.replaceChildren()
  add(modal,'h2',quality)
  add(modal,'p',names(v))
  const el=box(modal,'pulse-detail')
  detail={id,el}
  detailBody(el,v)
  add(modal,'small',t('Up to 30 recent samples. Availability uses known checks in the last day. Loss requires ICMP. Counters start with the source service or interface.',
   'حداکثر ۳۰ نمونهٔ اخیر. پایداری از بررسی‌های معتبر روز گذشته محاسبه می‌شود. اتلاف فقط برای ICMP است. شمارنده‌ها مربوط به سرویس یا رابط فعلی مبدأ هستند.'))
  dialogFooter(modal,[action(modal,t('Close','بستن'),()=>dismissWindow(modal))])
  openWindow(modal)
 }
 add(monitoring,'h2',quality)
 add(monitoring,'aside',t('Source service or interface rates. A dash means no reading. Service counters require systemd IP accounting and a compatible kernel.','سرعت سرویس یا رابط مبدأ. خط تیره یعنی داده موجود نیست. شمارنده‌های سرویس به IP accounting در systemd و کرنل سازگار نیاز دارند.'))
 table(monitoring,[kind,statusLabel,rateLabel,'Ping','Jitter','ICMP loss',availability,''],managed.map(([id,v])=>[
  names(v),...['status','rate','ping','jitter','loss','availability'].map(k=>bind(id,k)),cell=>action(cell,t('Details','جزئیات'),()=>details(id,v))]))
 add(automation,'h2',recoveryTitle)
 add(automation,'aside',t('Opt in per tunnel. Only enabled services are started. SSH failures do not trigger recovery.','برای هر تونل جداگانه فعال کنید. فقط سرویس‌های از قبل فعال‌سازی‌شده شروع می‌شوند. خطای SSH باعث بازیابی نمی‌شود.'))
 table(automation,[kind,statusLabel,t('Attempts','تلاش‌ها'),t('Last attempt','آخرین تلاش'),''],managed.map(([id,v])=>[
  names(v),bind(id,'recovery'),bind(id,'attempts'),bind(id,'last'),cell=>action(cell,recoveryTitle,()=>configure(id,v))]))
 function metrics(id,v){
  const values={status:stateLabel(v),rate:traffic(v),ping:quantity(v.ping,'ms'),jitter:quantity(v.jitter,'ms'),loss:quantity(v.loss,'%'),
   availability:quantity(v.availability,'%'),recovery:recoveryState(v),attempts:v.recovery?.enabled?(v.attempts||0)+' / '+v.recovery.limit:'—',last:date(v.lastAttempt)}
  for(const [k,el] of entries(cells(id))){
   el.textContent=values[k.replace(/^row-/,'')]
   if(k.endsWith('recovery'))el.className='recovery-badge '+(v.armed?'enabled':'')
  }
  if(detail?.id===id&&detail.el.isConnected&&modal.open&&detail.last!==v.checked){
   detailBody(detail.el,v)
   detail.last=v.checked
  }
 }
 const paint=new Map(),lights=new Map()
 const legend=box(map,'graph-key')
 const counters=new Map()
 let filter='',zoom=1
 function updateCounts(){
  const totals={up:0,down:0,connecting:0,uncertain:0}
  for(const [,v] of graphProfiles){
   if(!focus.value||[v.source,v.destination].includes(focus.value))totals[health(v)]++
  }
  for(const [color,button] of counters){
   button.lastChild.textContent=fmt(totals[color])
   button.setAttribute('aria-pressed',String((running.checked?'up':filter)===color))
  }
 }
 for(const [color,label] of entries({up:t('Active','فعال'),down:t('Disconnected','قطع'),connecting:t('Connecting','در حال اتصال'),uncertain:t('Unknown','نامشخص')})){
  const button=action(legend,'',()=>{
   filter=button.getAttribute('aria-pressed')==='true'||color==='up'?'':color
   running.checked=color==='up'&&!running.checked
   drawRoutes()
  })
  add(button,'span',label).className=color
  add(button,'bdi','')
  counters.set(color,button)
 }
 const controls=box(map,'map-controls')
 filters.after(controls)
 const routes=box(map,'routes')
 routes.tabIndex=0
 function scale(value){
  zoom=Math.min(3,Math.max(1,value))
  routes.style.setProperty('--zoom',zoom)
  fit.textContent=fmt(zoom*100)+'%'
 }
 action(controls,'−',()=>scale(zoom-.25)).setAttribute('aria-label',t('Zoom out','کوچک‌نمایی'))
 const fit=action(controls,fmt(100)+'%',()=>{scale(1);routes.scrollTo(0,0)})
 fit.title=t('Reset zoom','بازنشانی بزرگ‌نمایی')
 action(controls,'+',()=>scale(zoom+.25)).setAttribute('aria-label',t('Zoom in','بزرگ‌نمایی'))
 for(const button of controls.children)button.classList.add('map-zoom')
 const mobileTools=matchMedia('(max-width:720px), (max-height:500px) and (pointer:coarse)')
 mobileTools.addEventListener('change',()=>{if(mobileTools.matches)scale(1)},{signal})
 action(controls,t('Reset filters','حذف فیلترها'),()=>{
  focus.value=filter=''
  running.checked=false
  drawRoutes()
 })
 const expand=action(controls,'',()=>expandMap(!map.classList.contains('expanded')))
 function expandMap(on){
  map.classList.toggle('expanded',on)
  expand.textContent=on?t('Exit','خروج'):t('Expand','تمام‌صفحه')
 }
 expandMap(false)
 document.addEventListener('keydown',e=>{if(e.key==='Escape')expandMap(false)},{signal})
 window.addEventListener('hashchange',()=>expandMap(false),{signal})
 const info=box(map,'graph-info')
 info.setAttribute('aria-live','polite')
 const compact=matchMedia('(max-width:620px)')
 const wideMap=matchMedia('(min-width:1120px)')
 const orderKey='topology.order'
 let editing=false,order=[]
 try{
  const saved=JSON.parse(localStorage.getItem(orderKey)||'[]')
  if(Array.isArray(saved))order=saved
 }catch{}
 const editOrder=action(controls,t('Edit','ویرایش'),()=>{
  editing=!editing
  editOrder.textContent=editing?t('Done','پایان'):t('Edit','ویرایش')
  editOrder.setAttribute('aria-pressed',String(editing))
  resetOrder.hidden=!editing
  drawRoutes()
 })
 editOrder.className='edit-order'
 const resetOrder=action(controls,t('Auto layout','چیدمان خودکار'),()=>saveOrder([]))
 resetOrder.hidden=true
 function saveOrder(next){
  order=next
  drawRoutes()
  try{localStorage.setItem(orderKey,JSON.stringify(order))}
  catch{add(info,'span',t('Layout could not be saved','ذخیرهٔ چیدمان ممکن نشد'))}
 }
 function moveButtons(graph,id,x,y,column){
  const slot=svg(graph,'foreignObject',{x:x-36,y:y+18,width:72,height:32})
  const buttons=box(slot,'move-server')
  const index=column.indexOf(id)
  for(const step of [-1,1]){
   const other=column[index+step]
   const button=action(buttons,step<0?'↑':'↓',()=>{
    const next=[...new Set([...order,...keys(s.servers),...column])]
    const a=next.indexOf(id),b=next.indexOf(other)
    next[a]=other
    next[b]=id
    saveOrder(next)
   })
   button.disabled=other===undefined
   button.setAttribute('aria-label',(step<0?t('Move up','یک ردیف بالا'):t('Move down','یک ردیف پایین'))+' · '+serverName(s.servers[id]))
  }
 }
 function health(v){
  if(['changing','connecting','pending'].includes(v.status))return 'connecting'
  if(['stopped','partial','failed','disconnected'].includes(v.status))return 'down'
  return v.managed&&v.status==='running'&&!v.error?'up':'uncertain'
 }
 function svg(parent,tag,attrs){
  const el=document.createElementNS('http://www.w3.org/2000/svg',tag)
  for(const [k,value] of entries(attrs))el.setAttribute(k,value)
  parent.append(el)
  return el
 }
 function drawRoutes(){
  updateCounts()
  paint.clear()
  routes.replaceChildren()
  info.replaceChildren()
  const ids=new Set(focus.value||running.checked||filter?[]:keys(s.servers))
  const pairs=new Map()
  for(const [,v] of graphProfiles){
   if(focus.value&&![v.source,v.destination].includes(focus.value))continue
   if(filter&&health(v)!==filter||running.checked&&health(v)!=='up')continue
   ids.add(v.source);ids.add(v.destination)
   const pair=JSON.stringify([v.source,v.destination].sort())
   if(!pairs.has(pair))pairs.set(pair,[])
   pairs.get(pair).push(v)
  }
  if(!ids.size){add(routes,'aside',empty);return}
  const columns=[[],[]],unknown=[]
  for(const id of ids){
   const v=s.servers[id],code=(v?.sshCountry||v?.country||'').toUpperCase()
   if(!/^[A-Z]{2}$/.test(code))unknown.push(id)
   else columns[code==='IR'?0:1].push(id)
  }
  const linked=new Set(graphProfiles.flatMap(([,v])=>[v.source,v.destination]))
  const ranks=new Map(order.map((id,i)=>[id,i]))
  columns[1].push(...unknown)
  const peers=new Map()
  for(const column of columns){
   column.sort((a,b)=>Number(linked.has(b))-Number(linked.has(a))||
    (ranks.get(a)??Infinity)-(ranks.get(b)??Infinity))
   if(editing)for(const connected of [true,false]){
    const group=column.filter(id=>linked.has(id)===connected)
    for(const id of group)peers.set(id,group)
   }
  }
  const laneGap=compact.matches?36:40
  const spread=Math.max(0,...Array.from(pairs.values(),p=>p.length-1))*laneGap/2
  const iran=new Set(columns[0])
  const sameSideCount=Math.max(0,...Array.from(pairs.values(),links=>{
   const {source,destination}=links[0]
   return iran.has(source)===iran.has(destination)?links.length:0
  }))
  const bendStep=compact.matches?19:26
  const w=compact.matches?322+Math.max(0,sameSideCount-2)*bendStep:
   Math.max(wideMap.matches?820:610,500+sameSideCount*bendStep)
  const rowGap=editing?86:68
  const half=compact.matches?58:66
  const radius=compact.matches?11:13
  // Flag center accounts for button margin (3px) and padding (2px).
  const flagX=(id,center)=>center+(iran.has(id)?1:-1)*(half-5-radius)
  const h=184+Math.max(0,Math.max(...columns.map(c=>c.length))-1)*rowGap+2*spread
  const graph=svg(routes,'svg',{viewBox:'0 0 '+w+' '+h,role:'group','aria-label':pages.topology})
  graph.style.width='calc('+w+'px * var(--zoom,1))'
  const positions=new Map()
  function heading(x,y,text){
   svg(graph,'text',{x,y,'text-anchor':'middle',class:'graph-heading'}).textContent=text
  }
  columns.forEach((column,side)=>{
   const margin=compact.matches?62:86
   const x=side?w-margin:margin
   const outside=unknown.length?t('Other servers','سایر سرورها'):t('Outside Iran','خارج از ایران')
   heading(x,26,side?outside:t('Iran','ایران'))
   column.forEach((id,index)=>{
    const y=72+spread+index*rowGap
    positions.set(id,[x,y])
   })
  })
  function inspect(group,v,a,b,both){
   graph.querySelector('.selected')?.classList.remove('selected')
   group.classList.add('selected')
   info.replaceChildren()
   add(info,'strong',[v.name||v.label,mode(v)].filter(Boolean).join(' · '))
   add(info,'bdi',serverName(s.servers[a])+(both?' ↔ ':' → ')+serverName(s.servers[b])).dir='ltr'
   add(info,'span',stateLabel(v)+' · '+date(v.checked))
   if(v.rate)add(info,'bdi',traffic(v)+' Mbps')
   if(Number.isFinite(v.ping))add(info,'bdi',v.measurement+' · '+v.ping+' ms')
   if(v.error)add(info,'span',messages[v.error]||v.error).className='error'
  }
  for(const links of pairs.values())links.forEach((v,index)=>{
   const reverse=directionOf(v)==='reverse'
   const [a,b]=reverse?[v.destination,v.source]:[v.source,v.destination]
   const both=['gre','ip6gre','xgre','ipip','sit'].includes(v.ipxProfile)||!directionOf(v)
   const [left,y]=positions.get(a),[right,z]=positions.get(b)
   const same=Math.abs(left-right)<(compact.matches?112:128)
   const sign=same?((left+right)<w?1:-1):Math.sign(right-left)
   const x=flagX(a,left),u=flagX(b,right)
   const dx=u-x,dy=z-y,len=Math.hypot(dx,dy)
   if(!len)return
   // Keep parallel paths in a consistent order even for opposite directions.
   const offset=(index-(links.length-1)/2)*laneGap
   const bend=(compact.matches?25:44)+index*bendStep
   const cx=same?x+sign*2*bend:(x+u)/2
   const cy=(y+z)/2+(same?0:2*offset)
   const group=svg(graph,'g',{class:'graph-edge '+health(v),tabindex:0,role:'button'})
   const tooltip=svg(group,'title',{})
   const parallel=links.length>1
   const labelX=same?x+sign*(bend+(links.length-1-index)*bendStep+(compact.matches?35:85)):(x+u)/2
   const labelY=(y+z)/2+offset+(same?6:-8)
   const caption=svg(group,'text',{x:labelX,y:labelY,'text-anchor':'middle',class:'edge-label'})
   if(same&&parallel)svg(group,'text',{x:x+sign*bend,y:(y+z)/2+4,'text-anchor':'middle',class:'lane-index'}).textContent=index+1
   const kind=(v.kind==='Backpack'?'Backpack ':'')+(v.transport==='tun'?v.ipxProfile||'tun':v.transport||v.kind).toUpperCase()
   const renderStatus=()=>{
    group.setAttribute('class','graph-edge '+health(v)+(group.classList.contains('selected')?' selected':''))
    tooltip.textContent=mode(v)+' · '+stateLabel(v)+' · '+serverName(s.servers[a])+(both?' ↔ ':' → ')+serverName(s.servers[b])
    const delay=health(v)==='up'&&Number.isFinite(v.ping)?v.ping+' ms':'—'
    const title=v.name||v.label||kind
    caption.setAttribute('class','edge-label '+health(v))
    const prefix=parallel?(index+1)+' · ':''
    const limit=compact.matches?(same?7:13):24
    const short=title.length>limit?title.slice(0,limit-1)+'…':title
    caption.textContent=prefix+short
    if(compact.matches||parallel){
     svg(caption,'tspan',{x:labelX,dy:compact.matches?-11:-14}).textContent=delay
    }else caption.textContent+=' · '+delay
    tooltip.textContent=prefix+title+' · '+tooltip.textContent
    tooltip.textContent+=' · '+(v.measurement||'')+' '+delay+(v.rate?' · '+traffic(v)+' Mbps':'')
    if(v.rate&&!parallel&&!compact.matches)svg(caption,'tspan',{x:labelX,dy:14}).textContent=traffic(v)+' Mbps'
    group.setAttribute('aria-label',tooltip.textContent)
    if(group.classList.contains('selected'))inspect(group,v,a,b,both)
   }
   paint.set(v,renderStatus)
   renderStatus()
   const d='M '+x+' '+y+' Q '+cx+' '+cy+' '+u+' '+z
   svg(group,'path',{d,class:'hit'})
   svg(group,'path',{d,class:'line'})
   function arrow(t,flip){
    const r=1-t,px=r*r*x+2*r*t*cx+t*t*u,py=r*r*y+2*r*t*cy+t*t*z
    const angle=Math.atan2(r*(cy-y)+t*(z-cy),r*(cx-x)+t*(u-cx))*180/Math.PI
    svg(group,'polygon',{points:'-8,-6 8,0 -8,6 -5,0',transform:'translate('+px+' '+py+') rotate('+(angle+flip)+')'})
   }
   arrow(same?.76:.68,0)
   if(both)arrow(same?.24:.32,180)
   group.onclick=()=>inspect(group,v,a,b,both)
   group.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();group.onclick()}}
  })
  for(const label of graph.querySelectorAll('.edge-label,.lane-index'))graph.append(label)
  for(const [id,[x,y]] of positions){
   const v=s.servers[id]
   const slot=svg(graph,'foreignObject',{x:x-half,y:y-27,width:half*2,height:54})
   const node=action(slot,'',()=>{focus.value=focus.value===id?'':id;drawRoutes()})
   node.ondragstart=()=>false
   node.className='graph-node'
   node.dir=iran.has(id)?'rtl':'ltr'
   node.title=endpoints[id]||id
   node.setAttribute('aria-pressed',String(focus.value===id))
   const badge=add(node,'span','')
   badge.className='node-glow'
   if(v)flag(badge,v.sshCountry||v.country)
   if(!badge.firstChild)badge.textContent='?'
   const name=add(node,'strong',serverName(v))
   const address=add(node,'bdi',v?.address||'—')
   address.dir='ltr'
   name.dir='auto'
   if(editing)moveButtons(graph,id,x,y,peers.get(id))
   name.style.textAlign=address.style.textAlign=iran.has(id)?'right':'left'
  }
  add(info,'small',pairs.size?t('Select a line for tunnel details or a server to filter.','برای جزئیات روی خط و برای فیلتر روی سرور بزنید.'):t('No matching tunnel profiles','پروفایل تونلی با این فیلتر پیدا نشد'))
 }
 const indicator=add(legend,'small',s.sshEnabled?t('Last saved status','آخرین وضعیت ذخیره‌شده'):t('Monitoring disabled','پایش غیرفعال'))
 let after={},timer,request
 function applyFrame(frame){
  let redraw=false
  for(const [id,v] of graphProfiles){
   if(!v.managed)continue
   // Cached monitoring frames can still describe the previous configuration.
   if(s.tunnels[id].status==='changing'||!frame||s.liveFrame&&!frame.links[id])continue
   if(frame.links?.[id]?.checked&&frame.links[id].checked<s.tunnels[id].checked)continue
   const next=frame.links?.[id]||{status:'unknown',checked:null,error:''}
   const previous=health(v)
   const changed=v.ping!==next.ping||v.measurement!==next.measurement||v.status!==next.status||v.error!==next.error||v.checked!==next.checked
   Object.assign(v,{ping:null,measurement:null,rate:null,totals:null,jitter:null,loss:null,trend:[],availability:null,observations:0,lastDown:null,duration:null,recovering:false},next)
   metrics(id,v)
   if((running.checked||filter)&&previous!==health(v))redraw=true
   if(changed||next.rate){
    lights.get(id)?.(v)
    paint.get(v)?.()
   }
  }
  if(redraw)drawRoutes()
  else updateCounts()
  const checks=graphProfiles.map(([,v])=>v.status!=='stopped'&&v.checked).filter(Boolean)
  const timestamp=checks.length?new Date(Math.max(...checks)*1000).toLocaleTimeString(fa?'fa-IR':'en-GB'):'—'
  indicator.textContent=frame?t('Last check · ','آخرین بررسی · ')+timestamp:t('Monitoring unavailable · retrying','پایش در دسترس نیست · تلاش مجدد')
 }
 async function pollLinks(){
  clearTimeout(timer)
  if((map.hidden&&root.hidden&&sections.dashboard.hidden&&monitoring.hidden&&automation.hidden)||document.hidden||!s.sshEnabled||!graphProfiles.some(([,v])=>v.managed)){
   request?.abort()
   request=null
   return
  }
  if(request)return
  const current=request=new AbortController()
  const timeout=setTimeout(()=>current.abort(),8000)
  let frame
  try{
   const csrf=$('meta[name=csrf]').content
   const response=await fetch('/api/topology',{method:'POST',signal:current.signal,
    headers:{'Content-Type':'application/json','X-CSRF':csrf},body:JSON.stringify({after})})
   if((response.status===401||response.status===403)&&csrf===$('meta[name=csrf]').content){location.reload();return}
   if(response.ok)frame=(await response.json()).data
  }catch{}finally{clearTimeout(timeout)}
  if(request!==current)return
  request=null
  after=frame?.after||{}
  applyFrame(frame)
  onTopology(frame)
  timer=setTimeout(pollLinks,frame&&keys(after).length?450:2500)
 }
 if(!s.liveFrame){
 document.addEventListener('visibilitychange',pollLinks,{signal})
 window.addEventListener('hashchange',pollLinks,{signal})
 timer=setTimeout(pollLinks,0)
 signal.addEventListener('abort',()=>{clearTimeout(timer);request?.abort();request=null})
 }
 compact.addEventListener('change',drawRoutes,{signal})
 wideMap.addEventListener('change',drawRoutes,{signal})
 focus.onchange=drawRoutes
 running.onchange=()=>{filter='';drawRoutes()}
 drawRoutes()
 const liveLogs=t('Live logs','لاگ زنده')
 function openLogs(id,v){
  modal.replaceChildren()
  modal.classList.add('log-dialog')
  add(modal,'h2',liveLogs+' · '+mode(v))
  if(v.kind==='Backpack')add(modal,'aside',t('Backpack logs service events only.','برای Backpack فقط رویدادهای سرویس ثبت می‌شوند.'))
  const status=box(modal,'log-status')
  const output=add(modal,'pre','')
  output.dir='ltr'
  output.tabIndex=0
  const tools=box(modal,'tools')
  const tail=add(tools,'label','')
  const scroll=add(tail,'input','')
  scroll.type='checkbox'
  scroll.checked=true
  add(tail,'span',t('Auto-scroll','پیمایش خودکار'))
  action(tools,t('Close','بستن'),()=>modal.close())
  let timer,controller
  const states={pending:t('Connecting…','در حال اتصال…'),live:t('Live','زنده'),unverified:t('SSH not verified','SSH تأیید نشده'),logUnavailable:t('Logs unavailable','لاگ در دسترس نیست')}
  const sides=['source','destination']
  const names=sides.map(side=>serverName(s.servers[v[side]]))
  const headers=names.map((name,i)=>add(status,'small',[source,destination][i]+' · '+name))
  async function poll(){
   clearTimeout(timer)
   if(!modal.open||document.hidden||controller)return
   controller=new AbortController()
   const timeout=setTimeout(()=>controller?.abort(),7000)
   try{
    const response=await fetch('/api/tunnelLogs',{method:'POST',signal:controller.signal,
     headers:{'Content-Type':'application/json','X-CSRF':$('meta[name=csrf]').content},body:JSON.stringify({id})})
    const result=await response.json()
    if(result.error==='login')return location.reload()
    if(!response.ok){
     output.textContent=messages[result.error]||states.logUnavailable
     return
    }
    const rows=[]
    sides.forEach((side,i)=>{
     const data=result.data[side]
     headers[i].textContent=[source,destination][i]+' · '+names[i]+' · '+states[data.status]
     for(const [ts,message] of data.rows)rows.push([ts,names[i],message])
    })
    const text=rows.sort((a,b)=>a[0]-b[0]).map(([ts,name,message])=>new Date(ts).toLocaleString(fa?'fa-IR':'en-GB')+'  ['+name+']  '+message).join('\n')||t('No entries yet','هنوز رویدادی ثبت نشده است')
    if(output.textContent!==text){
     const top=output.scrollTop
     output.textContent=text
     output.scrollTop=scroll.checked?output.scrollHeight:top
    }
   }catch{
    headers.forEach((header,i)=>header.textContent=names[i]+' · '+states.logUnavailable)
   }finally{
    clearTimeout(timeout)
    controller=null
    if(modal.open&&output.isConnected&&!document.hidden)timer=setTimeout(poll,1500)
   }
  }
  modal.addEventListener('close',()=>{
   clearTimeout(timer)
   controller?.abort()
   document.removeEventListener('visibilitychange',poll)
   modal.classList.remove('log-dialog')
  },{once:true})
  document.addEventListener('visibilitychange',poll)
  openWindow(modal)
  poll()
 }
 const tunnelRows=new Map()
 const profileTable=table(root,[kind,source,destination,statusLabel,recoveryTitle,''],profiles.map(([id,v])=>[
  [v.name,mode(v)].filter(Boolean).join(' · '),endpoints[v.source],endpoints[v.destination],cell=>{
   tunnelRows.set(id,cell.parentElement)
   const light=add(cell,'span','')
   const text=add(cell,'span','')
   const stage=v.operationStage
   if(stage){
    const labels={prepare:t('Preparing engine','آماده‌سازی موتور'),check:t('SSH & engine check','بررسی SSH و موتور'),
     install:t('Engine installation','نصب موتور'),start:t('Starting service','راه‌اندازی سرویس'),stop:t('Stopping service','توقف سرویس'),
     status:t('Checking service','بررسی سرویس'),preflight:t('Cleanup check','بررسی پاک‌سازی'),remove:t('Removing files','حذف فایل‌ها')}
    const host=s.servers[stage.server]
    const note=add(cell,'small',[v.status==='changing'?'':v.error==='operationTimeout'?t('Timed out','اتمام مهلت'):t('Last failed step','آخرین مرحله ناموفق'),
     labels[stage.step],host?.label,stage.address||host?.address,
     stage.attempt>1?t('Retry 2/2','تلاش دوم از ۲'):'',
     stage.preserved?t('Previous tunnel kept','تونل قبلی حفظ شد'):''].filter(Boolean).join(' · '))
    note.className='operation-stage'
    note.title=date(stage.since)
   }
   function show(current){
    const color=health(current)
    light.className='tunnel-light '+color
    text.textContent=color==='connecting'?t('Connecting…','در حال اتصال…'):stateLabel(current)
    light.title=text.textContent
   }
   lights.set(id,show)
   show(v)
  },bind(id,'row-recovery'),
  cell=>{
   cell=box(cell,'server-actions')
   const menu=moreMenu(cell)
   if(v.managed){
    action(menu,quality,()=>details(id,graphProfiles.find(([k])=>k===id)[1]))
    action(menu,recoveryTitle,()=>configure(id,v)).disabled=!s.sshEnabled
   }
   if(v.managed)action(menu,liveLogs,()=>openLogs(id,v))
   action(menu,t('Inspect','جزئیات'),()=>{
    modal.replaceChildren()
    add(modal,'h2',mode(v))
    const details=[['ID',id],[source,endpoints[v.source]],[destination,endpoints[v.destination]],...(['gre','ip6gre','xgre','ipip','sit'].includes(v.ipxProfile)?[]:[[port,v.port]]),
     ...(v.transport==='tun'?[[source+' TUN',v.tunLocal||'—'],[destination+' TUN',v.tunRemote||'—'],['MTU',v.mtu||'—']]:[[forward,forwarding(v)]]),
     ...(v.managed&&v.transport!=='tun'?[
      [t('Forward IP on Start / Restart','آدرس فوروارد در شروع یا راه‌اندازی مجدد'),s.servers[v.source].address],
      ...(!v.publicForward&&v.status==='running'?[[t('Existing binding','آدرس فعلی'),t('May still use localhost until restarted','تا راه‌اندازی مجدد ممکن است هنوز محلی باشد')]]:[])
     ]:[]),
     ...(v.ipxProfile?[['IPX',v.ipxProfile.toUpperCase()]]:[]),
     ...(v.kind==='Backpack'?[[t('Available engine','موتور در دسترس'),catalog.Backpack.version],[t('Last successful start','نسخه در آخرین شروع موفق'),v.lastEngineVersion||'—']]:[]),
     [t('Last check','آخرین بررسی'),date(v.checked)],[lastError,cleanupMessage(v)]]
    for(const [k,val] of details)add(modal,'p',k+' · '+val)
    dialogFooter(modal,[action(modal,t('Close','بستن'),()=>dismissWindow(modal))])
    openWindow(modal)
   })
   const feedback=box(cell,'tunnel-feedback')
   feedback.hidden=true
   feedback.setAttribute('role','status')
   async function manage(cmd){
    const deleting=cmd==='delete'
    const op=deleting?'removeTunnel':'link'
    const data=deleting?{id}:{id,action:cmd}
    const buttons=[...cell.querySelectorAll('button:enabled')]
    buttons.forEach(el=>el.disabled=true)
    const reset=()=>{
     feedback.replaceChildren()
     feedback.hidden=true
     buttons.forEach(el=>el.disabled=false)
    }
    const progress=()=>{
     feedback.dataset.live=''
     feedback.hidden=false
     feedback.textContent=['start','restart'].includes(cmd)?t('Connecting…','در حال اتصال…'):t('Working…','در حال انجام…')
    }
    progress()
    const result=await api(op,data,true)
    const finish=async()=>{
     feedback.hidden=true
     try{await syncAfterChange()}finally{reset()}
    }
    if(!result?.confirm)return finish()
    const execute=async()=>{
     progress()
     await api(op,{...data,confirm:result.confirm})
     await finish()
    }
    if(['start','restart'].includes(cmd)&&!await ensureEngines(s,v,[v]))return finish()
    if(!deleting)return execute()
    feedback.replaceChildren()
    const hosts=result.data.cleanupHosts||[]
    const warning=hosts.length?t('Stop this tunnel and remove its service and configuration from ','توقف این تونل و حذف سرویس و تنظیمات آن از ')+hosts.join(' · ')+t(' and delete profile?',' و حذف پروفایل؟'):
     t('Delete saved profile?','پروفایل حذف شود؟')
    feedback.hidden=true
    const accepted=await askPanel(t('Delete tunnel?','تونل حذف شود؟'),warning,t('Confirm deletion','تأیید حذف'),
     [[kind,mode(v)],[source,endpoints[v.source]],[destination,endpoints[v.destination]]],true)
    if(!accepted)return reset()
    return execute()
   }
   const controls=box(cell,'tunnel-controls')
   let restart
   if(v.managed){
    if(v.status==='stopped')action(controls,t('Start','شروع'),()=>manage('start'))
    else{
     action(controls,t('Stop','توقف'),()=>manage('stop'))
     restart=action(controls,t('Restart','راه‌اندازی مجدد'),()=>manage('restart'))
    }
    if(v.transport==='tun'&&v.status==='running')action(controls,t('Test TUN','تست TUN'),async()=>{
     if(latestTest?.running||latestTest?.key===id&&latestTest.unread)return resumeTest()
     const modal=testWindow()
     add(modal,'h2',mode(v))
     const error=box(modal,'error');error.hidden=true
     const out=add(modal,'p',t('Measuring 1 MiB download and RTT…','در حال اندازه‌گیری دانلود ۱ مگابایت و تأخیر رفت‌وبرگشت…'))
     const footer=dialogFooter(modal,[action(modal,t('Close','بستن'),()=>dismissWindow(modal))])
     footer.lastElementChild.className='hide-test'
     openWindow(modal)
     if(!await ensureEngines(s,v,[v])){modal.close();return}
     const session=testSession(footer,id)
     const r=await session.measure({id,source:v.source,destination:v.destination}).finally(session.finish)
     out.textContent=session.failed?error.textContent:session.stopping?labels.stopped:r?r.mbps+' Mbps · RTT '+r.ms+' ms · ICMP '+(r.ping==null?t('Unavailable','در دسترس نیست'):r.ping+' ms'):''
    })
    action(menu,t('Check status','بررسی وضعیت'),()=>manage('status'))
   }
   if(v.managed||v.status==='stopped')action(menu,edit,()=>profile(id,v)).disabled=v.status==='changing'
   const remove=action(menu,t('Delete','حذف'),()=>manage('delete'))
   remove.className='danger'
   remove.disabled=v.status==='changing'&&Date.now()/1000-v.checked<180||!v.managed&&v.status!=='stopped'
   if(restart)controls.append(restart)
   controls.append(cell.querySelector('.server-more'))
   cell.append(menu,feedback)
   if(v.status==='changing')for(const button of controls.children)button.disabled=true
  }]))
 const noMatches=add(root,'aside',empty)
 watchStatus('tunnels',signal,selected=>{
  let visible=0
  for(const [id,row] of tunnelRows){
   row.hidden=!!selected&&statusMembers.tunnels.get(id)!==selected
   if(!row.hidden)visible++
  }
  profileTable.hidden=!!selected&&!visible
  noMatches.hidden=!profileTable.hidden
 })
 for(const [id,v] of managed)metrics(id,v)
 if(s.liveFrame)applyFrame(s.liveFrame)
 return applyFrame
}

localize(()=>{
Object.assign(messages,{
 operationTimeout:t('SSH operation timed out. Check service status before retrying.','مهلت عملیات SSH تمام شد. پیش از تلاش مجدد وضعیت سرویس را بررسی کنید.'),
 operationInterrupted:t('Operation interrupted. Monitoring resumed without replaying it.','عملیات قطع شد. پایش بدون تکرار عملیات از سر گرفته شد.'),
 cleanupAccess:t('Verify SSH and the original server addresses before deleting.','دسترسی SSH و آدرس اصلی سرورها را برای حذف بررسی کنید.'),
 cleanupUnsafe:t('Preflight failed. Check SSH, service identity and file ownership. Nothing was removed.','بررسی اولیه ناموفق بود. دسترسی SSH، شناسهٔ سرویس‌ها و مالکیت فایل‌ها را بررسی کنید. چیزی حذف نشد.'),
 cleanupIncomplete:t('Cleanup incomplete. Profile retained. Verify access and retry Delete.','پاک‌سازی کامل نشد. پروفایل حفظ شد. دسترسی را بررسی و دوباره حذف را بزنید.'),
 duplicateProvider:t('Already linked to another account.','این سرور از قبل به حساب دیگری متصل است.'),
 providerLinked:t('An address changed on a tunnel endpoint. Sync cancelled to preserve the tunnel.','آدرس یکی از سرورهای تونل تغییر کرده است. برای حفظ تونل همگام‌سازی لغو شد.'),
 cleanupStop:t('Could not verify both ends stopped. Configuration retained. Check SSH and retry Delete.','توقف هر دو سمت تأیید نشد. تنظیمات حفظ شد. دسترسی SSH را بررسی و دوباره حذف را بزنید.'),
 badForward:t('Use ports 1024–65535 and equal-length ranges. Example 8080,8081=9090,9100-9110','پورت‌های ۱۰۲۴ تا ۶۵۵۳۵ و بازه‌های هم‌اندازه وارد کنید. نمونه 8080,8081=9090,9100-9110'),
 duplicateForward:t('Each source port can appear only once.','پورت مبدأ تکراری است.'),
 forwardLimit:t('Maximum 256 source ports.','حداکثر ۲۵۶ پورت مبدأ مجاز است.'),
 forwardConflict:t('Tunnel port conflicts with a forward on the listening server.','پورت تونل در سرور شنونده با یکی از پورت‌های انتقال تداخل دارد.'),
 badDirection:t('Unsupported connection direction.','این جهت اتصال پشتیبانی نمی‌شود.'),
 linkIP:t('Use verified public IPv4 addresses, or IPv6 for IP6GRE.','از IPv4 عمومی تأییدشده و برای IP6GRE از IPv6 استفاده کنید.'),
 backpackMissing:t('The verified Backpack executable is required on both hosts.','فایل اجرایی تأییدشده Backpack روی هر دو سرور لازم است.'),
 installHost:t('Both hosts need root SSH, x86-64 Linux and systemd.','هر دو سرور باید SSH با دسترسی root و لینوکس x86-64 با systemd داشته باشند.'),
 installTun:t('Check iproute2 and /dev/net/tun on both hosts.','iproute2 و دسترسی به /dev/net/tun را روی هر دو سرور بررسی کنید.'),
 engineBusy:t('Engine in use. Stop the active tunnel or wait for the test to finish.','هسته در حال استفاده است. ابتدا تونل فعال را متوقف کنید یا تا پایان تست صبر کنید.'),
 engineChanged:t('The engine file changed. Check its version again.','فایل هسته تغییر کرده است. نسخه را دوباره بررسی کنید.'),
 engineRemovalFailed:t('Could not safely remove the engine. Check systemd, permissions and server connectivity.','حذف امن هسته امکان‌پذیر نبود. وضعیت systemd، دسترسی و اتصال سرور را بررسی کنید.'),
 engineInspect:t('Could not check engines. Verify root SSH and Python 3, then refresh.','بررسی هسته‌ها ناموفق بود. SSH روت و پایتون ۳ را بررسی و دوباره تلاش کنید.'),
 engineDownload:t('Check the HTTPS link, server internet access and file version, or transfer from the panel.','لینک HTTPS، اینترنت سرور و نسخهٔ فایل را بررسی کنید یا انتقال از پنل را انتخاب کنید.'),
 installFailed:t('Installation failed. Check Python 3, permissions, free space and systemd.','نصب ناموفق بود. پایتون ۳، دسترسی، فضای آزاد و systemd را بررسی کنید.'),
 helperMissing:t('Install the Lightnet service helper on both servers.','سرویس مدیریتی Lightnet را روی هر دو سرور نصب کنید.'),
 serviceFailed:t('Check the service, local ports and systemd permissions.','سرویس، پورت‌ها و دسترسی systemd را بررسی کنید.'),
 stopFailed:t('Stop unconfirmed. Verify both servers.','توقف تأیید نشد. هر دو سرور را بررسی کنید.'),
 testsOff:t('Temporary tests disabled','تست موقت غیرفعال است'),
 engineAccess:t('Panel cannot read the engine file. Check permissions on the engines directory and file.','پنل نمی‌تواند فایل موتور را بخواند. مجوزهای پوشهٔ engines و فایل موتور را بررسی کنید.'),
 missingEngine:t('Engine missing. Run the panel updater to download the verified release.','فایل موتور موجود نیست. برای دریافت نسخهٔ تأییدشده به‌روزرسانی را اجرا کنید.'),
 engineCache:t('Cannot update the test engine cache. Check directory ownership, permissions and free space.','ذخیرهٔ موتور تست ممکن نیست. مالکیت، مجوز پوشه و فضای آزاد سرور را بررسی کنید.'),
 wrongEngine:t('Engine checksum mismatch','نسخه فایل اجرایی تأیید نشد'),
 firewall:t('Cannot enforce peer-only access. Check iptables privileges.','محدودیت IP اعمال نشد. دسترسی iptables سرور شنونده را بررسی کنید.'),
 portBusy:t('Listener IP or port unavailable. Choose another port.','آدرس یا پورت سرور شنونده در دسترس نیست. پورت دیگری وارد کنید.'),
 nativeMTU:t('GRE and IPIP require MTU 576–1476.','برای GRE و IPIP مقدار MTU را از ۵۷۶ تا ۱۴۷۶ وارد کنید.'),
 testAddress:t('Check the source public IP, outbound route and IP version on both servers.','IP عمومی مبدأ، مسیر خروجی و نسخهٔ IP هر دو سرور را بررسی کنید.'),
 tunConflict:t('Temporary TUN conflicts with a route, interface or another test.','رابط، مسیر یا تست دیگری با TUN موقت تداخل دارد.'),
 tunRequirements:t('Temporary TUN needs root, systemd, iproute2 and engine prerequisites.','برای TUN موقت دسترسی روت، systemd، iproute2 و پیش‌نیازهای موتور لازم است.'),
 tunCheck:t('Check the private peer route, interface and Python 3 on the destination.','مسیر خصوصی، رابط تونل و پایتون ۳ را روی مقصد بررسی کنید.'),
 tunAddress:t('Choose distinct private IPv4 addresses in one private range.','دو آدرس IPv4 خصوصی متفاوت از یک محدوده خصوصی وارد کنید.'),
 missingHelper:t('Missing HTTPS helper. Run the updater to repair engine files.','فایل کمکی HTTPS موجود نیست. برای بازیابی، پنل را به‌روز کنید.'),
 visionDomain:t('Enter your own HTTPS domain.','دامنه HTTPS متعلق به خودتان را وارد کنید.'),
 bpAddress:t('SIT requires two distinct private IPv6 addresses.','برای SIT دو آدرس خصوصی IPv6 متفاوت وارد کنید.'),
 bpMTU:t('Backpack MTU must be 1280–1380.','MTU بک‌پک باید بین ۱۲۸۰ و ۱۳۸۰ باشد.'),
 tunMTU:t('MTU must be between 576 and 1500.','MTU باید از ۵۷۶ تا ۱۵۰۰ باشد.'),
 unsupported:t('Unsupported by this engine version.','این نسخه از موتور پشتیبانی نمی‌کند.'),
 engineExit:t('Startup failed. Check the selected port and dependencies.','اجرا ناموفق بود. پورت انتخابی و پیش‌نیازها را بررسی کنید.'),
 cleanup:t('Cleanup unconfirmed. Tests paused.','پاک‌سازی تأیید نشد. تست‌ها متوقف شدند.'),
 unverified:t('Verify SSH on both servers first.','ابتدا SSH هر دو سرور را تأیید کنید.'),
 listener:t('Check Python 3 and free the destination port.','پایتون ۳ و آزاد بودن پورت مقصد را بررسی کنید.'),
 noPath:t('No verified response. Check the forward and Python 3.','پاسخ معتبر دریافت نشد. مسیر انتقال و پایتون ۳ را بررسی کنید.'),
 probeFailed:t('Test failed. Check SSH and Python 3.','تست ناموفق بود. SSH و پایتون ۳ را بررسی کنید.'),
 sshAuth:t('SSH authentication failed. Check username, password and password login policy.','ورود SSH ناموفق بود. نام کاربری، رمز و امکان ورود با رمز را بررسی کنید.'),
 publicOnly:t('Only public server IPs are supported.','فقط آدرس عمومی سرور پشتیبانی می‌شود.'),
 keyChanged:t('Host key changed. Verify independently before forgetting the old key.','کلید میزبان تغییر کرده است. قبل از حذف کلید قبلی آن را جداگانه بررسی کنید.'),
 sshFailed:t('SSH failed. Check hostname, port and network access.','اتصال SSH ناموفق بود. آدرس، پورت و دسترسی شبکه را بررسی کنید.'),
 agentSource:t('Use the panel as the engine source for this Agent.','برای این Agent انتقال هسته از پنل را انتخاب کنید.'),
 agentOffline:t('Agent connection unavailable. Check HTTPS, local SSH and the installed port.','ارتباط Agent در دسترس نیست. HTTPS، سرویس SSH محلی و پورت نصب‌شده را بررسی کنید.'),
 agentDenied:t('Enable this Agent permission in Servers → Edit.','مجوز این عملیات را در ویرایش سرور برای Agent فعال کنید.'),
 sshOffline:t('SSH is disabled in this deployment or for this sample.','SSH برای این نصب یا سرور نمونه غیرفعال است.'),
 sshPort:t('Enter an SSH port between 1 and 65535.','پورت SSH باید بین ۱ تا ۶۵۵۳۵ باشد.'),
 identityDuplicate:t('Choose a different login name.','نام این دسترسی تکراری است.'),
 identityPassword:t('Enter a password for this username.','رمز این نام کاربری را وارد کنید.'),
 identityInvalid:t('Check the login name, username and password.','نام دسترسی، نام کاربری و رمز را بررسی کنید.'),
 identityMissing:t('Login changed or deleted. Reopen the form.','دسترسی تغییر کرده یا حذف شده است. فرم را دوباره باز کنید.'),
 identityLimit:t('Up to 100 saved logins.','حداکثر ۱۰۰ دسترسی قابل ذخیره است.'),
 sshUser:t('Provide a valid SSH username.','نام کاربری SSH را وارد کنید.'),
 reenter:t('Edit this server and enter the SSH username and password.','در ویرایش سرور نام کاربری SSH و رمز را وارد کنید.'),
 linked:t('Change the tunnel endpoints before removing this server.','ابتدا این سرور را از پروفایل‌های تونل خارج کنید.'),
 closed:t('Terminal closed. Reopen to reconnect.','ترمینال بسته شد. برای اتصال دوباره آن را باز کنید.'),
 busySSH:t('Close an existing terminal first.','ابتدا یکی از ترمینال‌ها را ببندید.')
})
})
function access(id,terminal,onConnected,host){
 return commit(terminal?'terminal':'ssh',terminal?{id,workspace:terminalWorkspace()}:{id},result=>{
  if(terminal)return shell(result.ticket,id,host,null,result.route)
  notify((result.route==='agent'?'Agent · ':'')+t('SSH successful','اتصال SSH موفق بود')+' · '+(result.country?countryName(result.country):t('Country unknown','کشور نامشخص')))
  onConnected()
 })
}
const terminalTabs=new Map()
let terminalWindow,terminalButton,terminalHosts={},activeTerminal
function terminalWorkspace(){
 return sessionStorage.terminalWorkspace ||= crypto.randomUUID()
}
function updateTerminalButton(){
 const visible=!!terminalWindow?.dialog.open
 if(!terminalButton){
  terminalButton=action(document.body,'',()=>showTerminal(activeTerminal))
  terminalButton.className='terminal-launch'
  add(terminalButton,'span','>_').dir='ltr'
  add(terminalButton,'small','')
 }
 terminalButton.hidden=visible||!terminalTabs.size
 terminalButton.title=t('Terminals','ترمینال‌ها')+' · '+fmt(terminalTabs.size)
 terminalButton.setAttribute('aria-label',terminalButton.title)
 terminalButton.lastChild.textContent=fmt(terminalTabs.size)
 if(!terminalTabs.size){delete sessionStorage.terminalView;return}
 sessionStorage.terminalView=JSON.stringify({visible,active:activeTerminal.id,full:terminalWindow.dialog.classList.contains('term-full')})
}
async function resumeTerminals(){
 if(!sessionStorage.terminalWorkspace||!sessionStorage.terminalView)return
 // A duplicated browser tab inherits sessionStorage. Only reloads should reclaim a PTY.
 if(performance.getEntriesByType('navigation')[0]?.type==='navigate'){
  delete sessionStorage.terminalWorkspace
  delete sessionStorage.terminalView
  return
 }
 const view=JSON.parse(sessionStorage.terminalView)
 const result=await api('terminalIO',{resume:terminalWorkspace()},false,true)
 if(!result||terminalTabs.size)return
 for(const item of result.tabs){
  const host=terminalHosts[item.id]
  if(host)shell(item.ticket,item.id,host,item)
 }
 if(!terminalWindow){delete sessionStorage.terminalView;return}
 activeTerminal=terminalTabs.get(view.active)||terminalTabs.values().next().value
 if(view.full)terminalWindow.expand.click()
 if(view.visible)showTerminal(activeTerminal)
 else updateTerminalButton()
}
function openTerminal(id){
 const tab=terminalTabs.get(id)
 if(tab)return showTerminal(tab)
 const host=terminalHosts[id]
 if(host)return access(id,true,null,host)
}
function showTerminal(tab){
 const {dialog,picker,title}=terminalWindow
 activeTerminal=tab
 for(const item of terminalTabs.values()){
  const selected=item===tab
  item.panel.hidden=!selected
  item.button.setAttribute('aria-selected',String(selected))
  item.button.tabIndex=selected?0:-1
 }
 title.textContent=tab.label
 picker.replaceChildren(new Option(t('+ Server','+ سرور'),''))
 for(const [id,v] of entries(terminalHosts)){
  if(!terminalTabs.has(id)&&!v.sample&&!v.pendingSince&&!v.deletingSince)
   picker.add(new Option((v.label||v.name||v.address)+' · '+v.address,id))
 }
 picker.disabled=picker.length===1
 if(!dialog.open)dialog.showModal()
 dialog.setAttribute('aria-label',dialog.querySelector('h2').textContent)
 tab.button.scrollIntoView({block:'nearest',inline:'nearest'})
 tab.activate()
 updateTerminalButton()
}
function closeTerminalWindow(){
 const {dialog}=terminalWindow
 dialog.close()
 dialog.remove()
 terminalWindow=activeTerminal=null
 updateTerminalButton()
}
function makeTerminalWindow(){
 const dialog=add(document.body,'dialog','')
 dialog.className='terminal'
 const title=add(add(dialog,'h2',t('Terminal','ترمینال')+' · '),'bdi','')
 title.parentElement.hidden=true
 dialog.classList.add('large-window')
 const bar=box(dialog,'term-bar')
 const list=box(bar,'term-tabs')
 list.setAttribute('role','tablist')
 list.setAttribute('aria-label',t('Server terminals','ترمینال‌های سرورها'))
 list.onkeydown=e=>{
  if(!['ArrowLeft','ArrowRight'].includes(e.key))return
  e.preventDefault()
  const tabs=[...terminalTabs.values()]
  const delta=(e.key==='ArrowRight')!==fa?1:-1
  showTerminal(tabs[(tabs.indexOf(activeTerminal)+delta+tabs.length)%tabs.length])
 }
 const plus=box(bar,'term-add')
 add(plus,'span','+')
 const picker=add(plus,'select','')
 const expand=action(bar,'⛶',()=>{
  const full=dialog.classList.toggle('term-full')
  expand.textContent=full?'⤢':'⛶'
  expand.title=full?t('Restore size','اندازهٔ قبلی'):t('Full screen','تمام‌صفحه')
  expand.setAttribute('aria-label',expand.title)
  expand.setAttribute('aria-pressed',String(full))
  updateTerminalButton()
  activeTerminal?.focus()
 })
 expand.className='term-expand'
 expand.title=t('Full screen','تمام‌صفحه')
 expand.setAttribute('aria-label',expand.title)
 const hide=action(bar,'−',()=>dialog.close())
 hide.title=t('Hide','مخفی کردن')
 hide.setAttribute('aria-label',hide.title)
 const closeAll=action(bar,'×',async()=>{
  if(!await askPanel(t('Close all terminals?','بستن همهٔ ترمینال‌ها؟'),
   t('All SSH connections in this window will end. Use Hide to keep them running.','همهٔ اتصال‌های SSH این پنجره قطع می‌شوند. برای حفظ اتصال‌ها از مخفی کردن استفاده کنید.'),
   t('Disconnect all','قطع همهٔ اتصال‌ها'),[[t('Tabs','تب‌ها'),fmt(terminalTabs.size)]],true))return
  for(const tab of terminalTabs.values())tab.dispose()
  closeTerminalWindow()
 })
 closeAll.title=t('Close all terminals','بستن همهٔ ترمینال‌ها')
 closeAll.setAttribute('aria-label',closeAll.title)
 dialog.onclose=updateTerminalButton
 picker.setAttribute('aria-label',t('Open another server','باز کردن سرور دیگر'))
 picker.onchange=async()=>{
  const id=picker.value
  picker.value=''
  if(!id)return
  picker.disabled=true
  try{await openTerminal(id)}
  finally{picker.disabled=picker.length===1}
 }
 return {dialog,list,picker,title,expand}
}
function shell(ticket,id,host,resume,route=resume?.route){
 if(!terminalWindow)terminalWindow=makeTerminalWindow()
 const {dialog,list}=terminalWindow
 const previous=terminalTabs.get(id)
 previous?.dispose()
 const panel=box(dialog,'term-panel')
 panel.id='term-panel-'+id
 panel.setAttribute('role','tabpanel')
 const group=box(list,'term-tab')
 const closeTab=action(group,'×',()=>disconnectTab())
 const button=action(group,'',()=>showTerminal(tab))
 button.setAttribute('role','tab')
 button.setAttribute('aria-controls',panel.id)
 button.title=host.address
 const dot=add(button,'i','')
 const label=host.label||host.name||host.address
 closeTab.title=t('Disconnect','قطع اتصال')+' · '+label
 closeTab.setAttribute('aria-label',closeTab.title)
 add(button,'bdi',label)
 panel.setAttribute('aria-label',label)
 const tab={id,panel,button,label,dispose,focus,activate(){
  resize()
  if(!initialized){term.open(screen);initialized=true}
  fit.fit()
  focus()
  if(!inFlight&&!disconnected){clearTimeout(timer);poll()}
 }}
 terminalTabs.set(id,tab)
 let initialized=false
 const top=box(panel,'term-info')
 const status=add(top,'span','')
 status.setAttribute('role','status')
 const light=add(status,'i','')
 const state=add(status,'span','')
 function showState(key,text){dot.className=light.className='signal '+key;state.textContent=text}
 showState('pending',t('Connecting…','در حال اتصال…'))
 const address=add(top,'bdi',host.address+' · SSH '+(host.sshPort||22))
 address.dir='ltr'
 const dimensions=add(top,'small','')
 dimensions.dir='ltr'
 const tools=box(panel,'term-tools')
 const screen=box(panel,'screen')
 screen.dir='ltr'
 const keys=box(panel,'term-keys')
 keys.dir='ltr'
 const controls=box(panel,'window-actions')
 const hint=add(controls,'small','')
 hint.setAttribute('role','status')
 let pending='',size={},timer,ended=false,disconnected=false,inFlight=false,feedback
 const term=new Terminal({fontSize:14,scrollback:5000,cursorBlink:true,allowProposedApi:false,
  fontFamily:'Consolas, "Liberation Mono", monospace',theme:{background:'#0c111b',foreground:'#e1e8f4',cursor:'#83c7ff',selectionBackground:'#365681'}})
 const fit=new FitAddon.FitAddon()
 term.loadAddon(fit)
 function focus(){if(dialog.open&&activeTerminal===tab&&!disconnected)term.focus()}
 function message(text){
  clearTimeout(feedback)
  hint.textContent=text
  feedback=setTimeout(()=>hint.textContent='',3500)
 }
 async function copySelection(){
  const text=term.getSelection()
  if(!text)return
  try{await navigator.clipboard.writeText(text);message(t('Copied','کپی شد'))}
  catch{message(t('Use Ctrl+Shift+C','از Ctrl+Shift+C استفاده کنید'))}
 }
 const copy=action(tools,t('Copy','کپی'),copySelection)
 copy.disabled=true
 term.onSelectionChange(()=>copy.disabled=!term.hasSelection())
 async function paste(text){
  if(!text||disconnected||activeTerminal!==tab||!dialog.open)return
  if(/[\r\n\x00-\x08\x0b-\x1f\x7f]/.test(text)){
   const ok=await askPanel(t('Paste into terminal?','چسباندن در ترمینال؟'),
    t('This text contains line breaks or control characters and may run commands immediately.','این متن شامل خط جدید یا نویسهٔ کنترلی است و ممکن است بلافاصله دستور اجرا کند.'),
    t('Paste','چسباندن'),[[t('Server','سرور'),host.address],[t('Characters','تعداد نویسه'),fmt(text.length)]],true)
   if(!ok||disconnected||activeTerminal!==tab||!dialog.open)return
  }
  term.paste(text)
  focus()
 }
 screen.addEventListener('paste',e=>{
  e.preventDefault();e.stopPropagation()
  paste(e.clipboardData?.getData('text/plain'))
 },true)
 async function pasteClipboard(){
  try{await paste(await navigator.clipboard.readText())}
  catch{message(t('Use Ctrl+Shift+V','از Ctrl+Shift+V استفاده کنید'));focus()}
 }
 const pasteButton=action(tools,t('Paste','چسباندن'),pasteClipboard)
 const mouseEvents=new AbortController()
 let selecting=false
 screen.addEventListener('pointerdown',e=>{
  selecting=e.pointerType==='mouse'&&e.button===0&&term.modes.mouseTrackingMode==='none'
 },true)
 screen.addEventListener('pointercancel',()=>selecting=false)
 document.addEventListener('pointerup',()=>{
  if(selecting&&dialog.open&&activeTerminal===tab&&term.hasSelection())copySelection()
  selecting=false
 },{signal:mouseEvents.signal})
 screen.addEventListener('contextmenu',e=>{
  if(e.shiftKey||e.ctrlKey||e.altKey||e.metaKey||e.button!==2||
     e.pointerType==='touch'||term.modes.mouseTrackingMode!=='none'||!e.target.closest('.xterm-screen'))return
  e.preventDefault()
  e.stopPropagation()
  if(!disconnected)pasteClipboard()
 },true)
 action(tools,t('Clear screen','پاک کردن صفحه'),()=>{term.clear();clearHistory=true;focus()})
 const smaller=action(tools,'A−',()=>zoom(-1))
 const font=add(tools,'small','14 px')
 const larger=action(tools,'A+',()=>zoom(1))
 smaller.setAttribute('aria-label',t('Smaller font','فونت کوچک‌تر'))
 larger.setAttribute('aria-label',t('Larger font','فونت بزرگ‌تر'))
 function zoom(delta){
  const n=Math.max(10,Math.min(24,term.options.fontSize+delta))
  term.options.fontSize=n
  font.textContent=n+' px'
  smaller.disabled=n===10;larger.disabled=n===24
  fit.fit();focus()
 }
 controls.prepend(top)
 controls.append(tools)
 const reconnect=action(controls,t('Reconnect','اتصال مجدد'),async()=>access(id,true,null,terminalHosts[id]||host))
 reconnect.hidden=true
 function disconnectTab(){
  dispose()
  if(terminalTabs.size)showTerminal(activeTerminal===tab?[...terminalTabs.values()].at(-1):activeTerminal)
  else closeTerminalWindow()
 }
 function send(data){
  if(ended||disconnected)return
  pending+=data
  if(!inFlight){clearTimeout(timer);timer=setTimeout(poll,10)}
 }
 for(const [key,value] of [['Ctrl+C','\x03'],['Tab','\t'],['Esc','\x1b'],['←','\x1b[D'],['↑','\x1b[A'],['↓','\x1b[B'],['→','\x1b[C'],['Home','\x1b[H'],['End','\x1b[F'],['Ctrl+L','\x0c'],['Enter','\r']]){
  action(keys,key,()=>{send(value);focus()})
 }
 let clearHistory=false
 if(resume?.output){
  term.write(Uint8Array.from(atob(resume.output),ch=>ch.charCodeAt(0)),()=>{if(!ended)term.onData(send)})
 }else term.onData(send)
 term.onResize(({cols,rows})=>{
  size={cols:Math.min(cols,500),rows:Math.min(rows,200)}
  dimensions.textContent=size.cols+' × '+size.rows
 })
 const observer=new ResizeObserver(()=>{if(dialog.open&&activeTerminal===tab&&initialized)fit.fit()})
 observer.observe(screen)
 const viewport=window.visualViewport
 function resize(){
  dialog.style.setProperty('--term-height',(viewport?.height||innerHeight)+'px')
  dialog.style.setProperty('--term-top',(viewport?.offsetTop||0)+'px')
 }
 resize()
 viewport?.addEventListener('resize',resize)
 viewport?.addEventListener('scroll',resize)
 function dispose(){
  mouseEvents.abort()
  terminalTabs.delete(id)
  panel.remove()
  group.remove()
  ended=true
  clearTimeout(timer);clearTimeout(feedback)
  viewport?.removeEventListener('resize',resize)
  viewport?.removeEventListener('scroll',resize)
  observer.disconnect()
  term.dispose()
  api('terminalIO',{ticket,close:true},false,true)
 }
 async function poll(){
  if(ended||disconnected||inFlight)return
  inFlight=true
  const limit=/[\uD800-\uDBFF]/.test(pending[15999]||'')?15999:16000
  const data={ticket,input:pending.slice(0,limit),...size}
  if(clearHistory){data.clear=true;clearHistory=false}
  size={}
  pending=pending.slice(data.input.length)
  const result=await api('terminalIO',data,false,true)
  inFlight=false
  if(ended)return
  if(result?.output)term.write(Uint8Array.from(atob(result.output),ch=>ch.charCodeAt(0)))
  if(!result||result.closed){
   disconnected=true
   pending=''
   term.options.disableStdin=true
   showState('offline',t('Disconnected','قطع شده'))
   reconnect.hidden=false
   pasteButton.disabled=true
   keys.inert=true
   return
  }
  if(!light.classList.contains('online'))showState('online',t('Connected','متصل')+(route==='agent'?' · Agent':''))
  timer=setTimeout(poll,pending?0:dialog.open&&activeTerminal===tab?120:result.output?300:1500)
 }
 if(resume){panel.hidden=true;poll()}else showTerminal(tab)
}

function monitorInventory(root,sync,onMetrics,background){
 const cells=new Map()
 const states={
  stale:t('Stale','قدیمی'),online:t('Online','آنلاین'),offline:t('SSH offline','SSH آفلاین'),pending:t('Connecting…','در حال اتصال…'),
  unverified:t('Connect SSH first','ابتدا SSH را وصل کنید'),disabled:t('Monitoring off','پایش غیرفعال'),
  sample,sshAuth:t('Login failed','خطای ورود'),keyChanged:t('Host key changed','کلید تغییر کرده'),
  sshFailed:t('SSH unavailable','وضعیت SSH نامشخص'),unavailable:t('Unavailable','نامشخص'),
  publicOnly:t('Unsupported address','آدرس پشتیبانی نمی‌شود')
 }
 const number=n=>n.toLocaleString(fa?'fa-IR':'en',{maximumFractionDigits:2})
 function size(kib){
  return kib>=1048576?number(kib/1048576)+' GiB':number(kib/1024)+' MiB'
 }
 function duration(seconds){
  if(seconds==null)return '—'
  const d=Math.floor(seconds/86400),h=Math.floor(seconds/3600)%24,m=Math.floor(seconds/60)%60
  return (d?fmt(d)+t('d ',' روز '):'')+fmt(h)+t('h ',' ساعت ')+fmt(m)+t('m ',' دقیقه ')+fmt(seconds%60)+t('s',' ثانیه')
 }
 const connecting=new Set()
 const dialog=add(document.body,'dialog','')
 dialog.className='server-details'
 dialog.setAttribute('aria-labelledby','details-title')
 let selected,body
 dialog.onclose=()=>{selected=null}
 function showStatus(el,data){
  const state=data.pending?'pending':data.status
  el.className='signal '+state
  el.title=data.agent&&state==='offline'?t('Agent offline','Agent آفلاین'):state==='stale'?states.stale+' · '+date(data.checked):states[state]||states.unavailable
  el.setAttribute('role','img')
  el.setAttribute('aria-label',el.title)
 }
 function update(id){
  const data=latest?.[id]||{status:latest?'pending':'unavailable'}
  const status=connecting.has(id)?{...data,pending:true}:data
  if(cells.has(id)){
   const {signal,uptime}=cells.get(id)
   showStatus(signal,status)
   uptime.textContent=duration(status.status==='online'?status.uptime:null)
  }
  if(dialog.open&&selected===id)draw(body,status)
 }
 function details(id,v){
  selected=id
  dialog.replaceChildren()
  add(dialog,'h2',serverName(v)).id='details-title'
  addressWithCopy(dialog,v.address)
  body=box(dialog,'health')
  if(v.status!=='unknown')add(dialog,'p',t('Inventory status','وضعیت ثبت‌شده')+' · '+(labels[v.status]||v.status))
  if(v.notes)add(dialog,'p',v.notes).dir='auto'
  dialogFooter(dialog,[action(dialog,t('Close','بستن'),()=>dialog.close())])
  openWindow(dialog)
  update(id)
 }
 function draw(el,data){
  el.replaceChildren()
  const header=box(el,'health-head')
  const state=data.status||'pending'
  const dot=add(header,'span','')
  showStatus(dot,data)
  add(header,'strong',dot.title)
  if(data.checked&&!data.lastSeen)add(header,'small',new Date(data.checked*1000).toLocaleTimeString(fa?'fa-IR':'en-GB'))
  if(!data.agent&&state==='online')add(el,'small','SSH')
  if(data.agent)add(el,'small','Lightnet Agent '+(data.version||'')+(data.lastSeen?' · '+date(data.lastSeen):''))
  if(state!=='online')return
  const grid=box(el,'metrics')
  for(const [key,name] of [['cpu','CPU'],['ram',t('RAM','رم')],['disk',t('Disk /','دیسک /')]]){
   const value=data[key]
   const percent=Array.isArray(value)?100*value[0]/value[1]:value
   const part=box(grid,'metric')
   add(part,'small',name)
   add(part,'bdi',percent==null?'—':number(Math.round(percent*10)/10)+'%')
   if(percent!=null){
    const meter=add(part,'progress','')
    meter.max=100;meter.value=percent;meter.setAttribute('aria-label',name)
    if(Array.isArray(value))add(part,'bdi',size(value[0])+' / '+size(value[1])).className='capacity'
   }
  }
  add(el,'small',(data.agent?t('HTTPS round trip','رفت‌وبرگشت HTTPS'):t('TCP ping','پینگ TCP'))+' '+(data.ping==null||data.agent&&!data.ping?'—':number(data.ping)+' ms')+' · '+t('Uptime','آپتایم')+' '+duration(data.uptime))
 }
 let latest={},timer,busy=false
 function receive(frame){
  latest=frame
  onMetrics(frame)
  for(const id of cells.keys())update(id)
 }
 async function poll(){
  if(background)return
  clearTimeout(timer)
  if((root.hidden&&sections.dashboard.hidden&&sections.accounts.hidden)||document.hidden||busy)return
  busy=true
  try{
   const after=Object.fromEntries(entries(latest||{}).map(([k,v])=>[k,v.revision]))
   const previous=latest
   latest=await api('metrics',{after},false,true)||null
   if(!latest&&previous)notify(t('Monitoring interrupted. Retrying…','پایش قطع شد. تلاش مجدد…'),'failure')
   onMetrics(latest)
   for(const id of cells.keys())update(id)
  }finally{
   busy=false
   if(!latest||Object.values(latest).some(v=>!['sample','disabled','unverified'].includes(v.status)))
    timer=setTimeout(poll,latest?150:3000)
  }
 }
 document.addEventListener('visibilitychange',poll)
 window.addEventListener('hashchange',poll)
 setTimeout(poll,0)
 return {details,receive,refresh:poll,reset:()=>cells.clear(),async reconnect(id){
  if(connecting.has(id))return
  connecting.add(id)
  update(id)
  try{await access(id,false,()=>{poll();sync()})}
  finally{connecting.delete(id);update(id)}
 },attach(id,signal,uptime){
  uptime.className="server-uptime"
  cells.set(id,{signal,uptime})
  update(id)
 }}
}

localize(()=>{
Object.assign(messages,{
 createdConflict:t('Creation accepted but automatic linking failed. Check the provider before retrying.','ساخت پذیرفته شد اما ثبت خودکار انجام نشد. قبل از تلاش دوباره حساب ارائه‌دهنده را بررسی کنید.'),
 cdnRejected:t('DNS request rejected. Check the record, TTL and proxy settings.','درخواست DNS رد شد. مقدار رکورد، TTL و پروکسی را بررسی کنید.'),
 cdnChanged:t('The record changed or confirmation expired. Reload the zone and review again.','رکورد تغییر کرده یا مهلت تأیید تمام شده است. دامنه را دوباره بارگیری و بررسی کنید.'),
 cloudDisabled:t('Enable management in Edit account first.','ابتدا در ویرایش حساب، مدیریت را فعال کنید.'),
 cloudProtected:t('This server hosts the panel or is linked to a tunnel. Operation blocked.','این سرور میزبان پنل یا مرتبط با تونل است. عملیات انجام نشد.'),
 cloudChanged:t('Server information changed. Reload the server list.','اطلاعات سرور تغییر کرده است. فهرست را دوباره بگیرید.'),
 expiredCloud:t('Confirmation expired. Review the operation again.','مهلت تأیید تمام شد. عملیات را دوباره بررسی کنید.'),
 cloudUncertain:t('No definitive response. Check your provider before retrying.','پاسخ قطعی نرسید. پیش از تلاش مجدد وضعیت را در سایت ارائه‌دهنده بررسی کنید.'),
 cloudRejected:t('Provider rejected the request. Check permissions, limits, location and server state.','ارائه‌دهنده درخواست را نپذیرفت. مجوزها، محدودیت‌ها، منطقه و وضعیت سرور را بررسی کنید.'),
 badKey:t('Use an OpenSSH public key (Ed25519 or RSA).','کلید عمومی OpenSSH از نوع Ed25519 یا RSA وارد کنید.')
})
})
function cloudConsole(id,account,sshEnabled,onImported,onChanged){
 const manageIt=account.provider==='ManageIt',doprax=account.provider==='Doprax'
 const snapshotsOnly=manageIt||doprax
 const titles={create:t('Create server','ساخت سرور'),keys:t('SSH keys','کلیدهای SSH'),
  addKey:t('Add public key','افزودن کلید عمومی'),deleteKey:t('Delete key','حذف کلید'),
  delete:t('Delete server','حذف سرور'),reboot:t('Reboot','ریبوت'),shutdown:t('Shut down','خاموش کردن'),
  powerOn:t('Power on','روشن کردن'),resize:t('Resize','تغییر پلن'),snapshot:t('Create snapshot','ساخت اسنپ‌شات'),
  copies:snapshotsOnly?t('Snapshots','اسنپ‌شات‌ها'):t('Backups & snapshots','بکاپ و اسنپ‌شات'),enableBackup:t('Enable backups','فعال‌سازی بکاپ'),
  disableBackup:t('Cancel backups','لغو بکاپ'),rebuild:t('Reinstall OS','نصب مجدد سیستم‌عامل')}
 const name=t('Name','نام'),cancel=t('Cancel','انصراف')
 function amount(value){
  const text=String(value??'').trim().replace(/(\.\d*?[1-9])0+$|\.0+$/,'$1')
  if(!manageIt)return text
  if(!/^\d+(?:\.\d+)?$/.test(text))return ''
  const [whole,fraction]=text.split('.')
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(fraction?'.'+fraction:'')
 }
 const price=p=>{
  const monthly=amount(p.monthly),hourly=amount(p.hourly)
  if(manageIt&&(monthly||hourly)){
   const unit=p.currency||t('toman','تومان')
   const estimate=hourly&&amount((Number(hourly.replaceAll(',',''))*720).toFixed(4))
   return [hourly&&hourly+' '+unit+t(' / hour',' در ساعت'),
    estimate&&t('30-day estimate (720 h): ','برآورد ۳۰ روز (۷۲۰ ساعت) ')+estimate+' '+unit,
    monthly&&t('Listed monthly price: ','نرخ ماهانه اعلامی ')+monthly+' '+unit].filter(Boolean).join(' · ')
  }
  const rates=[monthly&&monthly+t(' / month',' در ماه'),hourly&&hourly+t(' / hour',' در ساعت')].filter(Boolean).join(' · ')
  if(rates&&p.currency)return p.currency+' '+rates
  return t('Check price with provider','قیمت را از ارائه‌دهنده بررسی کنید')
 }
 let version=0,body
 function screen(title){
  if(!modal.open){
   modal.classList.add('cloud-dialog')
   modal.addEventListener('close',()=>{version++;modal.classList.remove('cloud-dialog')},{once:true})
  }
  version++
  modal.replaceChildren()

  add(modal,'h2',account.label+' · '+title)
  box(modal,'error').hidden=true
  body=box(modal,'cloud-body')
  openWindow(modal)
  modal.scrollTop=0
 }
 async function get(operation){
  const current=version
  const loading=add(body,'small',t('Loading…','در حال دریافت…'))
  const r=await api('cloud',{id,operation})
  loading.remove()
  return current===version?r:null
 }
 function field(parent,title,initial=''){
  const el=add(add(parent,'label',title),'input','')
  el.value=initial
  el.required=true
  return el
 }
 function choice(parent,title,values){
  return select(add(parent,'label',title),Object.fromEntries(values))
 }
 function write(parent,cmd,build){
  if(!account.manage)return
  const button=action(parent,titles[cmd],async()=>{
   const operation={cmd,...build()}
   let loading
   if(!modal.open){
    screen(titles[cmd])
    loading=add(body,'small',t('Checking server…','در حال بررسی سرور…'))
   }
   const current=version
   button.disabled=true
   const r=await api('cloud',{id,operation},true)
   loading?.remove()
   button.disabled=false
   if(!r?.confirm||current!==version)return
   screen(titles[cmd])
   const details=r.data
   const review=box(body,'cloud-review')
   add(review,'h3',details.target+' · '+account.provider)
   if(details.project)add(review,'p',t('Project · ','پروژه · ')+details.project)
   if(operation.address)add(review,'p',operation.address)
   if(details.plan){
    const p=details.plan
    regionLabel(review,p.region,details.country,details.location)
    add(review,'p',[p.name||p.id,hardware(p),price(p),operation.imageName].filter(Boolean).join(' · '))
   }
   if(cmd==='create')add(review,'p',operation.autoSSH?t('Save SSH credentials encrypted when available. Verify the host fingerprint in Servers.','در صورت دریافت، دسترسی SSH رمزنگاری می‌شود. اثر انگشت میزبان را در سرورها تأیید کنید.'):t('Auto-add to Servers without setting up SSH. Save the initial password when shown.','ثبت خودکار در سرورها بدون تنظیم SSH. اگر رمز اولیه نمایش داده شد، آن را همان‌جا نگه دارید.'))
   if(cmd==='rebuild')add(review,'p',details.image+' · '+details.region+' · ID '+operation.rid)
   if(cmd==='snapshot'&&operation.name)add(review,'p',operation.name)
   if(operation.public)add(review,'pre',operation.public)
   const warnings={
    rebuild:t('This erases the existing OS and local data. Linode deletes all disks and configuration profiles. Back up first. SSH host keys may change.','سیستم‌عامل و داده‌های محلی پاک می‌شوند. در لینود تمام دیسک‌ها و پروفایل‌های تنظیمات حذف می‌شوند. ابتدا بکاپ بگیرید. کلید میزبان SSH ممکن است تغییر کند.'),
    delete:details.inventoryId?t('Permanently deletes the server and its data. Once confirmed, its Servers entry, saved access and note links will be removed. Note text is kept.','سرور و داده‌های آن برای همیشه حذف می‌شوند. بعد از تأیید ارائه‌دهنده، رکورد سرور، دسترسی ذخیره‌شده و لینک یادداشت‌ها به این سرور هم پاک می‌شوند. متن یادداشت‌ها باقی می‌ماند.'):t('Permanently deletes the server and its data. No matching inventory entry was found.','سرور و داده‌های آن برای همیشه حذف می‌شوند. رکورد متناظر در فهرست سرورها پیدا نشد.'),
    disableBackup:t('Cancelling backups may permanently delete saved backups.','لغو سرویس ممکن است بکاپ‌های موجود را برای همیشه حذف کند.'),
    deleteKey:t('Removes the public key from the cloud account. Existing server access is unchanged.','کلید عمومی از حساب ابری حذف می‌شود. دسترسی سرورهای فعلی تغییر نمی‌کند.'),
    resize:t('May interrupt service and change billing. Automatic disk expansion is off.','ممکن است سرویس قطع شود و هزینه تغییر کند. افزایش خودکار دیسک غیرفعال است.'),
    snapshot:t('Storage may cost extra. Linode requires backups and replaces the previous manual snapshot.','ذخیره‌سازی ممکن است هزینه داشته باشد. در لینود بکاپ باید فعال باشد و اسنپ‌شات دستی قبلی جایگزین می‌شود.'),
    create:t('Creates a billable server. Network and extra services may cost more.','سرور واقعی و هزینه‌دار ساخته می‌شود. شبکه و خدمات جانبی ممکن است هزینه جدا داشته باشند.'),
    enableBackup:t('This turns on a paid backup service.','این عملیات سرویس بکاپ هزینه‌دار را فعال می‌کند.'),
    shutdown:t('Traffic stops. Billing can continue while powered off.','ارتباط قطع می‌شود. هزینه ممکن است در حالت خاموش هم ادامه داشته باشد.'),
    reboot:t('Connections will be interrupted.','اتصال‌ها موقتاً قطع می‌شوند.')}
   if(warnings[cmd])add(body,'p',warnings[cmd]).className='warn'
   const typed=['delete','deleteKey','disableBackup','rebuild'].includes(cmd)?field(body,t('Type the exact name to confirm','نام دقیق را برای تأیید بنویسید')):null
   const tools=box(body,'tools confirm-actions')
   const submit=action(tools,t('Confirm','تأیید')+' · '+titles[cmd],async()=>{
    const page=version
    submit.disabled=true
    const response=await api('cloud',{id,operation,confirm:r.confirm,typed:typed?.value})
    if(response)onChanged()
    if(page!==version||!response)return
    screen(titles[cmd])
    if(cmd==='delete'&&details.inventoryId){
     add(body,'p',response.tracking?t('Deletion requested. The entry will disappear from Servers when the provider confirms.','درخواست حذف ارسال شد. بعد از تأیید ارائه‌دهنده، رکورد از سرورها حذف می‌شود.'):t('Deletion requested. Inventory changed, so the local entry was kept.','درخواست حذف ارسال شد. به دلیل تغییر فهرست، رکورد محلی حفظ شد.'))
     action(body,t('View in Servers','مشاهده در سرورها'),()=>{modal.close();location.hash='servers'}).className='primary'
     return
    }
    if(cmd==='create'||cmd==='rebuild'){
     if(cmd==='rebuild'){
      add(body,'p',t('Reinstall request accepted. Check progress with the provider. Verify the new host fingerprint before reconnecting.','درخواست نصب مجدد پذیرفته شد. وضعیت را در حساب ارائه‌دهنده بررسی کنید. قبل از اتصال، اثر انگشت جدید میزبان را تأیید کنید.')).className='good'
     }else add(body,'p',response.linkFailed?messages.createdConflict:response.sshPending?t('SSH will connect after the public IP is assigned. Verify the host fingerprint.','پس از دریافت IP، اتصال SSH شروع می‌شود. اثر انگشت میزبان را بررسی کنید.'):t('Added to Servers. The public IP will update automatically. Enter your username and password later in Servers → More → Edit.','در سرورها ثبت شد. IP عمومی خودکار به‌روز می‌شود. نام کاربری و رمز را بعداً در سرورها ← سه‌نقطه ← ویرایش وارد کنید.')).className=response.linkFailed?'warn':'good'
     if(response.sshPending&&response.serverId)queueSSH([response.serverId])
     if(response.initialPassword){
      if(response.initialUsername)add(body,'p',t('Username · ','نام کاربری · ')+response.initialUsername)
      add(body,'p',response.sshPending?t('Initial password saved encrypted. SSH will be available after IP assignment.','رمز اولیه به‌صورت رمزنگاری‌شده ذخیره شد. پس از تخصیص IP در دسترس خواهد بود.'):manageIt?t('Save the initial password now. The panel does not store it.','رمز اولیه را اکنون نگه دارید. پنل آن را ذخیره نمی‌کند.'):t('Initial root password. Save it now. The panel does not store it.','رمز اولیه root را اکنون نگه دارید. پنل آن را ذخیره نمی‌کند.'))
      const password=add(body,'input','')
      password.type='password'
      password.dir='ltr'
      password.readOnly=true
      password.autocomplete='off'
      password.setAttribute('aria-label',t('Initial root password','رمز اولیه root'))
      password.value=response.initialPassword
      const show=t('Show password','نمایش رمز')
      const toggle=action(body,show,()=>{
       const hidden=password.type==='password'
       password.type=hidden?'text':'password'
       toggle.textContent=hidden?t('Hide password','پنهان کردن رمز'):show
      })
      modal.addEventListener('close',()=>password.value='',{once:true})
     }else if(!response.sshPending){
      add(body,'p',t('Check your provider account or email for the initial password. Use the provider console to reset it if needed.','رمز اولیه را از حساب ارائه‌دهنده یا ایمیل دریافت کنید. در صورت نیاز از کنسول ارائه‌دهنده برای بازنشانی رمز استفاده کنید.'))
     }
     action(body,t('View in Servers','مشاهده در سرورها'),()=>{modal.close();location.hash='servers'}).className='primary'
     return
    }
    add(body,'p',t('Request accepted. The server list will update automatically.','درخواست پذیرفته شد. فهرست سرورها خودکار به‌روز می‌شود.')+' '+(response.reference||'')).className='good'
   })
   submit.className=typed?'remove-entry':'primary'
   if(typed){
    submit.disabled=true
    typed.oninput=()=>submit.disabled=typed.value!==details.target
   }
   tools.prepend(action(tools,cancel,()=>dismissWindow(modal)))
  })
  if(['delete','deleteKey','rebuild'].includes(cmd))button.className='danger'
  return button
 }
 async function importServers(selectedId){
  screen(t('Import to Servers','ورود به فهرست سرورها'))
  const current=version
  const loading=add(body,'small',t('Loading…','در حال دریافت…'))
  const preview=await api('import',{id},true)
  loading.remove()
  if(!preview||version!==current||!modal.open)return
  if(selectedId&&!Object.hasOwn(preview.data,selectedId)){
   add(body,'aside',messages.cloudChanged)
   return
  }
  importSelection(body,id,account,preview,sshEnabled,onImported,()=>modal.close(),selectedId)
 }
 function machineMenu(menu,v){
  const server={rid:String(v.id),address:v.address,serverName:v.name}
  const off=['off','offline','stopped','powered_off','shutdown','poweredoff','powered-off'].includes(String(v.status).toLowerCase())
  if(account.manage){
   write(menu,off?'powerOn':'reboot',()=>server)
   if(!off)write(menu,'shutdown',()=>server)
  }
  action(menu,titles.copies,()=>copies(server))
  if(account.manage&&!doprax){
   action(menu,titles.resize,()=>plans(server,v.cloudRegion||v.region))
   action(menu,titles.rebuild,()=>reinstall(server,v))
  }
  action(menu,t('Bulk import','ورود گروهی'),()=>importServers(server.rid))
  if(account.manage)write(menu,'delete',()=>server)
 }
 async function reinstall(server,machine){
  screen(titles.rebuild+' · '+server.serverName)
  const catalog=await get({cmd:'catalog'})
  if(!catalog)return
  const regionId=machine.cloudRegion||machine.region
  regionLabel(body,regionId,machine.country)
  const images=catalog.images.filter(i=>(!i.arch||i.arch===machine.arch)&&(!i.regions||i.regions.includes(regionId)))
  if(!images.length){add(body,'aside',t('No compatible images found.','سیستم‌عامل سازگار پیدا نشد.'));return}
  const image=choice(body,t('Operating system','سیستم‌عامل'),images.map(i=>[i.id,i.name]))
  image.add(new Option(t('Select an image','سیستم‌عامل را انتخاب کنید'),''),0)
  image.value=''
  const submit=write(body,'rebuild',()=>({...server,image:image.value}))
  dialogFooter(body,[submit])
  submit.disabled=true
  image.onchange=()=>submit.disabled=!image.value
 }
 async function keysPage(){
  screen(titles.keys)
  const list=await get({cmd:'keys'})
  if(!list)return
  table(body,[name,t('Public key','کلید عمومی'),''],list.map(k=>[k.name,k.public.slice(0,24)+'…'+k.public.slice(-12),cell=>write(cell,'deleteKey',()=>({rid:k.id,name:k.name,public:k.public}))]))
  if(account.manage){
   const label=field(body,name)
   const pub=field(body,t('OpenSSH public key only','فقط کلید عمومی OpenSSH'))
   pub.dir='ltr'
   const saveKey=write(body,'addKey',()=>({name:label.value.trim(),public:pub.value.trim()}))
   dialogFooter(body,[saveKey])
   const validate=()=>saveKey.disabled=!label.value.trim()||!/^ssh-(ed25519|rsa) [A-Za-z0-9+/]+=*( .*)?$/.test(pub.value.trim())
   label.oninput=pub.oninput=validate
   validate()
  }
 }
 async function copies(server){
  screen(titles.copies+' · '+server.serverName)
  const list=await get({cmd:'copies',rid:server.rid})
  if(list)table(body,[name,t('Type','نوع'),t('Created','تاریخ ساخت')],list.map(r=>[r.name,r.kind,r.created]))
  if(!account.manage)return
  const label=manageIt?null:field(body,t('Snapshot name','نام اسنپ‌شات'))
  const tools=box(body,'tools')
  const save=write(tools,'snapshot',()=>({...server,name:label?.value.trim()}))
  if(doprax){
   save.disabled=true
   label.maxLength=128
   label.oninput=()=>save.disabled=!label.value.trim()
  }
  if(snapshotsOnly)return
  write(tools,'enableBackup',()=>server)
  write(tools,'disableBackup',()=>server)
 }
 async function plans(server,fixed){
  screen(server?titles.resize+' · '+server.serverName:titles.create)
  if(!account.manage)add(body,'aside',messages.cloudDisabled)
  const catalog=await get({cmd:'catalog'})
  if(!catalog)return
  if(doprax)add(body,'small',t('ProVM plans only','فقط پلن‌های ProVM'))
  const countries=catalog.countries||{}
  const ids=keys(catalog.regions)
  if(!ids.length){add(body,'aside',empty);return}
  add(body,'small',region)
  const picker=add(body,server?'div':'details','')
  picker.className='region-picker'
  const selected=server?picker:add(picker,'summary','')
  if(!server){
   const list=box(picker,'region-list')
   for(const id of ids){
    const option=action(list,'',()=>showRegion(id))
    regionLabel(option,id,countries[id],catalog.regions[id])
   }
  }
  add(body,'aside',t('Provider base prices. Availability and final charges are determined by the provider.','قیمت پایه از ارائه‌دهنده دریافت می‌شود. موجودی و مبلغ نهایی را ارائه‌دهنده تعیین می‌کند.'))
  const results=box(body,'cloud-plans')
  function showRegion(id){
   if(!server&&picker.open){picker.open=false;selected.focus()}
   selected.replaceChildren()
   regionLabel(selected,id,countries[id],catalog.regions[id])
   results.replaceChildren()
   const rows=catalog.plans.filter(p=>p.region===id).sort((a,b)=>a.monthly-b.monthly)
   table(results,[t('Plan','پلن'),t('Resources','منابع'),t('Price','قیمت'),''],rows.map(p=>[p.name||p.id,hardware(p),price(p),cell=>{
    if(!account.manage)return
    if(server)write(cell,'resize',()=>({...server,plan:p.id,region:p.region}))
    else action(cell,titles.create,()=>create(p,catalog.images,countries[id],catalog.projects,catalog.regions[id]))
   }]))
  }
  const first=ids.find(id=>catalog.plans.some(p=>p.region===id))
  showRegion(server?fixed:first||ids[0])
 }
 function create(plan,images,code,projects,locationName){
  screen(titles.create)
  regionLabel(body,plan.region,code,locationName)
  const parent=body
  if(manageIt&&!keys(projects).length){add(parent,'aside',t('Create a project in ManageIt first.','ابتدا در ManageIt یک پروژه بسازید.'));return}
  const project=manageIt?choice(parent,t('Project','پروژه'),entries(projects)):null
  add(parent,'p',[plan.name||plan.id,hardware(plan),price(plan)].join(' · '))
  const label=field(parent,manageIt?t('Server name · 6–63 letters, digits or hyphens','نام سرور · ۶ تا ۶۳ حرف انگلیسی، عدد یا خط تیره'):t('Server name · 3–63 letters, digits or hyphens','نام سرور · ۳ تا ۶۳ حرف انگلیسی، عدد یا خط تیره'))
  const valid=images.filter(i=>(!i.arch||i.arch===plan.arch)&&(!i.regions||i.regions.includes(plan.region)))
  if(!valid.length){add(parent,'aside',empty);return}
  const image=choice(parent,t('Operating system','سیستم‌عامل'),valid.map(i=>[i.id,i.name]))
  add(parent,'small',t('Password login · no SSH keys will be added.','ورود با رمز عبور · کلید SSH اضافه نمی‌شود.'))
  let auto=null
  if(sshEnabled&&manageIt)auto=manageSSHChoice(parent)
  else if(sshEnabled&&['Hetzner','Linode'].includes(account.provider)){
   const line=add(parent,'label','')
   auto=add(line,'input','')
   auto.type='checkbox'
   auto.checked=true
   add(line,'span',t('Save the initial root password encrypted in Servers','ذخیرهٔ رمز اولیه root به‌صورت رمزنگاری‌شده در سرورها'))
  }
  const button=write(parent,'create',()=>({autoSSH:auto?.checked,name:label.value.trim(),project:project?.value,region:plan.region,plan:plan.id,image:image.value,
      imageName:image.selectedOptions[0].text}))
  dialogFooter(parent,[button])
  label.oninput=()=>button.disabled=(manageIt&&label.value.trim().length<6)||!/^[A-Za-z0-9][A-Za-z0-9-]{1,61}[A-Za-z0-9]$/.test(label.value.trim())
  label.oninput()
 }
 return {plans,keysPage,machineMenu}
}
