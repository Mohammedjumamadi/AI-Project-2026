# مقارنة خدمات كشف الصور

يدعم المشروع Hive V3 وSightengine وAI or Not V2. وجود تكامل برمجي لا يعني
أن الحساب مفعّل: لا يُرسل طلب إلى خدمة ما إلا بعد ضبط مفاتيحها.

في `ai-service/.env`:

```dotenv
AI_ENGINE_PROVIDER=multi
AI_IMAGE_PROVIDERS=hive,sightengine,aiornot
HIVE_API_KEY=
HIVE_API_URL=https://api.thehive.ai/api/v3/hive/ai-generated-and-deepfake-content-detection
SIGHTENGINE_API_USER=
SIGHTENGINE_API_SECRET=
AIORNOT_API_KEY=
```

في `web/.env` ضع `AI_IMAGE_PROVIDER=multi` كي لا تحل نتيجة قديمة محل مقارنة جديدة.
أعد تشغيل خدمة التحليل بعد ضبط المفاتيح. لا تضع الأسرار في واجهة الموقع أو ملفات الأمثلة.

## السلوك

- تُرسل الصورة إلى الخدمات المفعلة بالتوازي، بطلب واحد لكل خدمة، ولا تُنشر برابط عام.
- تنتهي محاولات الاتصال بعد 18 ثانية إجمالًا، وتبقى مهلة الموقع 30 ثانية بعد الرفع.
- ترتيب `AI_IMAGE_PROVIDERS` يحدد الأولوية. الخلاصة تستخدم أول نتيجة صحيحة حسب الترتيب،
  وليس أسرع استجابة. Hive هو الأساسي في الإعداد الافتراضي.
- كل نتيجة تظهر مستقلة في صفحة المقارنة. لا تُجمع النسب في متوسط يسمى «دقة».
- الخدمة التي تنتهي مهلتها أو تفشل لا تحصل على درجة 0%، ولا تمنع عرض نتائج بقية الخدمات.
- إذا فشلت كل الخدمات يظهر خطأ واضح بدل اختلاق نتيجة.
- قد تحسب كل خدمة تكلفة مستقلة للصورة نفسها. AI or Not يستقبل طلب `ai_generated` فقط؛
  لا تُطلب فحوص NSFW أو البحث العكسي أو فحص الوجه المدفوع الإضافي.
- حد ملف AI or Not البالغ 10 ميجابايت يُحترم دون تحويل الملف إلى صورة مختلفة.

يمكن فحص حالة الإعداد بلا كشف مفاتيح عبر `GET /health` ثم `image_providers`.
تعني `configured` وجود الإعدادات فقط، وليست ضمانًا أن المفتاح صالح أو أن الرصيد متاح.

## حسابات الخدمات وتوثيقها

- [Hive](https://docs.thehive.ai/docs/ai-generated-and-deepfake-content-detection-playground)
- [Sightengine: التسجيل والمفاتيح](https://dashboard.sightengine.com/login)، [توثيق API](https://sightengine.com/docs/ai-generated-image-detection)
- [AI or Not](https://www.aiornot.com/dashboard/home)، [واجهة كشف الصور](https://www.aiornot.com/ai-image-detector)
