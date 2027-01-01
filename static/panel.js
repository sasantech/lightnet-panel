if(localStorage.theme==="dark")document.body.classList.add("dark")
let fa = document.documentElement.lang === 'fa'
const t = (en, persian) => fa ? persian : en
const $ = s => document.querySelector(s)
// Keep the original text nodes and controls, including typed values and file inputs.
const localizedText=Array.from(document.querySelectorAll('[data-i18n]'),el=>{
 const node=el.firstChild
 const pair=JSON.parse(el.dataset.i18n)
 el.replaceWith(node)
 return {node,pair}
})
const languageBindings=[]
function localize(draw){
 languageBindings.push(draw)
 draw()
}
function changeLanguage(language){
 if(!['en','fa'].includes(language))return
 document.cookie='lang='+language+'; Path=/; Max-Age=31536000; SameSite=Strict'
 if(document.documentElement.lang===language)return
 fa=language==='fa'
 document.documentElement.lang=language
 document.documentElement.dir=fa?'rtl':'ltr'
 for(const {node,pair} of localizedText)node.data=t(...pair)
 for(const draw of languageBindings)draw()
 document.dispatchEvent(new Event('panel-language'))
}
let messages
localize(()=>{messages = {
  denied:t('Sign-in failed','ورود ناموفق بود'),
  rate:t('Rate limit reached. Try again later.','تعداد درخواست‌ها زیاد است. کمی بعد دوباره تلاش کنید.'),
  backupRunning:t('Stop all tunnels before restoring a backup.','قبل از بازیابی بکاپ، همهٔ تونل‌ها را متوقف کنید.'),
  backupUnavailable:t('Automatic backup unavailable. Check the backup service and file.','بکاپ خودکار در دسترس نیست. سرویس بکاپ و فایل را بررسی کنید.'),
  backupSize:t('Backup exceeds the restore limit.','حجم بکاپ از حد مجاز بازیابی بیشتر است.'),
  invalid:t('Check the input and try again.','ورودی را بررسی و دوباره تلاش کنید.'),
  label:t('Enter a name of 1–80 characters.','نام باید بین ۱ تا ۸۰ نویسه باشد.'),
  address:t('Enter an IP address or hostname without a port or scheme.','IP یا نام میزبان را بدون پورت و پروتکل وارد کنید.'),
  country:t('Use a valid two-letter country code such as DE.','کد دوحرفی معتبر کشور مثل DE وارد کنید.'),
  region:t('Region must be 1–100 characters.','طول منطقه باید ۱ تا ۱۰۰ نویسه باشد.'),
  noteChanged:t('Note changed or deleted. Copy your draft and reopen the note.','یادداشت تغییر کرده یا حذف شده است. پیش‌نویس را کپی کرده و یادداشت را دوباره باز کنید.'),
  notes:t('Notes are limited to 5000 characters.','یادداشت حداکثر ۵۰۰۰ نویسه است.'),
  credentials:t('Check the token and its permissions for this action.','توکن و مجوز آن برای این عملیات را بررسی کنید.'),
  selection:t('Select at least one current server.','حداقل یک سرور از فهرست انتخاب کنید.'),
  provider:t('Check the provider name or choose a supported integration.','نام ارائه‌دهنده را بررسی یا سرویس پشتیبانی‌شده را انتخاب کنید.'),
  endpoints:t('Choose two different servers with distinct addresses.','دو سرور با آدرس متفاوت انتخاب کنید.'),
  port:t('Enter different ports between 1024 and 65535.','پورت‌های متفاوت بین ۱۰۲۴ و ۶۵۵۳۵ وارد کنید.'),
  cidr:t('Use two non-overlapping private IPv4 networks in CIDR notation.','دو شبکه خصوصی IPv4 بدون هم‌پوشانی با قالب CIDR وارد کنید.'),
  busy:t('Only stopped profiles can be edited.','فقط پروفایل متوقف قابل ویرایش است.'),
  active:t('Active','فعال'), offline:t('External access is disabled. Choose sample data.','دسترسی بیرونی غیرفعال است. داده نمونه را انتخاب کنید.')
}})
const loginTheme = $('#login-theme')
if (loginTheme) {
  const updateLabel = () => {
    loginTheme.textContent = document.body.classList.contains('dark')
      ? t('☀ Light mode','☀ حالت روشن') : t('☾ Dark mode','☾ حالت تاریک')
  }
  localize(updateLabel)
  loginTheme.onclick = () => {
    localStorage.theme = document.body.classList.toggle('dark') ? 'dark' : 'light'
    updateLabel()
  }
}
$('#lang').onclick=()=>changeLanguage(t('fa','en'))
const alertBox = $('[role=alert]')
document.addEventListener('invalid', e => {
  e.target.setCustomValidity(t('Enter a valid value','مقدار معتبر وارد کنید'))
  e.target.oninput = () => e.target.setCustomValidity('')
}, true)
const notices=add(document.body,'div','')
notices.className='panel-notices'
if(notices.showPopover)notices.popover='manual'
function notify(message,type='success'){
 if(!message)return
 if(type!=='failure')notices.querySelectorAll('.failure').forEach(el=>el.remove())
 const prior=[...notices.children].find(el=>el.lastChild.textContent===message)
 if(prior)prior.remove()
 while(notices.childElementCount>=3)notices.firstChild.remove()
 const item=add(notices,'div','')
 item.className='panel-notice '+type
 item.setAttribute('role',type==='failure'?'alert':'status')
 add(item,'b',type==='failure'?'!':type==='info'?'i':'✓').setAttribute('aria-hidden','true')
 add(item,'span',message)
 if(notices.showPopover){
  if(notices.matches(':popover-open'))notices.hidePopover()
  notices.showPopover()
 }
 setTimeout(()=>{
  item.classList.add('leaving')
  setTimeout(()=>{
   item.remove()
   if(!notices.childElementCount&&notices.showPopover)notices.hidePopover()
  },240)
 },type==='failure'?5600:3600)
}
let actionMessages
localize(()=>{actionMessages={
 tunnelStarted:t('Tunnel saved and started','تونل ذخیره و شروع شد'),
 tunnelRestarted:t('Tunnel updated and restarted','تونل به‌روزرسانی و دوباره راه‌اندازی شد'),
 login:t('Signed in','وارد شدید'),logout:t('Signed out','خارج شدید'),
 settings:t('Settings saved','تنظیمات ذخیره شد'),security:t('Sign-in details updated','اطلاعات ورود به‌روز شد'),
 note:t('Note saved','یادداشت ذخیره شد'),export:t('Backup ready','پشتیبان آماده شد'),
 restore:t('Backup restored','پشتیبان بازیابی شد'),account:t('Account saved','حساب ذخیره شد'),
 removeProvider:t('Provider account removed','حساب ارائه‌دهنده حذف شد'),removeCDN:t('CDN disconnected','اتصال CDN قطع شد'),
 test:t('Connection successful','اتصال برقرار شد'),refresh:t('Inventory refreshed','فهرست سرورها به‌روز شد'),
 dns:t('DNS changes saved','تغییرات DNS ذخیره شد'),tunnel:t('Tunnel saved','تونل ذخیره شد'),
 removeTunnel:t('Tunnel removed','تونل حذف شد'),link:t('Tunnel status updated','وضعیت تونل به‌روز شد')
}})
const sessionActions=new Set(['login','logout'])
const flash=sessionStorage.getItem('panelFlash')
sessionStorage.removeItem('panelFlash')
if(Object.hasOwn(actionMessages,flash))notify(actionMessages[flash])
function tunnelFailure(code,host){
 const ssh=['offline','sshFailed','sshAuth','keyChanged','publicOnly','unverified','reenter','operationTimeout'].includes(code)
 const detail=code==='offline'?t('Connection refused or timed out','اتصال رد شد یا مهلت آن تمام شد'):messages[code]
 return [host?.name,host?.address,ssh?t('SSH connection error','خطای اتصال SSH'):'',
  detail||t('Operation failed. Check the server and try again.','عملیات ناموفق بود. سرور را بررسی و دوباره تلاش کنید.')].filter(Boolean).join(' · ')
}
function apiNotice(op,payload,result){
 if(result.confirm)return
 if(op==='autoBackup'&&payload.action==='restore')return notify(actionMessages.restore)
 if(op==='note'&&payload.action==='delete')return notify(t('Note deleted','یادداشت حذف شد'))
 if(op==='tunnel'&&payload.apply){
  if(result.data?.error)notify(tunnelFailure(result.data.error,result.data.server),'failure')
  else notify(result.data?.action==='restart'?actionMessages.tunnelRestarted:actionMessages.tunnelStarted)
  return
 }
 if(op==='logout')sessionStorage.removeItem('pendingSSH')
 if(op==='cloud'&&payload.confirm){
  if(result.data?.linkFailed)notify(messages.createdConflict,'failure')
  else notify(t('Provider request accepted','درخواست توسط ارائه‌دهنده پذیرفته شد'))
 }else if(op==='link'&&result.data?.error){
  notify(messages[result.data.error]||t('Tunnel operation failed','عملیات تونل ناموفق بود'),'failure')
 }else if(sessionActions.has(op))sessionStorage.setItem('panelFlash',op)
 else if(actionMessages[op])notify(actionMessages[op])
}
async function readInstall(response,progress){
 const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
 let pending='',final
 try{
  while(true){
   const {value,done}=await reader.read()
   if(done)break
   const lines=(pending+value).split('\n')
   pending=lines.pop()
   for(const line of lines){
    const item=JSON.parse(line)
    if(item.stage)progress(item)
    else final=item
   }
  }
  if(pending||!final||(!final.error&&!['current','installed'].includes(final.data?.status)))throw Error('installFailed')
  return final
 }finally{reader.releaseLock()}
}
async function api(op, payload = {}, full = false, quiet = false, signal, errorTarget, progress) {
  if (!quiet) alertBox.hidden = true
  try {
    const csrf=$('meta[name=csrf]').content
    const headers={'Content-Type':'application/json','X-CSRF':csrf}
    if(progress)headers.Accept='application/x-ndjson'
    const response = await fetch('/api/' + op, {method:'POST',signal,headers,
      body:JSON.stringify(payload)})
    const streaming=progress&&response.headers.get('Content-Type')?.includes('application/x-ndjson')
    const result = streaming?await readInstall(response,progress):await response.json()
    if (csrf!==$('meta[name=csrf]').content) return
    if (op==='security'&&response.ok&&result.data?.csrf) $('meta[name=csrf]').content=result.data.csrf
    if (result.error === 'login') return location.reload()
    if(!response.ok&&result.error==='portConflict'&&result.data?.conflicts?.length){
      const conflicts=result.data.conflicts
      const target=$('dialog[open] .port-conflicts')
      if(target){
        showPortConflicts(target,conflicts)
        target.scrollIntoView({block:'nearest'})
      }
      notify(t('Port conflict','تداخل پورت')+' · '+conflictLine(conflicts[0]),'failure')
      return
    }
    // A failed remote start can already have saved the profile. Reconcile
    // the table instead of leaving a creation form that would duplicate it.
    if (!response.ok && op==='tunnel' && payload.apply && result.data?.id && result.data.error){
      apiNotice(op,payload,result)
      return result.data
    }
    if (!response.ok && op==='removeTunnel' && result.data?.cleanupIssues?.length){
      if(!quiet)notify(cleanupMessage(result.data),'failure')
      return
    }
    if((!response.ok||streaming&&result.error)&&(result.server||result.data?.server)){
      if(!quiet){
       const message=tunnelFailure(result.error,result.server||result.data.server)
       if(errorTarget){errorTarget.textContent=message;errorTarget.hidden=false}
       notify(message,'failure')
      }
      return
    }
    if (!response.ok||streaming&&result.error) throw Error(result.error)
    if(!quiet)apiNotice(op,payload,result)
    return full ? result : result.data
  } catch (e) {
    if (quiet||signal?.aborted) return
    const target = errorTarget || $('dialog[open] .error') || alertBox
    target.textContent = messages[e.message] || t('Request failed. Check connectivity and retry.','درخواست انجام نشد. اتصال را بررسی و دوباره تلاش کنید.')
    target.hidden = true
    notify(target.textContent,'failure')
  }
}
function bind(op, prepare = x => x) {
  const form = $('#'+op)
  if (!form) return
  form.onsubmit = async e => {
    e.preventDefault()
    if (await api(op,prepare(Object.fromEntries(new FormData(form))))) location.reload()
  }
}
const reveal = $('#show-password')
if (reveal) {
  const password = $('#login-password')
  const setVisible = visible => {
    password.type = visible ? 'text' : 'password'
    reveal.setAttribute('aria-label', visible ? t('Hide password','پنهان کردن رمز عبور') : t('Show password','نمایش رمز عبور'))
  }
  localize(()=>setVisible(password.type==="text"))
  reveal.onclick = () => setVisible(password.type === 'password')
  window.addEventListener('pagehide', () => setVisible(false))
  bind('login', data => {
    setVisible(false)
    return {...data, remember:data.remember === 'yes'}
  })
}
function add(parent, tag, text) {
  const el = document.createElement(tag)
  el.textContent = text
  parent.append(el)
  return el
}
function askPanel(title,message,accept='',fields=[],danger=false){
 const dialog=add(document.body,'dialog','')
 dialog.className='panel-question'
 dialog.setAttribute('aria-label',title)
 const card=add(dialog,'div','')
 card.className='server-confirm'
 add(card,'h2',title)
 add(card,'p',message)
 if(fields.length){
  const list=add(card,'dl','')
  for(const [label,value] of fields){
   if(value==null||value==='')continue
   add(list,'dt',label)
   add(add(list,'dd',''),'bdi',value)
  }
 }
 const footer=add(card,'div','')
 footer.className='confirm-actions'
 const cancel=add(footer,'button',accept?t('Cancel','انصراف'):t('Close','بستن'))
 cancel.onclick=()=>dialog.close()
 if(accept){
  const apply=add(footer,'button',accept)
  apply.className=danger?'remove-entry':'primary'
  apply.onclick=()=>dialog.close('yes')
 }
 return new Promise(resolve=>{
  dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='yes')}
  openWindow(dialog)
  cancel.focus()
 })
}
async function render() {
  try {
    const state = await api('state')
    if (!state) throw new Error()
    workspace(state)
    document.body.removeAttribute('data-loading')
    $('#startup').remove()
  } catch {
    $('#startup span').textContent = alertBox.textContent || t('Panel could not load.','پنل بارگذاری نشد.')
    $('#startup').classList.add('failed')
  }
}
if ($('#logout')) {
  $('#logout').onclick = async () => { if (await api('logout',{},true)) location.reload() }
  document.addEventListener('DOMContentLoaded',render)
}

