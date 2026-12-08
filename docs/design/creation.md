# יצירת DB: איך בקשה רצה

מה קורה מרגע ש-`POST /v1/databases/create` מגיע ועד שהתוצאה נשמרת. החוזה עצמו (שדות, קודים): `contracts/service-api.md`.
המנוע, ה-Redis וההתאוששות: `saga-engine-and-state.md`.

**בנוי:** יצירה באתר אחד. **לא בנוי:** `planned.md`.

---

## 1. המסלול

```
POST /v1/databases/create
 ├─ ולידציה של הגוף (Pydantic) ו-traceparent           ⇐ 422 מיד
 ├─ OperationStarter.start_once
 │   ├─ יש פעולה לאותו trace?                           ⇐ 202, שום דבר לא מתחיל
 │   ├─ CreationPreparation: שם, קלאסטר, ברירות מחדל     ⇐ 422 / 500 מיד
 │   ├─ התחלה אטומית: running + heartbeat
 │   └─ העברה ל-ThreadPoolTaskRunner                          ⇐ 202
 └─ ברקע: CreationExecution
     ├─ SingleSiteCreationPlanner: תוכנית צעדים
     ├─ SagaExecutor: נעילה ⇐ בדיקת שמות פנויים ⇐ צעדים
     └─ CreationOutcomeTranslator: התוצאה ⇐ OperationStore
```

`OperationStarter` (`operations/`) מחזיק את הסדר המשותף לכל פקודה (`saga-engine-and-state.md` סעיף 8). ההכנה, הריצה
ברקע ותרגום התוצאה ב-`creation/`, והמחלקות הקונקרטיות נבנות ב-`composition/service_wiring.py`.

---

## 2. ההכנה (לפני `202`)

1. **שם ה-DB** לפי `helm/files/defaults.yaml` (אחרת `invalid_name`), והכללים של Redis ב-`consts/redis_rules.py` (אורך
   הסיסמה, המילים של כלל ה-ACL, `SHARDS_COUNT_MAX`; אחרת `422 validation_error`).
2. **הקלאסטר** (`resolve_cluster`) מתוך `helm/files/clusters.yaml`, שבו המפתח של קלאסטר הוא ה-FQDN שלו, וכתובת ה-API
   נבנית ממנו. FQDN או כתובת API שחוזרים בקובץ עוצרים את השירות בעלייה. לפי `target.site`:
   - FQDN: הקלאסטר מסוג `dedicated` עם אותם סביבה, רשת, אתר ו-FQDN.
   - `generic`: כל הקלאסטרים ה-generic באותם סביבה, רשת ואתר הם מועמדים, ו-`resolve_cluster` בוחר. היום
     הפונקציה דורשת מועמד אחד בדיוק. כמה ⇐ `configuration_error`. בחירה בין כמה: `planned.md`.
   - אין קלאסטר מתאים ⇐ `no_matching_cluster`.
