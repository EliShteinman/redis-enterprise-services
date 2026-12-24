# חוזה: שירות הביניים ⇐ redis-enterprise-services

ה-API ש-redis-enterprise-services חושף לשירות הביניים: מה נשלח לכל route ומה חוזר. אותו חוזה מתואר גם ב-OpenAPI של
השירות (`/docs`), עם תיאור ודוגמה לכל שדה.

**בנוי היום:** יצירת DB באתר אחד, יצירת DB ב-Active-Active (route נפרד, סעיף 3א), מחיקה של שניהם (סעיף 3ב), עדכון
ההרשאות של שניהם (סעיף 3ג), הוספה והסרה של אתר (סעיף 3ד), עדכון ההגדרות של DB באתר אחד (סעיף 3ה) ושאילתת סטטוס.
**מתוכנן:** סעיף 7.

---

## 1. כללי

| נושא | ערך |
|---|---|
| פורמט | JSON. שדה לא מוכר בגוף הבקשה ⇐ `422 validation_error` |
| מזהה בקשה | header `traceparent` בפורמט W3C, חובה ב-routes של `/v1/`. חסר או לא תקין ⇐ `422 validation_error` על `header.traceparent`. ה-`trace_id` של הפעולה הוא ה-trace id שבו (32 תווי hex) |
| אסינכרוני | פקודה מחזירה מיד `202` עם `trace_id` בלבד, ועם header `Location`: הכתובת של שאילתת הסטטוס של הפעולה. המצב והתוצאה רק בשאילתת הסטטוס (סעיף 5) |
| IDs | ביצירה לא שולחים IDs. הם חוזרים בתוצאה, ובמחיקה ובעדכונים שולחים אותם מהתוצאה האחרונה (של היצירה או של עדכון קודם) |
| סיסמאות | סיסמה של יוזר נשלחת בבקשה וחוזרת בתוצאה (הקלאסטר לא מחזיר סיסמאות, ולכן חוזרת זו שהוא קיבל). בעדכון ההרשאות היא חוזרת רק כשהעדכון קבע אותה, ואחרת `null`. הסיסמה של `default_user` חוזרת לכל DB ב-`db.default_user_password`, כפי שהקלאסטר מחזיר אותה: היא פותחת את כל ה-DB, ולכן מוצגת רק למנהלים. שאר הסיסמאות הפנימיות של ה-DB ושל הקלאסטר לא חוזרות ולא נשמרות |
| הזדהות | `Authorization: Basic` עם שם המשתמש והסיסמה של שירות הביניים, חובה בכל כתובת חוץ מהפתוחות. חסר, לא קריא או שגוי ⇐ `401 unauthenticated` עם `WWW-Authenticate: Basic realm="redis-enterprise-services"` (סעיף 8). ההזדהות נבדקת לפני הכול: לפני בחירת ה-route, לפני `traceparent` ולפני קריאת הגוף. פתוחים רק `/health`, `/openapi.json` ו-`/docs`, בדיוק. כתובת לא מוכרת בלי הזדהות ⇐ `401`, ולא `404` |

| route | |
|---|---|
| `POST /v1/databases/create` | יצירת DB באתר אחד |
| `POST /v1/crdbs/create` | יצירת DB ב-Active-Active (סעיף 3א) |
| `POST /v1/databases/delete` | מחיקת DB באתר אחד (סעיף 3ב) |
| `POST /v1/crdbs/delete` | מחיקת DB ב-Active-Active (סעיף 3ב) |
| `POST /v1/databases/permissions/update` | עדכון היוזרים, הסיסמאות וכללי ה-ACL של DB באתר אחד (סעיף 3ג) |
| `POST /v1/crdbs/permissions/update` | אותו עדכון ב-Active-Active (סעיף 3ג) |
| `POST /v1/crdbs/sites/add` | הוספה של קלאסטר ל-CRDB קיים (סעיף 3ד) |
| `POST /v1/crdbs/sites/remove` | הסרה של קלאסטר מ-CRDB (סעיף 3ד) |
| `POST /v1/crdbs/sites/force-remove` | הסרה בכוח של קלאסטר שלא עונה (סעיף 3ד) |
| `POST /v1/crdbs/sites/purge` | ניקוי של קלאסטר שהוסר בכוח, כשהוא חוזר (סעיף 3ד) |
| `POST /v1/databases/settings/update` | עדכון ההגדרות של DB באתר אחד (סעיף 3ה) |
| `POST /v1/crdbs/settings/update` | אותו עדכון ב-Active-Active (סעיף 3ה) |
| `POST /v1/databases/upgrade` | שדרוג גרסת Redis של DB באתר אחד (סעיף 3ו) |
| `POST /v1/crdbs/upgrade` | אותו שדרוג ב-Active-Active (סעיף 3ו) |
| `POST /v1/databases/default-user-password/update` | החלפת הסיסמה של `default_user` ב-DB באתר אחד (סעיף 3ז) |
| `POST /v1/crdbs/default-user-password/update` | אותה החלפה ב-Active-Active (סעיף 3ז) |
| `GET /v1/operations/{trace_id}` | סטטוס ותוצאה של כל פעולה |
| `GET /health` | `200 {"status": "ok"}`. בלי `traceparent` ובלי הזדהות |

---

## 2. איך פקודה רצה

1. **בדיקות מקומיות**, בלי פנייה לקלאסטר: מבנה הגוף, כללי שם ה-DB, ושהיעד מתאים לקלאסטר בקונפיג. כשל ⇐ תשובה
   מיידית עם קוד HTTP (סעיף 6).
2. **קבלה:** `202` עם `{"trace_id"}`. הפעולה רצה ברקע. הפקודה לא מחזירה מצב או תוצאה.
   ה-header `Location` הוא `/v1/operations/{trace_id}`, ולפניו הכתובת של השירות כפי שהקורא רואה אותה, אם היא מוגדרת
   בקונפיג (`api.public_url`, וב-Helm `publicUrl`).
3. **תוצאה:** `GET /v1/operations/{trace_id}` עד ש-`status` סופי: `succeeded`, `rejected`, `rolled_back` או
   `requires_manual_intervention`. סטטוס שלא מוכר לקורא אינו סופי.

**אותו trace id פעמיים** לא מתחיל פעולה חדשה, גם עם span id אחר וגם עם גוף אחר. התשובה היא אותו `202` עם
`{"trace_id"}`, ואת המצב קוראים בשאילתת הסטטוס. לכן כל פקודה צריכה trace משלה.
- רק מבנה הגוף נבדק לפני החיפוש לפי trace. גוף שלא עומד בחוזה ⇐ `422`, גם אם כבר יש פעולה עם אותו trace.
  שאר הבדיקות המקומיות רצות רק כשה-trace חדש.
- פקודה שנדחתה מיד לא נשמרת. אותו trace עם גוף מתוקן מתחיל פעולה חדשה.
- אם השירות לא הצליח להעביר את הפקודה לריצה ברקע (למשל באמצע כיבוי), התשובה המיידית `500 internal_error` עם
  `internal error: unexpected RuntimeError`, והפעולה נשמרת כ-`rejected` עם `internal_error` וההודעה הקבועה. אותו trace יקבל
  `202`, ושאילתת הסטטוס תראה את התוצאה הזו עד שהיא פגה.
- פעולה שהתקבלה (`202`) ועוד חיכתה בתור כשהשירות כבה נשמרת מיד כ-`rejected` עם `internal_error` וההודעה הקבועה:
  שום דבר לא השתנה בקלאסטר.
- אחרי שהתוצאה פגה (סעיף 5), אותו trace מתחיל פעולה חדשה.

---

## 3. יצירה: `POST /v1/databases/create`

```json
{
  "target": {
    "site": {"environment": "PROD", "network": "net-a", "site": "NY", "cluster": "generic"}
  },
  "spec": {
    "database": {"name": "orders", "memory_size": 1073741824},
    "users": [
      {"name": "app", "password": "…", "acl_rule": "+@all ~orders:*"}
    ]
  }
}
```

שדות הבקשה והתשובה, עם הטיפוסים, החובה והתיאורים: ב-`/docs` וב-`/openapi.json`, שהם מקור האמת של החוזה. כאן רק מה
שהסכמה לא אומרת.

### `target`

**איך נמצא הקלאסטר:** הבקשה מתארת את הקלאסטר ולא יודעת את הכתובת שלו. השירות מתרגם אותו לכתובת לפי
`helm/files/clusters.yaml`, באותם `environment`, `network` ו-`site`: ב-`generic` קלאסטר מסוג `generic`, וב-FQDN
הקלאסטר מסוג `dedicated` עם ה-FQDN הזה. מכאן כל השלבים עובדים עם כתובת הקלאסטר.
- אין קלאסטר מתאים ⇐ `422 no_matching_cluster`.
- בקשה שתקינה לבד, אבל לא תקינה יחד עם ברירות המחדל של הקלאסטר ⇐ `500 configuration_error` עם הסיבה. `sharding: false`
  לא נכשל כך: הוא מוציא את `shard_key_regex` ואת `shards_count` מעל 1 של ברירות המחדל.
- ב-`generic` צריך להיות בדיוק קלאסטר אחד מתאים. יותר מאחד ⇐ `500 configuration_error`. בחירה בין כמה קלאסטרים
  מתוכננת (`design/planned.md`).

### `spec.database`

**כללים:** כל שדה עומד קודם בכללים של Redis עצמו (מהסכמה של הקלאסטר, `/v1/jsonschema`, ומבדיקה מול קלאסטר אמיתי), ועליהם
הכללים של Redis ב-`consts/`: `redis_names.py` לשמות, ו-`redis_rules.py` לאורך הסיסמה, למילים של כלל ה-ACL
ול-`SHARDS_COUNT_MAX` (וב-Active-Active גם לטווח של `compression`). השירות יכול להחמיר את אורך שם ה-DB בקונפיג, ולא מעבר לכלל של Redis. ערך שלא עומד בהם נדחה
מיד, לפני שמתחילה ריצה: שם ⇐ `422 invalid_name`; `SHARDS_COUNT_MAX` והטווח של `compression` הם גבולות על השדות עצמם,
ונבדקים כבר בקריאת הבקשה (התשובה מפרטת את השדה ב-`details`); אורך הסיסמה והמילים של כלל ה-ACL נבדקים בהכנה; שניהם
⇐ `422 validation_error`.

