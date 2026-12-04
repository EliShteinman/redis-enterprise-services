# עדכון הרשאות: יוזרים, סיסמאות וכללי ACL, באתר אחד ו-Active-Active

העדכון מביא את היוזרים של DB לרשימה המלאה שבבקשה: מוסיף יוזר חדש (ACL, role ו-user), משנה כלל ACL של יוזר קיים,
קובע סיסמה חדשה, ומסיר יוזר שלא ברשימה (user, role ו-ACL). החוזה: `docs/contracts/service-api.md`, סעיף 3ג. המסלול
(`CommandStarter`, `CommandExecution`, `OutcomeTranslator`) משותף עם היצירה והמחיקה, ורק ה-kind שונה:
`SingleSitePermissionsUpdate` ו-`ActiveActivePermissionsUpdate` (`update/`).

העובדות על הקלאסטר שהעיצוב נשען עליהן נבדקו במעבדה (2026-11-30, שני קלאסטרים 8.2.0-25), והן ב-
`redis-rest-api-behaviour.md`. ההקלטות: `re-map/rec/update-permissions/` במאגר המעבדה, עם `FINDINGS.md` (P1–P16).

## 1. הבקשה

- **העץ:** אותם מודלים של המחיקה (`DatabaseTree`, `CrdbTree`), מהתוצאה האחרונה: של היצירה, או של עדכון קודם.
  באתר אחד גם `target.cluster` (FQDN).
- **`users`:** הרשימה המלאה של היוזרים אחרי העדכון, `{name, acl_rule, password?}`. חובה, ויכולה להיות ריקה (מסירה
  את כל היוזרים). ב-AA רשימה אחת לכל האתרים.
- **ההשוואה לפי שם, מהבקשה בלבד** (`planning/update/users_diff.py`): ב-`users` ולא בעץ ⇐ נוסף; בשניהם ⇐ נשמר; בעץ ולא
  ב-`users` ⇐ מוסר. ב-AA ההשוואה לכל אתר בנפרד, מול ה-`permissions` של אותו אתר.
- **התוכנית נבנית מהבקשה, בלי קריאות,** ולכן המנוע לא משתנה. הדבר היחיד שתלוי בקלאסטר, אם כלל ה-ACL השתנה, נבדק
  בצעד עצמו (סעיף 3).

נדחה מיד (`422`), לפני שהפעולה קיימת:

| בדיקה | קוד |
|---|---|
| הגוף לא עומד בחוזה; שם יוזר פעמיים ב-`users` או ב-`permissions` של אותו DB או אתר | `validation_error` |
| יוזר שנוסף (באתר כלשהו) בלי `password`; סיסמה קצרה מ-`PASSWORD_MIN_LENGTH` (8) או ארוכה מ-`PASSWORD_MAX_LENGTH` (100); `acl_rule` מחוץ ל-`ACL_RULE_REGEX` (המילים של `consts/redis_rules.py`) | `validation_error` |
| שם של יוזר שנוסף, או שם ה-ACL או ה-role שנבנה ממנו, לא עומד בכללי השמות של Redis | `invalid_name` |
| FQDN שלא בקונפיג | `no_matching_cluster` |
| AA: שני אתרים שמובילים לאותו קלאסטר | `duplicate_sites` |

- **אורך הסיסמה:** הקלאסטר מקבל ב-REST עד 65536 תווים, אבל ה-data path מקבל עד 255, וסיסמה של 256 ומעלה נועלת את
  היוזר בחוץ. חומת האש חוסמת מעל 100 (P2). לכן `PASSWORD_MAX_LENGTH` (100) ב-`consts/redis_rules.py`. סיסמה ריקה מתקבלת בקלאסטר ועובדת ב-`AUTH`, והמינימום
  (8) חוסם אותה.
- **כלל ריק** מתקבל בקלאסטר בלי שינוי ובלי שגיאה (P9), ו-`ACL_RULE_REGEX` (ב-`planning/creation/request_rules.py`, מהמילים של `consts/redis_rules.py`) חוסם אותו.

## 2. הבדיקה תחת הנעילה

`check_before_start` רץ תחת הנעילה, לפני שה-record נוצר. כל ממצא ⇐ `rejected`, הנעילה משתחררת ושום דבר לא השתנה.
`error.resources[]` מונה בדיוק את מה שנמצא: קלאסטר, סוג, uid ושם.

**בדיקת העץ המלאה** (`ensure_the_whole_tree`): אותן קריאות של בדיקת המחיקה (`deletion.md`, סעיף 2). קוד הבדיקה אחד,
והמדיניות באובייקט הממצאים: `TreeFindings` של המחיקה מקבל אובייקט חסר כ"כבר נמחק", ו-`WholeTreeFindings` של העדכון
דוחה אותו.

