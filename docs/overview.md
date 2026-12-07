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
  שדות, headers, קודי שגיאה, הכללים של Redis, קטלוג השגיאות, תבניות המפתחות, פורמטי הלוג) כתובות ב-`consts/`, במקום
  אחד. `enums/` מחזיקה קבוצות ערכים סגורות, `dtos/` את הגופים שיוצאים לקלאסטר ול-cluster-client וחוזרים מהם (`dtos/cluster/`),
  ו-`models/` את המודלים הנמוכים שהקונפיג והקוד שמעליו חולקים (ערכי DB, טיפוסי "לא ריק", המודלים של העובדות ב-`consts`).
  מה בכל קובץ קונפיג, ומה בלי ברירת מחדל: `README.md`.
- **כל נושא בקונפיג נטען בעצמו** (`config/topic_settings.py`): הקטע שלו ב-YAML ומשתני הסביבה שלו. אין אובייקט אחד
  שמחזיק את כל הקונפיג, וכל חלק בקוד מקבל רק את הנושאים שהוא צריך. התיקיות ב-`config/` הן לפי ארבעת הקבצים:
  `service/`, `defaults/`, `redis_api/` ו-`clusters/`.

---

## 2. מה בנוי

**יצירת DB באתר אחד, מקצה לקצה.**

- **ממשק** (`contracts/service-api.md`): `POST /v1/databases/create` מחזיר `202` והריצה ברקע; `GET /v1/operations/{trace_id}`
  מחזיר את המצב. ה-trace id של `traceparent` מזהה את הפעולה, ואותו trace פעמיים לא מריץ פעמיים.
  שני ה-routes דורשים HTTP Basic של שירות הביניים (`contracts/service-api.md` סעיף 8).
- **הכנה, צעדים ותוצאה** (`design/creation.md`): בדיקות בלי הקלאסטר, הקלאסטר מהקונפיג, ברירות מחדל לפי מקום; DB,
  יוזרים, הרשאות וקריאה אחרונה של ה-DB; עץ ה-DB שכל ערך בו נקרא מהקלאסטר, או קוד שגיאה ומה שלא בוטל.
- **בטיחות** (`design/saga-engine-and-state.md`): נעילה ובדיקת שמות פנויים תחתיה, בדיקה בקלאסטר אחרי תוצאה לא ידועה,
  ביטול רק אחרי כישלון ודאי, heartbeat וסריקה שמסמנת פעולות של pod שנפל.
- **תצפית** (`README.md`): traces ו-metrics ב-OpenTelemetry, לוג לקונסול ולקובץ JSON, `/health` בשקט.

**נבדק מול קלאסטר אמיתי** (2026-11): הצלחה עם הרשאות שנבדקו בחיבור ל-DB, כשל בחמישה מששת הצעדים (הקריאה האחרונה
רק בטסטים) שהסתיים בביטול מלא, בקשות במקביל, אותו trace, וקריסה באמצע ריצה.

---

## 3. מה חסר

בחירת קלאסטר, הזדהות בטוקן, Active-Active, מחיקה, עריכה, קריאה ישירה לקלאסטר, `Location` בתשובת `202` וכלי לטיפול ידני:
הטבלה והעיצוב ב-`design/planned.md`.

---

## 4. מבנה הקוד

![שכבות הקוד](diagrams/01-layers.drawio.svg)

`src/redis_enterprise_services/`. כיווני הייבוא נאכפים ב-`import-linter` (`pyproject.toml`), מלמעלה למטה. כל שורה
בטבלה מקבצת כמה שכבות. הסדר המדויק בתוך שורה (למשל `recovery` מתחת ל-`steps` ו-`state`) נמצא ב-`pyproject.toml`.

| שכבה | חבילות | מה יש בה |
|---|---|---|
| הרכבה | `composition` | הרצת השרת (`server`), בניית האפליקציה (`app`), כל המחלקות הקונקרטיות ובדיקות הקונפיג בעלייה (`config_checks`) |
| כניסה | `api` | routes, `traceparent`, טיפול בשגיאות |
| פקודות | `creation` | הכנה, ריצה ברקע, תרגום התוצאה |
| תכנון | `planning` | בקשה ⇐ קלאסטר, ברירות מחדל, תוכנית צעדים, בדיקת שמות |
| צעדים, מצב וזיהוי קריסה | `steps`, `state`, `recovery` | צעדי ה-Saga מול הקלאסטר; המימושים ב-Redis; זיהוי קריסה |
| משאבים | `databases`, `resources` | ה-DB; repository אחד (`RestResourceRepository`) לכל סוגי המשאבים, לפי ה-`ResourceApi` של המשאב ב-`consts/resource_apis.py` |
| תעבורה | `cluster_failures`, `cluster`, `cluster_client` | קריאה ל-REST של הקלאסטר דרך cluster-client; מיון שגיאות הקלאסטר ל-Saga |
| מנוע ופעולות | `saga`, `operations` | מנוע ה-Saga, רשומת הפעולה |
| תשתית | `logger`, `telemetry`, `timing`, `background`, `liveness`, `config`, `exceptions` | |
| בסיס | `dtos`, `consts`, `inventory`, `urls`, `sequences`, `models`, `enums` | הגופים מול הקלאסטר וה-cluster-client (`dtos`), עובדות שמנוהלות במקום אחד (`consts`), הקלאסטר מהקונפיג (`ConfiguredCluster`), כתובות, פונקציות טהורות על רשימות (`repeated_values`), המודלים הנמוכים וה-enums |

- המנוע (`saga/`) גנרי: הוא לא מכיר קלאסטר, DB או cluster-client.
- המשאבים והתעבורה לא מכירים את ה-Saga. את שגיאות הקלאסטר ממיין ל-Saga `ClusterFailureClassifier`
  (`cluster_failures/`), שמממש את `FailureClassifier` ומייבא רק את `saga/contract/`.
- טסטים: `tests/unit/`, על הלוגיקה המרכזית. `tests/integration/` מריץ את סקריפטי ה-Lua מול ה-Redis של ה-saga-state
  בקלאסטרים המקומיים, ומדלג כשהוא לא זמין. הזרימה המלאה נבדקה ידנית מול הקלאסטרים המקומיים (סעיף 2).

---

## 5. איפה לקרוא עוד

| מסמך | מה יש בו |
|---|---|
| `README.md` | התקנה, הרצה, קונפיג |
| `contracts/service-api.md` | ה-API: שדות, תשובות, קודי שגיאה |
| `contracts/cluster-client.md` | מה השירות דורש מ-cluster-client |
| `design/creation.md` | איך בקשת יצירה רצה |
| `design/saga-engine-and-state.md` | המנוע, Redis, heartbeat וזיהוי קריסה, טיפול ידני |
| `design/redis-rest-api-behaviour.md` | התנהגויות של ה-REST API של הקלאסטר שהעיצוב נשען עליהן |
| `design/planned.md` | כל מה שלא בנוי, ושאלות פתוחות |

**דיאגרמות** ב-`docs/diagrams/` (`.drawio.svg`, נפתחות כתמונה ונערכות ב-draw.io): `01-layers`, השכבות והגורמים
החיצוניים, ו-`02-context`, מי קורא למי והטלמטריה.