function renderNotes(state,sync){
 const form=$('#note'),list=$('#notes')
 const {servers,text,title}=form.elements
 const selected=new Set([...servers.selectedOptions].map(o=>o.value))
 const hosts=Object.entries(state.servers).sort((a,b)=>serverName(a[1]).localeCompare(serverName(b[1])))
 servers.replaceChildren()
 for(const [id,server] of hosts){
  const option=new Option(serverName(server),id,false,selected.has(id))
  option.title=server.address
  servers.add(option)
 }
 if(!form.notesUI){
  const layout=box(list.parentElement,'notes-layout')
  const library=box(layout,'notes-library')
  layout.append(form)
  const tools=box(library,'notes-tools')
  const search=add(tools,'input','')
  search.type='search'
  search.placeholder=t('Search notes, servers or IP','جست‌وجوی متن، سرور یا IP')
  search.setAttribute('aria-label',search.placeholder)
  const filter=add(tools,'select','')
  filter.setAttribute('aria-label',t('Filter notes','فیلتر یادداشت‌ها'))
  const sort=add(tools,'select','')
  sort.setAttribute('aria-label',t('Sort notes','ترتیب یادداشت‌ها'))
  sort.add(new Option(t('Newest first','جدیدترین'),'new'))
  sort.add(new Option(t('Oldest first','قدیمی‌ترین'),'old'))
  sort.add(new Option(t('By title','عنوان'),'title'))
  const count=add(library,'small','')
  library.append(list)
  const counter=add(text.parentElement,'small','')
  text.oninput=()=>{
   counter.textContent=fmt(text.value.length)+' / '+fmt(50000)
   text.setCustomValidity(text.value&&!text.value.trim()?t('Enter note text','متن یادداشت را وارد کنید'):'')
  }
  text.oninput()
  const cancel=form.querySelector('button[type=button]')
  const heading=form.querySelector('h2')
  let initial=heading.textContent
  const warning=add(form,'small','')
  warning.className='warn'
  const ui=form.notesUI={filter,sort,search,count,warning}
  document.addEventListener('panel-language',()=>{
   initial=t('New note','یادداشت جدید')
   heading.textContent=ui.editing?t('Edit note','ویرایش یادداشت'):initial
   search.placeholder=t('Search notes, servers or IP','جست‌وجوی متن، سرور یا IP')
   search.setAttribute('aria-label',search.placeholder)
   filter.setAttribute('aria-label',t('Filter notes','فیلتر یادداشت‌ها'))
   sort.setAttribute('aria-label',t('Sort notes','ترتیب یادداشت‌ها'))
   sort.options[0].text=t('Newest first','جدیدترین')
   sort.options[1].text=t('Oldest first','قدیمی‌ترین')
   sort.options[2].text=t('By title','عنوان')
   text.oninput()
  })
  ui.reset=()=>{
   form.reset()
   servers.selectedIndex=-1
   text.oninput()
   heading.textContent=initial
   ui.editing=null
   ui.draw()
   cancel.hidden=warning.hidden=true
  }
  cancel.onclick=ui.reset
  ui.start=async(id,n)=>{
   if((text.value||title.value||servers.selectedOptions.length)&&
      !await askPanel(t('Replace draft?','جایگزینی پیش‌نویس؟'),t('Unsaved text will be lost.','متن ذخیره‌نشده از دست می‌رود.'),t('Replace','جایگزینی'),[],true))return
   ui.editing={id,revision:n.revision}
   ui.draw()
   heading.textContent=t('Edit note','ویرایش یادداشت')
   cancel.hidden=false
   warning.hidden=true
   title.value=n.title
   text.value=n.text
   text.oninput()
   for(const option of servers.options)option.selected=n.servers.includes(option.value)
   text.focus()
   form.scrollIntoView({block:'nearest'})
  }
  form.onsubmit=async e=>{
   e.preventDefault()
   const data={...ui.editing,title:title.value.trim(),text:text.value,servers:[...servers.selectedOptions].map(o=>o.value)}
   form.inert=true
   try{
    if(await api('note',data)){
     ui.reset()
     search.value=filter.value=''
     await sync()
    }
   }finally{form.inert=false}
  }
 }
 const ui=form.notesUI
 const {filter,sort,search,count,warning}=ui
 const before=filter.value
 filter.replaceChildren(new Option(t('All notes','همهٔ یادداشت‌ها'),''),new Option(t('Pinned','سنجاق‌شده'),'pin'),
  new Option(t('Unlinked','بدون سرور'),'none'))
 for(const [id,v] of hosts)filter.add(new Option(serverName(v),'host:'+id))
 filter.value=before
 if(filter.selectedIndex<0)filter.selectedIndex=0
 warning.textContent=messages.noteChanged
 warning.hidden=!ui.editing||state.notes[ui.editing.id]?.revision===ui.editing.revision
 function draw(){
  const q=search.value.trim().toLowerCase(),f=filter.value
  const all=Object.entries(state.notes)
  const rows=all.filter(([,n])=>{
   if(f==='pin'&&!n.pinned||f==='none'&&n.servers.length||f.startsWith('host:')&&!n.servers.includes(f.slice(5)))return false
   return !q||[n.title,n.text,...n.servers.flatMap(id=>[serverName(state.servers[id]),state.servers[id]?.address])].join(' ').toLowerCase().includes(q)
  })
  rows.sort(([,a],[,b])=>Number(b.pinned)-Number(a.pinned)||(sort.value==='title'?
    (a.title||a.text).localeCompare(b.title||b.text):(sort.value==='old'?1:-1)*(a.updated-b.updated)))
  list.replaceChildren()
  count.textContent=fmt(rows.length)+' / '+fmt(all.length)
  if(!rows.length)add(list,'small',all.length?t('No matching notes','یادداشتی پیدا نشد'):t('No notes yet','هنوز یادداشتی ثبت نشده است'))
  for(const [id,n] of rows){
   const card=box(list,'note-card')
   const header=box(card,'note-head')
   if(n.pinned)badge(header,t('Pinned','سنجاق‌شده'))
   if(n.title)add(header,'strong',n.title).dir='auto'
   if(n.updated)add(header,'small',date(n.updated/1000))
   add(card,'p',n.text).dir='auto'
   const linked=box(card,'note-links')
   for(const key of n.servers)badge(linked,serverName(state.servers[key]))
   const actions=box(card,'note-actions')
   const data={id,revision:n.revision}
   action(actions,edit,()=>ui.start(id,n))
   action(actions,t('Copy','کپی'),async()=>{
    try{await navigator.clipboard.writeText(n.text);notify(t('Copied','کپی شد'))}
    catch{notify(t('Clipboard unavailable','دسترسی به کلیپ‌بورد ممکن نیست'),'failure')}
   })
   action(actions,n.pinned?t('Unpin','برداشتن سنجاق'):t('Pin','سنجاق'),async()=>{
    if(await api('note',{...data,action:'pin'}))await sync()
   }).disabled=ui.editing?.id===id
   const removeNote=action(actions,t('Delete','حذف'),async()=>{
    const request={...data,action:'delete'}
    const preview=await api('note',request,true)
    if(!preview?.confirm||!await askPanel(t('Delete note?','حذف یادداشت؟'),t('Linked servers are unaffected.','سرورهای مرتبط تغییر نمی‌کنند.'),
       t('Delete note','حذف یادداشت'),[[t('Note','یادداشت'),n.title||n.text.slice(0,90)]],true))return
    if(await api('note',{...request,confirm:preview.confirm}))await sync()
   })
   removeNote.className="danger"
   removeNote.disabled=ui.editing?.id===id
  }
 }
 ui.draw=draw
 search.oninput=filter.onchange=sort.onchange=draw
 draw()
}
if ($('#backup')) {
 const form=$('#backup'), key=form.elements.key, saved=form.elements.stored
 const reveal=$('#reveal-key')
 function visible(show){
  key.type=show?'text':'password'
  reveal.textContent=show?t('Hide','مخفی کردن'):t('Show','نمایش')
  reveal.setAttribute('aria-pressed',String(show))
 }
 function generated(active){
  $('#key-reminder').hidden=!active
  saved.required=active
  saved.checked=false
 }
 $('#generate-key').onclick=async()=>{
  if(key.value&&!await askPanel(t('Replace recovery key?','جایگزینی رمز؟'),t('Save the current key first.','ابتدا رمز فعلی را ذخیره کنید.'),t('Replace','جایگزینی')))return
  const bytes=crypto.getRandomValues(new Uint8Array(32))
  key.value=btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','')
  visible(false)
  generated(true)
 }
 localize(()=>visible(key.type==="text"))
 reveal.onclick=()=>visible(key.type==='password')
 $('#copy-key').onclick=async()=>{
  if(!key.value)return key.focus()
  try{await navigator.clipboard.writeText(key.value);notify(t('Copied','کپی شد'))}
  catch{visible(true);key.select();notify(t('Copy the selected password manually','رمز انتخاب‌شده را دستی کپی کنید'),'failure')}
 }
 key.oninput=()=>generated(false)
 form.onreset=()=>{visible(false);generated(false)}
}
if ($('#backup')) $('#backup').onsubmit = async e => {
  e.preventDefault()
  const form = e.target
  const password = form.elements.key.value
  if (e.submitter?.value === 'export') {
    const result = await api('export',{password,includeSecrets:form.elements.includeSecrets.checked})
    if (!result) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([Uint8Array.from(atob(result.file),c=>c.charCodeAt(0))],{type:'application/zip'}))
    a.download = 'lightnet-'+new Date().toISOString().slice(0,10)+'.zip'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href),10000)
    form.reset()
    return
  }
  const archive = form.elements.archive.files[0]
  if (!archive || archive.size > 8*1024*1024) return notify(t('Select a backup under 8 MiB','پشتیبان کوچک‌تر از ۸ مگابایت انتخاب کنید'),'failure')
  const isZip=await archive.slice(0,2).text()==='PK'
  let file
  if(isZip){
    const bytes=new Uint8Array(await archive.arrayBuffer())
    let binary=''
    for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768))
    file=btoa(binary)
  }else file=(await archive.text()).trim()
  const payload={password,file}
  if(JSON.stringify(payload).length>8*1024*1024-256)return notify(messages.backupSize,'failure')
  await previewBackup('restore',payload)
}
function backupPrompt(title,detail,accept){
 const dialog=add(document.body,'dialog','')
 dialog.className='panel-question backup-dialog'
 const form=add(dialog,'form','')
 add(form,'h2',title)
 add(form,'p',detail).dir='auto'
 const input=add(add(form,'label',t('Admin password','رمز مدیر')),'input','')
 input.type='password'
 input.autocomplete='current-password'
 input.required=true
 const footer=box(form,'confirm-actions')
 action(footer,t('Cancel','انصراف'),()=>dialog.close())
 add(footer,'button',accept).type='submit'
 return new Promise(resolve=>{
  form.onsubmit=e=>{e.preventDefault();dialog.close('yes')}
  dialog.onclose=()=>{
   const value=dialog.returnValue==='yes'?input.value:''
   input.value=''
   dialog.remove()
   resolve(value)
  }
  openWindow(dialog)
  input.focus()
 })
}