**שם ה-DB:** הכלל של Redis: אותיות באנגלית, ספרות ו-`-`, לא מתחיל ולא נגמר ב-`-`, עד 64 תווים
השירות מחמיר לעד 20 תווים (`naming.database.max_length`). אחרת ⇐ `422 invalid_name`, והכללים שהופרו
ב-`error.message`.

**ברירות מחדל:** שדה שלא נשלח, או נשלח כ-`null`, מקבל את ברירת המחדל של השירות ליעד: `helm/files/defaults.yaml`,
עם הדריסות של הסביבה, הרשת, האתר והקלאסטר ב-`helm/files/clusters.yaml` (`design/creation.md` סעיף 2). השירות שולח
במפורש כל הגדרה שחשובה לו, גם כשהיא שווה לברירת המחדל של Redis, ויש סט מלא לכל סוג: `single_site` ו-`active_active`.

`aof_policy` או `snapshot_policy` שנשלחים בבקשה בלי `data_persistence` של אותו מצב ⇐ `422` מיד, לפני שמתחילה ריצה.
כך גם `sharding: false` יחד עם `shard_key_regex` או `shards_count` מעל 1. `sharding: false` מכל רמה (ברירות המחדל,
`clusters.yaml`, הבקשה) מוציא את `shard_key_regex` ואת `shards_count` מעל 1 של הרמות שמתחתיו, ובקשה עם `shards_count` מעל 1
או `shard_key_regex` מפעילה Sharding גם מעל ברירת מחדל של `sharding: false`. `memory_size` מעל
`request_limits.memory_size_max` (750GiB) או `shards_count` מעל `request_limits.shards_count_max` (50) ⇐ `422 validation_error`,
ביצירה ובעדכון ההגדרות. הגבולות בקונפיג (`helm/files/defaults.yaml`), וצריכים להתאים לסכמת הפיירוול: ערך שהפיירוול
חוסם נכשל באמצע הפעולה. ערכים שרק הקלאסטר יכול לבדוק (למשל זיכרון גדול מהקלאסטר, או `version` שלא קיים) נבדקים בקלאסטר, וכשהוא
דוחה, התוצאה היא `rolled_back` עם `cluster_request_failed`.

### `spec.users[]`

`password` ו-`acl_rule` נבדקים בהכנה מול `consts/redis_rules.py` (אורך הסיסמה, המילים של כלל ה-ACL), ואחרת ⇐ `422 validation_error`.
`acl_rule` ארוך מ-`request_limits.acl_rule_max_length` (256), או עם תו שאינו אות אנגלית, ספרה, רווח או אחד מ-`request_limits.acl_rule_symbols`
(`+-@~%&*.:_{}`) ⇐ `422 validation_error`. לכן אין תת-פקודות (`|`), selectors בסוגריים ותבניות עם `[ ]`: הפיירוול חוסם אותם.
שהפקודות והקטגוריות קיימות בודק הקלאסטר.

### מה נוצר בקלאסטר

1. ה-DB, עם הסיסמה של `default_user` מהשירות.
2. לכל יוזר: ACL בשם `{db}-{user}-acl` עם ה-`acl_rule` שלו, role בשם `{db}-{user}-role`, והיוזר עם ה-role.
3. קישור כל role ל-ACL שלו על ה-DB.

לפני שמשהו נוצר, השירות בודק בכל קלאסטר של הבקשה שכל השמות האלה פנויים: ה-DB, היוזרים, ה-ACLs וה-roles. בכל
יצירה, גם באתר בודד, שם ה-DB נבדק גם מול שמות ה-CRDBs. שם תפוס באתר כלשהו ⇐ `rejected` עם `name_taken`.

**אם צעד נכשל בוודאות,** כל מה שכבר נוצר נמחק בסדר הפוך, וההרשאות על ה-DB חוזרות לערכים הקודמים. התוצאה
`rolled_back`.

**אם לא ידוע אם צעד בוצע** (למשל timeout מול הקלאסטר), השירות בודק בקלאסטר. אם הוא לא יכול לקבוע מה קרה, הוא לא
מבטל כלום, והתוצאה `requires_manual_intervention`. כך גם כשביטול נכשל.

## 3א. יצירת Active-Active: `POST /v1/crdbs/create`

route נפרד ליצירת DB אחד על כמה אתרים (CRDB). אין שדה שבוחר סוג: ה-route קובע. הריצה (סעיף 2), הקבלה, הכישלון
והסטטוסים (סעיף 4), שאילתת הסטטוס (סעיף 5) והשגיאות (סעיף 6) זהים ליצירה באתר אחד, חוץ ממה שכתוב כאן.

```json
{
  "target": {
    "sites": [
      {"environment": "PROD", "network": "net-a", "site": "NY", "cluster": "generic"},
      {"environment": "PROD", "network": "net-a", "site": "TLV", "cluster": "generic"}
    ]
  },
  "spec": {
    "crdb": {"causal_consistency": false, "encryption": false, "compression": 3},
    "database": {"name": "orders", "memory_size": 1073741824},
    "users": [
      {"name": "app", "password": "…", "acl_rule": "+@all ~orders:*"}
    ]
  }
}
```

### `target`

השירות לא מגביל את מספר האתרים. הקלאסטר מגביל את `id` של instance ל-31, ויותר מזה לא נבדק.

כל אתר מתורגם לקלאסטר כמו בסעיף 3, עם אותן שגיאות (`no_matching_cluster`, `configuration_error`). בנוסף:
- אתרים ביותר מ-`network` אחת ⇐ `422 mixed_networks`. סביבה מעורבת לא נבדקת.
- שני אתרים שמתורגמים לאותו קלאסטר ⇐ `422 duplicate_sites`. קלאסטרים עם סיסמה שונה ל-`default_user` ⇐
  `500 configuration_error`: הטעות בקונפיג של הקלאסטרים, לא בבקשה. FQDN או כתובת API שחוזרים ב-`clusters.yaml`
  עוצרים את השירות כבר בעלייה.
- ברירות מחדל שנותנות הגדרות שונות לאתרים שונים, של ה-DB או של ה-CRDB ⇐ `500 configuration_error`, לפני ששום דבר נוצר,
  וההודעה מונה את השדות השונים (במצב שמירה שונה: `data_persistence`, לא `aof_policy` ו-`snapshot_policy`). זה קורה בעיקר
  כשהבקשה מערבבת סביבות; שליחת השדות שבהודעה במפורש בבקשה עוקפת את זה.

`mixed_networks` חוזר רק מה-route הזה. `duplicate_sites` חוזר גם מ-`POST /v1/crdbs/delete` (סעיף 3ב).

### `spec.crdb`

ההגדרות של ה-CRDB עצמו. האובייקט לא חובה, וכל שדה בו לא חובה.

`compression` מחוץ לטווח של `consts/redis_rules.py` ⇐ `422 validation_error`, כבר בקריאת הבקשה.

שדה שלא נשלח, או נשלח כ-`null`, מקבל את ברירת המחדל של השירות: `database_defaults.active_active.crdb`
ב-`helm/files/defaults.yaml`, ורק סביבה או רשת ב-`helm/files/clusters.yaml` יכולות לדרוס אותה (לא אתר ולא קלאסטר, כי CRDB
פרוס על כמה אתרים). כך גם הגדרות ה-DB של Active-Active (`active_active.database`). ערך שנשלח בבקשה קודם לקונפיג. היום: `causal_consistency: false`, `encryption: false`,
`compression: 3`. ההגדרות נשלחות לקלאסטר תמיד במפורש, וחייבות לצאת זהות לכל האתרים.

### `spec.database` ו-`spec.users[]`

אותם מודלים ואותם כללים כמו בסעיף 3. ברירות המחדל של ה-DB מהסט `active_active`.

### מה נוצר בקלאסטרים

CRDB אחד עם DB מקומי בכל אתר, היוזרים, ה-ACLs וה-roles בכל אתר (כל role מוגבל ל-DB המקומי של האתר
שלו), וכשיש יוזרים, PATCH אחד ל-CRDB שקושר בכל אתר כל role ל-ACL שלו. ל-`default_user` אותה סיסמה בכל האתרים.

בדיקת השמות הפנויים, הביטול וההתערבות הידנית כמו בסעיף 3, על כל הקלאסטרים של הבקשה.

---

## 3ב. מחיקה: `POST /v1/databases/delete` ו-`POST /v1/crdbs/delete`

מוחקת בדיוק את מה שהיצירה יצרה. הגוף הוא עץ הזהויות מהתוצאה האחרונה (של היצירה או של עדכון הרשאות), והמחיקה נדחית אם בקלאסטר יש משהו אחר עליו.
הריצה, הקבלה, הסטטוסים והשגיאות זהים ליצירה, חוץ ממה שכתוב כאן. `500` מיידי הוא רק `internal_error`: שום דבר
לפני ה-`202` לא מחזיר `configuration_error`. העיצוב: `docs/design/deletion.md`.

באתר אחד:

```json
{
  "target": {"cluster": "cluster-a.net-a"},
  "database": {
    "db_uid": 7,
    "name": "orders",
    "permissions": [
      {"user_uid": 12, "user_name": "app", "role_uid": 4, "role_name": "orders-app-role", "acl_uid": 9}
    ]
  }
}
```

ב-Active-Active, כל אתר נוכחי של ה-CRDB. האתר הראשון שולח את מחיקת ה-CRDB:

