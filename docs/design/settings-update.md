# עדכון הגדרות: ההגדרות של DB קיים, באתר אחד או ב-Active-Active

העדכון משנה את ההגדרות של ה-DB עצמו (זיכרון, eviction, persistence, replication, מספר shards…), לפי השדות
שהשתנו בלבד. החוזה: `docs/contracts/service-api.md`, סעיף 3ה. המסלול (`CommandStarter`, `CommandExecution`) משותף
עם שאר הפקודות, ורק ה-kind שונה: `SingleSiteSettingsUpdate` (`update/`). היוזרים, הסיסמאות וה-ACL לא כאן: הם בעדכון
ההרשאות (`permissions-update.md`). סעיפים 1–5 הם על אתר אחד. ב-Active-Active (`ActiveActiveSettingsUpdate`): סעיף 6.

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
  מיד, על `body.changes.<field>`. שדרוג גרסה הוא route נפרד (`version-upgrade.md`).
- **מצב שמירה בבקשה עצמה:** `aof_policy` או `snapshot_policy` יחד עם `data_persistence` של מצב אחר ⇐ `422
  validation_error` מיד, כמו ביצירה. בלי `data_persistence` בבקשה, ההתאמה נבדקת מול המצב של ה-DB (סעיף 2).
- **מילוי לפי מצב השמירה:** בקשה שמשנה את `data_persistence` ולא שולחת את המדיניות של המצב החדש (`aof_policy` ל-`aof`,
  `snapshot_policy` ל-`snapshot`) מקבלת אותה מהקונפיג, באותה דרך של היצירה (`database_defaults`, כולל ה-overrides של
  הקלאסטר). כך הקלאסטר לא נשאר עם מדיניות שלא נבחרה (`snapshot` בלי מדיניות ⇐ `406` בקלאסטר). אין ברירות מחדל אחרות:
  שדה שלא נשלח לא משתנה.
- `memory_size` או `shards_count` מעל `request_limits` שבקונפיג ⇐ `422 validation_error` מיד.
- FQDN שלא בקונפיג ⇐ `422 no_matching_cluster` מיד.
- **התוכנית נבנית מהבקשה ומהקונפיג, בלי קריאות.** מה שתלוי בערכים שבקלאסטר נבדק תחת הנעילה (סעיף 2).

## 2. הבדיקה תחת הנעילה

`check_before_start` רץ תחת הנעילה על שם ה-DB, לפני שה-record נוצר. כל ממצא ⇐ `rejected`, הנעילה משתחררת ושום דבר
לא השתנה.

1. **בדיקת העץ** (`DatabaseTreeCheck.ensure_exactly_the_tree`): אותה בדיקה של המחיקה ועדכון ההרשאות. DB שנמחק ידנית
   ⇐ `resource_missing`; uid עם שם אחר ⇐ `resource_mismatch`; משתמש, role או ACL זר על ה-DB ⇐ `foreign_resources`.
2. **קריאת הערכים הנוכחיים:** `GET /v1/bdbs/{db_uid}`, השדות שבבקשה ועוד `data_persistence`,
   `sharding` ו-`shards_count` (`DatabaseSettingsCheck`, `planning/update/database_settings_check.py`).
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

## 6. Active-Active: `POST /v1/crdbs/settings/update`

אותו עדכון על CRDB: ערך אחד לכל האתרים. כל מה שלא כתוב כאן זהה לאתר אחד. העובדות על הקלאסטר נבדקו במעבדה
(2026-11-30, 8.2.0-25). ההקלטות במאגר המעבדה, `re-map/rec/`: `update-drift`, `update-plan`, `update-shards`.

### הבקשה

- **העץ:** `CrdbTree` של המחיקה ועדכון ההרשאות, מהתוצאה האחרונה. אין `target`: האתרים בעץ. FQDN שלא בקונפיג ⇐
  `no_matching_cluster`, ושני אתרים שמובילים לאותו קלאסטר ⇐ `duplicate_sites`, מיד.
- **`changes`:** השדות של אתר אחד, ועוד `causal_consistency`, `encryption` ו-`compression` (0–6). לפחות שדה אחד.
  אין ערך שונה לכל אתר.