3. **ברירות מחדל** (`DatabaseDefaults`): הבסיס ב-`helm/files/defaults.yaml`, והדריסות לפי מקום ב-`helm/files/clusters.yaml`
   (המבנה, הרמות ופרטי הגישה: `README.md`, Configuration). הסיסמה של `default_user` היא `default_user_password` של
   הקלאסטר שעליו ה-DB נוצר.
   - הסדר: `database` של ברירות המחדל, אחריו `database` של הסביבה, הרשת, האתר והקלאסטר. הרמה הנמוכה ביותר שכתבה
     ערך קובעת. בסוף השדות שהבקשה שלחה ולא כ-`null`. התוצאה עוברת ולידציה ב-`NewDatabase`.
   - הדריסה היא לפי שדה ברמה העליונה. לשדות של ה-DB אין אובייקטים מקוננים שצריך למזג.
   - **שדות של מצב שמירה:** `aof_policy` שייך ל-`aof` ו-`snapshot_policy` ל-`snapshot`. אחרי המיזוג נקבע
     `data_persistence`. שדות של מצב אחר יוצאים, והשדות של המצב שנבחר מקבלים את `persistence_values` שלו אם הבקשה
     לא שלחה אותם. ב-`disabled` אין אף אחד מהם. בקשה שולחת `aof_policy` או `snapshot_policy` רק יחד עם ה-`data_persistence`
     שלהם, אחרת `422 validation_error`.
   - **שדות של Sharding** (`planning/spec/sharding_resolution.py`): `shard_key_regex` ו-`shards_count` מעל 1 שייכים
     ל-Sharding בלבד. כל רמה (ברירות המחדל, הסביבה, הרשת, האתר, הקלאסטר, הבקשה) נכנסת למיזוג בנפרד, לפי הסדר. רמה
     שכותבת `sharding: false` מוציאה אותם מהרמות שמתחתיה, ורמה ששולחת אחד מהם בלי `sharding` מוציאה את `sharding: false`
     של הרמות שמתחתיה. אחרי המיזוג: בלי `sharding`, `shards_count` מעל 1 או `shard_key_regex` מפעילים אותו. DB עם Sharding
     מקבל מ-`sharding_values` את מה שאף רמה לא קבעה: `shard_key_regex`, ו-`shards_count` (`2`, כמו ברירת המחדל של
     הקלאסטר). DB בלי Sharding נשלח עם `shards_count: 1`. `sharding` ו-`shards_count` נשלחים תמיד במפורש.
     `shards_count: 1` לא מדליק ולא מכבה Sharding: ה-`sharding` של הרמות עובר כמו שהוא. `sharding: false` יחד עם
     `shard_key_regex` או `shards_count` מעל 1 באותה רמה ⇐ `422` בבקשה, ועצירה בעלייה בקונפיג. `sharding_values` חייב
     לכלול `shard_key_regex` ו-`shards_count`, ולא `sharding`, אחרת השירות לא עולה.
   - כל רמה בקונפיג עוברת קודם את סוגי השדות של ה-DB, לפני המיזוג ולפני כל בדיקה: `null` נחשב לא נכתב, ו-`"false"` הוא
     false.
   - בעלייה: ערך שלא עובר את `DatabaseOptions` עוצר את השירות. כך גם הערכים שחלים יחד על כל קלאסטר בקונפיג: שתי
     רמות שכל אחת תקינה לבד ויחד לא, עוצרות את השירות.

כל מה שבשלב הזה לא נוגע בקלאסטר, ולכן כשל בו הוא תשובה מיידית, ושום דבר לא נשמר.

---

## 3. התוכנית

| # | מפתח | צעד | מה נשלח | ביטול |
|---|---|---|---|---|
| 1 | `database` | `CreateResourceStep` | `POST /v1/bdbs`, ואז המתנה ל-`active` | `DELETE`, ואז המתנה ל-404 |
| 2 | `acl/{user}` | `CreateResourceStep` | `POST /v1/redis_acls` `{name: {db}-{user}-acl, acl}` | `DELETE` |
| 3 | `role/{user}` | `CreateResourceStep` | `POST /v1/roles` `{name: {db}-{user}-role, management: db_viewer, resources: [ה-DB]}` | `DELETE` |
| 4 | `user/{user}` | `CreateResourceStep` | `POST /v1/users` `{name, password, role_uids: [ה-role]}` | `DELETE` |
| 5 | `permissions` | `UpdateDatabaseStep` | `PUT /v1/bdbs/{uid}` עם `roles_permissions`: זוג role ↔ ACL לכל יוזר | `PUT` של הרשימה הקודמת |
| 6 | `read-database` | `ReadDatabaseStep` | `GET /v1/bdbs/{uid}`: ה-DB המלא | אין מה לבטל |