async function viewBackupKey(){
 const password=await backupPrompt(t('Automatic backup key','رمز بکاپ خودکار'),
  t('This key unlocks all automatic backups created with it.','این رمز همهٔ بکاپ‌های خودکار ساخته‌شده با آن را باز می‌کند.'),t('Show','نمایش'))
 if(!password)return
 const data=await api('autoBackup',{action:'key',password})
 if(!data||location.hash.split('?')[0]!=='#backup')return
 const dialog=add(document.body,'dialog','')
 dialog.className='panel-question backup-dialog'
 add(dialog,'h2',t('Automatic backup key','رمز بکاپ خودکار'))
 const key=add(dialog,'input','')
 key.readOnly=true
 key.dir='ltr'
 key.setAttribute('aria-label',t('Recovery key','کلید بازیابی'))
 key.value=data.key
 add(dialog,'small',t('Closes in 30 seconds. Save the key separately.','تا ۳۰ ثانیهٔ دیگر بسته می‌شود. کلید را جدا نگه دارید.'))
 const footer=box(dialog,'confirm-actions')
 action(footer,t('Copy','کپی'),async()=>{
  try{await navigator.clipboard.writeText(key.value);notify(t('Copied','کپی شد'))}
  catch{key.select();notify(t('Copy manually','دستی کپی کنید'),'failure')}
 })
 action(footer,t('Close','بستن'),()=>dialog.close())
 const hide=()=>dialog.close()
 const timer=setTimeout(hide,30000)
 window.addEventListener('hashchange',hide)
 dialog.onclose=()=>{
  window.removeEventListener('hashchange',hide)
  clearTimeout(timer)
  key.value=data.key=''
  dialog.remove()
 }
 openWindow(dialog)
}

