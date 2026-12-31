# ה-REST API של Redis Enterprise: מה העיצוב נשען עליו

התנהגויות של [Redis Software REST API](https://redis.io/docs/latest/operate/rs/references/rest-api/) שהתיעוד לא עונה
עליהן, או שהעיצוב תלוי בהן. כולן נבדקו מול Redis Enterprise 8.x בקלאסטרים המקומיים, רובן גם דרך
cluster-client. מה בנוי ומה מתוכנן: `creation.md`, `planned.md`. P1–P16 הם הבדיקות של עדכון ההרשאות (2026-11-30, 8.2.0-25),
עם מספרי הרשומות ב-`re-map/rec/update-permissions/` במאגר המעבדה.

---

## 1. איתור לפי שם

ל-API אין חיפוש לפי שם. מאתרים משאב בשליפה של כל הרשימה מאותו סוג וסינון בקוד. כך עובדים אחרי תוצאה לא ידועה,
ובבדיקת השמות הפנויים (פעם אחת לכל סוג, לא פעם לכל שם).

| משאב | שם ייחודי? | שליפה |
|---|---|---|
| ACL | כן. שם קיים ⇐ `409 name_already_exists`, תלוי רישיות | `GET /v1/redis_acls` |
| role | כן, כמו ACL | `GET /v1/roles` |
| user | כן, כמו ACL. גם בלי `email` | `GET /v1/users`. `fields` לא מצמצם, וחוזר הכל |
| DB | **לא.** ה-API מקבל שני DBs עם אותו שם (ה-UI לא) | `GET /v1/bdbs?fields=uid,name,roles_permissions` (`DATABASE_API.list_fields` ב-`consts/resource_apis.py`) |
| CRDB | לפי `X-Task-ID` שאנחנו קובעים | `GET /v1/crdb_tasks/{id}` מחזיר את `crdb_guid` |

## 2. פעולות אסינכרוניות

| פעולה | איך יודעים שהסתיימה |
|---|---|
| יצירה ועדכון של DB | `status` חוזר ל-`active` (בדרך: `pending`, `active-change-pending`). התשובה כוללת `action_uid`. 1–6 שניות |
| מחיקת DB | `delete-pending`, ואז `404`. כשנייה עד 4 שניות |
| ACL, role, user | אם יש `action_uid`, `GET /v1/actions/{uid}` עד `completed` (או `failed`, `cancelled`, `aborted`) |
| CRDB | `GET /v1/crdb_tasks/{id}` עד `finished`, `failed` או `canceled` (נצפה בהקלטות). ב-`failed`: `errors` עם `cluster_name` |

בלי ההמתנה הצעד הבא נדחה: `PUT` ל-bdb מיד אחרי מחיקת role נדחה ב-`409 busy`, ו-`PUT` בזמן `active-change-pending`
נדחה ב-`409 db_busy`. שניהם זמניים.

## 3. משאבים

### ACL

- יצירה: `POST /v1/redis_acls` `{name, acl}`. התשובה ה-ACL המלא, בלי `action_uid`. כלל שגוי ⇐ `400 invalid_param` עם
  השגיאה של Redis. כלל ריק ⇐ `400 missing_field`.
- מחיקה: `action_uid`, וה-ACL נעלם מיד (`404 redis_acl_not_exist`).
- **יצירה מחדש עם אותו `uid` עובדת.**
- מחיקה של ACL שמחובר ל-DB מצליחה, והקלאסטר מסיר בעצמו את הזוגות שלו מ-`roles_permissions`.
- ACLs מובנים (`Full Access`) read-only: עריכה או מחיקה ⇐ `409`.
- **עדכון:** `PUT /v1/redis_acls/{uid}` `{acl}` ⇐ `200`, ה-ACL עם `action_uid`. `GET` מראה את הכלל החדש מיד, אבל
  ה-data path משתנה רק כשה-action מסתיים (כ-2–3 שניות). גם הביטול מתנהג כך. `PUT` חוזר עם הכלל שכבר שמור ⇐ `200`
  ו-action חדש שמסתיים (`rec/update-permissions`, P1, P4: 0040–0057, 0415–0476).
- כלל עם קטגוריה לא מוכרת או תחביר שגוי ⇐ `400 invalid_param`, וה-`description` מצטט את כל הכלל. פקודה לא מוכרת
  (`+nosuchcommand`) ⇐ `200`, ונשמרת. כלל ריק ב-`PUT` ⇐ `200` ו-action, והכלל לא משתנה, בלי שגיאה (P9: 0241–0263).

### role

- יצירה: `POST /v1/roles` `{name, management, resources: [{type: db, uids: ["7"]}]}`. ה-uids כמחרוזות; מספר ⇐
  `400 invalid_schema`. DB שלא קיים ⇐ `404 db_not_found`. `management` לא מוכר ⇐ `400` עם הערכים המותרים. התשובה בלי
  `action_uid`.
- מחיקה: `action_uid` (כחצי שנייה), וה-role נעלם מיד.
- **יצירה מחדש עם אותו `uid` עובדת.**
- `resources` מגביל את הגישה הניהולית (UI ו-REST) ל-DBs מסוימים. `uids: []` = אף DB. שדה חסר = כל ה-DBs. מחיקת DB
  מסירה אותו מ-`resources`.
- role שיוזר משתמש בו לא נמחק: `406 role_in_use`. מחיקה של role שמחובר ל-DB מסירה את הזוגות שלו, כמו ב-ACL.
- יוזר עם `management: none` מקבל `403` מה-REST API.

### user

- יצירה: `POST /v1/users` `{name, password, role_uids}`. התשובה היוזר המלא עם `action_uid`, והיוזר קיים מיד. role שלא
  קיים ⇐ `404 role_not_exist`. יוזר בלי role ⇐ `400`. סיסמה חלשה מתקבלת. `auth_method` ברירת מחדל `regular`.
- מחיקה: `action_uid`, והיוזר נעלם מיד (`404 user_not_exist`).
- **`uid` לא נשמר ביצירה מחדש:** `POST` מתעלם ממנו בשקט. אף משאב לא מפנה ל-uid של יוזר, ולכן זה לא שובר הפניות.
- **סיסמאות לא חוזרות מה-API.** `/v1/users/password` מאפשר כמה סיסמאות ליוזר (הוספה, החלפה, מחיקה).
- **החלפת סיסמה:** `PUT /v1/users/{uid}` `{password}` ⇐ `200`, היוזר עם `action_uid`. אותה סיסמה פעמיים עובר. חיבורים
  פתוחים ממשיכים לעבוד עם הסיסמה הישנה (P2, P4: 0058–0235, 0415–0476).
- **אורך ומדיניות:** כש-password complexity כבוי, האורך המינימלי של הקלאסטר לא נאכף (7 תווים עוברים), ו-`""` מתקבל
  ו-`AUTH` עם סיסמה ריקה עובד. כשהוא דלוק ⇐ `406 password_not_complex`. ה-REST מקבל עד 65536 תווים, אבל ה-data path
  מקבל עד 255: סיסמה של 256 ומעלה נועלת את היוזר בחוץ. חומת האש חוסמת מעל 100 (P2).
- `email_alerts` דלוק כברירת מחדל ביוזר חדש.

### DB (bdb)

- יצירה: `POST /v1/bdbs` מחזיר את ה-bdb המלא עם `uid`, `status: pending` ו-`action_uid`.
- **התשובות ליצירה, ל-`GET` המלא ולמחיקה כוללות `authentication_redis_pass`, `authentication_admin_pass` ו-
  `authentication_sasl_pass` בטקסט גלוי.** לכן השירות מוחק אותם (`DATABASE_API.secret_fields` ב-`consts/resource_apis.py`) מכל אובייקט לפני שהוא נשמר,
  אחרי בדיקת השלמות.
- `default_user: true` עם `authentication_redis_pass` ⇐ חיבור בלי סיסמה נדחה (`NOAUTH`), ועם הסיסמה עובד. בלי
  סיסמה, כל אחד מתחבר.
- **החלפת הסיסמה של `default_user`** (`/v1/bdbs/{uid}/passwords`, גוף `{"password"}`; נבדק ב-8.2.0-25, 2026-12-23). לכל DB כמה
  סיסמאות במקביל, וכל שינוי בתוקף תוך פחות משנייה:
  - `POST` מוסיף: הישנה והחדשה עובדות יחד. סיסמה שכבר קיימת ⇐ `406 new_password_same_as_current`.
  - `DELETE` מסיר ישנה. את האחרונה שנוספה, כשיש עוד אחת, אי אפשר להסיר: `406 not_supported_action`. לכן ביטול של הוספה הוא `PUT` עם
    הישנה. סיסמה שלא קיימת ⇐ `200` בלי שינוי. **הסרת הסיסמה היחידה ⇐ `200`, וה-DB נפתח בלי סיסמה.**
  - `PUT` משאיר רק את הסיסמה שנשלחה. כך גם `PUT /v1/bdbs/{uid}` עם `authentication_redis_pass`. עריכה של שדה אחר לא נוגעת בסיסמאות.
  - `authentication_redis_pass` מחזיר רק את האחרונה שנוספה. לא ראינו שדה שמראה שיש עוד סיסמאות.
  - חיבור פתוח נשאר פתוח גם אחרי שהסיסמה שלו הוסרה, אלא אם `disconnect_clients_on_password_removal` דלוק (ברירת המחדל: כבוי).
  - **ב-AA:** `PATCH` ל-CRDB עם `default_db_config.authentication_redis_pass` משאיר בכל האתרים רק את החדשה. `POST` ל-`/passwords` הוא
    לכל אתר בנפרד, וה-CRDB ממשיך להחזיק את הישנה עד ה-`PATCH`. `PATCH` עם הערך שה-CRDB כבר מחזיק לא מיישר אתר ששונה מקומית.
    הסנכרון בין האתרים תקין בכל המצבים, גם כשלכל אתר סיסמה אחרת.
- `GET /v1/bdbs/{uid}?fields=a,b` מחזיר רק את השדות. שם שדה לא קיים ⇐ `406 invalid_fields_query_param`. שדה קיים שלא
  הוגדר ב-DB (למשל `tags` לפני שהוגדר) לא חוזר בכלל, ולכן אין לו snapshot.
- `PUT` עם שדות בודדים ⇐ `200` וה-bdb המלא, `active-change-pending`. גם `PUT` עם אותו ערך עובר ל-`active-change-pending`.
  שדה לא קיים ⇐ `400 invalid_schema`. `PUT` עם `uid` ⇐ `500`.
- `tags`: הקלאסטר מוסיף לכל tag `isSystem: false`. `[]` מנקה. `null` ⇐ `400 invalid_schema`.
- בגרסה 8.x כל DB נוצר עם `bf`, `ReJSON`, `timeseries` ו-`search`.
- **`data_persistence: snapshot` חייב `snapshot_policy`.** בלי מדיניות ⇐ `406 invalid_data_persistence` ("Snapshot policy is
  missing"). `aof_policy` שנשלח עם `snapshot` נשמר בלי שימוש. נבדק ב-2026-11-09.
- **לא קובעים `uid` ביצירה.** לפי התיעוד, מי שקובע uid חייב לקבוע אותו בכל ה-DBs שאחריו, כי המספור האוטומטי עלול
  להתנגש בו.

**הפיכות של שדות** (על DB עם נתונים):

| שינוי | תוצאה | הפיך |
|---|---|---|
| `memory_size` למעלה ולמטה, `eviction_policy`, `data_persistence` | הצליח, הנתונים נשמרו | ✅ |
| הפעלת `sharding` (shard אחד) | הצליח | ✅ |
| `replication` הפעלה וכיבוי (2 nodes) | הצליח בשני הכיוונים, כ-2 שניות | ✅ |
| `shards_count` 1 ⇐ 2 | הצליח | ⛔ ההחזרה נכשלת |
| `shards_count` 2 ⇐ 1 | `406` ("requires asm_scaling") | - |
| כיבוי `sharding` עם 2 shards | `406 invalid_sharding` | - |
| `replication` עם node אחד | `406` | - |

ביצירה עם `sharding: true`, התיעוד של Redis לאובייקט ה-bdb קובע ש-`shard_key_regex` חובה. זה לא נבדק מול
קלאסטר, ולכן DB עם Sharding בלי `shard_key_regex` מקבל את הכללים של השירות (`sharding_values`).

### הרשאות (`roles_permissions`)

רשימה בתוך ה-bdb: `[{role_uid, redis_acl_uid}]`. `PUT` שולח את הרשימה המלאה ומחליף את הקודמת.

- יוזר חדש מתחבר רק אחרי שהזוג שלו נכנס לרשימה. הוצאת זוג מהרשימה סוגרת מיד את החיבורים הפתוחים של היוזר, גם כשהוא
  עדיין מחזיק את ה-role (P4, P16: 0415–0476).
- זוג שמפנה ל-role או ל-ACL שלא קיימים ⇐ `406 invalid_roles_permissions` (בלי לציין איזה uid), ושום דבר לא משתנה.
  uid שאינו מספר ⇐ `400 invalid_schema` (P11: 0264–0272).
- מחיקה של role או ACL שעדיין ברשימה ⇐ `200`, והזוג יורד מהרשימה בשקט. מחיקה של role שיוזר מחזיק ⇐
  `406 role_in_use` (P10: 0477–0527).

### dry_run

- קיים ביצירה ובעריכה של `bdbs`, `users`, `roles`, `redis_acls` ו-`crdbs`, ולא יוצר כלום.
- ב-`bdbs`: `POST /v1/bdbs?dry_run=1`. יש מקום ⇐ `200`. אין זיכרון ⇐ `406 insufficient_resources`. חריגה מה-shards
  של הרישיון ⇐ `400 invalid_license`.
- `provisional_memory` מ-`GET /v1/cluster/stats/last` (הזיכרון שעוד אפשר להקצות) תואם אותו: 7.52GB פנויים, dry_run
  עבר ב-1GB ונכשל ב-8GB.
- צעד שתלוי בתוצאה של צעד קודם (למשל יוזר עם `role_uids` של role שעוד לא נוצר) לא ניתן לבדיקה מראש.

### CRDB

- הבקשה ליצירה כוללת לכל קלאסטר URL, FQDN (`name`) ופרטי גישה. התשובה כוללת סיסמאות לכל instance.
- `X-Task-ID` חייב להיות UUID תקני (גרסאות 1–5); ערך אחר ⇐ `400`. אותו `X-Task-ID` פעמיים ⇐ `406 job_exists`, ולא
  נוצר CRDB שני. תוצאת task נשמרת 500 שניות כברירת מחדל, ולכן שולחים `X-Result-TTL` ארוך יותר (24 שעות).
  אחרי שהתוצאה פגה, `GET /v1/crdb_tasks/{id}` עונה `404` כמו ל-task שלא הגיע. שמות CRDB כפולים מותרים, ולכן שם לא
  מזהה CRDB. איך השירות משתמש בזה: `creation.md` סעיף 5.
- **הגדרות בין האתרים** (התיעוד של `crdb/database_config`): `version`, `sharding` ו-`shard_key_regex` חייבים להיות זהים,
  אחרת הסנכרון נכשל; `memory_size`, `eviction_policy`, `shards_count`, `shards_placement` ו-`proxy_policy` מומלץ שיהיו
  זהים; מצב השמירה ו-`replication` מותר שיהיו שונים. השירות שולח לכל האתרים אותן הגדרות (`creation.md` סעיף 5).
- את ה-`guid` הקלאסטר מייצר. אפשר לקבוע אותו ביצירה, אבל לא משתמשים בזה.
- dry_run: `dry_run=true` בלבד (`dry_run=1` נדחה). התשובה תמיד `200` עם task `queued`, והתוצאה רק ב-task. הוא בודק
  בכל אתר מקום, פורט ופרטי גישה. כשכמה אתרים בעייתיים, מדווח רק הראשון.
- יצירה שנכשלת באתר אחד (בשלב הבדיקה) לא משאירה כלום באף אתר. נבדק שוב ב-8.2.0-25: פורט תפוס רק ב-cluster2 ⇐ task
  `failed` עם `errors: [{cluster_name: cluster2.local, error_code: db_create_failed}]`, וב-cluster1 לא נשאר CRDB או bdb.
- **שמות כפולים מותרים:** CRDB שני עם אותו שם נוצר בהצלחה, כמו ב-bdb.
- **`default_db_config` מחזיק רק מה שנשלח:** בדיוק השדות שנשלחו ביצירה, ועוד `module_list`, `port` ו-`tls_mode` שהקלאסטר
  מוסיף. ערך ברירת מחדל שלא נשלח לא מופיע בו, אף שה-bdb המקומי מחזיק אותו (כ-172 שדות). `version` נשלח `8.4` ונשמר
  ב-bdb כ-`8.4.0`. לכל tag הקלאסטר מוסיף `isSystem: false`.
- `PATCH` ל-`default_db_config` משנה רק את השדות שנשלחו, ומגיע ל-bdb בכל אתר. שדה שלא נשלח ביצירה ונוסף ב-`PATCH`
  נשאר ב-`default_db_config` מאז.
- `PUT` ל-bdb מקומי משנה רק אותו: `default_db_config` והאתרים האחרים נשארים עם הערך הקודם, ושום דבר לא מתריע.
- **הוספה והסרה של אתר:** `POST /v1/crdbs/{guid}/updates` עם `{"add_instances": [<instance>]}` או
  `{"remove_instances": {"instances": [<id>]}}` (התיעוד אומר רשימה, וזה נדחה ב-`400`), עם task. מקבל `?dry_run=true`.
  `id` של instance הוא עד 31. ההסרה מחכה שהסנכרון יעביר לאתרים האחרים כל מה שהאתר קיבל, ולכן בלי קישורי סנכרון
  (`replication_links` ריק ב-`health_report`) היא לא מסתיימת.
- **cancel של שינוי מבנה באמצע:** ביטול של הסרת אתר השאיר CRDB שאי אפשר למחוק. `delete_crdb` נתקע על `posted`, ביטול
  בכוח עבר, אבל המחיקה החוזרת נכשלה ב-`busy` ו-`PUT /v1/crdbs/{guid}/purge` נכשל ב-`DB ... does not exist`.
- `GET /v1/crdb_tasks` מחזיר `{"tasks": [...]}`. `PATCH` שגוי ⇐ `400` עם `error_code: null`. cancel ל-task שהסתיים ⇐
  `406 invalid_input`. CRDB שנמחק ⇐ `404 not_found`.
- אתר שנופל באמצע יצירה: ה-task נשאר `started` בלי הגבלה, באתרים התקינים כבר יש bdb מקומי, וה-CRDB לא מופיע ב-
  `GET /v1/crdbs`. `POST /v1/crdb_tasks/{id}/actions/cancel` נכנס לתוקף כשהאתר חוזר, וה-bdb החלקי נמחק. בלי cancel
  היצירה מסתיימת. השירות לא שולח cancel בכלל (`creation.md` סעיף 5), וגם `force` עלול לשבור את ה-CRDB.
- מחיקה: `DELETE /v1/crdbs/{guid}` עם task. כ-10 שניות.
- `GET /v1/crdbs` מחזיר `{"crdbs": [...]}`.
- ה-uid של ה-bdb המקומי ידוע רק לקלאסטר עצמו: `local_databases` או `instances[].db_uid` של `GET /v1/crdbs/{guid}`
  באותו קלאסטר. לכן שואלים כל קלאסטר בנפרד. ה-`id` של כל instance ושם הקלאסטר שלו ב-`instances`.
- `instances[].db_config` דורס את `default_db_config` רק באותו קלאסטר. `PATCH` ל-`default_db_config` לא דורס override כזה.
- `PATCH` עם `instances: [{id, db_config: {roles_permissions}}]` מעדכן כל bdb מקומי עם הזוגות שלו (כ-7 שניות),
  וה-CRDB שומר אותם. `[]` בכל instance מחזיר את שניהם לרשימה ריקה. התיעוד לא מזכיר את השדה ב-`db_config`.
- **`roles_permissions` חי לכל instance.** החלפה של רשימה לא ריקה, וגם `[]`, מכל אתר: `200`, ה-task מסתיים, הערך
  השמור שווה למקומי ולמה שנשלח, וה-sync תקין. `[]` הוא לא המלכודת של `db_config: {}` (P5: 0607–0762).
- `PUT` מקומי ל-`roles_permissions` לא נראה בערך שה-CRDB שומר. `PATCH` לערך השמור לא עושה כלום, בלי שגיאה, גם כשה-bdb
  המקומי שונה ממנו. `PATCH` לערך אחר דורס את המקומי (P6: 0764–0850). שינוי מקומי של `role_uids` או של כלל לא משנה את
  אובייקט ה-CRDB באף אתר (P15: 0987–1025).
- `PATCH` עם זוגות של אובייקטים שחסרים באתר אחד ⇐ `200`, ה-task נכשל אחרי כ-2 שניות ב-`db_update_dryrun_failed` עם שם
  הקלאסטר, ושום אתר לא משתנה (P12: 0857–0909).
- אותו `X-Task-ID` שוב, כשה-task בתור או הסתיים ⇐ `406 job_exists`, וה-`description` מראה את המצב שלו. id חדש עם אותו
  גוף לא משנה כלום (P13: 0916–0967).
- סיסמה שהוחלפה באתר אחד בלבד: לכל אתר הסיסמה שלו (P14: 0968–0986).
- `tags` דרך `default_db_config` מגיעים לכל הקלאסטרים. `PUT` ל-bdb מקומי נשאר רק בו.
- ה-CRDB נוצר עם `search` ו-`ReJSON` בלבד.

## 4. עדכון מותנה (`cluster-state-id`)

כל תשובה כוללת header `cluster-state-id`. `PUT /v1/bdbs/{uid}` עם המזהה, אחרי שהמצב השתנה ⇐ `409 wrong_cluster_state_id`,
והשינוי של האחר נשמר.

| מה השתנה בינתיים | `PUT` עם המזהה הישן |
|---|---|
| `roles_permissions` של אותו DB | נדחה |
| DB **אחר** | נדחה: המזהה של כל הקלאסטר |
| יצירת ACL | עובר |
| DB שעבר מ-pending ל-`active` | נדחה: המזהה עולה גם בלי שינוי שלנו |

לכן לוקחים את המזהה מה-`GET` שממש לפני ה-`PUT`, ו-`wrong_cluster_state_id` הוא שגיאה זמנית. `PATCH /v1/crdbs` מתעלם
מהמזהה, ולכן שם הנעילה של השירות היא השמירה היחידה.

## 5. ריצות במקביל

`roles_permissions` הוא רשימה אחת, ושינוי שלה הוא קריאה ואז כתיבה. שתי ריצות שקוראות את אותה רשימה וכותבות כל אחת
את הזוג שלה דורסות זו את זו: הכתיבה השנייה מוחקת את הזוג של הראשונה. לכן השירות נועל את ה-DB לכל משך הריצה, ושולח
`cluster-state-id`. שינוי מחוץ לשירות (ה-UI של Redis) נתפס רק על ידי `cluster-state-id`.
