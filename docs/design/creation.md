# יצירת DB: איך בקשה רצה

מה קורה מרגע ש-`POST /v1/databases/create` (אתר אחד) או `POST /v1/crdbs/create` (Active-Active, סעיף 5) מגיע ועד שהתוצאה נשמרת. החוזה עצמו (שדות, קודים): `contracts/service-api.md`.
המנוע, ה-Redis וההתאוששות: `saga-engine-and-state.md`.

**בנוי:** יצירה באתר אחד ויצירת Active-Active (סעיף 5). **לא בנוי:** `planned.md`.

---

## 1. המסלול

```
POST /v1/databases/create                              (Active-Active: POST /v1/crdbs/create)
 ├─ ולידציה של הגוף (Pydantic) ו-traceparent           ⇐ 422 מיד
 ├─ CommandStarter.start_once ⇐ OperationStarter.start_once
 │   ├─ יש פעולה לאותו trace?                           ⇐ 202, שום דבר לא מתחיל
 │   ├─ kind.prepare: שם, קלאסטר, ברירות מחדל            ⇐ 422 / 500 מיד, אחרת הבקשה המוכנה
 │   ├─ התחלה אטומית: running + heartbeat
 │   └─ העברה ל-ThreadPoolTaskRunner                    ⇐ 202
 └─ ברקע: CommandExecution.run_and_save
     ├─ kind.plan: תוכנית צעדים
     ├─ SagaExecutor: נעילה ⇐ בדיקת שמות פנויים (kind.check_before_start) ⇐ צעדים
     └─ operation_from_ended_record: התוצאה ⇐ OperationStore
```

**סוג אחד לכל סוג DB.** המסלול משותף, ומה שתלוי בסוג (הכנה, תוכנית, בדיקת שמות, עץ התוצאה) במחלקה אחת לכל סוג
שמממשת את `CommandKind` (`commands/`). המסלול עצמו (`CommandStarter`, `CommandExecution`) משותף לכל פקודה, גם למחיקה ולעריכה. `OperationStarter` (`operations/`) מחזיק את הסדר המשותף לכל פקודה (`saga-engine-and-state.md`
סעיף 8), והמחלקות הקונקרטיות נבנות ב-`composition/`: לכל פקודה קובץ חיווט משלה (`creation_wiring.py`,
`deletion_wiring.py`, `permissions_update_wiring.py`), והחלקים שכמה פקודות חולקות נבנים פעם אחת ב-`command_parts.py`.

---

## 2. ההכנה (לפני `202`)

`SingleSiteCreation.prepare` באתר אחד, `ActiveActiveCreation.prepare` ב-Active-Active (שלב 4).

1. **שם ה-DB** לפי `DATABASE_NAME_LIMIT` ב-`consts/redis_names.py`, ועד `naming.database.max_length` ב-`helm/files/defaults.yaml` (אחרת `invalid_name`), והכללים של Redis ב-`consts/redis_rules.py` (אורך
   הסיסמה, המילים של כלל ה-ACL; אחרת `422 validation_error`). `SHARDS_COUNT_MAX` הוא גבול על השדה, ונבדק עוד קודם, בקריאת הבקשה.
   גם `request_limits` ב-`helm/files/defaults.yaml` נבדק כאן: אורך ותווים של `acl_rule`, `memory_size` ו-`shards_count`
   (אחרת `422 validation_error`). `shards_count` מעל הגבול בקונפיג עצמו עוצר את השירות בעלייה.
2. **הקלאסטר** (`resolve_cluster`) מתוך `helm/files/clusters.yaml`, שבו המפתח של קלאסטר הוא ה-FQDN שלו, וכתובת ה-API
   נבנית ממנו. FQDN או כתובת API שחוזרים בקובץ עוצרים את השירות בעלייה. לפי `target.site`:
   - FQDN: הקלאסטר מסוג `dedicated` עם אותם סביבה, רשת, אתר ו-FQDN.
   - `generic`: כל הקלאסטרים ה-generic באותם סביבה, רשת ואתר הם מועמדים, ו-`resolve_cluster` בוחר. היום
     הפונקציה דורשת מועמד אחד בדיוק. כמה ⇐ `configuration_error`. בחירה בין כמה: `planned.md`.
   - אין קלאסטר מתאים ⇐ `no_matching_cluster`.