- צעדים 2–4 חוזרים לכל יוזר, לפי הסדר בבקשה. צעד 5 אחד לכל היוזרים, ורק כשיש יוזרים. צעד 6 תמיד אחרון.
- כל הצעדים הפיכים. אין pivot, ולכן כשל ודאי בכל שלב מחזיר את הקלאסטר למצב שלפני הבקשה. ה-role נוצר אחרי ה-DB כי
  `resources` חייב uid של DB קיים, והיוזר אחרי ה-role כי הוא חייב role.
- **אובייקט מלא:** כל צעד יצירה שומר את כל מה שהקלאסטר החזיר, חוץ מ-`secret_fields` של המשאב, ורק אז בודק שכל שדה
  שנשלח חזר עם ערך (חוץ מ-`unreturned_fields`, היום סיסמת היוזר). חסר ערך ⇐ `incomplete_cluster_object`, כישלון
  ודאי: ה-uid כבר שמור, ולכן הביטול מוחק גם את האובייקט הזה.
- **צעד 6** קורא את ה-DB המלא: כל שדה של מודל היצירה ו-`required_fields` חייבים ערך, כל endpoint חייב
  `endpoint_fields`, ו-`roles_permissions` חייב להכיל כל זוג שצעד 5 קבע, בלי חשיבות לסדר. ערך חסר ⇐
  `incomplete_cluster_object`; ערך שלא מחזיק את מה שנקבע ⇐ `values_not_held`. שניהם אותו כישלון ודאי.
- **כל קריאה לקלאסטר מחזירה את האובייקט המלא,** ומי שקורא בוחר מה הוא צריך, כך שראוטים אחרים משתמשים באותן קריאות.
- **התוצאה** (`service-api.md` סעיף 4) נבנית רק מהאובייקטים ששמורים ב-saga record. הסיסמה היא זו שהקלאסטר קיבל.
- **המתנה בקלאסטר:** כל המתנה קוראת את המצב כל `poll_interval` עד `timeout` (`database.wait`, `action.wait`), ובודקת
  פעם אחרונה בדיוק בסוף הזמן. שגיאה שבטוח לקרוא אחריה שוב (cluster-client שלא התחבר או לא ענה, 5xx, `busy`, `db_busy`,
  `wrong_cluster_state_id`) נרשמת כ-WARNING והקריאה חוזרת; כל שגיאה אחרת עוצרת. נגמר הזמן ⇐ `cluster_timeout`, או
  שגיאת הקריאה האחרונה אם אף קריאה לא הצליחה.
- גוף ה-DB כולל גם `default_user: true`, `authentication_redis_pass` ו-`tags` (`database.default_tags`). הסיסמה
  מתווספת רק ברגע השליחה, ולא נכנסת לקלט של הצעד או ל-record.

**שמות.** כל ACL ו-role שייכים ליוזר אחד ב-DB אחד. שם יוזר עם `-` נדחה בולידציה, כי אחרת שתי בקשות שונות יכולות לקבל
אותו שם נגזר (DB `orders` עם יוזר `app-x`, ו-DB `orders-app` עם יוזר `x`).

**נעילה.** מפתחות `{api_url}/database/{db}` ו-`{api_url}/user/{user}` לכל יוזר, לפי כתובת הקלאסטר שנבחר. שמות ה-ACL וה-role נגזרים משם ה-DB, ולכן
הנעילה של ה-DB מכסה אותם.

**בדיקת שמות פנויים** (`NameAvailability` עם `requested_names`), כ-`check_before_start`: אחרי הנעילה ולפני הצעד הראשון. היא בודקת את ה-DB, ולכל
יוזר את השם שלו ואת שמות ה-ACL וה-role. ל-REST API אין חיפוש לפי שם, ולכן היא שולפת פעם אחת כל סוג משאב (`bdbs`,
`users`, `redis_acls`, `roles`) ומסננת בקוד. היא רצה תחת הנעילה, כי הקלאסטר לא אוכף שם DB ייחודי, ושתי בקשות שבודקות
לפני הנעילה היו עוברות יחד. היא מקבלת את רשימת הקלאסטרים לבדיקה (`ensure_free(clusters=...)`); ביצירה באתר אחד זה רק הקלאסטר שנבחר. שם תפוס ⇐ `name_taken`, והנעילה משתחררת.

