# מתוכנן: מה עוד לא בנוי

כל מה שבמסמך הזה **לא בנוי**. זה העיצוב שהקוד הקיים בנוי לאפשר: המנוע גנרי (pivot וצעדים שניתנים לחזרה כבר נתמכים),
והמשאבים, הצעדים והחוזה עם cluster-client משותפים. מה שבנוי: `creation.md`, `deletion.md` ו-`saga-engine-and-state.md`. העובדות על ה-REST API
של הקלאסטר שהעיצוב נשען עליהן: `redis-rest-api-behaviour.md`.

| נושא | מה חסר |
|---|---|
| בחירת קלאסטר | ב-`generic`, בחירה בין כמה קלאסטרים לפי מקום |
| הזדהות בטוקן | טוקן קצר במקום שם משתמש וסיסמה. היום HTTP Basic |
| Active-Active | עריכה של הגדרות CRDB (היצירה בנויה: `creation.md`, סעיף 5; המחיקה: `deletion.md`; עדכון ההרשאות: `permissions-update.md`; הוספה והסרה של אתר: `site-change.md`) |
| עריכה | עריכת DB (עדכון היוזרים, הסיסמאות וכללי ה-ACL בנוי: `permissions-update.md`) |
| קריאה ישירה לקלאסטר | route שמעביר בקשה כמו שהיא, בלי rollback |
| `Location` בתשובת `202` | כותרת שמפנה לראוט הסטטוס. החלק הראשון (בסיס הכתובת, כפי שהיא נראית מאחורי ה-gateway) מהקונפיג, והחלק השני (`/v1/operations/{trace_id}`) מהשירות. היום שירות הביניים בונה את הכתובת לבד מה-`trace_id`. אין לזה סעיף עיצוב: זה כל השינוי |

---

## 1. בחירת קלאסטר

היום `resolve_cluster` (`planning/placement.py`) דורש מועמד `generic` אחד לכל יעד. הבחירה הבאה תחליף את הבדיקה הזו באותה
פונקציה:

- **מתאים:** `POST /v1/bdbs?dry_run=1` עם ה-DB המבוקש, על כל מועמד, עם ברירות המחדל שחושבו עבורו. לא יוצר כלום.
  יש מקום ⇐ `200`. אין זיכרון ⇐ `406 insufficient_resources`. חריגה מה-shards של הרישיון ⇐ `400 invalid_license`.
- **איזה מהמתאימים:** שיטה מהקונפיג לכל יעד. **פתוח:** לפי עדיפות, או לפי מקום (הכי פנוי או הכי עמוס). הנתון למקום
  הוא `provisional_memory` מ-`GET /v1/cluster/stats/last`, והוא תואם את תוצאת ה-dry_run.
- **אין מתאים** ⇐ `rejected` עם קוד חדש, `insufficient_resources`.
- **מרוץ:** בקשה אחרת יכולה לתפוס את המקום בין הבדיקה ליצירה. צעד היצירה ייכשל ב-`insufficient_resources`, וה-Saga
  יבוטל כרגיל.
- `resolve_cluster` יקבל גם את ה-DB המבוקש, כדי להריץ את ה-dry_run.

## 2. הזדהות בטוקן

בנוי היום: HTTP Basic. העיצוב של הטוקן (הנפקה, טוקן קצר, החלפת מפתח חתימה, רענון אצל שירות הביניים) ב-
`contracts/service-api.md` סעיף 8, ליד מה שבנוי, כי המעבר משנה את החוזה. המעבר הוא מימוש חדש של `RequestAuthenticator`
וקונפיג, וה-routes לא משתנים.

## 3. Active-Active

היצירה כבר בנויה, ב-route נפרד (`POST /v1/crdbs/create`), ולכן היא לא במסמך הזה: העיצוב ב-`docs/design/creation.md`, סעיף 5,
והחוזה ב-`docs/contracts/service-api.md`, סעיף 3א. גם המחיקה (`deletion.md`) ועדכון ההרשאות (`permissions-update.md`)
בנויים. מה שלא בנוי: עריכה של הגדרות CRDB. הוספה והסרה של אתר: `site-change.md`. היעד בסעיף 4 והעריכה בסעיף 5.

## 4. עריכה: היעד וגילוי

**היעד:** כמו במחיקה (`deletion.md`): עץ הזהויות מהתוצאה האחרונה, וקלאסטר לפי ה-FQDN. בדיקת העץ של המחיקה
(`DatabaseTreeCheck`, `CrdbTreeCheck`) נבדקת גם כאן, עם הקודים שלה (`resource_missing`, `resource_mismatch`,
`foreign_resources`, `crdb_members_mismatch`, `local_database_missing`).

FQDN שלא בקונפיג ⇐ `no_matching_cluster` מיד.

**גילוי:** לפני שבונים תוכנית, השירות קורא את המצב הקיים מהקלאסטר. הקלאסטר הוא מקור האמת, לא התוצאה השמורה.
קודים חדשים בסטטוס (`rejected`):

