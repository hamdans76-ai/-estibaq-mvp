'use strict';
let fieldGeneration = 0;
const fieldTabs = [
  'مركز القيادة', 'الفروع والخدمات', 'مصادر الرصد', 'رادار المخاطر',
  'مركز الإنذار المبكر', 'التحليل الذكي', 'المعالجة والتحسين', 'قياس التميز', 'التقارير'
];

function fieldButton(label, click, cls='secondary') {
  const button=txt('button',label,cls);
  button.type='button';
  button.onclick=click;
  return button;
}

function fieldInput(parent, name, title, type, options={}) {
  const label=txt('label',title,'field');
  const input=document.createElement(type==='select'?'select':'input');
  if (type!=='select') input.type=type;
  Object.assign(input,{name,required:true},options);
  label.append(input);
  parent.append(label);
  return input;
}

function downloadReport(name, rows) {
  const quote=value=>{
    let s=String(value??'');
    if(typeof value==='string' && /^[\s\u0000-\u001f]*[=+@-]/.test(s)) s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  const csv=rows.map(row=>row.map(quote).join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a');
  a.href=url; a.download=name+'.csv'; a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}

function importCounts(text) {
  const header='day,branch_no,topic,orders,affected';
  const lines=text.replace(/^\uFEFF/,'').trim().split(/\r?\n/);
  if (lines.shift().replaceAll('"','')!==header || !lines.length || lines.length>100)
    throw Error('استخدم أعمدة القالب بالترتيب نفسه، مع صف واحد إلى 100 صف.');
  return lines.map((line,i)=>{
    const fields=line.split(',').map(s=>s.trim().replace(/^"([^"]*)"$/,'$1'));
    const [day,branch,topic,orders,affected]=fields;
    if (fields.length!==5 || !/^\d{4}-\d\d-\d\d$/.test(day) || !/^[a-z]+$/.test(topic) ||
        ![branch,orders,affected].every(v=>/^\d+$/.test(v))) throw Error('تحقق من صف الملف رقم '+(i+2));
    return {day,branch_no:Number(branch),topic,orders:Number(orders),affected:Number(affected)};
  });
}

async function renderWorkspace(business) {
  const generation=++fieldGeneration;
  const active=()=>generation===fieldGeneration;
  const root=el('fieldModules');
  const nav=txt('nav','','workspace-nav'), content=txt('div',''), feedback=txt('div','');
  nav.setAttribute('aria-label','أقسام المنشأة');
  feedback.setAttribute('role','status');
  const tools=txt('div','','row');
  const refresh=fieldButton('تحديث البيانات',()=>load());
  const add=fieldButton('إضافة رصد',()=>select(2),'primary');
  tools.append(add, refresh);
  root.replaceChildren(nav,tools,feedback,content);
  let data, selected=0, busy=false, branch='', topic='';
  const branchName=n=>{const b=business.branches[n-1];return b.name+' · '+b.city};
  const topicName=r=>data.topics[r.topic][0];
  const title=r=>topicName(r)+' — '+branchName(r.branch_no);
  const details=r=>r.day+' · '+r.affected+' من '+r.orders+' · '+r.rate+' لكل ألف';
  const signed=n=>(n>0?'+':'')+n;
  function notify(value) {
    feedback.replaceChildren(...(value?[txt('p',value,'status')]:[]));
  }
  function fail(e) {
    if(!active())return;
    if (e.status===401 || e.status===403) {
      loggedOut(); msg(e.status===401?'انتهت الجلسة. سجل الدخول مجددًا.':e.message);
    } else notify(e.message||'تعذرت قراءة البيانات.');
  }
  async function load(message='') {
    if (busy||!active()) return;
    busy=true; refresh.disabled=true; add.disabled=true;
    notify('جارٍ تحديث الرصد…');
    try {
      const next=await api('field/workspace');
      if(!active())return;
      data=next;
      select(selected);
      notify(message);
    } catch(e) {
      data=null;
      content.replaceChildren();
      fail(e);
    } finally {
      busy=false; refresh.disabled=false; add.disabled=!data;
    }
  }
  function saveForm(form,label,route,build) {
    const btn=txt('button',label);
    btn.type='submit'; form.append(btn);
    form.onsubmit=async e=>{
      e.preventDefault();
      if (busy||!active()) return;
      btn.disabled=true; busy=true; refresh.disabled=true;
      try {
        const payload=await build();
        if(!active())return;
        const result=await api('field/'+route,'POST',payload);
        busy=false;
        await load(route==='counts'?'تم حفظ '+result.saved+' من سجلات الرصد وتحليلها.':'تم حفظ المتابعة.');
      } catch(err) { fail(err); }
      finally {btn.disabled=false; refresh.disabled=false; busy=false;}
    };
  }
  function cards(items) {
    const grid=txt('div','','workspace-grid');
    for(const [label,value,hint] of items){
      const card=txt('article','','panel');
      card.append(txt('span',label,'muted'),txt('div',value??'—','metric'));
      if(hint)card.append(txt('small',hint));
      grid.append(card);
    }
    content.append(grid);
  }
  function empty(list, message) {
    if(!list.length) content.append(panel(message));
    return !list.length;
  }
  function state(r) {
    if(r.alert===null)return 'لا يوجد يوم سابق متصل';
    if(!r.review)return r.alert?'قيد المراجعة':'بلا إنذار';
    if(r.alert)return r.review.problem?'إنذار مؤكد':'إنذار مستبعد';
    return r.review.problem?'مشكلة فائتة':'لا توجد مشكلة';
  }
  function filters() {
    const box=txt('div','','grid');
    const b=fieldInput(box,'branchFilter','الفرع','select',{required:false});
    b.add(new Option('كل الفروع',''));
    business.branches.forEach((_,i)=>b.add(new Option(branchName(i+1),i+1)));
    b.value=branch;
    const t=fieldInput(box,'topicFilter','الموضوع','select',{required:false});
    t.add(new Option('كل الموضوعات',''));
    for(const [code,[name]] of Object.entries(data.topics))t.add(new Option(name,code));
    t.value=topic;
    b.onchange=t.onchange=()=>{branch=b.value;topic=t.value;select(selected)};
    content.append(box);
    return data.rows.filter(r=>(!branch||String(r.branch_no)===branch)&&(!topic||r.topic===topic));
  }
  function intake() {
    const sources=txt('div','','workspace-grid');
    const providers=[
      ['Google Maps','G','https://business.google.com/','إدارة ملف النشاط التجاري والتقييمات'],
      ['TikTok','♪','https://www.tiktok.com/','حساب المنشأة'],
      ['Snapchat','S','https://profile.snapchat.com/','الملف العام'],
      ['Instagram','◎','https://www.instagram.com/','حساب المنشأة المهني'],
      ['X','𝕏','https://x.com/','حساب المنشأة'],
      ['Facebook','f','https://business.facebook.com/','صفحة المنشأة'],
      ['YouTube','▶','https://studio.youtube.com/','قناة المنشأة'],
      ['WhatsApp','☎','https://business.whatsapp.com/','حساب الأعمال']
    ];
    content.append(txt('h4','مركز ربط منصات المنشأة'),txt('p','افتح إدارة حسابك لدى المنصة. هذه روابط تجهيز وليست تفويض OAuth أو ربطًا فعليًا. لا ترسل كلمات المرور إلى استباق.'));
    for(const [name,symbol,url,hint] of providers){
      const card=txt('article','','panel');
      const mark=txt('div',symbol,'metric');mark.setAttribute('aria-hidden','true');
      const link=txt('a','فتح إدارة الحساب');link.href=url;link.target='_blank';link.rel='noopener noreferrer';
      card.append(mark,txt('h4',name),txt('span','غير مرتبط','tag'),txt('p',hint),link);
      sources.append(card);
    }
    content.append(sources,txt('h4','إدخال الرصد المتاح حاليًا'));
    const container=txt('div','','grid');
    const manual=txt('form','','panel'), csv=txt('form','','panel');
    manual.append(txt('h4','الرصد اليومي'));
    const b=fieldInput(manual,'branch_no','الفرع','select');
    business.branches.forEach((_,i)=>b.add(new Option(branchName(i+1),i+1)));
    const t=fieldInput(manual,'topic','تصنيف الشكاوى','select');
    for(const [code,[name]] of Object.entries(data.topics)) t.add(new Option(name,code));
    const d=fieldInput(manual,'day','تاريخ الرصد بتوقيت الرياض','date',{max:data.today,min:'2000-01-01',value:data.today});
    const n=fieldInput(manual,'orders','إجمالي الطلبات','number',{min:1,max:10000000});
    const c=fieldInput(manual,'affected','الطلبات المتأثرة بهذا الموضوع','number',{min:0,max:50000});
    n.oninput=()=>c.max=Math.min(Number(n.value)||50000,50000);
    manual.append(txt('p','سجل الطلب المتأثر مرة واحدة فقط لكل موضوع. لا يمكن استبدال رصد محفوظ.'));
    saveForm(manual,'حفظ وتحليل','counts',()=>({source:'manual',rows:[
      {day:d.value,branch_no:Number(b.value),topic:t.value,orders:Number(n.value),affected:Number(c.value)}
    ]}));
    csv.append(txt('h4','استيراد CSV'),txt('p','استخدم التاريخ YYYY-MM-DD ورقم الفرع ورمز الموضوع وإجمالي الطلبات والمتأثرة. الحد 100 صف. تُحفظ الدفعة كاملة أو تُرفض كاملة.'),
      fieldButton('تنزيل قالب CSV',()=>downloadReport('estibaq-template',[['day','branch_no','topic','orders','affected']])));
    const help=txt('details','');
    help.append(txt('summary','أرقام الفروع ورموز الموضوعات'));
    business.branches.forEach((_,i)=>help.append(txt('p',(i+1)+' · '+branchName(i+1))));
    for(const [code,[name]] of Object.entries(data.topics))help.append(txt('p',code+' · '+name));
    csv.append(help);
    const file=fieldInput(csv,'upload','ملف الرصد','file',{accept:'.csv,text/csv'});
    saveForm(csv,'استيراد وتحليل','counts',async()=>{
      if(file.files[0].size>32768)throw Error('الملف يتجاوز 32 كيلوبايت.');
      return {source:'csv',rows:importCounts(await file.files[0].text())};
    });
    container.append(manual,csv);
    content.append(container,txt('p','مصادر الرصد المتاحة هي الإدخال اليدوي والملفات. لا يوجد اتصال تلقائي بمنصات خارجية.'));
    for(const [code,label] of [['manual','إدخال يدوي'],['csv','ملفات CSV']]) {
      const rows=data.rows.filter(r=>r.source===code);
      content.append(panel(label+' · '+(rows.length?rows.length+' سجل · آخر يوم '+rows[0].day:'لم يُسجّل رصد')));
    }
  }
  function reviewForm(r,box) {
    const more=txt('details','');
    more.append(txt('summary',r.alert?'مراجعة الإنذار':'تقييم يوم بلا إنذار'));
    const form=txt('form','');
    const problem=fieldInput(form,'problem','نتيجة التحقق','select');
    problem.add(new Option('اختر القرار',''));
    problem.add(new Option(r.alert?'تأكيد المشكلة':'تسجيل مشكلة فائتة','yes'));
    problem.add(new Option('استبعاد المشكلة','no'));
    const finding=fieldInput(form,'finding','ما الذي أظهرته المراجعة؟','text',{maxLength:350});
    const group=txt('div','','hidden');
    const action=fieldInput(group,'action','الإجراء المتفق عليه','text',{maxLength:350,required:false});
    const owner=fieldInput(group,'responsible','الفريق المسؤول','text',{maxLength:80,required:false});
    const event=fieldInput(group,'event_at','وقت رصد المشكلة ميدانيًا بالرياض، اختياري','datetime-local',{required:false,min:r.day+'T00:00'});
    problem.onchange=()=>{
      const yes=problem.value==='yes';
      action.required=owner.required=yes;
      group.classList.toggle('hidden',!yes);
      for(const input of group.querySelectorAll('input'))input.disabled=!yes;
    };
    form.append(group,txt('p','سجّل نتيجة المراجعة فقط بعد التحقق. لا تُدرج بيانات عملاء.'));
    saveForm(form,'اعتماد المراجعة','review',()=>{
      const yes=problem.value==='yes';
      return {observation_id:r.id,problem:yes,finding:finding.value,action:yes?action.value:null,
              responsible:yes?owner.value:null,event_at:yes&&event.value?event.value+'+03:00':null};
    });
    more.append(form);box.append(more);
  }
  function risk(r,review=false) {
    const box=txt('article','','panel');
    box.append(txt('span',state(r),'tag'),txt('h4',title(r)),txt('p',details(r)));
    if(r.before!==null)box.append(txt('p','اليوم السابق '+r.before+' لكل ألف · الفرق '+signed(Number((r.rate-r.before).toFixed(3)))));
    if(r.alert)box.append(txt('p','احتمال الزيادة تحت فرض ثبات المعدل '+(r.p<.0001?'أقل من 0.0001':r.p.toFixed(4))),
      txt('p','خطوة تحقق مقترحة · '+data.topics[r.topic][1]));
    if(r.review)box.append(txt('p','نتيجة المراجعة · '+r.review.finding));
    else if(review&&r.alert!==null)reviewForm(r,box);
    content.append(box);
  }
  function actionCard(r) {
    const review=r.review, done=review.completion;
    const box=txt('article','','panel');
    box.append(txt('span',done?'مكتمل':'قيد التنفيذ','tag'),txt('h4',title(r)),txt('p',details(r)),
      txt('p',review.action+' · '+review.responsible),txt('p',review.finding));
    if(!done) {
      const form=txt('form','');
      const note=fieldInput(form,'note','نتيجة التنفيذ','text',{maxLength:350});
      const minutes=fieldInput(form,'minutes_saved','وقت موفر بالدقائق، اختياري','number',{required:false,min:0,max:1000000});
      const sar=fieldInput(form,'saving_sar','توفير بالريال، اختياري','number',{required:false,min:0,max:100000000});
      saveForm(form,'تسجيل الإنجاز','complete',()=>({observation_id:r.id,note:note.value,
        minutes_saved:minutes.value===''?null:Number(minutes.value),saving_sar:sar.value===''?null:Number(sar.value)}));
      box.append(form);
    } else box.append(txt('p','نتيجة التنفيذ · '+done.note));
    const m=r.impact;
    box.append(txt('p',m?('آخر معدل بعد '+(done?'الإنجاز':'المراجعة')+' · '+m.day+' · '+m.rate+' لكل ألف · الفرق '+signed(m.delta)):
      'بانتظار رصد يوم لاحق '+(done?'للإنجاز':'للمراجعة')+' لنفس الفرع والموضوع.','status'));
    content.append(box);
  }
  function report(rows) {
    if(empty(rows,'لا توجد سجلات مطابقة للتقرير.')) return;
    const header=['التاريخ','الفرع','المدينة','الموضوع','المصدر','الطلبات','المتأثرة','السابق لكل ألف','الحالي لكل ألف','النتيجة','المراجعة','الإجراء','الفريق','الإنجاز','تاريخ القياس','المعدل اللاحق','الفرق لكل ألف','الدقائق الموفرة','التوفير بالريال'];
    const values=rows.map(r=>{
      const b=business.branches[r.branch_no-1], v=r.review, d=v?.completion;
      return [r.day,b.name,b.city,topicName(r),r.source,r.orders,r.affected,r.before,r.rate,state(r),v?.finding,v?.action,v?.responsible,d?.note,r.impact?.day,r.impact?.rate,r.impact?.delta,d?.minutes_saved,d?.saving_sar];
    });
    content.append(fieldButton('تنزيل تقرير الأداء CSV',()=>downloadReport('estibaq-'+data.today,[header,...values]),'primary'),
      txt('p',rows.length+' سجل · من '+rows.at(-1).day+' إلى '+rows[0].day+' · الفروع والموضوعات المحددة'));
    const scroll=txt('div','','report-scroll'), table=document.createElement('table');
    for(const [i,row] of [header,...values].entries()) {
      const tr=document.createElement('tr');
      for(const v of row)tr.append(txt(i?'td':'th',v??'—'));
      table.append(tr);
    }
    scroll.append(table);content.append(scroll);
  }
  function select(index) {
    if (!data||!active())return;
    selected=index;
    [...nav.children].forEach((button,i)=>button.setAttribute('aria-pressed',String(i===index)));
    content.replaceChildren(txt('h3',fieldTabs[index]));
    const m=data.metrics, rows=data.rows, actions=rows.filter(r=>r.review?.problem);
    const pct=x=>x===null?null:x+'٪';
    if(index===0){
      cards([['سجلات الرصد',m.records],['إنذارات تنتظر المراجعة',m.comparable?m.pending:null],
             ['إجراءات مفتوحة',m.reviewed?actions.length-m.completed:null],['وسيط السبق بالدقائق',m.lead]]);
      if(empty(rows,'ابدأ بإضافة طلبات يومين متتاليين للفرع والموضوع نفسيهما لقياس تغير المعدل.'))return;
      content.append(txt('h4','جودة الخدمة · أحدث رصد لكل فرع وموضوع'),txt('p','عدد الطلبات المتأثرة لكل ألف طلب. قد يتأثر الطلب بأكثر من موضوع، لذلك لا تُجمع المعدلات.'));
      const seen=new Set();
      for(const r of rows){
        const k=r.branch_no+':'+r.topic;
        if(seen.has(k))continue;
        seen.add(k);
        content.append(panel(title(r)+' · '+details(r)+' · '+state(r)));
      }
      content.append(txt('h4','أثر المعالجة'));
      const measured=actions.filter(r=>r.impact);
      if(!empty(measured,'لم يصل رصد لاحق صالح للقياس.'))for(const r of measured)
        content.append(panel(title(r)+' · '+r.day+' ← '+r.impact.day+' · '+signed(r.impact.delta)+' لكل ألف'));
    } else if(index===1){
      business.branches.forEach((b,i)=>{
        const rec=rows.filter(r=>r.branch_no===i+1);
        content.append(panel((i+1)+' · '+b.name+' — '+b.city+' · '+rec.length+' سجل · '+
          ([...new Set(rec.map(topicName))].join('، ')||'لم تُرصد خدمات بعد')));
      });
      content.append(txt('p','تُستخدم الفروع المعتمدة في طلب التسجيل. موضوعات النشاط المتاحة هي '+Object.values(data.topics).map(v=>v[0]).join('، ')));
    } else if(index===2) intake();
    else if(index===3){
      const results=filters();
      if(!empty(results,'لا توجد بيانات للرصد.')) results.forEach(r=>risk(r));
    } else if(index===4){
      cards([['قيد المراجعة',m.comparable?m.pending:null],['مؤكدة',m.reviewed?m.confirmed:null],['مستبعدة',m.reviewed?m.false:null]]);
      content.append(txt('p','تُقارن أيام متتالية فقط باختبار بواسون الشرطي أحادي الطرف. الزيادة عند احتمال لا يتجاوز 0.05 تستدعي تحققًا بشريًا. قارن أيامًا متكافئة في ظروف التشغيل.'));
      const results=filters().filter(r=>r.alert).sort((a,b)=>Number(!!a.review)-Number(!!b.review));
      if(!empty(results,'لا توجد إشارات للعرض ضمن التحديد.')) results.forEach(r=>risk(r,true));
    } else if(index===5){
      content.append(txt('p','تصنيف بحسب موضوع الرصد. تقترح المنصة ما يستحق الفحص، ويُسجّل السبب عند التحقق الميداني. راجع أيامًا بلا إنذار أيضًا لرصد المشكلات الفائتة.'));
      const results=filters();
      for(const code of Object.keys(data.topics)){
        const group=results.filter(r=>r.topic===code);
        if(!group.length)continue;
        const n=group.reduce((s,r)=>s+r.orders,0), c=group.reduce((s,r)=>s+r.affected,0);
        content.append(panel(data.topics[code][0]+' · '+c+' من '+n+' · '+(1000*c/n).toFixed(2)+' لكل ألف · '+data.topics[code][1]));
      }
      const compared=results.filter(r=>r.alert!==null);
      if(!empty(compared,'يلزم رصد يومين متتاليين للمقارنة.')) compared.forEach(r=>risk(r,true));
    } else if(index===6){
      content.append(txt('p','يقارن الأثر أحدث يوم بعد المراجعة بمعدل يوم الإنذار أو المشكلة. بعد تسجيل الإنجاز يبدأ القياس من اليوم التالي له بتوقيت الرياض. الفرق وصفي ولا يثبت السببية.'));
      const results=filters().filter(r=>r.review?.problem);
      if(!empty(results,'لم يُسجّل إجراء بعد.'))results.forEach(actionCard);
    } else if(index===7){
      cards([['دقة الإنذار',pct(m.precision)],['نسبة الاكتشاف',pct(m.recall)],['الإنذارات الخاطئة',m.reviewed?m.false:null],
        ['المشكلات الفائتة',m.reviewed?m.missed:null],['وسيط السبق بالدقائق',m.lead],['وسيط زمن الاستجابة بالدقائق',m.response],
        ['وقت العمل الموفّر بالدقائق',m.minutes],['التوفير المالي بالريال',m.sar]]);
      content.append(txt('p','تمت مراجعة '+m.reviewed+' من '+m.comparable+' رصدًا قابلًا للمقارنة. الدقة هي نسبة الإنذارات المؤكدة من الإنذارات المراجعة، والاكتشاف هو نسبتها من المشكلات المثبتة في العينة المراجعة. يتأثر القياسان باختيار العينة.'),
        txt('p','السبق هو وقت الرصد الميداني ناقص وقت توافر بيانات الإنذار. القيمة السالبة تعني تأخر الإشارة. الاستجابة حتى اعتماد المراجعة. مبالغ التوفير والوقت تقديرات يسجلها المسؤول عند الإنجاز. الشرطة تعني عدم توفر قياس.'));
    } else report(filters());
  }
  fieldTabs.forEach((title,i)=>nav.append(fieldButton(title,()=>{notify('');select(i)})));
  await load();
}