3. **ברירות מחדל** (`DatabaseDefaults`): הבסיס ב-`helm/files/defaults.yaml`, והדריסות לפי מקום ב-`helm/files/clusters.yaml`
   (המבנה, הרמות ופרטי הגישה: `README.md`, Configuration). הסיסמה של `default_user` היא `default_user_password` של
   הקלאסטר שעליו ה-DB נוצר.
   - `active_active` (גם `database` וגם `crdb` שלו) מותר רק ברמת סביבה ורשת, לא באתר ולא בקלאסטר בודד: הגדרות ה-DB
     של Active-Active הן הגדרות ה-CRDB, שפרוס על כמה אתרים באותה רשת, ולכן הן זהות בכל האתרים. `active_active` באתר
     או בקלאסטר נדחה כבר בטעינת הקונפיג.
   - **שני סוגים נפרדים, זה לצד זה:** בברירות המחדל DB באתר אחד לוקח רק את `single_site`, ו-DB ב-Active-Active רק את
     `active_active`. לכל אחד סט מלא משלו (`database`, `persistence_values`). אין ערך שעובר מסוג לסוג. ערך שצריך
     להשתנות בשני הסוגים משנים בשני הסטים: אין בדיקה שהם נשארים זהים.
   - הסדר לכל סוג: ברירת המחדל שלו, אחריה אותו סוג ברמות העץ. באתר אחד `database` בסביבה, ברשת, באתר ובקלאסטר.
     ב-Active-Active `active_active.database` בסביבה וברשת בלבד. הרמה הנמוכה ביותר שכתבה ערך קובעת. בסוף השדות שהבקשה שלחה ולא כ-`null`. התוצאה
     עוברת ולידציה ב-`NewDatabase`.
   - הגדרות ה-CRDB (`causal_consistency`, `encryption`, `compression`): `active_active.crdb` של ברירות המחדל, אחריו של
     הסביבה ושל הרשת. בסוף השדות שהבקשה שלחה ב-`spec.crdb` ולא כ-`null`: ערך מהבקשה קודם לקונפיג.
   - הדריסה היא לפי שדה ברמה העליונה. לשדות של ה-DB אין אובייקטים מקוננים שצריך למזג.
   - **שדות של מצב שמירה:** `aof_policy` שייך ל-`aof` ו-`snapshot_policy` ל-`snapshot`. אחרי המיזוג נקבע
     `data_persistence`. שדות של מצב אחר יוצאים, והשדות של המצב שנבחר מקבלים את `persistence_values` של הסט של אותו סוג אם הבקשה
     לא שלחה אותם. ב-`disabled` אין אף אחד מהם. בקשה שולחת `aof_policy` או `snapshot_policy` רק יחד עם ה-`data_persistence`
     שלהם, אחרת `422 validation_error`. ב-`persistence_values` יש שדה לכל מצב (`aof`, `snapshot`): קונפיג שכותב רק אחד
     מהם משאיר לשני את ברירת המחדל שלו.
   - **שדות של Sharding** (`planning/spec/sharding_resolution.py`): `shard_key_regex` ו-`shards_count` מעל 1 שייכים
     ל-Sharding בלבד. כל רמה (ברירות המחדל, הסביבה, הרשת, האתר, הקלאסטר, הבקשה) נכנסת למיזוג בנפרד, לפי הסדר. רמה
     שכותבת `sharding: false` מוציאה אותם מהרמות שמתחתיה, ורמה ששולחת אחד מהם בלי `sharding` מוציאה את `sharding: false`
     של הרמות שמתחתיה. אחרי המיזוג: בלי `sharding`, `shards_count` מעל 1 או `shard_key_regex` מפעילים אותו. DB עם Sharding
     מקבל מ-`sharding_values` את מה שאף רמה לא קבעה: `shard_key_regex`, ו-`shards_count` (`2`, כמו ברירת המחדל של
     הקלאסטר). DB בלי Sharding נשלח עם `shards_count: 1`. `sharding` ו-`shards_count` נשלחים תמיד במפורש.
     `shards_count: 1` לא מדליק ולא מכבה Sharding: ה-`sharding` של הרמות עובר כמו שהוא. `sharding: false` יחד עם
     `shard_key_regex` או `shards_count` מעל 1 באותה רמה ⇐ `422` בבקשה, ועצירה בעלייה בקונפיג. `sharding_values` חייב
     לכלול `shard_key_regex` ו-`shards_count`, ולא `sharding`, אחרת השירות לא עולה.
   - כל רמה בקונפיג עוברת קודם את סוגי השדות של ה-DB, לפני המיזוג ולפני כל בדיקה: `null` נחשב לא נכתב (גם בערכי `crdb` של `active_active`), ו-`"false"` הוא
     false. באותה טעינה כל רמה עוברת גם את הגבולות של Redis שעל השדות עצמם: `shards_count` עד `SHARDS_COUNT_MAX`, ו-`compression`
     בין `CRDB_COMPRESSION_MIN` ל-`CRDB_COMPRESSION_MAX`.
   - בעלייה: ערך שלא עובר את `DatabaseOptions` או את הגדרות ה-CRDB עוצר את השירות. כך גם הערכים שחלים יחד על כל
     קלאסטר בקונפיג, בכל אחד משני הסוגים: שתי רמות שכל אחת תקינה לבד ויחד לא, עוצרות את השירות.

