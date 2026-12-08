# מחיקה: DB באתר אחד ו-Active-Active

המחיקה מוחקת בדיוק את מה שהיצירה יצרה: ה-DB (או ה-CRDB), ובכל אתר את היוזרים, ה-roles וה-ACLs שלו. החוזה:
`docs/contracts/service-api.md`, סעיף 3ב. המסלול (`CommandStarter`, `CommandExecution`, `OutcomeTranslator`) משותף עם
היצירה (`creation.md`), ורק ה-kind שונה: `SingleSiteDeletion` ו-`ActiveActiveDeletion` (`deletion/`).

## 1. הבקשה: עץ הזהויות

הבקשה מביאה את מה שהתוצאה האחרונה (של היצירה או של עדכון הרשאות, `permissions-update.md`) החזירה, ולא יותר: הקלאסטר לפי ה-FQDN (השדה `cluster` של התוצאה), ה-uid והשם של
ה-DB, ולכל יוזר את ה-uid והשם של ה-user וה-role ואת ה-uid של ה-ACL. ב-AA: ה-guid והשם של ה-CRDB, ולכל אתר את
הקלאסטר, ה-`instance_id`, ה-`db_uid` וההרשאות שלו. האתר הראשון ברשימה שולח את מחיקת ה-CRDB.

- התוכנית נבנית מהבקשה בלבד, בלי קריאות, ולכן המנוע לא משתנה.
- שם ה-ACL לא נשלח: הוא נגזר משם ה-DB ושם היוזר (`user_resources.acl_name_template`).
- FQDN שלא בקונפיג ⇐ `422 no_matching_cluster` מיד.
- יוזר ששמו מופיע פעמיים באותו DB, או באותו אתר ב-AA ⇐ `422 validation_error` מיד, על `body.database.permissions`
  (ב-AA `body.crdb.sites.<n>.permissions`). אותו שם יוזר בשני אתרים תקין.
- ב-AA, שני אתרים שה-FQDN שלהם מוביל לאותו קלאסטר (אותו `api_url`) ⇐ `422 duplicate_sites` מיד.
- בדיקות מקומיות אחרות אין: את העץ יצר השירות עצמו.

## 2. בדיקת העץ: לפני שמשהו משתנה

`check_before_start` רץ תחת הנעילה, לפני שה-record נוצר. כל הבדל בין הבקשה לקלאסטר ⇐ `rejected`, הנעילה משתחררת
ושום דבר לא השתנה. השירות לא מסביר הבדל, לא מדלג עליו ולא מתקן אותו.
ההודעה אומרת כמה אובייקטים נמצאו, ו-`error.resources[]` מונה אותם (קלאסטר, סוג, uid, שם).

`DatabaseTreeCheck` (`planning/tree_check/`), בכל קלאסטר:

| קריאה | בדיקה | קוד |
|---|---|---|
| `GET /v1/bdbs/{db_uid}` | קיים; אותו שם; באתר אחד `crdt` לא `true`, ב-AA `crdt_guid` הוא ה-guid של הבקשה | `resource_missing`, `resource_mismatch` |
| אותו גוף, `roles_permissions` | כל זוג (role, ACL) של הבקשה קיים בו, וכל זוג בו הוא של הבקשה | `resource_mismatch`, `foreign_resources` |
| `GET /v1/bdbs?fields=uid,name,roles_permissions` | אין DB אחר שמחזיק role או ACL שלנו (מחיקת ה-ACL הייתה מורידה לו הרשאה בשקט) | `foreign_resources` |
| `GET /v1/roles/{uid}` | קיים; אותו שם; `resources` מכוון ל-DB הזה בלבד (גם `resources` ריק, role שה-DB שלו נמחק, הוא הבדל) | `resource_missing`, `resource_mismatch`, `foreign_resources` |
| `GET /v1/redis_acls/{uid}` | קיים; השם הוא השם הנגזר | `resource_missing`, `resource_mismatch` |
| `GET /v1/users` | כל יוזר של הבקשה ברשימה, עם אותו שם ו-`role_uids` שהוא בדיוק ה-role שלו; אין יוזר אחר עם role שלנו | `resource_missing`, `resource_mismatch`, `foreign_resources` |

- uid של role ו-uid של ACL הם מרחבים נפרדים, ולכן הם נבדקים בנפרד.
- **`roles_permissions` שאי אפשר לקרוא** (לא רשימה, או פריט בלי `role_uid` ו-`redis_acl_uid` מספריים), ב-DB שלנו או
  ב-DB אחר ⇐ `cluster_unavailable`, `rejected`, עם הקלאסטר שממנו הגיעה התשובה: הבדיקה לא יכולה להוכיח שאף אחד אחר לא
  משתמש ב-role או ב-ACL שלנו. שדה שחסר נחשב רשימה ריקה.
- **אובייקט של הבקשה שעונה `404`, או יוזר שלא ברשימה** ⇐ `resource_missing`, ו-`error.resources[]` מונה כל אובייקט
  שחסר. בקשה למחוק משהו שכבר לא קיים היא שגיאה, לא הצלחה.