| קוד | מתי |
|---|---|
| `database_not_found` | `db_uid` (או `crdb_guid`) לא נמצא |
| `sites_diverged` | ב-AA, אתר שונה מהאחרים בשדה שבעריכה |

## 5. עריכה

**עריכת DB** (`POST /v1/databases/update`): כל שדה של ה-DB חוץ מ-`name`, לפחות אחד. ברירות מחדל לא מוחלות.

| # | צעד | סוג |
|---|---|---|
| 1 | עדכון השדות ההפיכים | הפיך (`UpdateDatabaseStep`, כבר בנוי) |
| 2 | עדכון שדות שאי אפשר להחזיר | pivot |

- רשימת השדות שאי אפשר להחזיר תהיה ב-`consts/`. ידוע היום: הגדלת `shards_count`.
- **הסיסמה של `default_user`:** `/v1/bdbs/{uid}/passwords` מוסיף, מחליף או מוחק סיסמה, ואפשר להחזיק שתיים במקביל בזמן
  ההחלפה.
- הקלאסטר דוחה שינויים שהוא לא תומך בהם (למשל הקטנת `shards_count`), והשגיאה שלו חוזרת.
- `UpdateDatabaseStep` משווה את הערכים בקלאסטר לערכים שנשלחו בשוויון מלא (רק סדר ברשימות ב-`ORDER_INSENSITIVE_DATABASE_FIELDS`
  לא משנה). שדה שהקלאסטר מנרמל, למשל `tags` שמקבל `isSystem: false`, לא ייראה כמו הערך החדש, ו-`find_outcome` יחזיר
  `UpdateOutcomeUnclearError`. לפני שעורכים שדות כאלה צריך כלל השוואה ב-`consts/`. היום הצעד משמש רק ל-`roles_permissions`.
- **AA:** `PATCH /v1/crdbs/{guid}` אחד עם `default_db_config`. לפני כן בודקים שאין override באתר לשדות האלה.

**עריכת יוזרים** בנויה כעדכון הרשאות (`POST /v1/databases/permissions/update` ו-`POST /v1/crdbs/permissions/update`):
העיצוב ב-`permissions-update.md`, והחוזה ב-`docs/contracts/service-api.md`, סעיף 3ג.

## 6. קריאה ישירה לקלאסטר

`POST /v1/cluster-requests` עם `{cluster, method, path, body}`. מועבר כמו שהוא דרך אותו client ל-cluster-client, והתשובה של
הקלאסטר חוזרת כמו שהיא. בלי Saga, בלי rollback, בלי הגבלה על method או path. הכתובת חייבת להיות בקונפיג.

---

## שאלות פתוחות

| נושא | שאלה |
|---|---|
| בחירת קלאסטר | לפי עדיפות או לפי מקום? ואם לפי מקום, הכי פנוי או הכי עמוס? |
| שמות יוזרים | איך נאכפת ייחודיות, ואיך כל לקוח מקבל רק את שלו (למשל קידומת לשם)? החלטת מוצר |
| היקף בדיקת השמות | רק הקלאסטר שנבחר (היום), או גם קלאסטרים נוספים באותה רשת וסביבה? |
| שינוי שם של DB | לא הוחלט. אם יתאפשר, גם שמות ה-ACL וה-role שנגזרים ממנו ישתנו |
| התראות | `email_alerts` של ה-DB, ו-`email_alerts` / `bdbs_email_alerts` של היוזר (דלוק כברירת מחדל ביוזר חדש) |
| `tags` | ניהול tags מה-UI (היום נשלחים רק ה-tags מהקונפיג) |

### שדות DB לבדיקה עתידית

| שדה | מה הוא עושה |
|---|---|
| `auto_upgrade` | מעדכן את גרסת ה-DB אוטומטית אחרי שהקלאסטר מתעדכן |
| `master_persistence` | כותב AOF גם ב-master. כרגע ה-master לא כותב. |
| `replication_oom_threshold_percent` | ב-AA, מ-8.4: חוסם כתיבות של לקוחות לפני OOM, כדי שהסנכרון בין האתרים ימשיך |
| `mkms` | פקודות multi-key על פני כמה shards. ב-AA לא נתמך. |
| `slave_ha_priority` | הסדר שבו DBs מקבלים replica חדשה אחרי נפילת node |
| `metrics_export_all` | מוציא את כל המטריקות של ה-shards ל-Prometheus |
| `query_performance_factor` | מקצה יותר CPU ל-Search בכל shard. ב-8.x משתנה בלי restart. |

## להמשך בקוד

| מתי | מה |
|---|---|
| כשתהיה תשובת streaming | להחליף את `UnexpectedErrorMiddleware` (על `BaseHTTPMiddleware`) ב-middleware של ASGI טהור |
| טיפול ידני ב-Saga | כלי (endpoint או פקודה) במקום `redis-cli` |
