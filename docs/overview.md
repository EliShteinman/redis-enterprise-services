# redis-enterprise-services: סקירה

נקודת הכניסה למי שבודק את הפרויקט: מה השירות עושה, מה בנוי, מה חסר, ואיפה לקרוא עוד.

---

## 1. מה השירות עושה

השירות מקבל פעולה עסקית אחת על Redis Enterprise, למשל "צור DB עם שלושה יוזרים", ומבצע אותה כרצף של קריאות REST
לקלאסטר. הביצוע בנוי כ-**Saga**: לכל צעד יש פעולה מפצה, ואם צעד נכשל, מה שכבר נעשה מבוטל בסדר הפוך, והקלאסטר חוזר
למצב שלפני הבקשה. כשאי אפשר לדעת מה קרה, השירות לא מנחש: הוא עוצר ומסמן את הפעולה לטיפול ידני.

```
UI + company service -> adapter service -> redis-enterprise-services -> NGINX -> cluster-client -> clusters   (main network A)
                                                       |                    NGINX -> DataPower -> cluster-client -> clusters  (networks B, C)
                                                       +-> Redis (state, locks, results)
```

| רכיב | אחריות | בעלות |
|---|---|---|
| UI והשירות של החברה | מי מורשה להזמין, תקציב, הצוות האחראי ופרטי ההזמנה | החברה |
| שירות המתאם | רושם את ההזמנה ב-DB של הצוות, ומתרגם את הטופס הקבוע של החברה (אחד לכל הטכנולוגיות) לחוזה של השירות | של הבעלים, נכתב בתוך החברה (לא בריפו) |
| **redis-enterprise-services** | פירוק לצעדים, Saga, ביטול, נעילה, מציאת הקלאסטר | הפרויקט הזה |
| NGINX | ניתוב לפי `x-network` לריילי של הרשת, והוספת ה-authorization לריילי. הלוגים שלו ב-Filebeat | החברה |
| DataPower | בדיקת הבקשות והתשובות מול סכמה, ברשתות B ו-C בלבד. ברשת הראשית A אין DataPower | החברה |
| cluster-client | העברת כל קריאה לקלאסטר בתוך רשת היעד, ובדיקת התשובה מול סכמה | פרויקט נפרד |
| Redis של המצב | saga records, נעילות, תוצאות, heartbeats | Redis Enterprise של צוות אחר |
| Elastic | לוגים ו-traces מה-OpenTelemetry Collector של השירות ושל כל ריילי. כל השרשרת של הרשת הראשית A (המתאם, השירות, NGINX והריילי של A) שולחת לאותו Elastic. כל רשת מאחורי DataPower (B, C, וכל רשת שתתווסף) נפרדת לגמרי, ולכל אחת Elastic משלה, שהריילי שלה שולח אליו. המתאם ישלח את הלוגים שלו ב-Filebeat בהמשך | החברה |

![הקשר](diagrams/02-context.drawio.svg)

- **השירות לעולם לא פונה ישירות לקלאסטר.** כל קריאה עוברת דרך NGINX ו-cluster-client של הרשת, וברשתות B ו-C
  גם דרך DataPower (`contracts/cluster-client.md`). מזהה ה-trace (`traceparent`) עובר לאורך כל השרשרת.
- **השירות לא בודק הרשאות עסקיות.** הבקשה כבר אושרה ב-UI.
- **בקונפיג רק מה שמשתנה בין סביבות או שמכוונים אותו.** עובדות על Redis, על ה-cluster-client ועל החוזה (נתיבי REST, שמות
  שדות, headers, קודי שגיאה, הכללים של Redis לשמות, קטלוג השגיאות, פורמטי הלוג) כתובות ב-`consts/`, במקום אחד.
  `enums/` מחזיקה קבוצות ערכים סגורות, `dtos/` את הגופים
  שיוצאים לקלאסטר ול-cluster-client וחוזרים מהם (`dtos/cluster/`), ובענפי ה-API גם את הבקשות והתוצאות (`dtos/api/`).
  `models/` מחזיקה את המודלים הנמוכים שהקונפיג והקוד שמעליו חולקים (ערכי DB,
  טיפוסי "לא ריק"). הקונפיג בארבעה קבצים
  ב-`helm/files/`: `clusters.yaml` (הקלאסטרים), `defaults.yaml` (`database_defaults`, `naming`, `user_resources`),
  `service.yaml` (השירות עצמו: `server`, `log`, `telemetry`, `cluster_client`, `state`, `saga`, `background`, `liveness`)
  ו-`redis_api.yaml` (ההמתנות של `action` ו-`database`, וה-tags של DB). השירות קורא אותם מהתיקייה שמעבירים לו (`RES_CONFIG_DIR` בתמונה,
  ו-`run_local.py` מעביר את `helm/files`), ואין תיקיית ברירת מחדל. הסודות של הקלאסטרים ב-`clusters.yaml`, והגישה
  ל-Redis של מצב ה-saga רק ממשתני הסביבה `RES_STATE__URL` ו-`RES_STATE__KEY_PREFIX`.