- uid שעונה עם שם אחר הוא `resource_mismatch`.

`CrdbTreeCheck` (`planning/tree_check/`) ב-AA, נוסף על הבדיקה לכל אתר:

| קריאה | בדיקה | קוד |
|---|---|---|
| `GET /v1/crdbs/{guid}` בכל אתר | אותו שם | `resource_mismatch` |
| אותו גוף, `instances` | האתרים וה-instance ids הם בדיוק אלה של הבקשה | `crdb_members_mismatch` |
| אותו גוף | ה-`db_uid` של ה-instance המקומי הוא של הבקשה | `resource_mismatch` |
| אותו גוף, `instances[].db_config.roles_permissions` של ה-instance המקומי | שווה בדיוק לזוגות (role, ACL) של עץ האתר | `resource_mismatch` |
| `GET /v1/bdbs/{db_uid}` בכל אתר | ה-DB המקומי קיים כל עוד ה-CRDB קיים | `local_database_missing` |

- **`local_database_missing`** דוחה, כי מחיקת CRDB אחרי שה-DB המקומי שלו נמחק ישירות נתקעת ונועלת את ה-CRDB בכל
  הקלאסטרים. cancel לא עוזר.
- **כל האתרים חייבים לענות:** אתר שלא עונה ⇐ `cluster_unavailable`, וקלאסטר שדוחה קריאה ⇐ `cluster_request_failed`.
  בשני המקרים `rejected`, ושום דבר לא נשלח. מחיקת CRDB שנשלחת
  כשאתר מנותק נשארת `started` עד שהרשת חוזרת.
- **CRDB שכבר לא קיים באף אתר** ⇐ `resource_missing`, עם ה-CRDB (ה-`crdb_guid` שלו, באתר הראשון). שאר העץ נבדק
  בכל זאת: DB מקומי שחסר נוסף לאותה רשימה, ו-DB מקומי שעדיין עונה ב-uid שלו ⇐ `resource_mismatch`. CRDB שחסר רק
  בחלק מהאתרים ⇐ `crdb_members_mismatch`.
- **הסדר:** `resource_missing`, `resource_mismatch`, `crdb_members_mismatch`, `local_database_missing`, ואז
  `foreign_resources`. רק הקוד הראשון חוזר, עם האובייקטים שלו.
- **מרוץ:** בין הבדיקה למחיקה רק שינוי ידני יכול להיכנס. הנעילה עוצרת את השירות עצמו. זה מחוץ להיקף.

## 3. הצעדים

| # | מפתח | סוג | קריאה | כבר נמחק |
|---|---|---|---|---|
| 1 | `delete-database` (באתר אחד) | `PIVOT` | `DELETE /v1/bdbs/{uid}`, ואז `GET` עד `404` (`database.wait`) | `404` |
| 1 | `delete-crdb` (ב-AA) | `PIVOT` | באתר הראשון: `GET /v1/crdbs/{guid}`, ורק אם קיים `DELETE` עם `X-Task-ID` קבוע, והמתנה ל-task (`crdb.task.wait`) | `404` ב-`GET` או ב-`DELETE` |
| לכל יוזר | `delete-user/<user>`, `delete-role/<user>`, `delete-acl/<user>` (ב-AA עם הקידומת `<fqdn>/`) | `RETRIABLE` | `DELETE` לפי uid, והמתנה ל-action | `404` |

- **קודם ה-DB, ואז הילדים.** מחיקת ה-DB או ה-CRDB לא נוגעת ביוזרים, ב-roles וב-ACLs. role שה-DB שלו נמחק נשאר עם
  `resources` ריק, והיוזר שלו לא רואה כלום. לכן מה שנשאר אחרי ה-pivot לא נותן גישה לשום דבר.
- **DB שכבר נמחק:** `DELETE` חוזר על DB שנמצא ב-`delete-pending` עונה `409 db_busy`. הצעד קורא את ה-DB, ואם הוא
  ב-`delete-pending` (`DATABASE_DELETING_STATUS` ו-`DATABASE_BUSY_ERROR_CODE` ב-`consts/databases.py`) הוא מצטרף ומחכה במקום להיכשל.
- **CRDB שכבר נמחק** עונה ל-`DELETE` ב-`200` ו-task שנכשל אחר כך (`not_found`), ולא ב-`404`. לכן `GET` לפני השליחה,
  ובדיקה חוזרת אחרי task שנכשל: CRDB שכבר לא קיים ⇐ המחיקה הצליחה עכשיו (`already_gone: false`, כי ה-`GET` לפני
  השליחה מצא אותו). task שנכשל על CRDB שעוד קיים, או שאי אפשר לקרוא אותו שוב ⇐ הצעד קורא את
  ה-DB המקומי בכל אתר. כולם ענו וקיימים ⇐ כישלון ודאי, `rolled_back`, שום דבר לא השתנה. אחד מהם חסר, או לא
  נקרא ⇐ ייתכן שה-CRDB נמחק בחלקו, `requires_manual_intervention`.