4. **ב-Active-Active** (`POST /v1/crdbs/create`, `target.sites`, `ActiveActiveCreation.prepare`): כל אתר עובר את שלב 2 לבד. אחר כך, לפני ברירות המחדל: כל האתרים באותה רשת (אחרת
   `mixed_networks`), כל אתר על קלאסטר אחר (אחרת `duplicate_sites`), וכל הקלאסטרים עם אותה
   `default_user_password` (אחרת `configuration_error`: הקונפיג של הקלאסטרים, לא הבקשה). FQDN או כתובת API כפולים
   כבר עוצרים את השירות בעלייה. `spec.crdb.compression` כבר נבדק בקריאת הבקשה מול `CRDB_COMPRESSION_MIN` ו-`CRDB_COMPRESSION_MAX`
   ב-`consts/redis_rules.py` (אחרת `422 validation_error`). רק אז כל אתר עובר את שלב 3,
   וכל האתרים חייבים לצאת עם אותן הגדרות, של ה-DB ושל ה-CRDB (אחרת `configuration_error`, עם שמות השדות השונים). סעיף 5.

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
- **צעד 6** קורא את ה-DB המלא: כל שדה של מודל היצירה ו-`DATABASE_REQUIRED_FIELDS` חייבים ערך, כל endpoint חייב
  `DATABASE_ENDPOINT_FIELDS` (שניהם ב-`consts/databases.py`), ו-`roles_permissions` חייב להכיל כל זוג שצעד 5 קבע, בלי
  חשיבות לסדר. ערך חסר ⇐ `incomplete_cluster_object`; ערך שלא מחזיק את מה שנקבע ⇐ `values_not_held`. שניהם אותו
  כישלון ודאי.
- **כל קריאה לקלאסטר מחזירה את האובייקט המלא,** ומי שקורא בוחר מה הוא צריך, כך שראוטים אחרים משתמשים באותן קריאות.
- **התוצאה** (`service-api.md` סעיף 4) נבנית רק מהאובייקטים ששמורים ב-saga record. הסיסמה היא זו שהקלאסטר קיבל.
- **המתנה בקלאסטר:** כל המתנה קוראת את המצב כל `poll_interval` עד `timeout` (`database.wait`, `action.wait`,
  `crdb.task.wait`), ובודקת פעם אחרונה בדיוק בסוף הזמן. שגיאה שבטוח לקרוא אחריה שוב (cluster-client שלא התחבר או לא ענה,
  5xx, `busy`, `db_busy`, `wrong_cluster_state_id`) נרשמת כ-WARNING והקריאה חוזרת; כל שגיאה אחרת עוצרת. נגמר הזמן ⇐
  `cluster_timeout`, או שגיאת הקריאה האחרונה אם אף קריאה לא הצליחה.