async function loadBackups(section){
 let panel=section.querySelector('.auto-backups')
 if(!panel){
  panel=box(section,'auto-backups')
  const head=box(panel,'auto-head')
  add(head,'h2',t('Automatic backups','بکاپ‌های خودکار'))
  action(head,t('Show backup key','نمایش رمز بکاپ'),viewBackupKey)
  action(head,t('Refresh','تازه‌سازی'),()=>loadBackups(section))
  add(panel,'small',t('Encrypted ZIP files only. Older unencrypted TAR files are not listed.','فقط فایل‌های ZIP رمزگذاری‌شده نمایش داده می‌شوند. فایل‌های TAR قدیمی در این فهرست نیستند.'))
  box(panel,'auto-list')
 }
 if(panel.dataset.busy==='yes')return
 panel.dataset.busy='yes'
 const list=panel.querySelector('.auto-list')
 list.textContent=t('Loading…','در حال بارگذاری…')
 const result=await api('autoBackup',{action:'list'},false,true)
 panel.dataset.busy='no'
 panel.querySelector('button').disabled=!result?.items.length
 list.textContent=!result?messages.backupUnavailable:result.items.length?'':t('No automatic ZIP backups yet.','هنوز بکاپ خودکار ZIP ساخته نشده است.')
 for(const item of result?.items||[]){
  const row=box(list,'auto-row')
  const info=box(row,'auto-info')
  add(info,'strong',date(item.created))
  add(info,'small',item.name+' · '+Math.ceil(item.size/1024)+' KiB').dir='ltr'
  const controls=box(row,'auto-controls')
  const ref={name:item.name,revision:item.revision}
  action(controls,t('Download','دانلود'),async()=>{
   try{
    const response=await fetch('/api/autoBackup',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':$('meta[name=csrf]').content},body:JSON.stringify({...ref,action:'download'})})
    if(!response.ok)throw Error()
    const link=document.createElement('a')
    link.href=URL.createObjectURL(await response.blob())
    link.download=item.name
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),10000)
   }catch{notify(messages.backupUnavailable,'failure')}
  })
  action(controls,t('Restore','بازیابی'),async()=>{
   const password=await backupPrompt(t('Preview restore','پیش‌نمایش بازیابی'),item.name,t('Continue','ادامه'))
   if(password)await previewBackup('autoBackup',{...ref,action:'restore',password})
  })
  action(controls,t('Delete','حذف'),async()=>{
   const password=await backupPrompt(t('Permanently delete this backup?','این بکاپ برای همیشه حذف شود؟'),item.name,t('Delete backup','حذف بکاپ'))
   if(password&&await api('autoBackup',{...ref,action:'delete',password,confirm:true})){
    notify(t('Backup deleted','بکاپ حذف شد'))
    await loadBackups(section)
   }
  }).className='danger'
 }
}