- **אחרי מחיקה שהסתיימה, או כשתוצאה לא ידועה מראה שה-CRDB נמחק,** הצעד בודק שה-DB המקומי נעלם בכל אתר. DB מקומי
  שעדיין קיים, או שלא נקרא ⇐ `requires_manual_intervention`. הצעד שומר קודם את התוצאה שלו (ה-CRDB נמחק), עם
  ה-DBs המקומיים שלא נראו נמחקים, ורק אז עוצר.
- **האם ה-CRDB קיים**, בצעד ובביטול של היצירה, נקבע לפי `GET` ותשובה שאינה `404`, בלי לקרוא את הגוף, כדי שגוף חלקי
  (CRDB שנוצר בחלקו) לא יעצור את ביטול היצירה. בדיקת העץ כן קוראת את הגוף, ולכן CRDB שאי אפשר לקרוא נדחה
  (`cluster_unavailable`) ולא נמחק ב-route הזה.
- `CrdbDeletion` (`crdbs/`) הוא החלק המשותף: מחיקת ה-CRDB באתר המתאם. גם הביטול של יצירת CRDB משתמש בו, אבל רק
  בחלק הזה: הביטול לא בודק את ה-DBs המקומיים.
- **תוצאה לא ידועה:** כל צעד מוצא את התוצאה שלו לפי uid (`GET` ⇐ `404` = נמחק). ב-CRDB לפי ה-guid באתר המתאם,
  ואז ה-DBs המקומיים כמו אחרי מחיקה שהסתיימה. CRDB שעוד קיים ⇐ שליחה חוזרת עם אותו task id, שמצטרפת ל-task הקיים
  (`job_exists`).
- **קריאת task שנדחית אחרי השליחה** (`401`, `403`, `404`), או שאף קריאה שלו לא הצליחה לאורך כל ההמתנה ⇐ תוצאה לא
  ידועה, כמו ביצירה (`creation.md`): הצעד בודק לפי ה-guid אם ה-CRDB נמחק. שגיאה זמנית אחת ⇐ קוראים שוב.
- **הנעילה:** אותם מפתחות של היצירה, שם ה-DB ושמות היוזרים בכל קלאסטר של הבקשה. לא כל הקלאסטר.

## 4. התוצאה

- **הצלחה:** `deleted[]`, כל אובייקט עם הקלאסטר, הסוג, ה-uid, השם ו-`already_gone`. ב-AA ה-CRDB ראשון, עם
  `crdb_guid` ו-`uid: null`, באתר ששלח את המחיקה. בדיקת העץ כבר מצאה כל אובייקט, ולכן `already_gone` מופיע בשני
  מקרים: מישהו מחק את האובייקט ידנית בין הבדיקה לצעד, או ניסיון חוזר של הצעד עצמו (תשובה שאבדה, או שגיאה זמנית
  באמצע ההמתנה) מצא כבר נמחק את מה שהמחיקה הזו מחקה. התוצאה זהה: הוא לא בקלאסטר.
- **ב-AA, ה-DBs המקומיים:** אחרי ה-CRDB מופיע פריט `database` לכל אתר, עם ה-`db_uid` של הבקשה ואותו
  `already_gone` של ה-CRDB, כי מחיקת ה-CRDB מוחקת אותם. כך כל אובייקט שהבקשה מציינת חוזר בתשובה. כל עוד מחיקת
  ה-CRDB לא הסתיימה, הם מופיעים גם ב-`not_rolled_back[]`. חוץ ממקרה אחד: ה-CRDB נמחק, אבל DB מקומי עדיין קיים או
  לא נקרא. אז אין פריט CRDB, ומופיעים רק ה-DBs המקומיים האלה, כל אחד עם השגיאה של הצעד.
- **`requires_manual_intervention`:** `not_rolled_back[]` מונה כל אובייקט שהצעד שלו לא הסתיים, כולל ה-CRDB אם
  המחיקה שלו לא הסתיימה. CRDB שנמחק כשנשאר DB מקומי קיים או לא קריא: רק ה-DBs המקומיים האלה, בלי ה-CRDB. אחרי קריסה שהסריקה זיהתה הוא לא מופיע, כמו ביצירה. הנעילה נשארת עד טיפול ידני, כמו ביצירה. כלי לשחרור יגיע בהמשך.
- **מחיקה שנעצרה:** בקשה חדשה (trace חדש) עם אותו עץ נדחית ב-`resource_missing` על מה שכבר נמחק, כי הבקשה כבר
  לא מתארת את הקלאסטר. ההשלמה ידנית.

## 5. מה לא מטופל

- אובייקט שנוסף ידנית ל-DB (יוזר, role או ACL שלא מהיצירה) ⇐ `foreign_resources`, והמחיקה נדחית. אין ניקוי שלו.
- הוספה והסרה של אתר, ומחיקה של CRDB כשאתר מנותק לגמרי: שלב ב (`planned.md`).
