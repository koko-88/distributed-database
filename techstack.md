# التقنيات ومتطلبات التحقق لمشروع Simple Banking

المشروع يتيح إنشاء حساب، وقراءة رصيده، والتحويل بين حسابين. يبدأ الديمو من Swagger UI. معيار نجاح التحويل إن المرسل يُخصم منه المبلغ مرة واحدة، والمستلم يستلمه مرة واحدة، حتى لو العميل أعاد الطلب بعد انقطاع الاتصال.

التطبيق يستخدم Python وFastAPI وPsycopg 3. إعداد Docker Compose مبني على قالب الكلية ويشغّل ثلاث عقد CockroachDB وHAProxy. [تكليف الكلية، ص 1 و2](./Dist%20DB%20Final%20Project.pdf) · [قالب الكلية](https://github.com/LinlyBoi/dist-db-template)

## اختيار الأدوات

| المكوّن | الاختيار ودوره | أساس الاختيار |
| --- | --- | --- |
| التشغيل المحلي | Docker Compose يشغّل عقد CockroachDB وHAProxy وخدمة تهيئة الكلاستر على جهاز الديمو. لكل عقدة مساحة تخزين دائمة مستقلة. | المشروع محدد Compose. القالب يعرّف العقد ومساحات التخزين. [ملف Compose في القالب](https://github.com/LinlyBoi/dist-db-template/blob/main/docker-compose.yml) |
| قاعدة البيانات | CockroachDB **v23.1** مطلوب. نوصي بصورة القالب `cockroachdb/cockroach:v23.1.28` على العقد الثلاث. | التكليف يذكر 2 إلى 4 عقد. مع 3 نسخ مصوّتة لكل نطاق بيانات، فقد عقدة واحدة يترك صوتين من ثلاثة. الأغلبية دي تكفي لتأكيد الكتابة. الإصدار خرج من الدعم ويُستخدم هنا للديمو المحلي. [النصاب في CockroachDB](https://www.cockroachlabs.com/docs/v23.1/recommended-production-settings) · [حالة دعم الإصدار](https://www.cockroachlabs.com/docs/releases/release-support-policy) |
| توجيه اتصال SQL | HAProxy 3.4 يوزّع اتصالات SQL الجديدة بالتناوب ويفحص جاهزية العقد عبر `/health?ready=1`. التطبيق يتصل بمنفذ SQL المحلي اللي بيطبعه أمر `up`. | التطبيق يفتح اتصالًا جديدًا لو الاتصال انقطع. [إعداد HAProxy](./haproxy/haproxy.cfg) |
| الـAPI والديمو | Python 3.12 مع FastAPI وUvicorn. افتح عنوان Swagger اللي بيطبعه أمر `up` عشان تبعت الطلبات من المتصفح. | التكليف يقبل REST، وإنشاء الحساب من Swagger هو أول خطوة في الديمو. [Swagger UI في FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/) |
| الوصول للبيانات | Psycopg 3 بواجهة `psycopg.crdb.connect()` وSQL مباشر. المقترح دوال `def` في FastAPI واتصال مستقل لكل طلب نشط. | دعم CockroachDB موجود في Psycopg من 3.1. اتصال واحد مشترك ينفّذ استعلامات الطلبات بالتتابع. [دعم CockroachDB](https://www.psycopg.org/psycopg3/docs/api/crdb.html) · [التزامن في Psycopg](https://www.psycopg.org/psycopg3/docs/advanced/async.html) |
| الاختبارات والحمل | Ruff لفحص كود Python بالأمر `ruff check .`، و`pytest` لاختبارات السلوك والتكامل. اختبار التحويلات المتزامنة يستخدم `ThreadPoolExecutor` و`httpx.Client` لإرسال الطلبات إلى الـAPI. فحص الجاهزية المتزامن يستخدم `httpx.AsyncClient` و`asyncio.gather`. | اختبار التحويلات يطابق ردود HTTP مع صفوف CockroachDB والأرصدة. [Ruff](https://docs.astral.sh/ruff/linter/) · [pytest](https://docs.pytest.org/en/stable/getting-started.html) · [اختبار التحويلات](./tests/test_try_multiple_insertions_at_the_same_time.py) · [فحص الجاهزية](./tests/test_boilerplate.py) |

## تشغيل المشروع

نزّل الريبو بـGit. على Windows، افتح Docker Desktop على Linux containers، وافتح PowerShell 7.2 أو أحدث في جذر المشروع. تأكد إن `uv` متاح على الـPATH. أول تشغيل يحتاج إنترنت لتنزيل الاعتماديات وصور Docker.

```powershell
./scripts/dev.ps1 setup
./scripts/dev.ps1 up
./scripts/dev.ps1 doctor
```

`setup` يجهّز Python 3.12 وينشئ `.env` من `.env.example`. `up` يطبّق `schema.sql` عبر HAProxy، ويطبع عناوين Swagger وHAProxy. أول تشغيل ممكن ياخد عدة دقايق. افتح عنوان Swagger لما `doctor` يعرض إن الـAPI والـSQL جاهزين. `./scripts/dev.ps1 check` يفحص الـAPI والـreadiness وSwagger. لإيقاف المشروع بعد الديمو، شغّل `./scripts/dev.ps1 down`. [سكربت التشغيل](./scripts/dev.ps1)

## مسار الديمو وعقد الـAPI

اقتراح الديمو عملة واحدة ومبالغ بأصغر وحدة نقدية صحيحة. مثلًا `1500` يعني 15.00 لو العملة فيها 100 وحدة فرعية. يرسل العميل هيدر `Idempotency-Key` بقيمة UUID جديدة لكل عملية كتابة مقصودة، ويحتفظ بنفس القيمة لو اضطر يعيدها.

| خطوة الديمو من `/docs` | الطلب | النتيجة المنتظرة |
| --- | --- | --- |
| 1. إنشاء حسابين | افتح `POST /accounts` واضغط **Try it out**. أرسل `{"opening_balance_minor": 10000}` لحساب A، ثم `{"opening_balance_minor": 2000}` لحساب B بمفتاح مختلف. | لكل طلب `201` ومعرّف حساب مستقل ورصيده الافتتاحي. احتفظ بالمعرّفين للتحويل. |
| 2. تحويل مبلغ | أرسل `POST /transfers` بمفتاح ثالث. مرّر معرّفي الحسابين في `from_account_id` و`to_account_id`، والمبلغ في `amount_minor` بقيمة `1500`. | `201` ومعرّف تحويل. في قاعدة البيانات سجل تحويل واحد بهذا المفتاح. |
| 3. قراءة النتيجة | استدعِ `GET /accounts/{account_id}` لكل حساب، ثم أعد طلب التحويل بنفس المفتاح والبيانات واقرأ الرصيدين تاني. | القراءة ترجع `200`. رصيد A هو `8500` ورصيد B هو `3500` في القراءتين. الطلب المكرر يرجع معرّف التحويل الأصلي. |

قيم الرصيد في الجدول أمثلة تدخلها من Swagger. صفحة Swagger تستخدم ملفات CDN الافتراضية في FastAPI. [ملفات Swagger](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/)

## تصميم بيانات الباك إند

| الجدول | الحقول والقيود الأساسية |
| --- | --- |
| `accounts` | `id` مفتاح أساسي UUID عشوائي. `balance_minor` عدد صحيح `INT8 NOT NULL` بقيد `CHECK (balance_minor >= 0)`. يشير `create_key`، وهو فريد وإلزامي، إلى مفتاح طلب الإنشاء. |
| `transfers` | `id` مفتاح أساسي UUID عشوائي. `from_account_id` و`to_account_id` مفتاحان خارجيان إلزاميان إلى `accounts.id`. يشترط اختلافهما. `amount_minor` عدد صحيح إلزامي وموجب، و`created_at` وقت التسجيل. `request_key` فريد وإلزامي ويشير إلى مفتاح الطلب. `gateway_node_id` يسجّل عقدة استقبال SQL من نفس اتصال التحويل. |
| `idempotency_keys` | `request_key` مفتاح أساسي. يحفظ `operation`، وبصمة القيم المطبّعة في الطلب، وكود HTTP وجسم الرد النهائي. البصمة تشمل رصيد الافتتاح في الإنشاء، أو المرسل والمستلم والمبلغ في التحويل. |

```mermaid
erDiagram
    idempotency_keys {
        UUID request_key PK
        STRING operation
        STRING fingerprint
        INT2 response_status
        JSONB response_body
    }
    accounts {
        UUID id PK
        INT8 balance_minor
        UUID create_key FK,UK
    }
    transfers {
        UUID id PK
        UUID request_key FK,UK
        UUID from_account_id FK
        UUID to_account_id FK
        INT8 amount_minor
        INT8 gateway_node_id
        TIMESTAMPTZ created_at
    }
    idempotency_keys ||--o| accounts : opens
    idempotency_keys ||--o| transfers : records
    accounts ||--o{ transfers : sends
    accounts ||--o{ transfers : receives
```

كل تحويل مقبول له مرسل واحد ومستلم واحد. مفاتيح UUID العشوائية تتجنب توجيه الإدخالات الجديدة دائمًا إلى آخر قيمة في فهرس متزايد. التحويلات من حساب واحد تظل تتنافس على صف رصيده. اختبار توزيع الحمل يستخدم عدة أزواج من الحسابات ويطابق الرصيد النهائي لكل زوج. [تصميم المفاتيح في CockroachDB](https://www.cockroachlabs.com/docs/v23.1/performance-best-practices-overview) · [اختبار التحويلات](./tests/test_try_multiple_insertions_at_the_same_time.py)

**الخصم والإضافة وتسجيل النتيجة معاملة SQL واحدة بعزل `SERIALIZABLE`.** يحجز التطبيق مفتاح الطلب تحت قيد التفرّد. إذا سبقته محاولة أخرى، يقرأ نتيجتها ويقارن نوع العملية وبصمتها. للطلب الجديد يتحقق من الحسابين وحدود الرصيد، ويخصم بشرط كفاية الرصيد، ويضيف للمستلم، ويسجّل التحويل ونتيجته، ثم ينفّذ `COMMIT`. وبالمثل، يُكتب الحساب الجديد ونتيجة إنشائه في معاملة واحدة. النتيجة النهائية المحفوظة تكون نجاحًا أو رفضًا بنكيًا محسومًا. [المعاملات في CockroachDB](https://www.cockroachlabs.com/docs/v23.1/transactions) · [إدارة المعاملة في Psycopg](https://www.psycopg.org/psycopg3/docs/basic/transactions.html)

## حالات الفشل ومعايير القبول

أكواد HTTP التالية عقد مقترح للفريق. الكلية تطلب معالجة فشل المعاملات، وإعادة المحاولة عند فشل التسلسل، ومنع أثر الإرسال المكرر، والتحوّل لاتصال سليم. [التكليف، ص 1](./Dist%20DB%20Final%20Project.pdf#page=1)

| الحالة | السلوك والدليل المطلوب |
| --- | --- |
| بيانات غير صالحة | الرصيد الافتتاحي يقبل الصفر. الرصيد السالب، ومبلغ التحويل الصفري أو السالب أو الكسري، ومبلغ خارج مدى `INT8`، والتحويل لنفس الحساب، ومفتاح كتابة ناقص أو غير صالح، ترجع `422` قبل الكتابة. |
| حساب مفقود أو رصيد خارج الحدود | حساب مفقود يرجع `404`. عدم كفاية الرصيد يرجع `409 insufficient_funds`، وتجاوز رصيد المستلم مدى `INT8` بعد الإضافة يرجع `409 balance_limit`. في كل حالة عدد التحويلات الجديدة صفر. في طلب كتابة صحيح الشكل تُحفظ نتيجة الرفض للمفتاح. |
| طلب مكرر | عند تطابق البيانات يرجع نفس الكود والجسم، ويظهر تحويل واحد وأثر واحد على الأرصدة. تغيير العملية أو البيانات مع نفس المفتاح يرجع `409 key_reused`. |
| فشل التسلسل `SQLSTATE 40001` | التطبيق يعيد المعاملة كاملة بنفس المفتاح، بحد أقصى ثلاث محاولات. الاختبار يحقن الخطأ في المحاولة الأولى ثم يتحقق من تسجيل تحويل واحد. [اختبار إعادة المحاولة في CockroachDB](https://www.cockroachlabs.com/docs/v23.1/transaction-retry-error-example) |
| انقطاع SQL وقت `COMMIT` أو ظهور `40003` | نتيجة التأكيد مجهولة. يعيد التطبيق الاتصال عبر HAProxy ويبحث بالمفتاح. يعيد النتيجة المحفوظة أو ينفّذ المعاملة بنفس المفتاح تحت القيد الفريد. لو تعذّر الحسم في المهلة، يرجع `503` يوضّح للعميل أن عليه إعادة نفس المفتاح. بعد استعادة الاتصال وإعادة طلب صالح ومموّل، يوجد تحويل واحد وأثر مالي واحد. [معنى النتيجة المجهولة في CockroachDB](https://www.cockroachlabs.com/docs/v23.1/transactions) |

## إثبات التوزيع واستمرار الخدمة

يطلب التكليف اختبار التطبيق تحت الحمل، وإثبات استخدام كل العقد، وتجربة إدخالات متزامنة، وإسقاط عقدة أثناء التشغيل. الأعداد التالية أمثلة للديمو. استخدم حسابات مستقلة لكل تجربة، وسجّل عدد الطلبات والتزامن الفعليين ونتيجة التشغيل في التقرير. [التكليف، ص 1 و2](./Dist%20DB%20Final%20Project.pdf#page=2)

| التجربة | متى نعتبرها ناجحة؟ |
| --- | --- |
| إدخالات متزامنة | `./scripts/dev.ps1 try-multiple-insertions-at-the-same-time` يرسل 30 تحويلًا في دفعات من 6 طلبات، ويطابق صفوف التحويلات والأرصدة. |
| دليل استخدام العقد | التطبيق يحفظ معرّف عقدة SQL في `transfers.gateway_node_id`. الاختبار يعرض عدد التحويلات الناجحة لكل عقدة ويتأكد من استخدام الثلاث. [دالة معرّف العقدة](https://www.cockroachlabs.com/docs/v23.1/functions-and-operators) |
| سقوط عقدة وعودتها | `./scripts/dev.ps1 take-down-a-node` ينتظر ثلاث نسخ مصوّتة لنطاقات البنك و`NodeLiveness`، ويوقف `roach1` مؤقتًا. يتحقق من تسجيل تحويل ورد `201` أثناء التعطل، ثم يرجع العقدة ويتحقق من جاهزية نفس الـAPI. شغّله على كلاستر محلي مخصص للتجربة. |

لتجربة إعادة إرسال التحويل استخدم `./scripts/dev.ps1 idempotent-sends`. لتجربة خطأ التسلسل استخدم `./scripts/dev.ps1 retry-on-failed-serialization`. لتجربة خطأ اتصال في أول محاولة استخدم `./scripts/dev.ps1 connection-failover`. كل أمر يطبع النتيجة ويتحقق من الأرصدة وصف التحويل. [صفحة العرض ونتائج التجارب](./presentation/index.html)

لو اختبار تعطّل العقدة وقف عند شرط النسخ المصوّتة، الكلاستر لسه محتاج يكمّل توزيع النسخ. الاختبار بيطبع آخر توزيع قرأه قبل ما يخرج. تشغيل العقد التلاتة شرط للبدء، والاختبار ينتظر كمان وجود ثلاثة مصوّتين لكل نطاق قبل التعطيل.

للتقرير، احتفظ بطلب التحويل وردّه، والرصيدين، وصف التحويل، وحالة العقد قبل العطل وبعده.

## التسليم

- **Schema وERD.** [ملف SQL](./schema.sql) ينشئ الجداول وقيودها، و[رسم الـERD](./ERD.pdf) يوضّح المفاتيح والعلاقات.
- **GitHub والتوثيق.** يضم الريبو كود التطبيق، وإعداد Compose وHAProxy، وملف SQL، والاختبارات. يشرح التوثيق طريقة التشغيل والوصول لـSwagger وإعادة تجربتي الحمل والعطل.
- **الديمو والتقرير.** يبدأ الديمو بإنشاء الحسابات من Swagger، ثم يبيّن التحويل والتكرار والتزامن وتعطل عقدة. [تقرير PDF](./ddb_report.pdf) فيه خطوات الفريق ونتائج التجارب.
- **التسليم الإداري.** الفريق من 4 إلى 6 أفراد. يحدد التكليف موعد التسليم يوم **21 ديسمبر 2026**، ويطلب أسماء الفريق وكوده في النموذج. [تعليمات التسليم، ص 2](./Dist%20DB%20Final%20Project.pdf#page=2) · [نموذج الكلية](https://forms.gle/ZYqkxJkjejVNZqwn6)