```json
{
  "crdb": {
    "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
    "name": "orders",
    "sites": [
      {"cluster": "cluster-a.net-a", "instance_id": 1, "db_uid": 3, "permissions": [{"user_uid": 12, "user_name": "app", "role_uid": 4, "role_name": "orders-app-role", "acl_uid": 9}]},
      {"cluster": "cluster-b.net-a", "instance_id": 2, "db_uid": 5, "permissions": [{"user_uid": 8, "user_name": "app", "role_uid": 3, "role_name": "orders-app-role", "acl_uid": 6}]}
    ]
  }
}
```

- `cluster` הוא ה-FQDN מהשדה `cluster` של התוצאה. כל שאר הערכים מאותה תוצאה.
- **יוזר פעמיים:** שם יוזר שמופיע פעמיים ב-`permissions` של אותו DB או אותו אתר ⇐ `422 validation_error` מיד, על
  `body.database.permissions` (ב-AA `body.crdb.sites.<n>.permissions`). אותו שם יוזר בשני אתרים תקין.
- **אתר פעמיים (AA):** שני אתרים שה-FQDN שלהם מוביל לאותו קלאסטר ⇐ `422 duplicate_sites` מיד.
- **כבר נמחק:** DB, CRDB או ילד של הבקשה שכבר לא קיים הוא שגיאה: `resource_missing`, ו-`error.resources[]` מונה
  כל אובייקט שחסר. כל הבדל בין הבקשה לקלאסטר נדחה לפני ששום דבר משתנה.
- **נדחה, שום דבר לא השתנה** (`rejected`, עם האובייקטים ב-`error.resources[]`): `resource_missing`,
  `resource_mismatch`, `foreign_resources`, `crdb_members_mismatch`, `local_database_missing` (סעיף 6). קריאה של הבדיקה שנכשלת:
  קלאסטר שלא עונה ⇐ `cluster_unavailable`, קלאסטר שדוחה אותה ⇐ `cluster_request_failed`. בשני המקרים `rejected`, ושום
  דבר לא השתנה. ב-AA כל אתר חייב לענות.
- **הצלחה:** `database` הוא `null`, ו-`deleted[]` מונה כל אובייקט שנמחק (סעיף 4).

## 3ג. עדכון הרשאות: `POST /v1/databases/permissions/update` ו-`POST /v1/crdbs/permissions/update`

מביא את היוזרים של DB לרשימה המלאה שבבקשה: מוסיף, משנה כלל ACL, קובע סיסמה ומסיר. הגוף הוא עץ הזהויות מהתוצאה
האחרונה (אותו מבנה של המחיקה, סעיף 3ב), ועוד `users`. הריצה, הקבלה, הסטטוסים והשגיאות זהים ליצירה, חוץ ממה שכתוב
כאן. `500` מיידי הוא רק `internal_error`: שום דבר לפני ה-`202` לא מחזיר `configuration_error`. העיצוב:
`docs/design/permissions-update.md`.

באתר אחד:

```json
{
  "target": {"cluster": "cluster-a.net-a"},
  "database": {
    "db_uid": 7,
    "name": "orders",
    "permissions": [
      {"user_uid": 12, "user_name": "app", "role_uid": 4, "role_name": "orders-app-role", "acl_uid": 9},
      {"user_uid": 13, "user_name": "reporter", "role_uid": 5, "role_name": "orders-reporter-role", "acl_uid": 10}
    ]
  },
  "users": [
    {"name": "app", "acl_rule": "+@all -@dangerous ~orders:*", "password": "N3w-Passw0rd"},
    {"name": "analyst", "acl_rule": "+@read ~orders:*", "password": "An4lyst-Passw0rd"}
  ]
}
```

ב-AA, `crdb` כמו במחיקה (האתר הראשון שולח את פקודת ה-CRDB), ו-`users` אחד לכל האתרים:

```json
{
  "crdb": {"crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01", "name": "orders", "sites": ["…"]},
  "users": [{"name": "app", "acl_rule": "+@all ~orders:*"}]
}
```

- **`users`** חובה, כל שם פעם אחת, ויכול להיות ריק (מסיר את כל היוזרים). שם שב-`permissions` ⇐ היוזר נשמר; שם חדש ⇐
  יוזר נוסף, עם role ו-ACL משלו; יוזר מ-`permissions` שלא ב-`users` ⇐ מוסר עם ה-role וה-ACL שלו. ב-AA ההשוואה
  לכל אתר בנפרד.
- **`acl_rule`:** יוזר שנשמר מקבל את הכלל כשה-ACL שלו מחזיק כלל אחר. אותו תחביר ואותם גבולות כמו ביצירה, גם
  ליוזר שהכלל שלו לא השתנה.
- **`password`:** חובה ליוזר שנוסף (ב-AA: שנוסף באתר כלשהו, ואז אותה סיסמה בכל האתרים). ליוזר שנשמר: סיסמה חדשה, או
  לא נשלח כדי להשאיר את הנוכחית. בין 8 ל-100 (`PASSWORD_MIN_LENGTH` ו-`PASSWORD_MAX_LENGTH` ב-`consts/redis_rules.py`)
  תווים. סיסמה לא מתבטלת: הקלאסטר לא מחזיר את הישנה.
- **נדחה מיד (`422`):** יוזר שנוסף בלי `password`, סיסמה באורך שמחוץ לטווח, או `acl_rule` מחוץ לתחביר או לגבולות ⇐
  `validation_error`. שם של יוזר שנוסף, או שם ה-ACL או ה-role שנבנה ממנו, לא עומד בכללי השמות ⇐ `invalid_name`.
  FQDN שלא בקונפיג ⇐ `no_matching_cluster`. AA, שני אתרים לאותו קלאסטר ⇐ `duplicate_sites`. יוזר פעמיים ⇐
  `validation_error`, כמו במחיקה.
- **נדחה, שום דבר לא השתנה** (`rejected`, עם האובייקטים ב-`error.resources[]`): אותה בדיקת עץ של המחיקה. כל
  אובייקט של העץ שכבר לא בקלאסטר (ה-DB, user, role או ACL של כל יוזר בעץ, גם של יוזר שהעדכון מסיר, ב-AA ה-CRDB)
  ⇐ `resource_missing`; ב-AA DB מקומי שחסר כשה-CRDB קיים ⇐ `local_database_missing`; זוג של יוזר בעץ שחסר
  ב-`roles_permissions`, או ב-AA זוגות שה-CRDB שומר אחרת מהעץ ⇐ `resource_mismatch`; role עם `resources` ריק ⇐
  `foreign_resources`. שם של יוזר שנוסף תפוס ⇐ `name_taken`.
- **הצלחה:** `database` בצורה של תוצאת היצירה, שנקרא מהקלאסטר (סעיף 4).

## 3ד. הוספה והסרה של אתר: `POST /v1/crdbs/sites/add` ו-`POST /v1/crdbs/sites/remove`

מוסיף קלאסטר ל-CRDB קיים, או מסיר ממנו קלאסטר. הגוף הוא עץ הזהויות של ה-CRDB מהתוצאה האחרונה (אותו מבנה של המחיקה,
סעיף 3ב), ועוד `cluster`, וגם `users` בהוספה. הריצה, הקבלה, הסטטוסים והשגיאות זהים ליצירה, חוץ ממה שכתוב כאן.
`500` מיידי הוא `internal_error`, ובהוספה גם `configuration_error`: לקלאסטר החדש סיסמה אחרת ל-`default_user` מאשר
לאתרים הקיימים. הטעות בקונפיג של הקלאסטרים, לא בבקשה, כמו ביצירת AA (סעיף 3א). העיצוב: `docs/design/site-change.md`.

הוספה:

```json
{
  "crdb": {"crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01", "name": "orders", "sites": ["…"]},
  "cluster": "cluster-c.net-a",
  "users": [{"name": "app", "acl_rule": "+@all ~orders:*", "password": "N3w-Passw0rd"}]
}
```

הסרה:

```json
{
  "crdb": {"crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01", "name": "orders", "sites": ["…"]},
  "cluster": "cluster-b.net-a"
}
```

- **`cluster`:** ה-FQDN של הקלאסטר, כמו שהוא כתוב בקונפיג.
- **`users` (רק בהוספה):** היוזרים של האתר החדש, כל שם פעם אחת, וכל אחד עם `password`. אותם כללים של עדכון ההרשאות
  (סעיף 3ג).
- **נדחה מיד (`422`):**
  - **`validation_error`:** יוזר בלי `password`, סיסמה או `acl_rule` מחוץ לכללים, יוזר פעמיים. בהסרה: `cluster` שאינו
    אתר בעץ, או שהוא האתר היחיד.
  - **`invalid_name`:** שם יוזר, או שם ה-ACL או ה-role שנבנה ממנו, לא עומד בכללי השמות.
  - **`no_matching_cluster`:** FQDN שלא בקונפיג.
  - **`duplicate_sites`:** שני אתרים לאותו קלאסטר, או הוספה של קלאסטר שכבר אתר בעץ.
  - **`mixed_networks`:** בהוספה, קלאסטר ברשת אחרת מהאתרים הקיימים.
- **נדחה, שום דבר לא השתנה** (`rejected`): אותה בדיקת עץ של המחיקה ועדכון ההרשאות, על כל האתרים: כל הבדל בין
  הבקשה לקלאסטר, ובהם אובייקט של העץ שכבר לא קיים (`resource_missing`). בהוספה גם `name_taken`: שם ה-DB, או שם user, ACL או role של יוזר, כבר תפוס בקלאסטר החדש.
- **הצלחה:** סעיף 4.

### אתר שלא עונה: `POST /v1/crdbs/sites/force-remove`

`sites/remove` דורש שכל האתרים יענו, ודוחה אתר שנפל ב-`cluster_unavailable`. השירות אף פעם לא עובר לבד להסרה בכוח:
היא route נפרד, עם אותו גוף של ההסרה. העיצוב: `docs/design/unreachable-site.md`.

- **"לא עונה" הוא מנקודת המבט של ה-cluster-client:** אם רק הדרך ממנו לאתר חסומה, האתר תקין ובכל זאת יוסר. לכן לפני
  הבקשה צריך לוודא שהאתר באמת נפל.
