# עדכון הגדרות: ההגדרות של DB קיים באתר אחד

העדכון משנה את ההגדרות של ה-DB עצמו (זיכרון, eviction, persistence, replication, מספר shards…), לפי השדות
שהשתנו בלבד. החוזה: `docs/contracts/service-api.md`, סעיף 3ה. המסלול (`CommandStarter`, `CommandExecution`) משותף
עם שאר הפקודות, ורק ה-kind שונה: `SingleSiteSettingsUpdate` (`update/`). היוזרים, הסיסמאות וה-ACL לא כאן: הם בעדכון
ההרשאות (`permissions-update.md`). ב-Active-Active העדכון עוד לא בנוי (סעיף 6).

## 1. הבקשה

- **העץ:** אותו `DatabaseTree` של המחיקה ועדכון ההרשאות, מהתוצאה האחרונה, ו-`target.cluster` (FQDN). ההרשאות בעץ
  נבדקות כמו במחיקה, ולכן יוזר זר על ה-DB נדחה (`foreign_resources`).
- **`changes`:** רק השדות שהמשתמש שינה, עם הערך החדש. לא הטופס המלא ולא הערך הישן. לפחות שדה אחד. `null` נחשב
  כשדה שלא נשלח.
- **השדות שמותר לערוך** (`DatabaseChanges`, `planning/spec/database_changes.py`): כל שדות מודל
  היצירה חוץ מ-`name`, `version`, `sharding` ו-`shard_key_regex`:
  `memory_size`, `replication`, `shards_count`, `data_persistence`, `aof_policy`, `snapshot_policy`, `eviction_policy`,
  `shards_placement`, `proxy_policy`, `slave_ha`. אותם טיפוסים ואותם גבולות של היצירה.
- **שדה שלא מותר לערוך** (`name`, `version`, `sharding`, `shard_key_regex`, וכל שדה לא מוכר) ⇐ `422 validation_error`
  מיד, על `body.changes.<field>`. שדרוג גרסה הוא route נפרד (לא בנוי).
- **מצב שמירה בבקשה עצמה:** `aof_policy` או `snapshot_policy` יחד עם `data_persistence` של מצב אחר ⇐ `422
  validation_error` מיד, כמו ביצירה. בלי `data_persistence` בבקשה, ההתאמה נבדקת מול המצב של ה-DB (סעיף 2).
- **מילוי לפי מצב השמירה:** בקשה שמשנה את `data_persistence` ולא שולחת את המדיניות של המצב החדש (`aof_policy` ל-`aof`,
  `snapshot_policy` ל-`snapshot`) מקבלת אותה מהקונפיג, באותה דרך של היצירה (`database_defaults`, כולל ה-overrides של
  הקלאסטר). כך הקלאסטר לא נשאר עם מדיניות שלא נבחרה (`snapshot` בלי מדיניות ⇐ `406` בקלאסטר). אין ברירות מחדל אחרות:
  שדה שלא נשלח לא משתנה.
- FQDN שלא בקונפיג ⇐ `422 no_matching_cluster` מיד.
- **התוכנית נבנית מהבקשה ומהקונפיג, בלי קריאות.** מה שתלוי בערכים שבקלאסטר נבדק תחת הנעילה (סעיף 2).

## 2. הבדיקה תחת הנעילה

`check_before_start` רץ תחת הנעילה על שם ה-DB, לפני שה-record נוצר. כל ממצא ⇐ `rejected`, הנעילה משתחררת ושום דבר
לא השתנה.

1. **בדיקת העץ** (`DatabaseTreeCheck.ensure_exactly_the_tree`): אותה בדיקה של המחיקה ועדכון ההרשאות. DB שנמחק ידנית
   ⇐ `resource_missing`; uid עם שם אחר ⇐ `resource_mismatch`; משתמש, role או ACL זר על ה-DB ⇐ `foreign_resources`.
2. **קריאת הערכים הנוכחיים:** `GET /v1/bdbs/{db_uid}`, השדות שבבקשה ועוד `data_persistence` ו-
   `shards_count` (`DatabaseSettingsCheck`, `planning/update/database_settings_check.py`).
3. **הכללים על המיזוג** (`planning/update/settings_changes.py`), לפי הסדר. רק הממצא הראשון חוזר:

| ממצא | קוד |
|---|---|
| `aof_policy` או `snapshot_policy` בלי שהבקשה משנה את `data_persistence`, וה-DB במצב שמירה אחר (אותו כלל של היצירה, על המיזוג) | `invalid_change` |
| `shards_count` קטן מהנוכחי: Redis לא מוריד shards (`406 requires asm_scaling`) | `invalid_change` |
| `shards_count` שאינו כפולה של הנוכחי: Redis מגדיל רק לכפולה (3 ⇐ 4 ⇐ `406 invalid_sharding`) | `invalid_change` |
| שדה שבבקשה כבר מחזיק את הערך המבוקש | `already_held` |

- **`error.fields[]`** מונה כל שדה שנמצא: `field`, `current` (הערך בקלאסטר) ו-`requested`. ההודעה אומרת למה.
- **`already_held` לכל שדה, לא רק כשכל הבקשה כבר קיימת:** הבקשה אומרת שהערך הנוכחי שונה, ולכן ערך שכבר קיים הוא
  הבדל בין העותק של המערכת לקלאסטר (שינוי ידני, או תוצאה שאבדה). לפי הכלל, כל הבדל נחסם לפני שמשהו משתנה.
- **מדיניות של מצב שמירה כבוי לא נחשבת `already_held`:** הקלאסטר מחזיר `aof_policy` גם כשהשמירה כבויה, והוא לא בתוקף.
  לכן בקשה שמדליקה `aof` עם אותה מדיניות עוברת.
- **שדה ששונה ידנית ולא נשלח** לא נבדק ולא נחסם: השירות לא יודע מה הערך שהמערכת מצפה לו. התוצאה מראה את הערך
  האמיתי.
- ההשוואה היא של `UpdateDatabaseStep` (`databases/value_comparison.py`): JSON שווה, מספר שלם ו-float שלם שווים.

## 3. הצעדים

הסדר: השדות ההפיכים ⇐ קריאת ההרשאות ⇐ השדות שאי אפשר להחזיר (pivot) ⇐ קריאה חוזרת.

| # | מפתח | סוג | צעד | מתי |
|---|---|---|---|---|
| 1 | `settings` | `COMPENSATABLE` | `UpdateDatabaseStep`: `PUT` אחד עם כל השדות ההפיכים, עם `cluster-state-id` | כשיש שדה הפיך |
| 2 | `read-permissions` | `COMPENSATABLE` | `ReadPermissionsStep`, ההרשאות של העץ, בלי בדיקת כלל ACL | תמיד |
| 3 | `irreversible-settings` | `PIVOT` | `UpdateDatabaseIrreversiblyStep`: `PUT` של השדות שאי אפשר להחזיר | כשיש שדה כזה |
| 4 | `read-database` | `RETRIABLE` | `ReadDatabaseAfterPivotStep`: ה-DB המלא, מצפה לכל הערכים שנשלחו | תמיד |

- **שדות שאי אפשר להחזיר:** `IRREVERSIBLE_DATABASE_FIELDS` ב-`consts/databases.py`. היום רק `shards_count` (העלאה;
  הורדה נדחית לפני כן, סעיף 2).
- **`UpdateDatabaseStep`** (כבר בנוי): שומר את הערכים הישנים לפני ה-`PUT`, מחכה ל-`active`. ביטול: מחזיק את החדשים ⇐
  `PUT` של הישנים; מחזיק את הישנים ⇐ כלום; אף אחד מהם ⇐ `update_outcome_unclear` (טיפול ידני).
- **`UpdateDatabaseIrreversiblyStep`** (`steps/update_database_irreversibly.py`): קורא את הערכים הישנים ואת
  ה-`cluster-state-id`, שולח `PUT`, ורק אחרי שהקלאסטר קיבל אותו שומר את הערכים הישנים ומחכה ל-`active`. כך `PUT`
  שנדחה הוא כישלון בלי תוצאה, וכל מה שלפניו מתבטל (`rolled_back`); כישלון אחרי שה-`PUT` התקבל (למשל `active` שלא
  הגיע) הוא טיפול ידני. תוצאה לא ידועה של ה-`PUT` ⇐ קורא את השדות: מחזיק את החדשים ⇐ מחכה ל-`active` והסתיים; אחרת ⇐
  שולח שוב (אותו ערך פעמיים לא מזיק). אין ביטול.
- **הקריאה האחרונה `RETRIABLE`:** היא חייבת לבוא אחרי ה-pivot, והמנוע דורש סדר עולה של סוגים. בלי pivot, כישלון שלה
  מבטל את צעד 1 כמו קריאה הפיכה.