| נמצא | במחיקה | בעדכון |
|---|---|---|
| DB, role או ACL של יוזר שנשמר עונה `404` | כבר נמחק, עובר | `resource_missing` |
| יוזר שנשמר לא ב-`GET /v1/users` | שורה בלוג, עובר | `resource_missing` |
| זוג (role, ACL) של יוזר שנשמר לא ב-`roles_permissions` של ה-DB | שורה בלוג, עובר | `resource_mismatch` על ה-DB |
| role עם `resources` ריק (נשאר אחרי DB שנמחק) | עובר | `foreign_resources` |
| AA: ה-CRDB לא קיים באף אתר | עובר, ונבדקים רק הילדים | `resource_missing` (crdb) |
| AA: ה-DB המקומי חסר | `local_database_missing` | `resource_missing` (database) |
| AA: ב-`instances[].db_config.roles_permissions` שה-CRDB שומר יש זוג שאינו בעץ של אותו אתר, או חסר זוג של יוזר שנשמר | שורה בלוג, עובר | `resource_mismatch` על ה-DB של האתר |
| כל שאר הממצאים של המחיקה | | אותם קודים |

- **יוזר שהעדכון מסיר וכבר לא קיים** (user, role או ACL), או שהזוג שלו כבר לא ב-DB או בערך השמור ב-CRDB: לא
  ממצא. שורה בלוג, והצעד שלו מסתיים מיד כ-`already_gone`.
- **הזוגות השמורים ב-CRDB:** `PATCH` לערך ששמור ב-CRDB לא עושה כלום, גם כשה-DB המקומי שונה ממנו. `PUT` מקומי לא
  משנה את הערך השמור (P6). לכן הבדיקה דוחה ערך שמור שלא תואם את העץ: זוג עודף, או זוג חסר של יוזר שנשמר.
  זוג חסר של יוזר שהעדכון מסיר הוא שורה בלוג בלבד.
- **הסדר:** `resource_missing`, ואז הסדר של המחיקה. רק הקוד הראשון חוזר.

**שמות פנויים:** שם ה-user, ה-ACL וה-role של כל יוזר שנוסף, בכל קלאסטר שבו הוא נוסף ⇐ `name_taken`.

כלל ה-ACL לא נבדק כאן: הוא לא חלק מהעץ, והצעד שלו קורא אותו.

## 3. הצעדים

הסדר: יצירה ⇐ עדכון ACL ⇐ עדכון הזוגות ⇐ קריאה חוזרת ⇐ סיסמאות ⇐ הסרה. כל הצעדים ההפיכים קודם, ואין pivot.

**באתר אחד:**

| # | מפתח | סוג | צעד | מתי |
|---|---|---|---|---|
| 1 | `acl/<u>`, `role/<u>`, `user/<u>` | `COMPENSATABLE` | צעדי היצירה (`CreationSteps.user_steps`), עם ה-`db_uid` מהעץ | לכל יוזר שנוסף |
| 2 | `update-acl/<u>` | `COMPENSATABLE` | `UpdateAclStep` | לכל יוזר שנשמר |
| 3 | `permissions` | `COMPENSATABLE` | `UpdateDatabaseStep`: הרשימה המלאה (הזוגות שנשמרו + שנוספו), עם `cluster-state-id` | כשיוזר נוסף או מוסר |
| 4 | `read-database` | `COMPENSATABLE` | `ReadDatabaseStep`, מצפה לרשימה החדשה | תמיד |
| 5 | `read-permissions` | `COMPENSATABLE` | `ReadPermissionsStep` | תמיד |
| 6 | `password/<u>` | `RETRIABLE` | `SetUserPasswordStep` | לכל יוזר שנשמר ונשלחה לו `password` |
| 7 | `delete-user/<u>`, `delete-role/<u>`, `delete-acl/<u>` | `RETRIABLE` | צעדי המחיקה (`DeleteResourceStep`) | לכל יוזר שמוסר |

**`UpdateAclStep`** (`steps/permissions/update_acl.py`):
- קורא את ה-ACL ושומר `{uid, name, old_rule}`. אותו כלל ⇐ לא שולח כלום. אחרת `PUT {acl}` ומחכה ל-action: הכלל
  נכנס לתוקף ב-data path רק כשה-action מסתיים (P4).
- **ביטול:** מחזיק את הכלל החדש ⇐ `PUT` של הישן ומחכה. מחזיק את הישן ⇐ כלום. אף אחד מהם ⇐
  `update_outcome_unclear` (טיפול ידני).