- **האתר לא עונה:** השירות מנסה לקרוא אותו לפי `saga.step_retry` (6 ניסיונות, כ-30 שניות של המתנות). תשובה אחת, גם שגיאה של
  הקלאסטר, ⇐ `rejected` עם `site_still_answers`. כשה-cluster-client עצמו לא עונה אי אפשר לדעת ⇐ `cluster_unavailable`.
- **קלאסטר שהותקן מחדש וחזר ריק לפני שהוסר** עונה, ולכן גם ההסרה בכוח וגם ההסרה הרגילה נדחות. הטיפול ידני.
- **כל שאר האתרים** חייבים לענות ולהתאים לעץ, כמו בהסרה הרגילה.
- **הצלחה:** `database` עם האתרים שנשארו, ו-`detached_site`: מה שנשאר בקלאסטר שלא ענה. צריך לשמור אותו בשביל הניקוי.
- **כשהאתר חוזר הוא לא יודע שהוסר:** לקוחות שמחוברים אליו ממשיכים לקרוא ולכתוב, והכתיבות לא מגיעות לאתרים האחרים.

### ניקוי של אתר שהוסר בכוח: `POST /v1/crdbs/sites/purge`

```json
{
  "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
  "name": "orders",
  "site": {"cluster": "cluster-b.net-a", "instance_id": 2, "db_uid": 5, "permissions": ["…"]}
}
```

- **`site`:** ה-`detached_site` מהתוצאה של ההסרה בכוח, כמו שהוא.
- **מוחק** את ה-DB שנשאר באתר, **כולל נתונים שנכתבו רק בו**, ואחריו את היוזרים, ה-roles וה-ACLs שלו.
- **נדחה, שום דבר לא השתנה** (`rejected`): השירות שואל כל אתר אחר שהאתר המנותק עוד מונה.
  - אחד מהם עדיין מונה את האתר, או שהאתר הוא החבר היחיד ⇐ `crdb_members_mismatch`.
  - לאף אחד מהם כבר אין את ה-CRDB ⇐ `crdb_members_mismatch`: אין מי שיאשר שהאתר הוסר, ואולי אצלו העותק האחרון של הנתונים.
    לכן **מנקים את האתר לפני שמוחקים את ה-CRDB**. אחרי המחיקה הניקוי ידני.
  - אחד מהם לא עונה ⇐ `cluster_unavailable`. אחד מהם לא בקונפיג ⇐ `no_matching_cluster`.
  - ה-CRDB כבר לא באתר ⇐ `resource_missing`. אובייקט אחר שונה מהבקשה ⇐ אותם קודים של בדיקת העץ.
- **הצלחה:** `deleted[]` עם ה-DB, היוזרים, ה-roles וה-ACLs. `database` הוא `null`. אחריה אפשר להוסיף את הקלאסטר בחזרה ב-`sites/add`.

---

## 3ה. עדכון הגדרות: `POST /v1/databases/settings/update`

משנה את ההגדרות של DB קיים באתר אחד: רק השדות שב-`changes`. הגוף הוא עץ הזהויות מהתוצאה האחרונה (אותו מבנה של
המחיקה, סעיף 3ב), ועוד `changes`. הריצה, הקבלה, הסטטוסים והשגיאות זהים ליצירה, חוץ ממה שכתוב כאן. `500` מיידי הוא
`internal_error`, או `configuration_error` כשהמילוי של מצב השמירה מהקונפיג לא תקין. העיצוב: `docs/design/settings-update.md`.

```json
{
  "target": {"cluster": "cluster-a.net-a"},
  "database": {
    "db_uid": 7,
    "name": "orders",
    "permissions": [
      {"user_uid": 12, "user_name": "app", "role_uid": 4, "role_name": "orders-app-role", "acl_uid": 9}
    ]
  },
  "changes": {"memory_size": 2147483648, "eviction_policy": "allkeys-lru", "shards_count": 4}
}
```

- **`changes`** חובה, לפחות שדה אחד, ורק השדות שהמשתמש שינה, עם הערך החדש. שדה שלא נשלח (או `null`) לא משתנה. מותר:
  `memory_size`, `replication`, `shards_count`, `data_persistence`, `aof_policy`, `snapshot_policy`, `eviction_policy`,
  `shards_placement`, `proxy_policy`, `slave_ha`, עם אותם ערכים מותרים של היצירה (סעיף 3). `memory_size` או `shards_count` מעל
  הגבול שבקונפיג ⇐ `422 validation_error`.
- **לא מותר לערוך:** `name`, `version` (שדרוג גרסה הוא route נפרד, סעיף 3ו), `sharding` ו-`shard_key_regex`.
- **מצב שמירה:** `aof_policy` רק עם `aof` ו-`snapshot_policy` רק עם `snapshot`, כמו ביצירה. בקשה שמשנה את
  `data_persistence` ולא שולחת את המדיניות של המצב החדש מקבלת אותה מהקונפיג, כמו ביצירה.
- **`shards_count`** רק עולה, ורק לכפולה של המספר הנוכחי (כלל של Redis): מ-1 לכל מספר, מ-2 ל-4, 6, 8…, מ-3 ל-6, 9,
  12…. ב-DB בלי Sharding, Redis מדליק Sharding בעצמו עם ה-`shard_key_regex` הרגיל. ההעלאה לא חוזרת: היא רצה אחרונה,
  אחרי שכל שאר השינויים הצליחו.
- **נדחה מיד (`422`):** `changes` ריק, שדה שלא מותר לערוך או לא מוכר, `aof_policy` או `snapshot_policy` עם
  `data_persistence` של מצב אחר באותה בקשה ⇐ `validation_error`. FQDN שלא בקונפיג ⇐ `no_matching_cluster`. יוזר פעמיים
  ⇐ `validation_error`, כמו במחיקה.
- **נדחה, שום דבר לא השתנה** (`rejected`): אותה בדיקת עץ של המחיקה (`resource_missing`, `resource_mismatch`,
  `foreign_resources`, עם האובייקטים ב-`error.resources[]`), ואז מול הערכים בקלאסטר, עם השדות ב-`error.fields[]`:
  - `invalid_change`: ערך שאי אפשר להגיע אליו מהערך הנוכחי: `shards_count` קטן מהנוכחי או לא כפולה שלו, או
    `aof_policy` / `snapshot_policy` בלי שינוי של `data_persistence` כשה-DB במצב שמירה אחר.
  - `already_held`: שדה שב-`changes` כבר מחזיק בקלאסטר את הערך המבוקש. כל שדה כזה נדחה, גם כששדות אחרים בבקשה
    משתנים.
- **שדה ששונה ידנית ולא נשלח** לא נבדק: התוצאה מחזירה את הערך האמיתי שלו.
- **הצלחה:** `database` בצורה של תוצאת היצירה, שנקרא מהקלאסטר בסוף העדכון (סעיף 4).

### ב-Active-Active: `POST /v1/crdbs/settings/update`

אותו עדכון, עם ערך אחד לכל האתרים. מה שלא כתוב כאן זהה לאתר אחד.

```json
{
  "crdb": {
    "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
    "name": "orders",
    "sites": [
      {"cluster": "cluster-a.net-a", "instance_id": 1, "db_uid": 3, "permissions": []},
      {"cluster": "cluster-b.net-a", "instance_id": 2, "db_uid": 5, "permissions": []}
    ]
  },
  "changes": {"memory_size": 2147483648, "compression": 6, "shards_count": 4}
}
```

- **`crdb`:** אותו עץ של המחיקה (סעיף 3ב). אין `target`.
- **`changes`:** השדות של אתר אחד, ועוד `causal_consistency`, `encryption` ו-`compression` (0–6).
- **נדחה מיד:** שני אתרים על אותו קלאסטר ⇐ `422 duplicate_sites`. מדיניות שמירה מהקונפיג ששונה בין האתרים ⇐ `500
  configuration_error`. שליחה של המדיניות בבקשה מונעת את זה.
- **נדחה, שום דבר לא השתנה** (`rejected`), לפי הסדר: בדיקת העץ של המחיקה ב-AA, אתרים שלא מחזיקים את אותן הגדרות
  (`sites_diverged`, עם הערך בכל אתר ב-`error.diverged_fields[]`, סעיף 4), ואז `invalid_change` ו-`already_held`.
- **`shards_count`** ב-CRDB שנוצר בלי Sharding ⇐ `invalid_change`: Redis לא מדליק Sharding ב-CRDB קיים.
- **הצלחה:** `database` מסוג `active_active`, שנקרא מכל האתרים ומה-CRDB, עם `user_password: null`.

## 3ו. שדרוג גרסה: `POST /v1/databases/upgrade`

משדרג את גרסת Redis של DB קיים. הגוף הוא אותו עץ ואותו `target` של עדכון ההגדרות (סעיף 3ה), ועוד `version`. מה שלא
כתוב כאן זהה לעדכון ההגדרות. העיצוב: `docs/design/version-upgrade.md`.

```json
{
  "target": {"cluster": "cluster-a.net-a"},
  "database": {"db_uid": 7, "name": "orders", "permissions": []},
  "version": "8.6"
}
```

- **`version`** חובה, בצורה `major.minor`. אין ברירת מחדל. צורה אחרת ⇐ `422 validation_error`.
- **אי אפשר להחזיר שדרוג:** Redis לא מוריד גרסה.
- **נדחה, שום דבר לא השתנה** (`rejected`), לפי הסדר: בדיקת העץ של המחיקה, ואז:
  - `invalid_change`: ה-DB בגרסה גבוהה מהמבוקשת, או שהקלאסטר לא תומך בגרסה. הגרסה ב-`error.fields[]`.
  - `already_held`: ה-DB כבר בגרסה המבוקשת.
  - `resource_not_ready`: ה-DB לא `active`. ה-DB ב-`error.resources[]`.
- **בזמן השדרוג** הנתונים נשארים, גם בלי replication ובלי שמירה לדיסק. בלי replication הלקוחות מקבלים ניתוק או שגיאות
  `LOADING` לזמן קצר, ולכן הם צריכים לנסות שוב.
