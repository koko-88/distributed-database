# Simple Banking

مشروع قواعد بيانات موزّعة لفتح الحسابات، قراءة الأرصدة، والتحويل بين الحسابات. التطبيق بيستخدم FastAPI وPsycopg، وDocker Compose بيشغّل ثلاث عقد CockroachDB 23.1 وHAProxy.

## التشغيل

هتحتاج Git وPowerShell 7.2 أو أحدث و`uv` وDocker مع Compose. على Windows شغّل Docker Desktop على Linux containers. أول تشغيل يحتاج إنترنت لتنزيل صور Docker واعتماديات Python.

```powershell
git clone https://github.com/koko-88/distributed-database.git
cd distributed-database
./scripts/dev.ps1 setup
./scripts/dev.ps1 up
./scripts/dev.ps1 doctor
```

أول تشغيل ببيانات فاضية ممكن ياخد عدة دقايق. لما `doctor` يبيّن إن الـAPI والـSQL جاهزين، افتح رابط Swagger اللي طبعه `up`.

## جرّب تحويل في Swagger

1. افتح `POST /accounts` واضغط **Try it out**. اعمل حساب بـ`opening_balance_minor` قيمته `10000` وحساب تاني قيمته `2000`. استخدم `Idempotency-Key` مختلف لكل طلب. لتوليد مفتاح استخدم `(New-Guid).ToString()` في PowerShell.
2. افتح `POST /transfers`. حط معرّفي الحسابين في `from_account_id` و`to_account_id`، وحط `1500` في `amount_minor` واستخدم مفتاح جديد. النتيجة المتوقعة `201` ومعرّف تحويل.
3. أعد طلب التحويل بنفس المفتاح والبيانات. المفروض يرجع نفس معرّف التحويل. اقرأ الحسابين من `GET /accounts/{account_id}`. المفروض الأرصدة تفضل `8500` و`3500`.

## الاختبارات والنتائج

من جذر الريبو، والكلاستر شغّال، نفّذ كل أمر لوحده.

| الأمر | النتيجة المتوقعة |
| --- | --- |
| `./scripts/dev.ps1 check` | فحوص جاهزية الـAPI وSwagger. |
| `./scripts/dev.ps1 idempotent-sends` | الطلب الأصلي وإعادته بيسجّلوا تحويل واحد إجمالًا. تغيير المبلغ بنفس المفتاح يرجّع `409`. |
| `./scripts/dev.ps1 try-multiple-insertions-at-the-same-time` | 30 تحويل ناجح، والأرصدة متطابقة، وسجل التحويلات بيبيّن استخدام العقد التلاتة كبوابات SQL. |
| `./scripts/dev.ps1 retry-on-failed-serialization` | التطبيق يعيد المحاولة بعد `40001` ويسجّل تحويل واحد. |
| `./scripts/dev.ps1 connection-failover` | التطبيق يعيد الاتصال بعد إغلاق أول اتصال SQL ويسجّل تحويل واحد. |
| `./scripts/dev.ps1 take-down-a-node` | `roach1` بتبقى `DOWN`، وتحويل يرجع `201` أثناء توقفها. بعد رجوعها نفس الـAPI يرجّع `200` للجاهزية. |

اختبار سقوط العقدة بيستنى ثلاثة مصوّتين لكل نطاق في الكلاستر. لو طبع نطاقات لسه نسخها ناقصة، سيب الكلاستر شغّال وأعد الاختبار بعد اكتمال النسخ.

النتائج بتظهر في التيرمينال. على Windows افتح صفحة العرض بالأمر ده وحدّثها بعد كل اختبار عشان تشوف آخر نتيجة ومخرجاتها.

```powershell
Invoke-Item ./presentation/index.html
```

بعد ما تخلص، أوقف المشروع.

```powershell
./scripts/dev.ps1 down
```

## ملفات المشروع

- [تكليف الكلية](./Dist%20DB%20Final%20Project.pdf)
- [مخطط البيانات](./schema.sql) و[رسم الـERD](./ERD.pdf)
- [تقرير المشروع](./ddb_report.pdf) و[تفاصيل التقنيات والتجارب](./techstack.md)