- גוף ה-DB כולל גם `default_user: true`, `authentication_redis_pass` ו-`tags` (`database.default_tags`). הסיסמה
  מתווספת רק ברגע השליחה, ולא נכנסת לקלט של הצעד או ל-record.

**שמות.** כל ACL ו-role שייכים ליוזר אחד ב-DB אחד. שם יוזר עם `-` נדחה בולידציה, כי אחרת שתי בקשות שונות יכולות לקבל
אותו שם נגזר (DB `orders` עם יוזר `app-x`, ו-DB `orders-app` עם יוזר `x`).

**נעילה.** מפתחות `{api_url}/database/{db}` ו-`{api_url}/user/{user}` לכל יוזר, לפי כתובת הקלאסטר שנבחר. שמות ה-ACL וה-role נגזרים משם ה-DB, ולכן
הנעילה של ה-DB מכסה אותם.

**בדיקת שמות פנויים** (`NameAvailability` עם `requested_names`), כ-`check_before_start`: אחרי הנעילה ולפני הצעד הראשון. היא בודקת את ה-DB, ולכל
יוזר את השם שלו ואת שמות ה-ACL וה-role. ל-REST API אין חיפוש לפי שם, ולכן היא שולפת פעם אחת כל סוג משאב (`bdbs`,
`crdbs`, `users`, `redis_acls`, `roles`) ומסננת בקוד. שם ה-DB נבדק גם מול שמות ה-CRDBs, בכל יצירה. היא רצה תחת הנעילה, כי הקלאסטר לא אוכף שם DB ייחודי, ושתי בקשות שבודקות
לפני הנעילה היו עוברות יחד. היא מקבלת את רשימת הקלאסטרים לבדיקה (`ensure_free(clusters=...)`): ביצירה באתר אחד
הקלאסטר שנבחר, וב-Active-Active הקלאסטר של כל אתר. שם תפוס ⇐ `name_taken`, והנעילה משתחררת.

---

## 4. התוצאה

`CommandExecution` מתרגם כל סוף לרשומת פעולה, ושומר אותה:

| מה קרה | הפעולה |
|---|---|
| ה-Saga הצליח | `succeeded` עם עץ ה-DB, שה-`succeeded_operation` של הסוג בונה (`creation/creation_result.py`). באתר אחד (`created_database_result`): `DatabaseResult` עם `kind: "single_site"` ואובייקט `cluster` אחד: ה-DB מהקריאה האחרונה, היוזר, ה-ACL וה-role מתשובות היצירה שלהם. ב-Active-Active (`created_active_active_result`, ב-`creation/active_active_creation_result.py`): `ActiveActiveDatabaseResult`, סעיף 5 |
| ה-Saga `rolled_back` או `requires_manual_intervention` | אותו סטטוס, עם `error` של הצעד שעצר (`stopped_at`), ו-`not_rolled_back` |
| שגיאה של הפרויקט לפני שה-Saga התחיל (נעילה, שם תפוס, שגיאת קלאסטר בבדיקת השמות, שגיאה בבניית התוכנית) | `rejected` עם הקוד הציבורי שלה |
| שגיאה (של הפרויקט או לא צפויה) אחרי שה-Saga התחיל | יש record ⇐ כמו בסוף רגיל, מתוך ה-record (record שנשמר כ-`running` ⇐ `requires_manual_intervention`). צעד שנעצר בלי שגיאה משלו מקבל את השגיאה שקטעה את הריצה: שגיאה של הפרויקט עם הקוד וההודעה שלה, או שגיאה לא צפויה כ-`internal_error` עם `internal error: unexpected <type>`. record שלא נקרא ⇐ `requires_manual_intervention` עם אותה שגיאה |
| שגיאה לא צפויה לפני שה-Saga התחיל | אין saga record ⇐ `rejected` עם `internal_error`, וה-`message` הוא `internal error: unexpected <type>` |
| record שאי אפשר לבנות ממנו את התוצאה (למשל uid חסר) | `requires_manual_intervention` עם `internal_error`, וה-`message` הוא `internal error: unexpected <type>`. `not_rolled_back` מופיע כשאפשר לבנות אותו מה-record |