- **הצלחה:** `database` בצורה של תוצאת היצירה, עם הגרסה המלאה ב-`settings.version`.

### ב-Active-Active: `POST /v1/crdbs/upgrade`

בקשה אחת משדרגת את כל האתרים. הגוף: `crdb`, אותו עץ של עדכון ההגדרות, ו-`version`. אין `target`.

- **נדחה מיד:** שני אתרים על אותו קלאסטר ⇐ `422 duplicate_sites`.
- **הבדיקות** הן של אתר אחד, בכל האתרים: אף אתר לא בגרסה גבוהה מהמבוקשת, כל קלאסטר תומך בה, וכל ה-DBs `active`.
- **אתרים בגרסאות שונות** לא נדחים, כל עוד לפחות אחד צריך את השדרוג. `already_held` רק כשכולם כבר בגרסה המבוקשת.
- **השדרוג נשלח ואי אפשר לקבוע איך הסתיים** (למשל הזמן עבר וה-DB לא בגרסה המבוקשת) ⇐ `requires_manual_intervention`. באתר
  אחד הקוד הוא `internal_error`, והסיבה בהודעה.
- **נכשל אחרי שחלק מהאתרים שודרגו** ⇐ `requires_manual_intervention`, וההודעה כוללת את הגרסה בכל אתר. אחרי
  שהטיפול הידני משחרר את הנעילה, אותה בקשה עם trace חדש משלימה את האתרים שנשארו. כך גם כשאתר היה בגרסה המבוקשת עוד לפני
  הבקשה, או כשאי אפשר לקרוא את הגרסה אחרי השדרוג.
- **הצלחה:** `database` מסוג `active_active`, שנקרא מכל האתרים ומה-CRDB, עם `user_password: null`.

## 3ז. הסיסמה של `default_user`: `POST /v1/databases/default-user-password/update`

מחליף את הסיסמה של `default_user` ב-DB קיים. הגוף הוא אותו עץ ואותו `target` של עדכון ההגדרות (סעיף 3ה), ועוד `password`. מה שלא
כתוב כאן זהה לעדכון ההגדרות. העיצוב: `docs/design/default-user-password.md`.

```json
{
  "target": {"cluster": "cluster-a.net-a"},
  "database": {"db_uid": 7, "name": "orders", "permissions": []},
  "password": "N3w-Default-Passw0rd"
}
```

- **`password`** חובה. 8 תווים לפחות, ועד `request_limits.default_user_password_max_length` (50). אחרת ⇐ `422 validation_error`.
- **ההחלפה מיידית:** החדשה נכנסת, וכל סיסמה קודמת מפסיקה לעבוד. חיבור פתוח לא מתנתק. היוזרים של ה-DB לא מושפעים.
- **אותה סיסמה שוב** לא נדחית: אחרי הבקשה רק היא עובדת, גם אם מישהו הוסיף עוד סיסמה ידנית.
- **נדחה, שום דבר לא השתנה** (`rejected`): בדיקת העץ של המחיקה.
- **נכשל** ⇐ `rolled_back`, והסיסמה הקודמת מוחזרת, גם אם מישהו החליף אותה ב-DB ידנית בזמן הפעולה. סיסמה נוספת שהוסיפו ידנית לא מוחזרת.
  כשאי אפשר לקבוע אם צעד הצליח, או כשגם ההחזרה נכשלה ⇐ `requires_manual_intervention`, וייתכן שהחדשה בתוקף.
- **הצלחה:** `database` בצורה של תוצאת היצירה, עם הסיסמה שנקראה מהקלאסטר ב-`db.default_user_password`.

הקונפיג (`default_user_password` ב-`clusters.yaml`) לא משתנה, והוא קובע רק את הסיסמה של DB חדש.

### ב-Active-Active: `POST /v1/crdbs/default-user-password/update`

בקשה אחת מחליפה בכל האתרים. הגוף: `crdb`, אותו עץ של עדכון ההגדרות, ו-`password`. אין `target`.

- **נדחה מיד:** שני אתרים על אותו קלאסטר ⇐ `422 duplicate_sites`.
- **אתר שהסיסמה שלו שונתה ידנית** לא נדחה: גם הוא מקבל את החדשה. בביטול כל אתר מקבל בחזרה את הסיסמה שהייתה לו.
- **הצלחה:** `database` מסוג `active_active`, עם הסיסמה שנקראה מכל אתר. אתר שיתווסף אחר כך מקבל את הסיסמה של ה-CRDB.

## 4. התשובה

### קבלה (`202`)

```http
Location: https://gateway.example/redis/v1/operations/4bf92f3577b34da6a3ce929d0e0e4736
```
```json
{"trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"}
```

### הצלחה

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "status": "succeeded",
  "database": {
    "kind": "single_site",
    "name": "orders",
    "memory_size": 1073741824,
    "cluster": {
      "cluster": "cluster-a.net-a", "cluster_url": "https://cluster-a.net-a:9443",
      "environment": "PROD", "network": "net-a", "site": "NY",
      "access": {
        "endpoints": [ {"dns_name": "redis-12000.cluster-a.net-a", "port": 12000, "addr": ["10.0.0.5"]} ]
      },
      "db": {
        "db_uid": 7,
        "default_user_password": "D3fault-Passw0rd",
        "settings": {"name": "orders", "memory_size": 1073741824, "version": "8.4.0", "replication": true,
                     "data_persistence": "aof", "aof_policy": "appendfsync-every-sec", "…": "…"},
        "permissions": [
          {"user_uid": 12, "user_name": "app", "user_password": "S3cure-Passw0rd",
           "acl_uid": 9, "acl_rule": "+@all ~orders:*", "role_uid": 4, "role_name": "orders-app-role"}
        ]
      }
    }
  }
}
```

כל ערך של ה-DB, של היוזר, של ה-ACL ושל ה-role נקרא מהקלאסטר. אין ערך שמגיע מהבקשה, חוץ מסיסמת היוזר: הקלאסטר אף פעם לא מחזיר אותה,
ולכן חוזרת הסיסמה שהקלאסטר קיבל כשיצר את היוזר. `cluster` (ה-FQDN של הקלאסטר), `cluster_url`, `environment`, `network` ו-`site` מגיעים
מהקונפיג. ביצירה באתר אחד `kind` הוא תמיד `single_site`. `settings` מחזיק תמיד את כל שדות היצירה, וכל שדה והטיפוס שלו מפורטים ב-`/openapi.json`.

### הצלחה ב-Active-Active

אותה מעטפת, ו-`database` עם `kind: "active_active"` (מקוצר: השדות של כל ענף כמו למעלה):

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "status": "succeeded",
  "database": {
    "kind": "active_active",
    "name": "orders",
    "memory_size": 1073741824,
    "crdb": {
      "guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
      "causal_consistency": false,
      "encryption": false,
      "featureset_version": 12,
      "protocol_version": 1,
      "default_db_config": {"name": "orders", "memory_size": 1073741824, "replication": true, "eviction_policy": "noeviction", "default_user": true, "tags": ["…"], "port": 12000, "tls_mode": "disabled", "…": "…"}
    },
    "clusters": [
      {"cluster": "cluster-a.net-a", "cluster_url": "https://cluster-a.net-a:9443", "environment": "PROD", "network": "net-a", "site": "NY",
       "instance_id": 1, "compression": 3,
       "access": {"endpoints": ["…"]}, "db": {"db_uid": 7, "settings": {"…": "…"}, "permissions": ["…"]}},
      {"cluster": "cluster-b.net-a", "cluster_url": "https://cluster-b.net-a:9443", "environment": "PROD", "network": "net-a", "site": "TLV",
       "instance_id": 2, "compression": 3,
       "access": {"endpoints": ["…"]}, "db": {"db_uid": 4, "settings": {"…": "…"}, "permissions": ["…"]}}
    ]
  }
}
```

כל ענף מגיע מה-DB המקומי באותו אתר, עם היוזר, ה-ACL וה-role שנוצרו בו. `kind` הוא תמיד `active_active`.

`default_db_config` מחזיק את ההגדרות שהשירות שלח, ועוד מה שהקלאסטר מוסיף (`port`, `tls_mode`, `module_list` ו-`isSystem` על כל tag).
שדה שה-CRDB לא שומר לא מופיע. שדות אחרים שמישהו הוסיף ל-CRDB מחוץ לשירות לא מוחזרים. הרשימה המלאה ב-`/openapi.json`.

השירות מתאים instance לענף לפי `cluster_url`, כשהוא משווה בלי רישיות ועם הפורט ברירת המחדל של הסכמה, ובודק שכל
instance שייך לאחד הענפים.

