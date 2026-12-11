# خطة يوم المسابقة: مسار Agentic AI (السبت ١٢ ديسمبر · GUST)

## قبل لا تطلع من البيت
- [ ] لابتوب + شاحن.
- [ ] مفتاح Claude API فيه رصيد (تأكد من console.anthropic.com إن فيه credit).
- [ ] نسخة من مجلد `najma-agent` (zip) على اللابتوب وعلى فلاش.
- [ ] الـTeam ID وكلمة السر من الورقة (مو اسم الفريق).

## ٩:٠٠ إلى ٩:٣٠: التسجيل وفتح الـworkspace
1. ادخل البورتال بالـTeam ID وكلمة السر.
2. **نزّل الـmanual**، فهو المرجع الوحيد.
3. افتح الـworkspace وانتظر، أول تشغيل ياخذ كم دقيقة. **لا تضغط أكثر من مرة.**

## ٩:٣٠ إلى ١٠:٣٠: التوصيل (أهم ساعة)
وزّع الفريق:
| الشخص | المهمة |
|---|---|
| ١ | يقرأ الـmanual: شكل الـrequest/response اللي يرسله الـgrader، وأسماء أدوات البنك، وطريقة التحقق من العميل |
| ٢ | يرفع مجلدنا للـworkspace ويشغّل `pip install -r requirements.txt` ويحط المفتاح في `.env` |
| ٣ | ينسخ ملفات الـpolicy pack (عربي وإنجليزي) لمجلد `policies/` ويحذف ملف الـsample |

بعدها افتح Claude Code أو أي مساعد AI داخل الـworkspace والصق **البرومبت اللي تحت** بالضبط.

## ١٠:٣٠ إلى ١٤:٣٠: التجربة والتحسين
1. شغّل الوكيل: `.venv/bin/python -m agent.server` (بورت 9000).
2. افتح الداشبورد: `http://localhost:9000/dashboard`.
3. سوّ Practice run من البورتال، وشغّل كمان `eval/run_practice.py` على الـ30 طلب.
4. في الداشبورد اضغط على أي سطر غلط وشوف الـtrace: أي أداة استدعى؟ ليش اختار هالـaction؟
5. صلّح **القواعد العامة** في `agent/prompts.py` أو في وصف الأدوات. **لا تفصّل الحل على الـ30 سؤال**، لأن الأسئلة المخفية غيرها.
6. راقب الوقت: لازم كل رد أقل من ٢٠ ثانية. إذا الدقة ضعيفة جرّب `EFFORT=medium` في `.env` وقارن.

## ١٥:٠٠: Code freeze
- [ ] الوكيل شغّال على بورت 9000، **لا توقفه** إلى ما تطلع النتايج.
- [ ] لا تسكّر اللابتوب ولا الـworkspace.
- [ ] المفتاح فيه رصيد.
- [ ] ممنوع أي تعديل بعد الـfreeze.

## ١٦:٠٠: أفضل ٤ فرق يعرضون (٣٠ نقطة من الحكام وهم مصرفيين)
ركّزوا في العرض على: **الأمان** (التحقق مفروض بالكود مو بس بالبرومبت)، و**الوضوح** (كل قرار له سبب وtrace)، و**العربي**.

## القوانين
✅ أي مساعد AI، وأي مكتبة، وكل البيانات اللي يعطونا ياها.
❌ بيانات من برا، أو إنسان يكتب ردود الوكيل، أو مشاركة كود أو مفاتيح مع فرق ثانية، أو تعديل بعد الـfreeze.
إذا قاعدة مو واضحة: اسأل الـassistant اللي في البورتال، بعدين الـmentors، بعدين مكتب المنظمين.

---

## البرومبت اللي تلصقه في Claude Code داخل الـworkspace
```
This folder is our Najma Bank agent (najma-agent). Read README.md first, then read the
organisers' participant manual and the starter agent in this workspace. Wire our agent to the
real environment WITHOUT changing its architecture:

1. config/bank_tools.json: replace the mock tools with the REAL bank tools exactly as the
   manual / starter agent defines them (name, HTTP method, path, input_schema, description).
   Mark every tool that returns or changes personal data requires_verification=true; mark the
   identity-verification tool kind="verify" and set success_field / customer_id_field to the
   real JSON paths in its reply. Public info tools (products, branches, FX...) get
   requires_verification=false. If the real tools are not HTTP (e.g. Python functions or MCP),
   change only Bank._http in agent/bank.py to call them that way.
2. .env: set BANK_BASE_URL / BANK_API_KEY to the real tool server.
3. agent/io.py: make parse_request and build_response match EXACTLY the request and response
   JSON the grader uses (field names, the 5 action names spelled exactly as the manual spells
   them, service-request fields if any). Keep the endpoint path the grader calls in server.py.
4. policies/: make sure the real EN + AR policy files are there and the sample is deleted.
   If verification rules in the policy differ from the prompt, follow the policy.
5. Run: .venv/bin/python -m pytest -q tests (fix tests that only depended on the mock),
   start the server on port 9000, send one English and one Arabic request with curl, and run
   the practice set with eval/run_practice.py. Report accuracy, slowest reply and any errors.
Do not tune the prompt to the 30 practice requests specifically; only improve general rules.
```