- **`not_rolled_back`** (`CommandKind.remaining_resources`): כל צעד שנשאר `done`, `unresolved`, `compensating` או
  `compensation_failed`, עם הסוג, השם והקלאסטר מהתוכנית, וה-uid מהתוצאה. ב-`permissions` השם וה-uid הם של ה-DB (ב-Active-Active ה-uid הוא `null`, ו-`crdb_guid` מזהה את הפריט).
  `last_error` הוא `"<code>: <message>"` של השגיאה האחרונה: של הביטול אם נכשל, אחרת של הצעד, עם הקוד הציבורי.
- **קודים ציבוריים:** `PUBLIC_CODE_BY_INTERNAL_CODE` (`operations/errors/public_codes.py`) ממפה את הקוד הפנימי של כל
  חריגה, לפי מחלקת החריגה, לקוד ציבורי, וקוד שלא מופיע שם הוא `internal_error`. `ERROR_CODE_RULES` (`consts/errors.py`) נותן לכל קוד ציבורי את ה-`kind`, את סטטוס ה-HTTP, את המשמעות ואת
  `shows_cluster_details`: `cluster_url` ו-`cluster_error_code` נוספים רק לקודים שבהם הוא `true`. `Operation.failed`
  נותן ל-`requires_manual_intervention` תמיד `needs_investigation`.
- **סדר השמירה:** המנוע משחרר את הנעילה, ורק אחר כך הפעולה נשמרת.

---

## 5. Active-Active

החוזה: `service-api.md` סעיף 3א. המפרק הוא `ActiveActiveCreationPlanner`, והצעדים ב-`steps/`.

**יצירה:**

| # | צעד | סוג |
|---|---|---|
| 1 | `POST /v1/crdbs` עם `X-Task-ID` ו-`X-Result-TTL` שאנחנו קובעים, המתנה ל-task | הפיך: `DELETE` + task |
| 2 | לכל קלאסטר: איתור ה-bdb המקומי ו-`id` של ה-instance (`GET /v1/crdbs/{guid}` באותו קלאסטר), המתנה ל-`active` | קריאה בלבד |
| 3..N | לכל קלאסטר ולכל יוזר: ACL, role עם `resources` של ה-bdb **המקומי**, user | הפיך |
| N+1 | רק כשיש יוזרים: `PATCH` אחד ל-CRDB עם `instances[].db_config.roles_permissions`, רשימה לכל instance | הפיך: `PATCH` עם הערכים שנקראו לפני השינוי |
| N+2 | לכל קלאסטר: קריאת ה-bdb ובדיקה שההרשאות נשמרו | קריאה בלבד |
| N+3 | קריאת ה-CRDB ובדיקה ש-`default_db_config` מחזיק כל שדה שנשלח (tags משווים לפי `key` ו-`value`), וש-`causal_consistency`, `encryption` ו-`compression` של כל instance הם כמו שנשלחו | קריאה בלבד |

- **אותם צעדים, כמה קלאסטרים:** המפרק פורש כל צעד מקומי לצעד לכל קלאסטר, עם מפתח שמתחיל בקלאסטר. אותה מחלקה, פרמטר
  קלאסטר שונה. כשל באחד מבטל את האחרים כרגיל.
- **כל ההגדרות במפורש ב-`default_db_config`:** אותו גוף כמו ביצירה באתר בודד, אחרי מילוי ברירות המחדל. הקלאסטר שומר
  ב-CRDB רק מה שנשלח, ולכן רק כך ה-CRDB מחזיק את התמונה המלאה, ובדיקת drift משווה כל bdb מקומי מולו.
  `instances[].db_config` לא נשלח, חוץ מההרשאות. ברירות מחדל שנותנות ערך שונה לאתרים של אותו CRDB ⇐ שגיאת קונפיג לפני
  ששום דבר נוצר.
- **אותן הגדרות בכל אתר:** כל האתרים מקבלים אותו `default_db_config`, ולכן שדות שחייבים להיות זהים (`version`,
  `sharding`, `shard_key_regex`) לא יכולים להיות שונים.