### הצלחה של מחיקה

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "status": "succeeded",
  "database": null,
  "deleted": [
    {"cluster_url": "https://cluster-a.net-a:9443", "resource_type": "database", "uid": 7, "name": "orders", "already_gone": false},
    {"cluster_url": "https://cluster-a.net-a:9443", "resource_type": "user", "uid": 12, "name": "app", "already_gone": false},
    {"cluster_url": "https://cluster-a.net-a:9443", "resource_type": "role", "uid": 4, "name": "orders-app-role", "already_gone": false},
    {"cluster_url": "https://cluster-a.net-a:9443", "resource_type": "acl", "uid": 9, "name": "orders-app-acl", "already_gone": false}
  ]
}
```

ב-AA הפריט הראשון הוא ה-CRDB: `resource_type: crdb`, `uid: null` ו-`crdb_guid`, באתר ששלח את המחיקה. אחריו פריט
`database` לכל אתר, עם ה-`db_uid` של הבקשה (מחיקת ה-CRDB מוחקת אותו), ואז היוזר, ה-role וה-ACL של כל אתר. `deleted` מופיע רק בהצלחה של מחיקה, של הסרת אתר או של ניקוי אתר.
`already_gone: true` כשהאובייקט כבר לא היה בקלאסטר כשהצעד הגיע אליו: מישהו מחק אותו ידנית בין בדיקת העץ לצעד, או
שניסיון חוזר של הצעד מצא כבר נמחק את מה שהמחיקה הזו מחקה. בדיקת העץ עצמה דוחה אובייקט שחסר (`resource_missing`).

### הצלחה של עדכון הרשאות

אותו `database` של היצירה (`single_site` או `active_active`), שנקרא מהקלאסטר בסוף העדכון: ה-DB, ולכל יוזר ב-`users`,
לפי הסדר שלו, ה-user, ה-role וה-ACL. `user_password` מופיע רק ליוזר שהעדכון קבע לו סיסמה (נוסף, או נשמר ונשלחה לו
`password`), ולשאר `null`. ב-AA `crdb` מה-CRDB כפי שנקרא, וכל ענף עם היוזרים של האתר שלו.

### הצלחה של עדכון הגדרות

אותו `database` של היצירה (`single_site`), שנקרא מהקלאסטר בסוף העדכון: ה-DB עם כל ההגדרות שלו, גם אלה שלא נשלחו, ולכל
יוזר בעץ, לפי הסדר שלו, ה-user, ה-role וה-ACL, עם `user_password: null`. העדכון לא משנה uid-ים או שמות, ולכן העץ
של הבקשה הבאה לא משתנה.

### הצלחה של הוספה והסרה של אתר

- **הוספה:** `database` בצורה של עדכון ההרשאות ב-AA, עם כל האתרים כולל החדש, שנקרא מהקלאסטרים בסוף. `user_password`
  מופיע רק ליוזרים של האתר החדש.
- **הסרה:** `database` עם האתרים שנשארו, שנקרא ממש לפני ההסרה, ו-`deleted[]` כמו במחיקה: ה-DB המקומי של האתר המוסר,
  וה-user, ה-role וה-ACL של כל יוזר שלו.
- **הסרה שנעצרה אחרי שהאתר יצא** (`requires_manual_intervention`): גם שם `database` הוא העץ של האתרים שנשארו. יש
  לשמור אותו ולשלוח אותו כעץ של הפקודה הבאה.

- **הסרה בכוח:** `database` עם האתרים שנשארו, ו-`detached_site` במקום `deleted[]`, כי באתר שלא ענה שום דבר לא נמחק:

```json
"detached_site": {
  "cluster": "cluster-b.net-a", "instance_id": 2, "db_uid": 5,
  "permissions": [{"user_uid": 8, "user_name": "app", "role_uid": 6, "role_name": "orders-app-role", "acl_uid": 7}]
}
```

- **ניקוי:** `database` הוא `null`, ו-`deleted[]`: ה-DB שנשאר באתר, ואחריו ה-user, ה-role וה-ACL של כל יוזר.

**איזה סוג חזר:** `GET /v1/operations/{trace_id}` מחזיר פעולה מכל route. בהצלחה של יצירה, עדכון הרשאות, עדכון
הגדרות, שדרוג גרסה או הוספה והסרה של אתר, `database.kind` אומר איזה מבנה חזר: `single_site` עם `cluster`, או `active_active` עם `crdb`
ו-`clusters[]`. בהצלחה של מחיקה או ניקוי `database` הוא `null` ויש `deleted[]`, ובהצלחה של הסרת אתר יש גם `database` וגם
`deleted[]`, ובהסרה בכוח `database` ו-`detached_site`. כל עוד אין הצלחה `database` הוא `null`, חוץ מעדכון הרשאות שנעצר בסיסמה או בהסרה, או אחריהן, בלי שום
ביטול, ומהסרת אתר שנעצרה אחרי שהאתר יצא: שם `database` הוא העץ שנקרא ממש לפני הצעדים האלה (למטה). שאר הגוף זהה בכל הסוגים.

**מאיפה הערכים:** כל אובייקט חייב לחזור מלא כבר בתשובה ליצירה שלו: כל שדה שנשלח חוזר עם ערך. השדות שהקלאסטר אף
פעם לא מחזיר קבועים בקוד (`unreturned_fields` ב-`consts/resource_apis.py`, היום רק סיסמת היוזר). אחרי עדכון ההרשאות, צעד אחרון קורא את ה-DB
המלא, ובודק שיש ערך לכל שדות מודל היצירה, ל-`uid`, ל-`status` ול-`endpoints`, שכל endpoint מלא, ושההרשאות שנקבעו
נמצאות ב-`roles_permissions`. אובייקט לא מלא, שדה בלי ערך, DB בלי endpoint עם `dns_name`,
`port` ו-`addr` הם כישלון ודאי (`incomplete_cluster_object`), וגם הרשאות שלא נמצאות ב-DB (`values_not_held`). בציבורי
שתיהן `cluster_request_failed`: הכל מתבטל.

### כישלון

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "status": "rolled_back",
  "database": null,
  "error": {
    "code": "cluster_request_failed",
    "kind": "known_failure",
    "message": "POST https://cluster-a.net-a:9443/v1/bdbs was refused with status 400 (invalid_schema)",
    "cluster_url": "https://cluster-a.net-a:9443",
    "cluster_error_code": "invalid_schema"
  },
  "not_rolled_back": []
}
```

| `status` | משמעות |
|---|---|
| `running` | הפעולה עוד רצה |
| `succeeded` | הכל הצליח |
| `rejected` | נדחה לפני ששום דבר השתנה. הסיבה ב-`error.code` |
| `rolled_back` | נכשל, והכל בוטל. שום דבר לא השתנה |
| `requires_manual_intervention` | נכשל, ולא הכל בוטל, או שלא ידוע מה נשאר. דורש טיפול ידני |

**שדות שתמיד קיימים** (חובה בסכמה): `trace_id`, `status` ו-`database`, שהוא `null` כל עוד אין הצלחה (חוץ מעדכון
הרשאות שנעצר בחלק שאינו הפיך, למטה). `error`, `not_rolled_back`, `deleted` ו-`detached_site`
מופיעים רק כשיש להם ערך.

**`error`:** השגיאה של הצעד שעצר את הפעולה. `cluster_url` ו-`cluster_error_code` מופיעים רק ב-`cluster_request_failed`,
`cluster_unavailable` ו-`cluster_timeout`. `cluster_error_code` מופיע רק כשהקלאסטר החזיר קוד שגיאה משלו.

**`error.resources[]`:** רק בשגיאה על אובייקטים מסוימים (היום בבדיקת העץ של מחיקה, העדכונים והשדרוג, וב-`resource_not_ready`): לכל אובייקט `cluster_url`,
`resource_type`, `uid` ו-`name` (השם כפי שנקרא בקלאסטר, כשנקרא).

**`error.fields[]`:** רק בשגיאה על ערכים של שדות (היום `invalid_change` ו-`already_held` בעדכון ההגדרות ובשדרוג גרסה): לכל שדה
`field` (השם שלו בבקשה), `current` (הערך בקלאסטר) ו-`requested` (הערך שבבקשה). אלה הגדרות של ה-DB, בלי
סודות.

**`error.diverged_fields[]`:** רק ב-`sites_diverged`: לכל שדה שונה `field`, `stored` (הערך השמור ב-CRDB, או `null` כשאין
שם ערך אחד) ו-`sites[]`, עם `cluster_url` ו-`value` לכל אתר, גם לאתרים שזהים לערך השמור. ב-`compression` ה-CRDB שומר ערך
לכל אתר, ולכן `stored` הוא `null`, ו-`value` הוא הערך ששמור לאתר.

```json
{
  "field": "eviction_policy",
  "stored": "noeviction",
  "sites": [
    {"cluster_url": "https://cluster-a.net-a:9443", "value": "noeviction"},
    {"cluster_url": "https://cluster-b.net-a:9443", "value": "allkeys-lru"}
  ]
}
```

**`error.kind`:** מה עושים עם השגיאה. כל קוד ממופה לסוג אחד (`ERROR_CODE_RULES` ב-`consts/errors.py`):

| `kind` | משמעות |
|---|---|
| `customer_fixable` | הלקוח מבין ומתקן לבד, למשל שם תפוס או שם לא חוקי |
| `known_failure` | התמיכה מבינה את הסיבה מהקוד, למשל קלאסטר לא זמין. ב-`cluster_unavailable` וב-`cluster_timeout` אחרי ביטול מלא, אפשר לנסות שוב מאוחר יותר |
| `needs_investigation` | צריך לעקוב אחרי ה-trace לאורך השרשרת: השירות, ה-cluster-client והקלאסטר |

`requires_manual_intervention` הוא תמיד `needs_investigation`, בלי קשר לקוד. קורא שמקבל סוג שהוא לא מכיר (סוג
שיתווסף בעתיד) צריך לקרוא אותו כ-`needs_investigation`. הסוג
של כל קוד בטבלה שבסעיף 6.

**`error.message`:** טקסט של השירות, לא גוף גולמי ממי שמתחת, ובלי ערכים: הודעה שאומרת מה נכשל ואיפה, למשל
`POST <url> was refused with status 409 (name_already_exists)`, או רק מיקומי השדות השגויים. הגופים המלאים, והטקסט
וה-traceback של שגיאה לא צפויה, בלוג של השירות תחת ה-trace. ההודעות של `internal_error` בסעיף 6.

**`not_rolled_back[]`:** מה שנשאר בקלאסטר.
- ב-`rolled_back`: רשימה ריקה.
- ב-`requires_manual_intervention`: מה שנשאר, כולל משאב שלא ידוע אם נוצר (`uid: null`, והשגיאה של הצעד). השדה
  לא מופיע אחרי קריסה שהסריקה זיהתה (הסריקה לא בונה אותו), או כשה-record של הריצה לא נקרא. כשה-record נקרא אבל אי
  אפשר לבנות ממנו את התוצאה, השדה מופיע עם כל מה שה-record מראה שנוצר (גם אחרי ריצה שהצליחה). הקוד הוא `internal_error`, חוץ ממקרה
  שבו ה-record לא נקרא: אז הקוד הוא של השגיאה שקטעה את הריצה.
