if(localStorage.theme==="dark")document.body.classList.add("dark")
const fa = document.documentElement.lang === 'fa'
const t = (en, persian) => fa ? persian : en
const $ = s => document.querySelector(s)
const messages = {
  denied:t('Sign-in failed','ورود ناموفق بود'),
  rate:t('Rate limit reached. Try again later.','تعداد درخواست‌ها زیاد است. کمی بعد دوباره تلاش کنید.'),
  invalid:t('Check the input and try again.','ورودی را بررسی و دوباره تلاش کنید.'),
  label:t('Enter a name of 1–80 characters.','نام باید بین ۱ تا ۸۰ نویسه باشد.'),
  address:t('Enter an IP address or hostname without a port or scheme.','IP یا نام میزبان را بدون پورت و پروتکل وارد کنید.'),
  country:t('Use a valid two-letter country code such as DE.','کد دوحرفی معتبر کشور مثل DE وارد کنید.'),
  region:t('Region must be 1–100 characters.','طول منطقه باید ۱ تا ۱۰۰ نویسه باشد.'),
  notes:t('Notes are limited to 5000 characters.','یادداشت حداکثر ۵۰۰۰ نویسه است.'),
  credentials:t('Check the token and its permissions for this action.','توکن و مجوز آن برای این عملیات را بررسی کنید.'),
  selection:t('Select at least one current server.','حداقل یک سرور از فهرست انتخاب کنید.'),
  provider:t('Check the provider name or choose a supported integration.','نام ارائه‌دهنده را بررسی یا سرویس پشتیبانی‌شده را انتخاب کنید.'),
  endpoints:t('Choose two different servers with distinct addresses.','دو سرور با آدرس متفاوت انتخاب کنید.'),
  port:t('Enter different ports between 1024 and 65535.','پورت‌های متفاوت بین ۱۰۲۴ و ۶۵۵۳۵ وارد کنید.'),
  cidr:t('Use two non-overlapping private IPv4 networks in CIDR notation.','دو شبکه خصوصی IPv4 بدون هم‌پوشانی با قالب CIDR وارد کنید.'),
  busy:t('Only stopped profiles can be edited.','فقط پروفایل متوقف قابل ویرایش است.'),
  active:t('Active','فعال'), offline:t('External access is disabled. Choose sample data.','دسترسی بیرونی غیرفعال است. داده نمونه را انتخاب کنید.')
}
const loginTheme = $('#login-theme')
if (loginTheme) {
  const updateLabel = () => {
    loginTheme.textContent = document.body.classList.contains('dark')
      ? t('☀ Light mode','☀ حالت روشن') : t('☾ Dark mode','☾ حالت تاریک')
  }
  updateLabel()
  loginTheme.onclick = () => {
    localStorage.theme = document.body.classList.toggle('dark') ? 'dark' : 'light'
    updateLabel()
  }
}
$('#lang').onclick = () => {
  document.cookie = 'lang=' + t('fa','en') + '; Path=/; Max-Age=31536000; SameSite=Strict'
  location.reload()
}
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
const actionMessages={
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
}
const reloadActions=new Set(['login','logout','settings','security','note','restore','account','removeProvider','removeCDN','tunnel','removeTunnel','link'])
const flash=sessionStorage.getItem('panelFlash')
sessionStorage.removeItem('panelFlash')
if(Object.hasOwn(actionMessages,flash))notify(actionMessages[flash])
const applyFailure=sessionStorage.tunnelApplyError
sessionStorage.removeItem('tunnelApplyError')
if(applyFailure)setTimeout(()=>notify(messages[applyFailure]||t('Could not apply tunnel settings. Check the tunnel status.','اعمال تنظیمات ناموفق بود. وضعیت تونل را بررسی کنید.'),'failure'),0)
function apiNotice(op,payload,result){
 if(result.confirm)return
 if(op==='tunnel'&&payload.apply){
  if(result.data?.error)sessionStorage.tunnelApplyError=result.data.error
  else sessionStorage.panelFlash=result.data?.action==='restart'?'tunnelRestarted':'tunnelStarted'
  return
 }
 if(op==='logout')sessionStorage.removeItem('pendingSSH')
 if(op==='cloud'&&payload.confirm){
  if(result.data?.linkFailed)notify(messages.createdConflict,'failure')
  else notify(t('Provider request accepted','درخواست توسط ارائه‌دهنده پذیرفته شد'))
 }else if(op==='link'&&result.data?.error){
  notify(messages[result.data.error]||t('Tunnel operation failed','عملیات تونل ناموفق بود'),'failure')
 }else if(reloadActions.has(op))sessionStorage.setItem('panelFlash',op)
 else if(actionMessages[op])notify(actionMessages[op])
}
async function api(op, payload = {}, full = false, quiet = false, signal, errorTarget) {
  if (!quiet) alertBox.hidden = true
  try {
    const response = await fetch('/api/' + op, {method:'POST',signal,
      headers:{'Content-Type':'application/json','X-CSRF':$('meta[name=csrf]').content},
      body:JSON.stringify(payload)})
    const result = await response.json()
    if (result.error === 'login') return location.reload()
    // A failed remote start can already have saved the profile. Reconcile
    // the table instead of leaving a creation form that would duplicate it.
    if (!response.ok && op==='tunnel' && payload.apply && result.data?.id && result.data.error){
      apiNotice(op,payload,result)
      return result.data
    }
    if (!response.ok) throw Error(result.error)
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

function renderNotes(state) {
  const form = $('#note')
  const selected=new Set(Array.from(form.elements.servers.selectedOptions,o=>o.value))
  form.elements.servers.replaceChildren()
  $('#notes').replaceChildren()
  for (const [id,item] of Object.entries(state.servers)) {
    form.elements.servers.add(new Option(serverName(item),id,false,selected.has(id)))
  }
  for (const note of Object.values(state.notes)) {
    const card = add($('#notes'),'div','')
    add(card,'p',note.text).dir = 'auto'
    add(card,'small',note.servers.map(id=>serverName(state.servers[id])).join(' · '))
  }
  if (!Object.keys(state.notes).length) $('#notes').textContent = t('No notes yet','هنوز یادداشتی ثبت نشده است')
  form.onsubmit = async e => {
    e.preventDefault()
    const data = new FormData(form)
    if (await api('note',{text:data.get('text'),servers:data.getAll('servers')})) location.reload()
  }
}

if ($('#backup')) $('#backup').onsubmit = async e => {
  e.preventDefault()
  const form = e.target
  const password = form.elements.key.value
  if (e.submitter?.value === 'export') {
    const result = await api('export',{password})
    if (!result) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([result.file],{type:'application/octet-stream'}))
    a.download = 'lightnet.lnb'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href),10000)
    form.reset()
    return
  }
  const archive = form.elements.archive.files[0]
  if (!archive || archive.size > 8*1024*1024) return notify(t('Select a backup under 8 MiB','پشتیبان کوچک‌تر از ۸ مگابایت انتخاب کنید'),'failure')
  const payload = {password,file:await archive.text()}
  const preview = await api('restore',payload,true)
  if (!preview) return
  const labels = {servers:t('Servers','سرورها'), notes:t('Notes','یادداشت‌ها'),
    settings:t('Settings','تنظیمات'), tunnels:t('Tunnels','تونل‌ها'), accounts:t('Accounts','حساب‌ها')}
  const fields = Object.entries(preview.data).filter(([k])=>labels[k]).map(([k,v])=>[labels[k],v])
  if (await askPanel(t('Restore backup?','پشتیبان بازیابی شود؟'),
    t('This replaces panel data and clears saved integration and SSH credentials. Restored tunnels stay stopped.','داده‌های پنل جایگزین و دسترسی‌های ذخیره‌شدهٔ سرویس‌ها و SSH پاک می‌شوند. تونل‌های بازیابی‌شده متوقف می‌مانند.'),
    t('Restore backup','بازیابی پشتیبان'),fields,true)) {
    if (await api('restore',{...payload,confirm:preview.confirm})) location.reload()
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