- **כל נושא בקונפיג נטען בעצמו** (`config/topic_settings.py`): הקטע שלו ב-YAML ומשתני הסביבה שלו. אין אובייקט אחד
  שמחזיק את כל הקונפיג, וכל חלק בקוד מקבל רק את הנושאים שהוא צריך. התיקיות ב-`config/` הן לפי ארבעת הקבצים:
  `service/`, `defaults/`, `redis_api/` ו-`clusters/`.

---

## 2. מה בנוי

**יצירת DB באתר אחד, מקצה לקצה.**

- **ממשק:** (`contracts/service-api.md`) `POST /v1/databases/create` מחזיר `202`, והריצה ברקע.
  `GET /v1/operations/{trace_id}` מחזיר את המצב. `traceparent` (W3C) חובה, וה-trace id שבו מזהה את הפעולה.
  אותו trace פעמיים לא מריץ פעמיים.
- **הכנה:** בדיקת שם, מציאת הקלאסטר לפי היעד (`target.site`, אתר אחד) מ-`helm/files/clusters.yaml`, וברירות מחדל מ-`helm/files/defaults.yaml` עם
  הדריסות של הסביבה, הרשת, האתר והקלאסטר.
- **צעדים:** קודם ה-DB, אחריו לכל יוזר ACL, role ו-user, אחר כך קישור ההרשאות על ה-DB, ובסוף קריאת ה-DB המלא
  ובדיקה שהוא מחזיק את מה שנשלח. כל צעד מחכה לסיום הפעולה בקלאסטר.
- **בטיחות:**
  - נעילה על ה-DB ועל היוזרים לכל משך הריצה, ובדיקה תחתיה שכל השמות פנויים.
  - תוצאה לא ידועה (timeout, cluster-client שלא ענה) נבדקת בקלאסטר לפני ניסיון חוזר.
  - ביטול רק אחרי כישלון ודאי. כל השאר ⇐ `requires_manual_intervention`, והנעילה נשארת.
- **התאוששות:** heartbeat לכל פעולה, וסריקה בכל pod שמסמנת פעולות של pod שנפל.
- **תוצאה:** עץ ה-DB (`kind: "single_site"`, קלאסטר אחד), שכל ערך בו נקרא מהקלאסטר (endpoints, הגדרות, הרשאות עם ה-uids), או קוד שגיאה ציבורי, הקלאסטר וקוד השגיאה שלו, ורשימה של מה שלא בוטל.
- **תצפית:** traces ו-metrics ב-OpenTelemetry, וה-trace ממשיך ללוגים ול-cluster-client. הלוג לקונסול כשורה או כ-JSON,
  ואפשר גם קובץ JSON מתחלף. `/health` לא נכנס ללוגים מתחת ל-WARNING, ולא ל-traces ול-metrics.

**נבדק מול קלאסטר אמיתי:** הצלחה עם הרשאות שנבדקו בחיבור ל-DB, כשל בכל אחד מששת הצעדים שהסתיים בביטול מלא,
בקשות במקביל, אותו trace, וקריסה באמצע ריצה (`design/creation.md` סעיף 5).

---

## 3. מה חסר

פירוט ועיצוב: `design/planned.md`.

| נושא | מה חסר |
|---|---|
| בחירת קלאסטר | היום קלאסטר `generic` אחד לכל יעד. בחירה בין כמה לפי מקום (dry_run) |
| הזדהות | אין הזדהות מול השירות |
| Active-Active | יצירה, עריכה ומחיקה של CRDB. היצירה ב-route נפרד, `POST /v1/crdbs/create` |
| מחיקה | מחיקת DB עם היוזרים שלו |
| עריכה | עריכת DB ועריכת רשימת היוזרים |
| קריאה ישירה לקלאסטר | route שמעביר בקשה כמו שהיא |
| `Location` בתשובת `202` | השירות לא מחזיר כתובת לראוט הסטטוס; שירות הביניים בונה אותה מה-`trace_id` |
| טיפול ידני | אין כלי. נעשה ב-`redis-cli` (`design/saga-engine-and-state.md` סעיף 10) |