- ב-`rejected`: לא מופיע.
- **במחיקה:** כל אובייקט שהצעד שלו לא הסתיים, כלומר מה שעוד לא נמחק. ב-AA, כל עוד מחיקת ה-CRDB לא הסתיימה:
  ה-CRDB, ופריט `database` לכל DB מקומי. אם ה-CRDB נמחק אבל DB מקומי עדיין קיים או לא נקרא: אין פריט CRDB, ומופיע
  רק פריט `database` לכל DB מקומי כזה, עם השגיאה של הצעד.
- **בעדכון הרשאות:** עצירה עם ביטול שנכשל (לפני הסיסמה או ההסרה הראשונה, או בה עצמה כשהיא נדחתה): כל מה שנוצר או
  שונה ולא בוטל (ACL, role ו-user שנוצרו, ACL שהכלל שלו שונה, `permissions`). עצירה לפני הסיסמה או ההסרה הראשונה
  על תוצאה לא ידועה שלא נמצאה, בלי שום ביטול (ייתכן שהבקשה הראשונה עוד תגיע לקלאסטר): כל מה שנוצר או שונה, והאובייקט
  של הצעד הזה, למשל ה-ACL שהכלל שלו אולי שונה, עם השגיאה של הצעד. עצירה בסיסמה או בהסרה, או אחריהן, בלי שום ביטול:
  כל יוזר שהסיסמה שלו לא נקבעה, וכל user, role ו-ACL שלא הוסרו, כל אחד באתר שלו.

**`database` אחרי עדכון הרשאות שנעצר** בסיסמה או בהסרה, או אחריהן, בלי שום ביטול (`requires_manual_intervention`): העץ
שנקרא ממש לפני הצעדים האלה, עם `user_password` רק לסיסמאות שנקבעו. ה-DB כבר מחזיק את היוזרים, הכללים והזוגות החדשים, ובקשה עם
העץ הישן הייתה נדחית. שומרים את העץ הזה ושולחים אותו בעדכון הבא.

---

## 5. סטטוס: `GET /v1/operations/{trace_id}`

`200` עם המצב הנוכחי (סעיף 4). `trace_id` שאינו 32 תווי hex קטנים, או שכולו אפסים ⇐ `422 validation_error` על
`path.trace_id`. `trace_id` לא מוכר ⇐ `404 operation_not_found`. גוף השגיאות כאן הוא `{"trace_id", "error"}`, בלי `status`
(סעיף 6), כדי ש-`404` לא ייקרא כמו פעולה שנדחתה.

**כמה זמן התוצאה נשמרת:** `succeeded`, `rejected` ו-`rolled_back` נשמרים 7 ימים (`state.finished_ttl`),
ואחר כך ה-`trace_id` לא מוכר. `requires_manual_intervention` נשמר עד שמטפלים בו ידנית.

**קריסה:** אם ה-pod שהריץ פעולה נפל, pod אחר מזהה את זה תוך כדקה או שתיים ומסמן אותה:
- `rejected` עם `internal_error`, אם הריצה עוד לא התחילה (לא נוצר כלום);
- `rolled_back` עם `internal_error`, אם הריצה כבר הסתיימה בביטול מלא ורק שמירת הפעולה אבדה;
- אחרת `requires_manual_intervention` עם `internal_error`, גם אם בפועל עוד לא נוצר כלום, וגם אם הריצה הצליחה ורק שמירת
  הפעולה אבדה (ביצירה ה-DB קיים, אבל `database` הוא `null`; במחיקה האובייקטים נמחקו, אבל אין `deleted`; בעדכון
  ההרשאות ההרשאות השתנו, אבל `database` הוא `null`). אחרי קריסה
  כזו `not_rolled_back` לא מופיע, גם במחיקה.

**נעילה אחרי `requires_manual_intervention`:** בדרך כלל הנעילה על ה-DB ועל היוזרים נשארת, גם אחרי קריסה. עד שמטפלים
בפעולה ידנית, כל פקודה על אותם שמות באותו קלאסטר מסתיימת ב-`resources_locked`. יוצא מן הכלל: הריצה עצמה הסתיימה
ב-`succeeded` או ב-`rolled_back`, ורק הפעולה סומנה `requires_manual_intervention`: ב-`succeeded` כשה-pod נפל לפני ששמר
את הפעולה, ובשניהם כשאת התוצאה לא היה אפשר לבנות מה-record. ה-record הסופי כבר נכתב, ולכן הנעילה משתחררת, ופקודות חדשות על אותם שמות לא
נחסמות.

---

## 6. שגיאות

תשובה מיידית עם שגיאה:
- **בפקודה** (סעיפים 3 עד 3ו): בנויה כמו כישלון בסטטוס, `{"trace_id", "status": "rejected", "database": null, "error"}`,
  כי הפקודה נדחתה ושום דבר לא השתנה.
- **בכל השאר** (שאילתת הסטטוס, כתובת לא קיימת, method שגוי): `{"trace_id", "error"}`, בלי `status`, כי אין פעולה שנדחתה.
  `trace_id` הוא של הבקשה עצמה: מה-`traceparent`, או, בלי `traceparent` תקין, של ה-trace שהשירות פתח לבקשה.

גם כאן יש ב-`error` את `kind` (סעיף 4), לפי הטבלה למטה. `not_found`, `method_not_allowed` ו-`http_error` הם
`needs_investigation`, כי הם מצביעים על באג בצד הקורא.

ב-`validation_error` יש גם `error.details`: רשימה של `{location, message}` לכל שדה שלא עומד בחוזה, למשל
`body.spec.database.memory_size` או `header.traceparent`.

| `code` | `kind` | איפה | מתי |
|---|---|---|---|
| `validation_error` | `customer_fixable` | מיד, `422` | הבקשה לא עומדת בחוזה, או בכללים של Redis (`consts/redis_rules.py`) |
| `unauthenticated` | `known_failure` | מיד, `401` | אין `Authorization: Basic`, הוא לא קריא, או ששם המשתמש או הסיסמה שגויים. התשובה לא אומרת מה מהם, וה-`message` קבוע: `the credentials are missing or wrong` |
| `invalid_name` | `customer_fixable` | מיד, `422` | שם ה-DB, או שם של יוזר שנוסף או של ה-ACL או ה-role שלו, לא עומד בכללי השמות |
| `no_matching_cluster` | `customer_fixable` | מיד, `422`. בניקוי גם בסטטוס, `rejected` | אין קלאסטר שמתאים ליעד, או במחיקה, בעדכונים ובהוספה והסרה של אתר: אין קלאסטר עם ה-FQDN. בניקוי גם: חבר אחר של ה-CRDB לא בקונפיג |
| `mixed_networks` | `customer_fixable` | מיד, `422` | ב-`POST /v1/crdbs/create`: אתרים ביותר מרשת אחת. ב-`POST /v1/crdbs/sites/add`: הקלאסטר החדש ברשת אחרת |
| `duplicate_sites` | `customer_fixable` | מיד, `422` | ב-`POST /v1/crdbs/create`, `POST /v1/crdbs/delete`, `POST /v1/crdbs/permissions/update`, `POST /v1/crdbs/settings/update`, `POST /v1/crdbs/upgrade`, `POST /v1/crdbs/default-user-password/update`, `POST /v1/crdbs/sites/remove` ו-`POST /v1/crdbs/sites/force-remove`: שני אתרים שמתורגמים לאותו קלאסטר. ב-`POST /v1/crdbs/sites/add` גם קלאסטר שכבר אתר |
| `not_found` | `needs_investigation` | מיד, `404` | כתובת לא קיימת, בבקשה עם הזדהות תקינה |
| `operation_not_found` | `known_failure` | מיד, `404` | `trace_id` לא מוכר, או שהתוצאה שלו כבר פגה |
| `method_not_allowed` | `needs_investigation` | מיד, `405` | method שהכתובת לא מקבלת. בכתובת שאינה פתוחה רק עם הזדהות תקינה, ואחרת `401` |
| `http_error` | `needs_investigation` | מיד, עם ה-status של ה-HTTP | שגיאת HTTP אחרת של ה-framework, שאין לה קוד משלה |
| `configuration_error` | `known_failure` | מיד `500`, או בסטטוס | בעיה בקונפיג של השירות, למשל כמה קלאסטרים `generic` לאותו יעד. בסטטוס רק כרשת ביטחון: רשת בלי cluster-client נדחית כבר בעלייה |
| `internal_error` | `needs_investigation` | מיד `500`, או בסטטוס | שגיאה לא צפויה, או שגיאה פנימית בלי קוד ציבורי משלה (ההודעות מתחת לטבלה). הפרטים בלוג לפי `trace_id` |
| `name_taken` | `customer_fixable` | בסטטוס, `rejected` | שם של DB, יוזר, ACL או role תפוס באחד הקלאסטרים, או שם ה-DB תפוס על ידי CRDB |
| `resources_locked` | `known_failure` | בסטטוס, `rejected` | פעולה אחרת על אותו DB או אותם יוזרים, באחד הקלאסטרים של הבקשה, לא הסתיימה תוך 30 שניות |
| `resource_mismatch` | `needs_investigation` | בסטטוס, `rejected` | במחיקה, בעדכונים ובהוספה והסרה של אתר: אובייקט של הבקשה מחזיק בקלאסטר שם או סוג אחר, זוג של יוזר בעץ חסר ב-`roles_permissions`, או ב-AA ה-CRDB שומר זוגות אחרים מהעץ |
| `resource_missing` | `needs_investigation` | בסטטוס, `rejected` | במחיקה, בעדכונים ובהוספה והסרה של אתר: אובייקט של הבקשה (DB, CRDB, user, role או ACL) כבר לא בקלאסטר. `error.resources[]` מונה בדיוק מה חסר |
| `foreign_resources` | `needs_investigation` | בסטטוס, `rejected` | במחיקה, בעדכונים ובהוספה והסרה של אתר: אובייקט שלא בבקשה מחובר ל-DB או לאחד האובייקטים שלו, או role עם `resources` ריק |
| `crdb_members_mismatch` | `needs_investigation` | בסטטוס, `rejected` | במחיקה, בעדכונים ובהוספה והסרה של אתר ב-AA: ל-CRDB יש אתרים או instances אחרים מהבקשה. בניקוי: האתר עוד חבר, או שאין מי שיאשר שהוסר |
| `local_database_missing` | `needs_investigation` | בסטטוס, `rejected` | במחיקה, בעדכונים ובהוספה והסרה של אתר ב-AA: ה-DB המקומי של אתר חסר כשה-CRDB קיים (מחיקת ה-CRDB הייתה נתקעת) |
| `sites_diverged` | `needs_investigation` | בסטטוס, `rejected` | בעדכון הגדרות ב-AA: האתרים לא מחזיקים את אותן הגדרות, או לא את אלה ששמורות ב-CRDB. `error.diverged_fields[]` מונה כל שדה עם הערך בכל אתר |
| `invalid_change` | `customer_fixable` | בסטטוס, `rejected` | בעדכון הגדרות ובשדרוג גרסה: ערך שאי אפשר להגיע אליו מהערך שבקלאסטר (סעיפים 3ה ו-3ו). `error.fields[]` מונה כל שדה עם הערך הנוכחי והמבוקש |
| `already_held` | `customer_fixable` | בסטטוס, `rejected` | בעדכון הגדרות ובשדרוג גרסה: שדה שכבר מחזיק בקלאסטר את הערך המבוקש. `error.fields[]` מונה כל שדה כזה |
| `resource_not_ready` | `known_failure` | בסטטוס, `rejected` | בשדרוג גרסה: ה-DB לא `active` באחד האתרים, ולכן השדרוג לא התחיל |
| `site_still_answers` | `known_failure` | בסטטוס, `rejected` | הסרה בכוח של אתר שעונה, גם אם בשגיאה. שום דבר לא השתנה. לאתר תקין מתאים `POST /v1/crdbs/sites/remove` |
| `cluster_request_failed` | `known_failure` | בסטטוס | הקלאסטר דחה בקשה, DB הגיע ל-`creation-failed`, פעולה בקלאסטר הסתיימה ב-`failed`, `cancelled` או `aborted`, task של CRDB הסתיים ב-`failed` או `canceled` (ההודעה מונה כל אתר שנכשל לפי ה-`cluster_name` שבשגיאות ה-task, או `an unnamed cluster` (`UNNAMED_CLUSTER_MESSAGE` ב-`consts/errors.py`) בלעדיו, עם קוד השגיאה שלו; `cluster_url` הוא הקלאסטר המתאם, ו-`cluster_error_code` מופיע רק כשהמתאם עצמו נכשל בקוד אחד), או אובייקט שנקרא מהקלאסטר לא מחזיק את מה שנשלח או נקבע (`incomplete_cluster_object`, `values_not_held`), או שינוי שנשלח ואי אפשר היה לקרוא מה הוא שינה (`update_unconfirmed`, תמיד עם `requires_manual_intervention`) |
| `cluster_unavailable` | `known_failure` | בסטטוס | הקלאסטר או cluster-client לא זמינים, או שהתשובה לא קריאה. בהחלפת הסיסמה של `default_user` לאותה סיסמה, גם 5xx של הקלאסטר בכל הניסיונות |
| `cluster_timeout` | `known_failure` | בסטטוס | הקלאסטר לא סיים פעולה בזמן, למשל DB שלא הגיע ל-`active`, או task של CRDB שעוד רץ (הוא עוד עלול להסתיים) |

