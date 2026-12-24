"""Isolated Arabic UI for the synthetic integrated core."""
from datetime import datetime, timezone, timedelta
from quality_lab.service_quality import WEIGHTS, Improvement, implement, verify, opportunities
from quality_lab.core_coverage_demo import scenario, volume_scenario
from quality_lab.core_exposure_compare import compare_exposure
from quality_lab.core_alert_demo import run_example
from quality_lab.core_case_demo import example_timeline, example_repeated_timeline
from quality_lab.core_case_store_demo import run_persistence_demo
from quality_lab.core_case_recovery_demo import recovery_demo
from quality_lab.core_source_demo import run_source_demo
from quality_lab.core_linked_case_demo import run_linked_demo
from quality_lab.core_case_rereview_demo import run_rereview_demo
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document

def render(st):
    if st.session_state.get("show_onboarding",False):
        if st.button("العودة إلى المحرك الموحد"):
            st.session_state.show_onboarding=False
            st.rerun()
        from quality_lab.core_onboarding_preview import render as onboarding_render
        onboarding_render()
        return
    if st.button("انضمام منشأة | المختبر"):
        st.session_state.show_onboarding=True
        st.rerun()
    st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>',unsafe_allow_html=True)
    st.title('استباق | المحرك الموحد')
    st.warning('بيانات اصطناعية فقط')
    st.markdown(' · '.join(f'[{label}](#{anchor})' for label,anchor in [["حالة الوحدات الست","section-1"],["الإنذار المبكر","section-2"],["المعرفة المؤسسية","section-3"],["التوصيات","section-4"],["جودة الخدمات | ESQI","section-5"],["الأسباب الجذرية وإجراءات التحسين","section-6"],["الفرص التشغيلية والاستثمارية","section-7"],["تغطية مصادر الشكاوى","section-8"],["أداء النماذج في الاختبارات","section-9"],["إدارة إصدارات النماذج","section-10"],["تحليل الشكاوى","section-11"]]))
    now=datetime.now(timezone.utc)
    rows=[dict(tenant='demo',is_test=True,source_type='support',source_id=str(i),
               author_token=str(i),category='التوصيل',sentiment='negative',
               text=['ماني راضي عن التوصيل','لين متى التوصيل، أبي أعرف موعد طلبي','يا سلام التوصيل ما وصل','زين بس التوصيل تأخر','التوصيل صار حريق'][i],published_at=now.isoformat()) for i in range(5)]
    docs=[Document('demo','demo-policy','سياسة التوصيل',frozenset({'analyst'}))]
    result=run(rows+[rows[0]],docs,'demo',{'analyst'},now,'التوصيل',resolution_review=True)
    st.metric('الشكاوى المقبولة',result['risk']['accepted'])
    st.metric('الشكاوى المكررة',result['intake']['duplicates'])
    st.subheader('حالة الوحدات الست',anchor='section-1')
    st.table([{'الوحدة':name,'الحالة':status} for name,status in [
        ('NLP','قواعد تجريبية'),('Knowledge','بحث نصي افتراضي'),
        ('Risk','رصد اصطناعي'),('Quality','عينة غير كافية'),
        ('Agents','توصيات للمراجعة'),('Learning','تدريب مختبري دون اعتماد')]])
    st.caption('التغطية التاريخية غير مؤكدة؛ لا استنتاج عن الاتجاه العام')
    st.subheader('الإنذار المبكر',anchor='section-2')
    for category,count,level in result['risk']['patterns']:
        st.warning(f'{category}: {count} ({level})')
    st.subheader('تحليل الشكاوى',anchor='section-11')
    st.caption('مؤشرات لغوية اصطناعية للمراجعة وليست أسباباً أو خطورة مؤكدة')
    sentiment_labels={'negative':'سلبي','positive':'إيجابي','neutral':'محايد',None:'غير محسوم'}
    status_labels={'review_mixed':'مشاعر مختلطة','review_sarcasm':'سخرية محتملة','review_implicit':'شكوى ضمنية','rule_only':'قاعدة لغوية','abstain':'غير محسوم'}
    priority_labels={'urgent_review':'مراجعة عاجلة','review':'مراجعة','unknown':'غير محددة'}
    category_labels={'delivery':'التوصيل','payment':'المدفوعات','support':'الدعم','technical':'تقني'}
    st.table([{'المشاعر':sentiment_labels[item['sentiment']['sentiment']],
               'حالة التحليل':status_labels.get(item['sentiment']['status'],'مراجعة'),
               'الموضوع': '، '.join(category_labels[x['category']] for x in item['cause']['categories']),
               'الأولوية':priority_labels[item['severity']['priority']],
               'الدليل':'، '.join(x['evidence'] for x in item['cause']['categories']+item['severity']['signals'])}
              for item in result['complaint_review']])
    st.subheader('المعرفة المؤسسية',anchor='section-3')
    for hit in result['knowledge']:
        st.write(hit['source'],hit['evidence'])
    st.subheader('التوصيات',anchor='section-4')
    st.write(result['agents'])
    st.subheader('جودة الخدمات | ESQI',anchor='section-5')
    st.caption('مثال اصطناعي مستقل عن سجلات الشكاوى أعلاه')
    complete=st.checkbox('محاكاة اكتمال التغطية',value=False)
    before_ledger,retail_ledger,government_ledger=scenario(now.date(),complete=complete)
    snapshot=retail_ledger['snapshot']
    quality=retail_ledger['quality']
    st.write('مؤشر ESQI: '+(str(quality['score']) if quality['score'] is not None else 'غير متاح'))
    for key,label in zip(WEIGHTS,['رضا العملاء','الحل في الموعد','نجاح الخدمة','عدم تكرار المشكلة','استقرار الخدمة','سهولة الخدمة']):
        d=quality['dimensions'][key]
        if d['rate'] is None:
            st.write(f'{label}: غير متاح')
        else:
            st.write(f"{label}: {d['favourable']}/{d['eligible']} | {d['rate']}%")
            st.progress(d['rate']/100)
    st.subheader('الأسباب الجذرية وإجراءات التحسين',anchor='section-6')
    st.caption('فرضيات للمراجعة وليست أسباباً مثبتة')
    for category,count,level in result['risk']['patterns']:
        st.write(f'{category}: {count} مشاركين | فرضية تحتاج إلى مراجعة الأدلة')
    st.caption('طلبات المعالجة الصريحة: اقتراحات للمراجعة وليست تكليفًا أو سببًا مثبتًا')
    action_labels={'refund_request':'استرداد المبلغ','replacement_request':'استبدال المنتج',
                   'technical_repair_request':'إصلاح الخلل التقني','delivery_status_request':'تحديث حالة الطلب',
                   'delivery_completion_request':'إكمال التوصيل','support_response_request':'استجابة الدعم',
                   'billing_review_request':'مراجعة الفاتورة','cancellation_request':'إلغاء الطلب'}
    role_labels={'billing_reviewer':'مراجع المدفوعات','returns_reviewer':'مراجع المرتجعات',
                 'technical_reviewer':'مراجع التقنية','operations_reviewer':'مراجع العمليات',
                 'support_reviewer':'مراجع الدعم'}
    metric_labels={'on_time_resolution':'الحل في الموعد','successful_service':'نجاح الخدمة'}
    for item in result['resolution_review']:
        if item['proposal'] is not None:
            proposal=item['proposal']
            st.write('طلب العميل: '+action_labels[item['requested_action']])
            st.write('الدور المقترح: '+role_labels[proposal['suggested_owner_role']])
            st.write('مؤشر المتابعة: '+metric_labels[proposal['metric']])
            st.caption('بانتظار المراجعة البشرية؛ لم يتم تنفيذ الإجراء')
    st.caption('مثال مستقل لمحاكاة متابعة إجراء تحسين')
    scope=snapshot.scope
    before=before_ledger['snapshot']
    case=Improvement(scope,'demo-1','مسؤول العمليات','on_time_resolution','مراجعة تأخر التوصيل',now.date()-timedelta(days=7))
    case=implement(case,now.date()-timedelta(days=7))
    case,outcome=verify(case,before,snapshot)
    st.write('الإجراء: '+case.action)
    st.write('المسؤول: '+case.owner_role)
    st.write('أثر التحسين: '+(str(outcome['delta'])+' نقطة مئوية' if outcome['delta'] is not None else 'غير متاح'))
    st.caption('التحسن المرصود لا يثبت العلاقة السببية')
    st.subheader('الفرص التشغيلية والاستثمارية',anchor='section-7')
    st.caption('مقترحات اصطناعية مستقلة عن الشكاوى؛ ليست إثباتاً للطلب أو الجدوى')
    suggestions=[dict(scope=scope,is_test=True,kind='suggestion',category='جدولة التوصيل',author_token=str(i),source_type=channel,published_at=now.isoformat()) for i,channel in enumerate(('support','survey','support'))]
    for opportunity in opportunities(scope,suggestions,now,{'جدولة التوصيل'}):
        st.write('الفرصة: '+opportunity['category'])
        st.write(f"المشاركون المستقلون: {opportunity['independent_tokens']} | القنوات: {opportunity['channels']}")
        st.caption('فرضية تحتاج إلى التحقق من الطلب والتكلفة والجدوى')
    st.subheader('تغطية مصادر الشكاوى',anchor='section-8')
    st.write('الدعم: 5 سجلات اصطناعية مقبولة')
    st.caption('لا توجد تغطية حية مؤكدة لأي مصدر. عدد السجلات لا يمثل نسبة التغطية.')
    st.write(f"أيام التغطية المكتملة: {retail_ledger['complete_days']}/{retail_ledger['expected_days']}")
    if retail_ledger['missing_days']:
        st.write('أيام بلا سجل: '+ '، '.join(retail_ledger['missing_days']))
    st.caption('مقارنة قطاعين ببيانات اصطناعية مفصلة لسبعة أيام؛ ليست بيانات مؤسسات حقيقية')
    for label,ledger in [('التجزئة: توصيل الطلبات',retail_ledger),('القطاع الحكومي: حجز المواعيد',government_ledger)]:
        st.write(label)
        score=ledger['quality']['score']
        rate=ledger['complaint_records_per_1000']
        st.write('ESQI: '+(str(score) if score is not None else 'غير متاح'))
        st.write('سجلات الشكاوى لكل 1000 معاملة: '+(str(rate) if rate is not None else 'غير متاح'))
        st.write('المعاملات: '+(str(ledger['transactions']) if ledger['transactions'] is not None else 'غير متاح'))
    st.caption('المعدل يعبر عن سجلات الشكاوى وليس الحوادث الفريدة أو نسبة العملاء المتضررين.')
    st.markdown('#### مقارنة فترتين بالمعدل وحجم المعاملات')
    trend=compare_exposure(before_ledger,retail_ledger,tenant="demo",roles={"analyst"})
    if trend['status'] != 'descriptive_review_only':
        st.write('اتجاه معدل الشكاوى: غير متاح')
    else:
        st.write(f"معدل الشكاوى السابق والحالي: {trend['before']['rate_per_1000']} ← {trend['after']['rate_per_1000']} لكل 1000 معاملة")
        st.write(f"التغير في المعدل: {trend['rate_delta_per_1000']} سجل لكل 1000 معاملة")
    st.caption('اختبار مستقل: أثر تغير حجم المعاملات')
    volume_before,volume_after=volume_scenario(now.date(),complete=complete)
    volume=compare_exposure(volume_before,volume_after,tenant="demo",roles={"analyst"})
    if volume['status'] != 'descriptive_review_only':
        st.write('مقارنة حجم المعاملات: غير متاحة')
    else:
        st.write(f"عدد سجلات الشكاوى: {volume['before']['complaint_records']} ← {volume['after']['complaint_records']}")
        st.write(f"حجم المعاملات: {volume['before']['transactions']} ← {volume['after']['transactions']}")
        st.write(f"المعدل لكل 1000 معاملة: {volume['before']['rate_per_1000']} ← {volume['after']['rate_per_1000']}")
        if volume['direction_conflict']:
            st.info('ارتفاع عدد الشكاوى لا يعني ارتفاع معدلها')
    st.caption('مقارنة وصفية اصطناعية للمراجعة فقط، لا تحدد الأهمية الإحصائية ولا تطلق إنذارًا.')
    st.markdown('#### فرز مؤشرات التصاعد للمراجعة')
    st.caption('محاكاة مستقلة لأسبوعين مكتملين داخل قناة واحدة؛ لا تصدر إنذارات.')
    probes=[('نمط منتشر عبر الأيام والرموز','spread'),('ارتفاع الحجم فقط','volume'),
            ('تكرار من رمز واحد','single_token'),('تجمع في يوم واحد','single_day')]
    for label,kind in probes:
        review=run_example(now.date(),kind,complete=complete)
        if review["status"]=="blocked":
            st.write(f'{label}: التقييم متوقف لنقص التغطية')
        else:
            state='مرشح للمراجعة فقط' if review['review_candidates'] else 'لا يستوفي شروط الفرز'
            st.write(f'{label}: {state}')
    st.caption('الرموز المختلفة ليست إثباتًا لأشخاص مستقلين. لا يعد الفرز إثباتًا للتصاعد أو الخطورة.')
    st.markdown('#### متابعة حالة التصاعد')
    st.caption('محاكاة لسجل حالة واحدة، من الفرز إلى التحقق بعد سبعة أيام مكتملة.')
    lifecycle=example_timeline(now.date(),complete=complete)
    if lifecycle['state']=='screening_blocked':
        st.write('متابعة الحالة: بانتظار اكتمال التغطية')
    else:
        st.write(f"زمن الاستجابة الأولية: {lifecycle['response_hours']} ساعة")
        st.write(f"زمن تنفيذ الإجراء: {lifecycle['assignment_to_implementation_hours']} ساعة")
        st.write(f"معدل الشكاوى قبل الإجراء وبعده: {lifecycle['baseline_rate']} ← {lifecycle['followup_rate']} لكل 1000 معاملة")
        st.write(f"زمن المتابعة حتى الإغلاق: {lifecycle['detection_to_closure_hours']} ساعة")
        if lifecycle['state']=='reviewed_closed':
            st.write('حالة المتابعة: إغلاق بمحاكاة مراجعة بشرية')
        worsening=example_timeline(now.date(),followup='increase')
        missing=example_timeline(now.date(),followup='missing')
        if worsening['state']=='needs_followup':
            st.write('ارتفاع المعدل: الحالة تحتاج إلى متابعة')
        if missing['state']=='implemented':
            st.write('نقص تغطية المتابعة: الإغلاق محظور')
        st.markdown('#### الإجراءات التصحيحية المتعاقبة')
        repeated=example_repeated_timeline(now.date())
        first,second=repeated['cycles']
        st.write(f"خط الأساس ← الإجراء الأول ← الإجراء الثاني: {repeated['baseline_rate']} ← {first['followup_rate']} ← {second['followup_rate']} لكل 1000 معاملة")
        st.write(f"الإجراءات المقاسة: {repeated['completed_cycles']}")
        partial=example_repeated_timeline(now.date(),second_count=9)
        if partial['state']=='needs_followup':
            st.write('تحسن جزئي فوق خط الأساس: تبقى الحالة مفتوحة')
        if repeated['state']=='reviewed_closed':
            st.write('الإغلاق بعد الإجراء الثاني بمحاكاة مراجعة بشرية')
        incomplete=example_repeated_timeline(now.date(),missing=True)
        if incomplete['state']=='implemented':
            st.write('نقص أدلة الإجراء الثاني: لا قياس جديد ولا إغلاق')
        st.markdown('#### استعادة سجل الحالة')
        restored=run_persistence_demo(now.date())
        if restored['restored']:
            st.write('استعادة الحالة من SQLite: تطابق السجل')
        if restored['final']=='reviewed_closed':
            st.write(f"بعد الاستعادة: {restored['completed_cycles']} إجراء مقاس، {restored['events']} حدثًا محفوظًا")
        recovery=recovery_demo(now.date())
        if recovery['second']=='already_committed' and recovery['events']==2:
            st.write('استعادة بعد انقطاع التأكيد: دون تكرار الحدث')
        if recovery['evidence_bound']:
            st.write('بصمة بيانات القياس: مرتبطة بالسجل')
        st.markdown('#### تحقق مصادر الأدلة')
        provenance=run_source_demo(now.date())
        if provenance['claim']=='unattested_origin':
            st.write('ادعاء غير متحقق: لا يعتمد كدليل')
        if provenance['identity_only']=='origin_attested_only':
            st.write('التحقق من المنشأ لا يثبت صحة الادعاء')
        if provenance['pending']=='blocked_source_review':
            st.write('مصدر بانتظار مراجعة المحتوى: الفرز الموثق محظور')
        if provenance['approved']=='review_only':
            st.write(f"أدلة اجتازت محاكاة المراجعة: {provenance['candidates']} مرشح للمراجعة فقط")
        if provenance['revoked']=='blocked_source_review':
            st.write('سحب اعتماد المصدر: يمنع قبول الدليل')
        if provenance['learning']=='eligible_for_label_review' and not provenance['training_approved']:
            st.write('مؤهل لمراجعة التصنيف فقط: لا تدريب تلقائي')
        linked=run_linked_demo(now.date())
        if linked['restored']:
            st.write('سجل المصادر والحالات: استعادة مشتركة من SQLite')
        st.write(f"الحالات المتأثرة بسحب المصدر: {linked['after']} من {linked['inspected']}")
        if linked['before']==0 and linked['after']==1 and linked['case_states']==['detected','detected']:
            st.write('إعادة المراجعة مطلوبة دون تغيير الحالة التاريخية')
        rereview=run_rereview_demo(now.date())
        if rereview['status']=='revalidated':
            st.write('استبدال الدليل: إعادة تحقق مطابقة للقياس الأصلي')
        st.write(f"الحالات المحتاجة لإعادة المراجعة: {rereview['before']} ← {rereview['after']}")
        if rereview['state']=='detected':
            st.caption('حالة التصاعد التاريخية لم تتغير.')
        corrected=run_rereview_demo(now.date(),changed=True)
        st.write(f"تقييم مصحح مستقل: {corrected['historical_rate']:.2f} ← {corrected['corrected_rate']:.2f} لكل 1000 معاملة")
        if corrected['approved']==1 and corrected['blocked']==1 and not corrected['qualifies']:
            st.write('التقييم المصحح لا يستوفي شروط التصاعد، والحالة السابقة لا تُغلق تلقائياً')
        qualifying=run_rereview_demo(now.date(),changed=True,disposition="qualifying")
        nonqualifying=run_rereview_demo(now.date(),changed=True,disposition="nonqualifying")
        if qualifying['link_status']=='verified_opening_link' and qualifying['new_cases']==1:
            st.write('التقييم المصحح المستوفي: حالة جديدة واحدة بقرار صريح')
        if nonqualifying['new_cases']==0 and nonqualifying['historical_frozen']:
            st.write('التقييم المصحح غير المستوفي: لا حالة جديدة والسجل السابق محفوظ')
        recovered=run_rereview_demo(now.date(),changed=True,disposition="qualifying",recover=True)
        if recovered['first']=='applied' and recovered['second']=='already_committed':
            st.write('استعادة قرار التصحيح: حفظ واحد وتأكيد دون تكرار')
        if recovered['link_status']=='verified_opening_link':
            st.write(f"سجل الاستعادة: {recovered['parent_events']} أحداث سابقة و{recovered['child_events']} حدث جديد")
        st.caption('تحقق اصطناعي؛ لا إثبات لصحة مصدر خارجي أو مراجعة بشرية فعلية.')
        st.caption('قاعدة مؤقتة للمحاكاة فقط؛ لا تخزين لبيانات المستخدمين.')
    st.caption('بيانات اصطناعية، لا إجراء أو مراجعة بشرية فعلية، ولا استنتاج سببي.')
    st.caption('التعلم: بانتظار بيانات مراجعة مستقلة')
    st.subheader('أداء النماذج في الاختبارات',anchor='section-9')
    st.caption('نتائج تاريخية على 30 حالة معاد استخدامها، وليست دقة إنتاجية')
    st.table([
        {'النموذج':'TF-IDF','الدقة':'70%','Macro F1':'67.36%','استدعاء السلبي':'90%','الاعتماد':'غير معتمد'},
        {'النموذج':'CAMeLBERT','الدقة':'73.33%','Macro F1':'72.86%','استدعاء السلبي':'60%','الاعتماد':'غير معتمد'}])
    st.caption('BGE-M3: استرجاع 4 من 4 وثائق في اختبار اصطناعي؛ البحث الهجين غير معتمد إنتاجياً')
    st.subheader('إدارة إصدارات النماذج',anchor='section-10')
    st.info('التدريب والحفظ والاعتماد المختبري والاسترجاع متاحة برمجياً. لا يوجد إصدار جديد معتمد.')

if __name__=='__main__':
    import streamlit as st
    render(st)