async function previewBackup(op,payload){
  const preview = await api(op,payload,true)
  if (!preview) return
  const labels = {credentials:t('Saved credentials','دسترسی‌های ذخیره‌شده'),servers:t('Servers','سرورها'), notes:t('Notes','یادداشت‌ها'),
    settings:t('Settings','تنظیمات'), tunnels:t('Tunnels','تونل‌ها'), accounts:t('Accounts','حساب‌ها')}
  const fields = Object.entries(preview.data).filter(([k])=>labels[k]).map(([k,v])=>[labels[k],v])
  if (await askPanel(t('Restore backup?','پشتیبان بازیابی شود؟'),
    'credentials' in preview.data ? t('Replace panel data and credentials, including saved SSH logins? Verify SSH fingerprints again. Tunnels and Telegram stay off. Admin login is unchanged.','داده‌ها و دسترسی‌ها از جمله ورودهای SSH جایگزین شوند؟ اثر انگشت SSH را دوباره بررسی کنید. تونل‌ها و تلگرام خاموش می‌مانند. حساب مدیر تغییر نمی‌کند.') :
    t('This replaces panel data and clears saved integration and SSH credentials. Restored tunnels stay stopped.','داده‌های پنل جایگزین و دسترسی‌های ذخیره‌شدهٔ سرویس‌ها و SSH پاک می‌شوند. تونل‌های بازیابی‌شده متوقف می‌مانند.'),
    t('Restore backup','بازیابی پشتیبان'),fields,true)) {
    if (await api(op,{...payload,confirm:preview.confirm})) {
      $('#backup').reset()
      sessionStorage.removeItem('pendingSSH')
      syncPanel({restore:true})
    }
  }
}