---

## 4. התוצאה

`CreationExecution` מתרגם כל סוף לרשומת פעולה, ושומר אותה:

| מה קרה | הפעולה |
|---|---|
| ה-Saga הצליח | `succeeded` עם עץ ה-DB (`created_database_result` ב-`creation/creation_result.py`), `kind: "single_site"` ואובייקט `cluster` אחד: ה-DB מהקריאה האחרונה, היוזר, ה-ACL וה-role מתשובות היצירה שלהם |
| ה-Saga `rolled_back` או `requires_manual_intervention` | אותו סטטוס, עם `error` של הצעד שעצר (`stopped_at`), ו-`not_rolled_back` |
| שגיאה של הפרויקט לפני שה-Saga התחיל (נעילה, שם תפוס, שגיאת קלאסטר בבדיקת השמות, שגיאה בבניית התוכנית) | `rejected` עם הקוד הציבורי שלה |
| שגיאה (של הפרויקט או לא צפויה) אחרי שה-Saga התחיל | יש record ⇐ כמו בסוף רגיל, מתוך ה-record (record שנשמר כ-`running` ⇐ `requires_manual_intervention`). צעד שנעצר בלי שגיאה משלו מקבל את השגיאה שקטעה את הריצה: שגיאה של הפרויקט עם הקוד וההודעה שלה, או שגיאה לא צפויה כ-`internal_error` עם `internal error: unexpected <type>`. record שלא נקרא ⇐ `requires_manual_intervention` עם אותה שגיאה |
| שגיאה לא צפויה לפני שה-Saga התחיל | אין saga record ⇐ `rejected` עם `internal_error`, וה-`message` הוא `internal error: unexpected <type>` |
| record שאי אפשר לבנות ממנו את התוצאה (למשל uid חסר) | `requires_manual_intervention` עם `internal_error`, וה-`message` הוא `internal error: unexpected <type>`. `not_rolled_back` מופיע כשאפשר לבנות אותו מה-record |

- **`not_rolled_back`** (`CreationOutcomeTranslator`): כל צעד שנשאר `done`, `unresolved`, `compensating` או
  `compensation_failed`, עם הסוג, השם והקלאסטר מהתוכנית, וה-uid מהתוצאה. ב-`permissions` השם וה-uid הם של ה-DB.
  `last_error` הוא `"<code>: <message>"` של השגיאה האחרונה: של הביטול אם נכשל, אחרת של הצעד, עם הקוד הציבורי.
- **קודים ציבוריים:** `PUBLIC_CODE_BY_INTERNAL_CODE` (`operations/errors/public_errors.py`) ממפה את הקוד הפנימי של כל
  חריגה, לפי מחלקת החריגה, לקוד ציבורי, וקוד שלא מופיע שם הוא `internal_error`. `ERROR_CODE_RULES` (`consts/errors.py`) נותן לכל קוד ציבורי את ה-`kind`, את סטטוס ה-HTTP, את המשמעות ואת
  `shows_cluster_details`: `cluster_url` ו-`cluster_error_code` נוספים רק לקודים שבהם הוא `true`. `Operation.failed`
  נותן ל-`requires_manual_intervention` תמיד `needs_investigation`.
- **סדר השמירה:** המנוע משחרר את הנעילה, ורק אחר כך הפעולה נשמרת.

---

## 5. מודל ה-DB והיוזרים

**גרסת DB:** Redis 8.4. ה-modules מובנים בגרסה, ולכן `module_list` לא חלק מהמודל. כל שדה במודל חוץ מ-`name`
ו-`memory_size` מקבל ברירת מחדל מהקונפיג, וה-UI יכול לדרוס אותה (סעיף 2). שדה שלא במודל לא מגיע מה-UI, והקלאסטר
קובע אותו.

