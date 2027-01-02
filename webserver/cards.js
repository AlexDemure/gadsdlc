 const glyphs={
  play:"M5 4v16l14-8z",login:"M10 5V3h10v18H10v-2M3 12h12m-5-5 5 5-5 5",unlink:"M4 4l16 16M14 5l1-1a4 4 0 0 1 6 6l-3 3M10 19l-1 1a4 4 0 0 1-6-6l3-3",refresh:"M20 5v6h-6M4 19v-6h6M5 8a8 8 0 0 1 15 3M4 13a8 8 0 0 0 15 3",
  open:'M14 4h6v6M20 4 10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5',
  copy:'M9 9h11v12H9zM15 6V3H4v12h2',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
  ok:'m4 12 5 5L20 6',error:'M6 6l12 12M18 6 6 18'
 };
 function paint(element,symbol){
  element.innerHTML='<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+glyphs[symbol]+'"/></svg>';
 }
 function action(label,url,symbol='open'){
  const a=url?linkTo('',url):button('');a.className='compact';a.title=label;a.setAttribute('aria-label',label);paint(a,symbol);return a;
 }
 function compact(element,label,symbol){
  element.title=label;element.setAttribute('aria-label',label);
  element.classList.add('compact');paint(element,symbol);return element;
 }
 function signal(state,title){
  const light=node('span',null,'indicator');light.dataset.state=state;
  light.setAttribute('role','status');light.setAttribute('aria-label',title);light.title=title;return light;
 }
 function clientCard(key,name,type,download,url,relayUrl,ssh,watch){
  const item=node('article',null,'clientBox panel'),line=node('div',null,'clientTop'),label=node('span',name);
  label.append(node('small',type));line.append(icon(key,name),label,indicator(key==='happier'?'happier':'coder'));
  if(download){
   const get=action('Скачать '+name,download,'download');get.append(node('span','Скачать'));get.classList.add('download');line.append(get);
  }
  const play=action('Инструкция по '+name,null,'play');play.onclick=watch;
  line.append(play,action(key==='happier'?'Открыть Happier':'Открыть Coder',url));item.append(line);
  const title=key==='happier'?'Адрес Relay':'Подключение к Coder';
  const values=key==='happier'?[relayUrl]:['coder login '+coder,'coder list',...(key==='orca'?ssh:['coder config-ssh --no-wildcard',...ssh])];
  const heading=node('small',title);item.append(heading);
  const code=node('code',values[0]),copy=action('Скопировать '+title,null,'copy'),field=node('div',null,'field');
  if(values.length>1){
   const select=node('select');select.setAttribute('aria-label','Команды Coder для '+name);
   for(const cmd of values)select.append(new Option(cmd.startsWith('coder login')?'Вход в Coder':cmd==='coder list'?'Список рабочих мест':cmd==='coder config-ssh --no-wildcard'?'Настройка SSH':cmd.slice(10),cmd));
   select.onchange=()=>{code.textContent=select.value};heading.replaceWith(select);
  }
  copy.onclick=async()=>{
   copy.disabled=true;
   try{await navigator.clipboard.writeText(code.textContent);paint(copy,'ok')}
   catch{paint(copy,'error')}
   setTimeout(()=>{paint(copy,'copy');copy.disabled=false},1600);
  };
  field.append(code,copy);item.append(field);return item;
 }
 function connectionCard(key,label,url,light){
  const item=node('div',null,'accessCell accountGroup'),title=node('div',null,'clientTop');
  title.append(icon(key,label),node('strong',label));
  if(light)title.append(light);
  if(url)title.append(action('Открыть '+label,url));
  item.append(title);return item;
 }
