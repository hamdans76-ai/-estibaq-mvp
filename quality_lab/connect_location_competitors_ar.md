# استباق Connect — دراسة آليات رصد الفروع 2026-12-26

## الأدلة العامة
- ذكي https://zakii.io/how-it-works : ربط ملف Google لكل فرع، طلب التقييم عبر QR وواتساب، تصنيف الشكاوى ومقارنة الفروع. https://zakii.io/pricing : 279 ريال شامل الضريبة حتى خمسة فروع و25 للفرع الإضافي، واتساب حسب الاستهلاك. لا إثبات لطريقة API الداخلية.
- قيّمني https://qaymeni.sa/en/branches : QR مخصص لكل فرع، مقارنة المتوسط وعدد الردود.
- Birdeye https://birdeye.com/review-reports/ و https://birdeye.com/blog/listings-management-for-franchises/ : تقارير المواقع ودقة بيانات الأدلة والتغطية.
- لوسيديا https://www.lucidya.com/help/social-listening-overview : رصد حسابات مملوكة وعامة وكلمات مفتاحية، تقييمات وتنبيهات. https://www.lucidya.com/help/data-sources-and-historical-limits : اختلاف التغطية حسب نوع الرصد والمنصة. https://www.lucidya.com/pricing/social-listening : اختلاف الباقات. لا دليل على آلية إسناد كل شكوى لفرع.
- Google https://developers.google.com/my-business/reference/businessinformation/rest/v1/accounts.locations/list و https://developers.google.com/my-business/content/location-data : استرجاع المواقع المتاحة بتفويض OAuth وصلاحية business.manage، تسجيل التطبيق مطلوب. لا إثبات حصول استباق على صلاحية.
- https://support.google.com/contributionpolicy/answer/7400114 : منع التلاعب بالتقييمات؛ لا انتقاء التقييمات الإيجابية.

## متطلبات مقترحة
سجل فروع مستقل ومعرف مدينة وفرع، استيراد المواقع المصرح بها ومراجعتها، إضافة يدوية للفرع غير المدرج، حساب مركزي أو مدينة أو فرع أو مجموعة فروع، إسناد مؤكد أو محتمل أو غير محدد، عدم مضاعفة الإشارة المركزية، فصل موقع العميل عن موقع الفرع، QR لكل فرع، رصد عام بالكلمات والحسابات حيث يسمح المصدر، رصد خاص بالتفويض. تغطية الاتصال وحداثة البيانات مستقلة عن حالة الخطر. لا تفعيل مدفوع أو اتصال فعلي. الدراسة من الوثائق العامة وليست تجربة حساب مدفوع أو تحقق من البنية الداخلية. التالي تنفيذ سجل جغرافي واختبار الحساب المشترك.