---

## 4. מבנה הקוד

![שכבות הקוד](diagrams/01-layers.drawio.svg)

`src/redis_enterprise_services/`. כיווני הייבוא נאכפים ב-`import-linter` (`pyproject.toml`), מלמעלה למטה. כל שורה
בטבלה מקבצת כמה שכבות. הסדר המדויק בתוך שורה (למשל `recovery` מתחת ל-`steps` ו-`state`, ו-`resources` מתחת לארבע
חבילות המשאבים) נמצא ב-`pyproject.toml`.

| שכבה | חבילות | מה יש בה |
|---|---|---|
| הרכבה | `server`, `app`, `composition` | הרצת השרת, בניית האפליקציה וכל המחלקות הקונקרטיות |
| כניסה | `api` | routes, `traceparent`, טיפול בשגיאות |
| פקודות | `creation` | הכנה, ריצה ברקע, תרגום התוצאה |
| תכנון | `planning` | בקשה ⇐ קלאסטר, ברירות מחדל, תוכנית צעדים, בדיקת שמות |
| צעדים, מצב וזיהוי קריסה | `steps`, `state`, `recovery` | צעדי ה-Saga מול הקלאסטר; המימושים ב-Redis; זיהוי קריסה |
| משאבים | `databases`, `acls`, `roles`, `users`, `resources` | repository לכל סוג משאב |
| תעבורה | `cluster`, `cluster_client`, `cluster_access` | קריאה ל-REST של הקלאסטר דרך cluster-client |
| מנוע ופעולות | `saga`, `operations` | מנוע ה-Saga, רשומת הפעולה |
| תשתית | `logger`, `telemetry`, `timing`, `background`, `liveness`, `config`, `exceptions` | |
| בסיס | `consts`, `inventory`, `urls`, `sequences`, `models`, `enums` | עובדות שמנוהלות במקום אחד (`consts`), הקלאסטר מהקונפיג (`ConfiguredCluster`), כתובות, פונקציות טהורות על רשימות (`repeated_values`), המודלים הנמוכים (ערכי DB, טיפוסי "לא ריק", והמודלים של העובדות ב-`consts`: `NameLimit`, `ErrorCodeRule`) וה-enums |

- המנוע (`saga/`) גנרי: הוא לא מכיר קלאסטר, DB או cluster-client.
- המשאבים והתעבורה לא מכירים את ה-Saga.
- טסטים: `tests/unit/`, על הלוגיקה המרכזית. `tests/integration/` מריץ את סקריפטי ה-Lua מול ה-Redis של ה-saga-state
  בקלאסטרים המקומיים, ומדלג כשהוא לא זמין. הזרימה המלאה נבדקה ידנית מול הקלאסטרים המקומיים (`design/creation.md` סעיף 5).

---

## 5. איפה לקרוא עוד

| מסמך | מה יש בו |
|---|---|
| `README.md` | התקנה, הרצה, קונפיג |
| `contracts/service-api.md` | ה-API: שדות, תשובות, קודי שגיאה |
| `contracts/cluster-client.md` | מה השירות דורש מ-cluster-client |
| `design/creation.md` | איך בקשת יצירה רצה |
| `design/saga-engine-and-state.md` | המנוע, Redis, heartbeat וזיהוי קריסה, טיפול ידני |
| `design/database-and-user-model.md` | שדות ה-DB והיוזרים, ומה נשאר בחוץ |
| `design/redis-rest-api-behaviour.md` | התנהגויות של ה-REST API של הקלאסטר שהעיצוב נשען עליהן |
| `design/planned.md` | כל מה שלא בנוי, ושאלות פתוחות |

### דיאגרמות

כל הדיאגרמות ב-`docs/diagrams/`, כקבצי `.drawio.svg`: נפתחים כתמונה, ונערכים ב-draw.io.

| דיאגרמה | מה היא מראה |
|---|---|
| `01-layers` | כל השכבות, מלמעלה למטה, והגורמים החיצוניים |
| `02-context` | הארכיטקטורה ברמת השירותים, מלמעלה למטה: מי קורא למי, והטלמטריה. נקודת ההתחלה לכל סוכן חדש |