// Keep controls inside their original form so native validation and Enter still work.
function dialogFooter(parent,buttons){
 const row=add(parent,'div','')
 row.className='window-actions'
 row.append(...buttons)
 return row
}
async function dismissWindow(dialog){
 if(dialog.dataset.checking||dialog.querySelector('[aria-busy=true]:not([data-test-run])'))return
 const changed=dialog.querySelector('[data-edited]')
 if(changed){
  dialog.dataset.checking='1'
  const discard=await askPanel(t('Discard changes?','تغییرات کنار گذاشته شود؟'),
   t('Your changes have not been saved.','تغییرات شما ذخیره نشده است.'),t('Discard','کنار گذاشتن'),[],true)
  delete dialog.dataset.checking
  if(!discard||!dialog.contains(changed))return
 }
 dialog.close()
}
function openWindow(dialog){
 const title=dialog.querySelector('h2')
 if(title&&!title.closest('.window-title')){
  const bar=document.createElement('div')
  bar.className='window-title'
  title.before(bar)
  bar.append(title)
  const close=add(bar,'button','×')
  close.type='button'
  close.setAttribute('aria-label',dialog.classList.contains('cloud-dialog')?t('Close','بستن'):t('Close window','بستن پنجره'))
  close.onclick=()=>dismissWindow(dialog)
  dialog.setAttribute('aria-label',title.textContent)
 }
 dialog.classList.toggle('large-window',!!dialog.querySelector('form,.choices,.cloud-body,.sheet,pre,.screen,.pulse-detail'))
 dialog.oncancel=e=>{e.preventDefault();dismissWindow(dialog)}
 dialog.oninput=e=>{
  if(!dialog.querySelector('.cloud-review')&&e.target.closest('form:not(.engine-form),.cloud-body')&&!e.target.readOnly)
   e.target.dataset.edited='1'
 }
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
async function busyAction(button,callback,event){
 if(button.getAttribute('aria-busy')==='true')return
 button.setAttribute('aria-busy','true')
 try{return await callback(event)}
 finally{button.removeAttribute('aria-busy')}
}