- **מילוי לפי מצב השמירה** מהסט `active_active`. סביבות שנותנות לאתרים מילוי שונה ⇐ `configuration_error`, כמו ביצירה.

### הבדיקה תחת הנעילה

לפי הסדר, ורק הממצא הראשון חוזר:

1. **בדיקת העץ** של ה-CRDB (`CrdbTreeCheck`).
2. **האתרים זהים** ⇐ אחרת `sites_diverged` (`needs_investigation`), ושום דבר לא משתנה.
3. **הכללים של סעיף 2** (`invalid_change`, `already_held`) על הערך המשותף, וגם על שלוש ההגדרות של ה-CRDB.
   בנוסף, `shards_count` ב-CRDB שנוצר בלי Sharding ⇐ `invalid_change`: Redis לא מדליק Sharding ב-CRDB קיים
   (`crdt_sharding_violation`), בשונה מ-DB באתר אחד.

**מה משווים ב-`sites_diverged`:** כל שדה שמותר לערוך, גם אם לא נשלח, ועוד `version`, `sharding` ו-`shard_key_regex`.
מדיניות שמירה (`aof_policy`, `snapshot_policy`) נבדקת רק במצב השמירה שלה, כי כיבוי השמירה משאיר מדיניות ישנה באתר.

| השוואה | למה היא נחוצה |
|---|---|
| ה-DB המקומי של כל אתר מול האחרים | שינוי ידני באתר אחד לא נראה ב-CRDB, ושום דבר לא מתריע |
| ה-DB המקומי מול `default_db_config` של ה-CRDB, בשדות ששמורים בו (חוץ מ-`version`, שהקלאסטר מנרמל) | `PATCH` מחיל רק שדה ששונה מהערך **השמור**. אם כל האתרים שונו ידנית לאותו ערך, בקשה לערך השמור מסתיימת ב-`finished` ולא משנה כלום |
| אין `instances[].db_config` שדורס שדה כזה | דריסה של אתר קודמת ל-`default_db_config`: ה-`PATCH` מסתיים ב-`finished` והאתר לא משתנה |
| `crdt_causal_consistency` המקומי מול ה-CRDB, ו-`compression` זהה בכל ה-instances | אלה ההגדרות של ה-CRDB עצמו |

ל-`compression` ול-`encryption` ששונו ידנית ב-`crdt_sources` המקומי אין בדיקה.

**מה חוזר:** `error.diverged_fields[]`, פריט לכל שדה שנמצא בו הבדל, עם הערך השמור ב-CRDB והערך בכל אתר (גם באתרים
שזהים לו). `stored` הוא `null` כשאין ב-CRDB ערך אחד לשדה: הוא לא
שמור, או `compression`, ששמור לכל אתר. באתר עם דריסה, `value` הוא הערך של ה-DB המקומי.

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

### הצעדים

| # | מפתח | סוג | צעד | מתי |
|---|---|---|---|---|
| 1 | `settings` | `COMPENSATABLE` | `PATCH /v1/crdbs/{guid}` אחד, מהאתר הראשון, עם כל השדות ההפיכים | כשיש שדה הפיך |
| 2 | `<fqdn>/read-permissions` | `COMPENSATABLE` | `ReadPermissionsStep` | לכל אתר |
| 3 | `irreversible-settings` | `PIVOT` | `PATCH` של `shards_count`, עם task id משלו | כש-`shards_count` נשלח |
| 4 | `<fqdn>/read-database` | `RETRIABLE` אחרי צעד 3, אחרת `COMPENSATABLE` | ה-DB המקומי, מצפה לכל הערכים שנשלחו | לכל אתר |
| 5 | `read-crdb` | כמו צעד 4 | ה-CRDB, מצפה לערכים שנשלחו | תמיד |

- **גוף ה-`PATCH`:** הגדרות ה-DB ב-`default_db_config`, `causal_consistency` ו-`encryption` ברמה העליונה, ו-`compression`
  ב-`instances: [{id, compression}]` לכל אתר. `compression` ברמה העליונה מתקבל ולא משנה כלום.
- **אסור לשלוח `instances[].db_config` ריק:** `{}` מחליף את הסיסמה הפנימית של ה-instance ושובר את הסנכרון, וה-task
  מסתיים ב-`finished`. לכן הגוף של `compression` לא כולל `db_config` בכלל.