- **אין dry_run:** יצירה שנכשלת בשלב הבדיקה של הקלאסטר (מקום, פורט, פרטי גישה), גם באתר אחד, לא משאירה כלום באף אתר
  ומחזירה אותה שגיאה שה-dry_run היה מחזיר, ולכן בדיקה מראש לא מוסיפה. אתר שנופל באמצע היצירה הוא מקרה אחר (הסעיף הבא).
- **אתר שנופל באמצע יצירה** (ה-task נשאר `started`): אחרי `crdb.task.wait.timeout` (600 שניות) ⇐
  `requires_manual_intervention`. לא שולחים cancel (החלטת הבעלים): בניסוי ישן cancel של יצירה עבד ומחק את ה-bdb
  החלקי, אבל cancel של שינוי מבנה אחר (הסרת אתר) השאיר CRDB שאי אפשר למחוק, ולכן לא מסתכנים. אדם מחליט לפי ה-task id
  ששמור ב-record.
- **אתר שנופל באמצע ביטול:** גם ביטול של CRDB (מחיקה, או שחזור ההרשאות) מחכה עד 600 שניות, ו-timeout שלו חוזר לפי
  `compensation_retry` (5 ניסיונות). מחיקת CRDB לוקחת כך כ-50 דקות, ושחזור ההרשאות יותר, כי ניסיון אחד שלו
  יכול לחכות לעד שלושה tasks. כל הזמן הזה הפעולה ב-`running`. אחר כך ⇐ `requires_manual_intervention`.
- **task שנכשל:** הקלאסטר מבטל בעצמו את מה שה-task התחיל (נבדק: כשל ב-cluster2 לא השאיר כלום ב-cluster1). בכל זאת,
  אחרי task של יצירה שנכשל השירות בודק שאין CRDB בשם ה-DB. אם יש ⇐ `requires_manual_intervention`. השם כנראה של היצירה
  הזו, כי בדיקת השמות לפני היצירה דוחה שם שתפוס על ידי CRDB. הנעילה מגינה רק מפני הרצות של השירות הזה, ולכן CRDB באותו
  שם מה-UI או מכלי אחר בזמן הזה גם הוא נגמר בהתערבות ידנית.
- **task id קבוע:** ה-`X-Task-ID` נגזר מה-saga ומהצעד. בקשה שנשלחת שוב עם אותו id נענית `406 job_exists`, כלומר
  הראשונה הגיעה, והצעד מחכה ל-task הקיים במקום להיכשל. צעד ההרשאות קורא את ה-task שלו לפני שהוא מחליט: task שעוד
  רץ ⇐ תוצאה לא ידועה, וביטול מחכה שה-task יסתיים לפני שהוא משחזר. task שכבר הסתיים ב-`failed` או `canceled` ⇐ כישלון
  ודאי, וה-saga מבטל את מה שנוצר לפניו. גם הקלאסטר חייב להחזיר את אותו id בתשובה. id אחר ⇐ מיד
  `requires_manual_intervention`, בלי חיפוש ובלי שליחה חוזרת, כי שליחה חוזרת לקלאסטר שמתעלם מה-id יכולה ליצור CRDB
  שני.
- **task id של ביטול:** הביטול (מחיקת ה-CRDB, או שחזור ההרשאות) שולח task id שני, שנגזר מה-id של הצעד
  (`undo_task_id`), כך שב-record יש עד שני task ids לכל צעד. מחיקת ה-CRDB בביטול משתמשת באותו חלק של
  `POST /v1/crdbs/delete` שמוחק את ה-CRDB באתר המתאם (`CrdbDeleter`, `deletion.md`), בלי בדיקת ה-DBs המקומיים: CRDB שכבר
  לא קיים (`404`, או task שנכשל על CRDB שנמחק בינתיים) = הביטול הצליח. ביטול שנכשל לא נשלח שוב עם id חדש: הוא מצטרף ל-task
  שנכשל עד שהתוצאה פגה, ונגמר בהתערבות ידנית.