**מה השירות מוסיף לגוף היצירה:**
- `default_user: true` ו-`authentication_redis_pass`, עם `default_user_password` של הקלאסטר (`helm/files/clusters.yaml`). אותה סיסמה בכל ה-DBs של הקלאסטר, בכוונה (החלטת
  הבעלים): זו לא פרצה. חיבור בלי סיסמה נדחה (`NOAUTH`),
  וחיבור עם הסיסמה עובד. הסיסמה לא נכנסת לקלט של הצעד ולא ל-saga record: היא ב-`DATABASE_API.secret_fields` ב-`consts/resource_apis.py`, ונמחקת
  מתשובת ה-bdb לפני שהיא נשמרת.
- `tags` מ-`database.default_tags` (היום `[]`). כך השדה קיים תמיד, ועדכון שלו בהמשך יוכל לשמור snapshot.

**לא נשלחים, ולא במודל:**
- **`port`:** הקלאסטר מקצה פורט אוטומטית, גם ב-AA.
- **`tls_mode`:** אין TLS. החיבור הוא בשם משתמש וסיסמה בלבד.
- **`roles_permissions`:** ה-Saga בונה אותו מהיוזרים.
- **`email` ו-`auth_method` של יוזר:** אין מיילים ליוזרים, וברירת המחדל של הקלאסטר היא `regular`.

**נשארו מחוץ למודל:**
- **אבטחה:** TLS ותעודות לקוח, `data_internode_encryption`, mTLS, `disabled_commands`.
- **פריסה:** OSS Cluster, `oss_sharding`, `rack_aware`, `hash_slots_policy`, `avoid_nodes` ו-`use_nodes`.
- **גיבוי ונתונים:** backup, import, export, Replica Of.
- **AA:** `encryption`, `featureset_version`, `crdt_repl_backlog_size`, `crdt_xadd_id_uniqueness_mode`,
  `crdt_syncer_auto_oom_unlatch`.
- **כוונון פנימי:** חיבורים ו-proxy, סנכרון הדרגתי, defrag, pipeline, `maxclients`, `max_connections`,
  `repl_backlog_size`, `slave_buffer`, `max_aof_file_size`, `recovery_wait_time`.
- **הגדרות פנימיות של יכולות:** search, timeseries, probabilistic, `audit_settings`.
- **ברירות מחדל של Redis שלא צריך לשלוח:** `resp3`, `shard_block_foreign_keys`.
- **סוגים אחרים:** memcached, Redis Flex, שדות deprecated, שדות לקריאה בלבד.

**יוזר, ACL ו-role:**

| משאב | שדה | מקור | הערה |
|---|---|---|---|
| ACL | `name` | נגזר: `{db}-{user}-acl` | |
| ACL | `acl` | ה-UI (`users[].acl_rule`), מחרוזת ACL גולמית (למשל `+@all ~*`), לא ריקה | |
| role | `name` | נגזר: `{db}-{user}-role` | |
| role | `management` | קונפיג, ברירת מחדל `db_viewer` | |
| role | `resources` | נגזר: `[{type: db, uids: [ה-DB]}]` | מגביל את ה-role ל-DB של היוזר בלבד |
| user | `name` | ה-UI, חובה | המפתח של היוזר. בלי `-`, וכל שם פעם אחת בבקשה. הקלאסטר אוכף ייחודיות, תלוית רישיות |
| user | `password` | ה-UI, חובה, לפחות `PASSWORD_MIN_LENGTH` תווים (8, ב-`consts/redis_rules.py`) | |
| user | `role_uids` | ה-Saga | |

- **`email_alerts` של יוזר חדש דלוק כברירת מחדל**. מה לעשות איתו פתוח: `planned.md`.