- **הערכים הישנים** נשמרים לפני ה-`PATCH`. שדה שלא שמור ב-`default_db_config` (לא נשלח ביצירה) נשמר מה-DB המקומי. הוא
  זהה בכל האתרים, כי זה נבדק. אחרי ביטול הוא נשאר שמור ב-CRDB, עם הערך הישן.
- **ביטול של צעד 1:** מחכה ל-task שנשלח, ואז כמו `UpdateCrdbInstancesStep`: מחזיק את החדשים ⇐ `PATCH` של הישנים; את
  הישנים ⇐ כלום; אף אחד מהם ⇐ `update_outcome_unclear`.
- **אחרי הביטול** השירות קורא את כל האתרים. אתר שלא מחזיק את הערכים הישנים ⇐ `update_outcome_unclear`.
- **בלי `shards_count`** גם הקריאות בסוף ניתנות לביטול: אתר שלא קיבל את השינוי ⇐ הכל מתבטל (`rolled_back`).
- **ה-pivot נכשל:** הקלאסטר מריץ dry run על כל האתרים לפני השינוי, ולכן task שנכשל בו לא שינה כלום. השירות לא מסתמך
  על קוד השגיאה, וקורא את `shards_count` בכל אתר: הישן בכולם ⇐ כישלון ודאי, והכל מתבטל (`rolled_back`); אחרת,
  או כשאתר לא ניתן לקריאה ⇐ `requires_manual_intervention`.
- **תשובה שאבדה:** ה-task id קבוע לכל צעד, ולכן הצעד מצטרף ל-task הקיים, כמו ביצירה.
- **הקריאה בכל אתר בסוף** היא ההוכחה שהשינוי הגיע: `finished` של task לא אומר שהאתרים השתנו.

**הנעילה:** שם ה-DB בכל קלאסטר של העץ. `PATCH /v1/crdbs` מתעלם מ-`cluster-state-id`, ולכן זו השמירה היחידה.

**התוצאה:** `database` בצורה של היצירה (`active_active`), שנקרא מכל האתרים ומה-CRDB, עם `user_password: null`.
`not_rolled_back` מונה את ה-CRDB, כשהשינויים בו נשארו או שלא ידוע אם נשארו.

### מה נבדק במעבדה

דרך השירות, על שני קלאסטרים 8.2.0-25 (2026-12-23):

- `PATCH` אחד עם `default_db_config`, `causal_consistency`, `encryption` ו-`instances[].compression` מחיל את כולם.
- `{id, compression}` לא נוגע ב-`roles_permissions` השמורים, והיוזרים ממשיכים להתחבר.
- הביטול מחזיר את השדות ההפיכים לערך הישן בשני האתרים וב-CRDB. ההגדלה ל-512 shards נדחתה, ושום אתר לא גדל.
- שני האתרים מחזירים את השדות שמשווים באותה צורה, גם אחרי יצירה, הסרה והוספה של אתר דרך השירות.
- הנתונים עוברים בין האתרים בשני הכיוונים אחרי כל שינוי וכל ביטול, כולל `encryption`.

**הסכמה של התשובות:** ב-CRDB עם `encryption: true` הקלאסטר מוסיף `client_cert` ו-`client_key` לכל instance, גם
ב-`GET /v1/crdbs`. סכמה שלא מתירה אותם ברשימה (לפני 2026-12-23) חוסמת את כל התשובה ב-`502 response_rejected`. הרשימה
נקראת בבדיקת השם, ולכן CRDB מוצפן אחד חוסם יצירת CRDB והוספת אתר על אותם קלאסטרים. `?fields=name` לא מסנן את התשובה.

## 7. מה לא מטופל

- **יישור של אתר שונה:** `sites_diverged` רק עוצר. route שמיישר את האתרים הוא נפרד, ורק אדם מפעיל אותו. אתר שיש בו
  יותר shards מהאחרים לא ניתן ליישור ב-`PATCH`: Redis לא מוריד shards.
- **שדרוג גרסה:** route נפרד.
- **הסיסמה של `default_user`:** route נפרד (`default-user-password.md`).