- **קריאת task שנדחית אחרי השליחה:** קלאסטר או cluster-client שדוחים את קריאת ה-task (למשל `401`, `403`, `404`) ⇐ תוצאה
  לא ידועה (`crdb_task_read_refused`), ולא כישלון ודאי. התוצאה נמצאת לפי ה-task id, כמו בסעיף הבא, ואם גם זה נדחה ⇐
  `requires_manual_intervention`. קוד השגיאה של הקלאסטר נשמר. שגיאה זמנית (`5xx`, קוד זמני, cluster-client שלא עונה) נקראת
  שוב כמו קודם. אם אף קריאה לא הצליחה לאורך כל ההמתנה אחרי השליחה ⇐ גם זו תוצאה לא ידועה
  (`crdb_task_unanswered`), ולא `rolled_back`.
- task של יצירה שנכשל, ולא היה אפשר לקרוא אם נשאר אחריו CRDB: התוצאה לא ידועה (`crdb_leftover_unknown`),
  ולא `rolled_back`.
- **תוצאה לא ידועה של היצירה:** מאתרים לפי ה-`X-Task-ID` שלנו, לא לפי השם, כי שמות CRDB כפולים מותרים. task
  שעוד רץ ⇐ מחכים לו עד `crdb.task.wait.timeout`, ואז ממשיכים לפי מה שהוא הסתיים. task שלא נמצא (`404`) כשקיים
  CRDB באותו שם ⇐ `requires_manual_intervention`, כי ייתכן שהוא של היצירה הזו. task שלא נמצא בלי CRDB באותו שם
  נחשב כזה שלא הגיע, ולכן לא השאיר כלום. זה לא מוכח: יצירה חלקית משאירה bdb מקומי בלי CRDB ברשימה, אבל אז ה-task
  קיים, וה-404 קורה רק אם הוא לא הגיע או שתוצאתו פגה (24 שעות).
- **המתאם** הוא הקלאסטר הראשון ברשימה. ה-FQDN (`name` של instance) נלקח מה-URL של הקלאסטר, ולכן שני קלאסטרים
  חייבים FQDN וכתובת API שונים: מפתחות הצעדים בנויים מה-FQDN, וכפילות כזו עוצרת את השירות בעלייה.
- **סביבה מעורבת** לא נבדקת (באחריות השירות שבונה את הבקשות): אתר DEV ואתר PROD באותה רשת שמקבלים ברירות מחדל
  שונות נגמרים ב-`500 configuration_error`, למרות שהטעות בבקשה.
- **נעילה:** את ה-DB ואת היוזרים בכל קלאסטר משתתף. `PATCH /v1/crdbs` נשלח בלי `cluster-state-id`, כך שההרשאות
  ב-AA נשענות על הנעילה בלבד, והנעילה מגינה רק מפני הרצות של השירות הזה, לא מפני שינוי מה-UI או מכלי אחר.
  **פתוח:** האם `PATCH /v1/crdbs` מכבד `cluster-state-id` (לא נבדק).
- **tags:** דרך ה-CRDB (`default_db_config.tags`), לא דרך ה-bdb המקומי.
- **הסנכרון בין האתרים** רץ ישירות בין הקלאסטרים, לא דרך cluster-client. רק הבקשות של השירות עוברות דרכו. גם
  כתובת ה-API שנבנית מה-FQDN בקונפיג נשלחת כ-URL של ה-instance, והקלאסטר המתאם קורא אליה ישירות, ולכן כל קלאסטר חייב
  להגיע לכתובת ה-API של כל האחרים. הסנכרון דורש גם שכל קלאסטר יפענח את `redis-<port>.<fqdn>` של האחרים.
## 6. מודל ה-DB והיוזרים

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
| user | `password` | ה-UI, חובה, לפחות `PASSWORD_MIN_LENGTH` (8) ולכל היותר `PASSWORD_MAX_LENGTH` (100) תווים, ב-`consts/redis_rules.py` | |
| user | `role_uids` | ה-Saga | |

- **`email_alerts` של יוזר חדש דלוק כברירת מחדל**. מה לעשות איתו פתוח: `planned.md`.