- **תשובה שאבדה:** מחזיק את הישן ⇐ לא נמצא, וזה נגמר ב-`requires_manual_intervention` בלי ביטול: הצעד כבר שמר
  תוצאה, ואחרי תוצאה לא ידועה כל מה שאינו הצלחה הוא טיפול ידני (`saga-engine-and-state.md`), כי ה-`PUT` הראשון אולי
  עוד יגיע לקלאסטר. מחזיק את החדש ⇐ שולח את אותו כלל שוב ומחכה ל-action
  החדש: `PUT` חוזר של אותו כלל מחזיר action חדש שמסתיים (P1).

**`SetUserPasswordStep`** (`steps/permissions/set_user_password.py`): `PUT /v1/users/{uid} {password}`, מחכה ל-action, ורק אז
שומר `{uid, name}`, בלי הסיסמה. הסיסמה נשמרת רק בקלט של הצעד, כמו בצעד היוזר של היצירה. בלי תוצאה שמורה ⇐ לא נמצא,
והמנוע שולח שוב: אותה סיסמה פעמיים לא מזיקה (P2). אין ביטול: הסיסמה הישנה לא ידועה. חיבורים פתוחים ממשיכים לעבוד
עם הסיסמה הישנה (P4).

**`ReadPermissionsStep`** (`steps/permissions/read_permissions.py`), עם `PermissionReader` (`resources/permission_reader.py`)
ו-`held_as_wanted` (`resources/held_permission.py`): לכל
יוזר ברשימה, לפי הסדר של `users`, קורא את ה-user, ה-role וה-ACL. כלל שאינו הכלל שנקבע, או יוזר שלא מחזיק את ה-role
שלו ⇐ `values_not_held`. ה-reader הוא החלק שהקריאה ובדיקת הסטייה העתידיות ישתמשו בו.

**שני צעדי הכתיבה החדשים** פותחים את ה-repository של ה-ACL או היוזר לפי `ClusterAddress`, משתמשים ב-`RestResourceRepository.start_update` (`PUT` לפי uid, מחזיר `action_uid`)
ומחכים ל-action דרך `ResourceUpdateWaiter` (`resources/resource_update_waiter.py`, לפי כתובת הקלאסטר).

**הקריאה החוזרת לפני הסיסמאות:** קריאה שנכשלת בחלק ההפיך מבטלת הכל. אחרי סיסמה, קריאה שנכשלת הייתה נגמרת בטיפול
ידני ונעילה שנשארת, בגלל קריאה. הסיסמאות וההסרות שאחריה לא משנות את מה שנקרא: סיסמאות לא נקראות, ויוזרים שהוסרו לא
בתוצאה.

**Active-Active:**

| # | מפתח | סוג | צעד |
|---|---|---|---|
| 1 | `<fqdn>/acl/<u>`, `<fqdn>/role/<u>`, `<fqdn>/user/<u>` | `COMPENSATABLE` | כמו באתר אחד, לכל אתר, עם ה-`db_uid` של האתר |
| 2 | `<fqdn>/update-acl/<u>` | `COMPENSATABLE` | לכל אתר, לכל יוזר שנשמר בו |
| 3 | `permissions` | `COMPENSATABLE` | `UpdateCrdbInstancesStep` באתר הראשון: `PATCH` אחד של `instances[].db_config.roles_permissions` לכל אתר שהרשימה שלו משתנה; guid ו-instance ids מהעץ; task id קבוע |
| 4 | `<fqdn>/read-database`, `<fqdn>/read-permissions` | `COMPENSATABLE` | לכל אתר |
| 5 | `read-crdb` | `COMPENSATABLE` | `ReadCrdbStep` בלי ציפיות: מדווח מה שקרא |
| 6 | `<fqdn>/password/<u>` | `RETRIABLE` | לכל אתר, אותה סיסמה |
| 7 | `<fqdn>/delete-user/<u>` … | `RETRIABLE` | לכל אתר |

- **הסרת כל היוזרים של אתר** שולחת `{roles_permissions: []}`, `db_config` לא ריק. זה לא המלכודת של `{}`: `[]` מכל
  אתר עובר, ה-task מסתיים, הערך השמור והמקומי שווים, והסנכרון תקין (P5).
- **אתר שאין בו שינוי בזוגות** לא נכלל ב-`PATCH`.
- `PATCH /v1/crdbs` מתעלם מ-`cluster-state-id`, ולכן הנעילה של השירות היא השמירה היחידה.
- **`PATCH` עם אובייקט שחסר באתר אחד:** `200`, ה-task נכשל אחרי כ-2 שניות ב-`db_update_dryrun_failed` עם שם הקלאסטר,
  ושום אתר לא השתנה (P12) ⇐ כישלון ודאי, הכל מתבטל.