ה-`message` של `internal_error`:
- שגיאה לא צפויה (שאף טיפול לא תפס): `internal error: unexpected <type>` (`UNEXPECTED_ERROR_MESSAGE` ב-`consts/errors.py`), מיד ובסטטוס.
  הטקסט של השגיאה עצמה לא מתפרסם, כי הוא יכול להכיל ערכים.
- שגיאה פנימית מוכרת: מיד, ההודעה הקבועה `internal error`. בסטטוס (וב-`last_error`), ההודעה המפורטת של השגיאה שעצרה:
  של הצעד, או של השגיאה שקטעה את הריצה כשלצעד אין שגיאה משלו, גם כשה-record לא נקרא.
- בסטטוס, אחרי כשל בהעברה לרקע או אחרי קריסה: ההודעה הקבועה `internal error`.

אלה הקודים היחידים שחוזרים. בסכמה הם רשימות סגורות (`enum`): ב-`error` של הסטטוס `PublicErrorCode`, כלומר כל
הקודים חוץ מששת הקודים של ה-API (`validation_error`, `unauthenticated`, `not_found`, `operation_not_found`, `method_not_allowed`,
`http_error`; `invalid_name`, `no_matching_cluster`, `mixed_networks` ו-`duplicate_sites` חוזרים בפועל רק מיד); בתשובה
המיידית כל הקודים. המיפוי מקוד פנימי לקוד ציבורי ב-`operations/errors/public_errors.py`
(`PUBLIC_CODE_BY_INTERNAL_CODE`), הקודים ב-`consts/errors.py` (`ERROR_CODE_RULES`), והטקסטים של הדחיות המיידיות לכל route ב-OpenAPI ב-
`consts/error_descriptions.py` (`ROUTE_REJECTION_DESCRIPTIONS`).

---

## 7. מתוכנן

מה שלא בנוי, ומה שהוא ישנה בחוזה (routes, יעדים וקודים חדשים): `docs/design/planned.md`.

---

## 8. הזדהות

**היום:** HTTP Basic. שירות הביניים שולח `Authorization: Basic <base64(username:password)>` בכל בקשה, חוץ מהכתובות הפתוחות (סעיף 1).
- שם המשתמש והסיסמה רק ממשתני הסביבה `RES_AUTH__USERNAME` ו-`RES_AUTH__PASSWORD` (ב-Kubernetes מ-Secret). מפתח `auth` בקובץ
  קונפיג עוצר את השירות בעלייה. בלי שניהם השירות לא עולה. כך גם כשיש בהם תו שאינו ASCII מודפס, או `:` בשם המשתמש: HTTP Basic לא יכול להעביר אותם.
- שם המשתמש והסיסמה נבדקים שניהם תמיד, בהשוואה בזמן קבוע (`secrets.compare_digest`), גם כששם המשתמש כבר שגוי.
- כישלון ⇐ `401 unauthenticated` בפורמט הדחייה הרגיל (סעיף 6): בפקודה `{"trace_id", "status": "rejected", "database": null, "error"}`,
  בשאילתת הסטטוס `{"trace_id", "error"}`. הלוג של השירות כותב `WARNING` עם הסיבה (אין פרטים או פרטים שגויים), ה-method
  והנתיב, בלי הפרטים עצמם.
- ב-OpenAPI: security scheme בשם `HTTPBasic` (`type: http`, `scheme: basic`) על כל ה-routes של `/v1/`, ו-`401` ברשימת התשובות שלהם.
- השירות לא בודק הרשאות עסקיות. הבקשה כבר אושרה ב-UI, וההזדהות רק מוודאת שהיא הגיעה משירות הביניים.

**בקוד:** `AuthenticationMiddleware` של Starlette, שרץ לפני ה-routes. `BasicAuthenticationBackend`
(`api/authentication/basic_authentication_backend.py`) קורא את הפרטים, משווה אותם, ומחזיק את רשימת הכתובות הפתוחות.
`reject_unauthenticated` (`api/authentication/unauthenticated_rejection.py`) בונה את תשובת ה-`401`. החיבור ב-`require_authentication`
(`composition/app.py`). route חדש סגור כברירת מחדל, ונפתח רק כשמוסיפים את הכתובת שלו ל-`open_paths`. ה-`Security` על ה-routers
רק מצהיר על ההזדהות ב-OpenAPI.

**מתוכנן: טוקן** (לא בנוי).
- **הנפקה:** route חדש, `POST /v1/auth/token`, מקבל את פרטי ה-Basic של היום (או client id וסוד) ומחזיר
  `{"access_token", "token_type": "Bearer", "expires_in"}`. זה ה-route היחיד שמקבל את הסוד הקבוע.
- **טוקן קצר:** JWT חתום, תקף דקות (מהקונפיג, למשל 15), עם `sub` (שירות הביניים), `iat`, `exp`, `kid` (מזהה מפתח החתימה)
  ו-`jti`. בכל בקשה: `Authorization: Bearer <token>`. השירות בודק חתימה ותוקף בלבד, בלי מצב: כל pod בודק לבד.
- **החלפת מפתח חתימה:** המפתחות ב-Secret, לא בקונפיג. יש מפתח נוכחי, שחותם, ומפתח קודם, שרק מאומת. בהחלפה: מוסיפים מפתח
  חדש כנוכחי, הנוכחי עובר להיות קודם, ואחרי זמן חיים אחד של טוקן לפחות מוחקים את הקודם. במשך ההחלפה טוקנים של שני המפתחות
  מתקבלים, לפי ה-`kid`. `kid` לא מוכר ⇐ `401`.
- **רענון אצל שירות הביניים:** מבקש טוקן בעלייה, שומר אותו בזיכרון, ומבקש חדש כשנשאר פחות מרבע מהתוקף. `401` על בקשה עם
  טוקן ⇐ מבקש טוקן חדש פעם אחת ושולח שוב את אותה בקשה, עם אותו `traceparent` (אותו trace לא מריץ פעמיים, סעיף 2). אין refresh
  token: הסוד הקבוע מנפיק טוקן חדש.
- **מה משתנה:** `AuthenticationBackend` חדש במקום `BasicAuthenticationBackend`, שבודק חתימה, תוקף ו-`kid`,
  נושא קונפיג למפתחות ולתוקף, ה-route של ההנפקה, וה-challenge `Bearer` ב-`401`. ה-routes של הפקודות ושל הסטטוס לא משתנים,
  ו-`401 unauthenticated` נשאר אותו קוד. ב-OpenAPI ה-security scheme מתחלף מ-`HTTPBasic` ל-`HTTPBearer`.