- **קריאת ההרשאות לפני ה-pivot:** העדכון לא משנה אותן, והתוצאה צריכה אותן.

**הנעילה:** שם ה-DB בקלאסטר (`lock_keys`), כמו בכל פקודה על ה-DB.

## 4. התוצאה

- **הצלחה:** `database` בצורה של היצירה (`single_site`), מ-`read-database` ו-`read-permissions`, עם `user_password`
  `null` לכל יוזר. כל ערך נקרא מהקלאסטר, גם שדות שלא נשלחו (U2-6).
- **העץ לא משתנה:** uid-ים ושמות נשארים, ולכן גם אחרי כישלון אותו עץ מתאים לבקשה הבאה. `database` הוא `null` בכל
  כישלון.

| נעצר ב | תוצאה |
|---|---|
| צעדים 1–2, או צעד 3 שהקלאסטר דחה | הכל מתבטל ⇐ `rolled_back`. ביטול שנכשל ⇐ `requires_manual_intervention`, ו-`not_rolled_back` מונה את ה-DB |
| צעד 3 שנכשל אחרי שהקלאסטר קיבל את ה-`PUT`, תוצאה לא ידועה שלא נפתרה, או צעד 4 אחרי צעד 3 | `requires_manual_intervention`, הנעילה נשארת. `not_rolled_back` מונה את ה-DB, שהשינויים בו נשארו |
| צעד 4 בלי צעד 3 | הכל מתבטל ⇐ `rolled_back` |

## 5. הנחות שצריך לבדוק במעבדה

נבדק (`redis-rest-api-behaviour.md`, "הפיכות של שדות"): `memory_size`, `eviction_policy`, `data_persistence`,
`replication` הפיכים; `shards_count` 1 ⇐ 2 עובר ולא חוזר; 2 ⇐ 1 ⇐ `406`.
במעבדה 2026-12-08 (8.2.0): 1 ⇐ 3 ו-3 ⇐ 6 עוברים, 3 ⇐ 4 ⇐ `406 invalid_sharding`, 6 ⇐ 3 ⇐ `406`. ב-DB בלי Sharding,
`PUT {"shards_count": 2}` עובר ו-Redis מדליק Sharding עם `shard_key_regex` הרגיל (`.*\{(?<tag>.*)\}.*`, `(?<tag>.*)`).
`sharding: true` בלי `shard_key_regex` נדחה ב-`406`.

| הנחה | למה חשוב |
|---|---|
| `aof_policy`, `snapshot_policy`, `shards_placement`, `proxy_policy` ו-`slave_ha` הפיכים בשני הכיוונים | הם בצעד ההפיך. אם אחד לא הפיך, הוא עובר ל-`IRREVERSIBLE_DATABASE_FIELDS` |
| `GET` מחזיר את `aof_policy` ו-`snapshot_policy` בכל מצב שמירה, ו-`snapshot_policy` באותה צורה שנשלחה | `UpdateDatabaseStep` דורש שכל שדה שהוא משנה קיים (`unrestorable_fields`), והקריאה האחרונה משווה לערך שנשלח |
| העלאת `shards_count` ב-DB עם Sharding (גם 2 ⇐ 4) מסתיימת ב-`active` בזמן ההמתנה של `wait_until_active` | אחרת ה-pivot נגמר ב-`cluster_timeout` |
| העלאת `shards_count` יחד עם שינוי זיכרון: הסדר (זיכרון קודם, shards אחר כך) עובר | הזיכרון לכל shard משתנה |
| הדלקה וכיבוי של `sharding`, ושינוי `shard_key_regex` ב-DB עם נתונים | אם הפיכים, אפשר להוסיף אותם לשדות שמותר לערוך (U2-1) |

## 6. מה לא מטופל

- **Active-Active** (`POST /v1/crdbs/settings/update`, U2-7): `PATCH` אחד של `default_db_config` לכל האתרים, וההגדרות
  של ה-CRDB עצמו (`causal_consistency`, `encryption`, `compression`). לפני השינוי קוראים את כל האתרים, ואתר שונה
  בשדה כלשהו ⇐ `sites_diverged`. הכללים של סעיף 2 עובדים על ערכים, ולכן אותם כללים ישמשו לכל אתר.
- **שדרוג גרסה:** route נפרד.
- **הסיסמה של `default_user`:** לא חלק מהעדכון.