- **אותו `X-Task-ID` פעמיים** ⇐ `406 job_exists` (P13), והצעד מצטרף ל-task הקיים, כמו ביצירה.
- **סיסמה שנקבעה באתר אחד ונדחתה באחר:** לכל אתר הסיסמה שלו (P14) ⇐ `requires_manual_intervention`, והאתר מופיע
  ב-`not_rolled_back`. אין עיצוב שמונע את זה בלי הסיסמה הישנה.

**הנעילה:** שם ה-DB וכל שם יוזר של העץ ושל `users`, בכל קלאסטר של הבקשה.

## 4. התוצאה

- **הצלחה:** `database` בצורה של היצירה (`single_site` או `active_active`), שנבנה מ-`read-database`,
  `read-permissions` (ו-`read-crdb`), לפי הסדר של `users`. `user_password` רק ליוזרים שהפקודה קבעה להם סיסמה:
  יוזר שנוסף, ויוזר שנשמר ונשלחה לו `password`. לשאר `null`.
- **איך נגמר כישלון:**

| נעצר ב | תוצאה |
|---|---|
| צעדים 1–5 | הכל מתבטל ⇐ `rolled_back`. ביטול שנכשל ⇐ `requires_manual_intervention` |
| צעד של 1–5 שהתוצאה שלו לא ידועה ולא נמצאה | `requires_manual_intervention`, שום דבר לא מתבטל, הנעילה נשארת. `database` הוא `null`, ו-`not_rolled_back` מונה כל שינוי שהסתיים, ואת האובייקט של הצעד הזה (ב-`update-acl`: ה-ACL) כמי שאולי השתנה, עם השגיאה של הצעד |
| הצעד הראשון של 6–7, שהקלאסטר או ה-cluster-client דחו | הכל מתבטל ⇐ `rolled_back` |
| הצעד הראשון של 6–7, שהקלאסטר או ה-cluster-client דחו, וביטול נכשל | `requires_manual_intervention`, כמו ביטול שנכשל בצעדים 1–5: `database` הוא `null`, ו-`not_rolled_back` מונה מה שלא בוטל |
| צעד מאוחר יותר ב-6–7, או תוצאה לא ידועה שהשליחה החוזרת לא פותרת | `requires_manual_intervention`, הנעילה נשארת. ב-DB כבר היוזרים, הכללים והזוגות החדשים |
| `delete-role` עונה `406 role_in_use` | כמו השורה הקודמת (מישהו נתן את ה-role ליוזר אחר אחרי הבדיקה) |

- **`not_rolled_back[]`:** כשרץ ביטול ואחד הביטולים נכשל (עצירה בצעדים 1–5, או בצעד הראשון של 6–7), או כשצעד של 1–5
  נעצר על תוצאה לא ידועה שלא נמצאה (בלי ביטול, הצעד עצמו מופיע כמי שאולי השתנה): כל אובייקט שהצעד
  שלו הסתיים ולא בוטל (כמו ביצירה): ACL, role ו-user שנוצרו, ACL שהכלל שלו שונה (ACL שכבר החזיק את הכלל לא מופיע),
  ו-`permissions`. בעצירה בחלק שאינו הפיך (צעד של 6–7 בלי שום ביטול): כל אובייקט שהצעד שלו לא הסתיים (כמו במחיקה):
  יוזר שהסיסמה שלו לא נקבעה, וכל user, role ו-ACL שלא הוסרו.
- **`database` אחרי עצירה בחלק שאינו הפיך** (צעד של 6–7, ושום צעד לא בוטל): העץ שנקרא ב-`read-permissions`
  (וב-`read-crdb`), עם `user_password` רק לסיסמאות שנקבעו. אחרי ביטול, גם ביטול שנכשל, ואחרי תוצאה לא ידועה בצעדים 1–5, `database` הוא `null`. שירות הביניים שומר אותו ושולח אותו כעץ של הבקשה הבאה, כי העץ הישן כבר לא מה שבקלאסטר ובדיקת
  העץ הייתה דוחה אותו. אובייקטים של יוזר שהוסר ולא נמחקו כבר לא מחוברים ל-DB, ולכן אף בקשה לא תראה אותם:
  `not_rolled_back` היא הרשימה של המפעיל.

## 5. מה לא מטופל

- הסיסמה של יוזר שנשמר לא נבדקת בהתחברות: 5 כניסות שגויות ל-REST נועלות את היוזר.
- קריאה של המצב ובדיקת סטייה (route קריאה): בהמשך, על בסיס `PermissionReader`.
- הוספה והסרה של אתר: `planned.md`.
