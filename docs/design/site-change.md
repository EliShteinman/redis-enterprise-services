# הוספה והסרה של אתר ב-Active-Active

מוסיף קלאסטר ל-CRDB קיים, או מסיר ממנו קלאסטר. החוזה: `docs/contracts/service-api.md`, סעיף 3ד. המסלול
(`CommandStarter`, `CommandExecution`) משותף עם שאר הפקודות, ורק ה-kind שונה: `CrdbSiteAddition` ו-`CrdbSiteRemoval`
(`site_change/`).

העובדות על הקלאסטר נבדקו במעבדה (2026-12-03, שני קלאסטרים 8.2.0-25). התרחיש הוא
`re-map/tools/run_site_change.py` במאגר המעבדה, וההקלטות ב-`docs/reference/route-recordings-site-change/`.

## 1. מה Redis עושה

- **הקריאה:** `POST /v1/crdbs/{guid}/updates` נשלחת לחבר ב-CRDB. התשובה היא task, שהשירות עוקב אחריו כמו בשאר פעולות
  ה-CRDB (`CrdbTasks`). זו הדרך היחידה להוסיף או להסיר instance.
- **הוספה:**
  - הגוף: `{"add_instances": [{"cluster": {"url", "name", "credentials"}, "compression"}]}`. ה-`compression` הוא זה
    של ה-instance באתר המתאם, כפי שה-CRDB מחזיר אותו. הוא נשמר לכל instance, ואין ערך ברמת ה-CRDB. נבדק במעבדה
    (`route-recordings-site-change/compression/`): CRDB עם compression 6, ואתר שנוסף בלי `compression` קיבל 3,
    ברירת המחדל של Redis, ולא את ה-6 של האתר הקיים. `compression` מפורש מתקבל, גם ערך ששונה מהאתרים האחרים.
  - ה-CRDB עצמו פותח את ה-DB המקומי בקלאסטר החדש. ה-DB כבר `active` כשה-task מסתיים, אחרי כ-8 שניות.
  - ל-instance החדש אין `roles_permissions`.
  - Redis נותן ל-instance את ה-id הפנוי הראשון, ויכול לתת שוב id שהתפנה.
- **הסרה:**
  - הגוף: `{"remove_instances": {"instances": [<id>]}}`. זה אובייקט, ולא רשימה כמו בתיעוד (ממצא 63).
  - ה-DB המקומי באתר המוסר נמחק, וה-CRDB שם מחזיר `404`.
  - ה-user, ה-role וה-ACL נשארים באתר המוסר, וה-`resources` של ה-role מתרוקן.
  - הסרה של האתר הראשון עובדת כששולחים אותה לחבר אחר.
- **מה העיצוב נמנע ממנו:**
  - **הסרה של כל ה-instances** מוחקת את ה-CRDB ואת המידע, בלי אישור (ממצא 64). לכן אתר אחרון לא מוסר, וזו מחיקה.
  - **הסרה רגילה כשהאתר המוסר לא עונה** נועלת את ה-CRDB עד שהוא חוזר (קטלוג 16). לכן בדיקת העץ קוראת כל אתר לפני
    שמשהו משתנה.
  - **הוספה כשבקלאסטר החדש יש DB באותו שם** יוצרת שני DBs עם אותו שם (ממצא 75). לכן השם נבדק.
  - **`dry_run`** מחזיק את הנעילה של ה-CRDB (ממצא 66), ולכן לא משתמשים בו.
  - **`force_remove` ו-`purge`** לא בשימוש.

## 2. הבקשה

- **`crdb`:** אותו עץ של המחיקה ושל עדכון ההרשאות (`CrdbTree`), מהתוצאה האחרונה.
  - העץ נותן את האתרים הקיימים, ה-`instance_id` וה-`db_uid` של כל אחד, וההרשאות שלו.
  - האתר הראשון בעץ שולח את הוספת ה-instance. בהסרה שולח האתר הראשון שנשאר.
- **`cluster`:** ה-FQDN של הקלאסטר שמוסיפים או מסירים. השירות מוצא את ה-URL ואת פרטי הגישה בקובץ הקלאסטרים.
- **`users` (רק בהוספה):** היוזרים של האתר החדש, `{name, acl_rule, password}`. כולם חדשים באתר, ולכן `password`
  חובה לכל אחד. ההשוואה ליוזרים של האתרים הקיימים לא נבדקת: זו החלטה של שירות הביניים.

נדחה מיד (`422`):

| בדיקה | קוד |
|---|---|
| הגוף לא עומד בחוזה; יוזר פעמיים; יוזר בלי `password`; סיסמה או `acl_rule` מחוץ לכללים | `validation_error` |
| הסרה: `cluster` אינו אתר בעץ, או שהוא האתר היחיד בעץ | `validation_error` |
| שם של יוזר, או שם ה-ACL או ה-role שנבנה ממנו, לא עומד בכללי השמות | `invalid_name` |
| FQDN שלא בקונפיג (בעץ או ב-`cluster`) | `no_matching_cluster` |
| שני אתרים לאותו קלאסטר; הוספה של קלאסטר שכבר אתר בעץ | `duplicate_sites` |
| הוספה: הקלאסטר החדש ברשת אחרת מהאתרים הקיימים | `mixed_networks` |
| הוספה: לקלאסטר החדש סיסמה אחרת ל-`default_user` מאשר לאתרים הקיימים (`500`, טעות בקונפיג) | `configuration_error` |

## 3. הבדיקה תחת הנעילה

- **בדיקת העץ המלאה** (`ensure_the_whole_tree`), כמו בעדכון ההרשאות, כשכל היוזרים של העץ נשמרים. היא קוראת כל אתר.
  אתר שלא עונה, או עץ שלא תואם, מסיימים את הפעולה ב-`rejected`, ושום דבר לא משתנה.
- **הוספה, שמות פנויים בקלאסטר החדש:** שם ה-DB (גם כשם של CRDB), ושם ה-user, ה-ACL וה-role של כל יוזר ⇐ `name_taken`.
  זה תופס גם שאריות של אתר שהוסר מחוץ לשירות.

**הנעילה:** שם ה-DB וכל שם יוזר של העץ ושל `users`, בכל קלאסטר של הבקשה, כולל הקלאסטר החדש או המוסר.

## 4. הצעדים

**הוספה.** כל הצעדים הפיכים, ואין pivot:

| # | מפתח | סוג | צעד |
|---|---|---|---|
| 1 | `add-instance` | `COMPENSATABLE` | `AddCrdbInstanceStep` באתר הראשון: `add_instances`, task id קבוע, מחכה ל-task, ושומר את ה-instance id לפי ה-URL של הקלאסטר. הביטול: הסרה רגילה של ה-instance שנמצא כרגע לפי ה-URL |
| 2 | `<fqdn>/local-database` | `COMPENSATABLE` | `FindLocalCrdbInstanceStep` באתר החדש, כמו ביצירה: ה-`instance_id` וה-`db_uid` המקומי |
| 3 | `<fqdn>/acl/<u>`, `<fqdn>/role/<u>`, `<fqdn>/user/<u>` | `COMPENSATABLE` | צעדי היצירה (`CreationSteps.user_steps`), עם ה-`db_uid` מצעד 2 |
| 4 | `permissions` | `COMPENSATABLE` | `UpdateCrdbInstancesStep` באתר הראשון: `roles_permissions` רק ל-instance החדש |
| 5 | `<fqdn>/read-database`, `<fqdn>/read-permissions` | `COMPENSATABLE` | לכל אתר. באתר החדש מצפים לזוגות ולכללים שנקבעו. באתר קיים מצפים לזוגות של העץ, והכלל לא נבדק כי הוא לא בעץ |
| 6 | `read-crdb` | `COMPENSATABLE` | `ReadCrdbStep` בלי ציפיות |

**הסרה.** הקריאות קודם, ואז נקודת האל-חזור:

| # | מפתח | סוג | צעד |
|---|---|---|---|
| 1 | `<fqdn>/read-database`, `<fqdn>/read-permissions` | `COMPENSATABLE` | לכל אתר שנשאר, כמו האתרים הקיימים בהוספה |
| 2 | `read-crdb` | `COMPENSATABLE` | `ReadCrdbStep` בלי ציפיות |
| 3 | `remove-instance` | `PIVOT` | `RemoveCrdbInstanceStep` באתר הראשון שנשאר: `remove_instances`, task id קבוע, מחכה ל-task, ובודק שה-DB המקומי באתר המוסר נמחק |
| 4 | `<fqdn>/delete-user/<u>`, `<fqdn>/delete-role/<u>`, `<fqdn>/delete-acl/<u>` | `RETRIABLE` | צעדי המחיקה, לכל יוזר של האתר המוסר |

- **הקריאות לפני ההסרה:** ההסרה לא משנה את האתרים שנשארים ואת ה-instance ids שלהם. לכן קריאה שנכשלת נגמרת לפני
  שמשהו השתנה, ולא בטיפול ידני.
- **`add-instance` אחרי תשובה שאבדה:** מה שמכריע הוא ה-instance של הקלאסטר, לפי ה-URL: הוא ב-CRDB ⇐ הצעד גמור; הוא
  לא שם ⇐ הצעד לא רץ. אותו task id מצטרף ל-task רק כל עוד הוא רץ (`406 job_exists`). אחרי שהסתיים, אותו id פותח
  task חדש (ממצא 80).
- **`add-instance` שה-task שלו נכשל:** אם הקלאסטר בכל זאת נכנס ל-CRDB, הצעד שומר את ה-instance לפני שהוא מדווח על
  הכישלון, כדי שהביטול יסיר אותו. בלי זה הפעולה הייתה `rolled_back` עם חבר עודף ב-CRDB.
- **`remove-instance` אחרי תשובה שאבדה:** ה-instance כבר לא ב-CRDB ⇐ הצעד גמור.

## 5. התוצאה

- **הוספה הצליחה:** `database` בצורה של עדכון ההרשאות ב-AA, עם כל האתרים כולל החדש, שנקרא מהקלאסטרים.
  `user_password` רק ליוזרים של האתר החדש.
- **הסרה הצליחה:**
  - `database`: העץ של האתרים שנשארו. ה-`read-crdb` נקרא לפני ההסרה, ולכן ה-instance של האתר המוסר מסונן ממנו.
  - `deleted[]`: ה-DB המקומי באתר המוסר, וה-user, ה-role וה-ACL של כל יוזר שלו.
- **כישלון בהוספה:** הכל מתבטל ⇐ `rolled_back`, כולל הסרה של ה-instance. ביטול שנכשל ⇐ `requires_manual_intervention`,
  ו-`not_rolled_back` מונה את מה שנשאר, כמו ביצירה.
- **כישלון בהסרה:**
  - **לפני צעד 3:** שום דבר לא השתנה ⇐ `rolled_back`.
  - **צעד 3 נכשל, ה-instance עדיין חבר וה-DB המקומי שלו קיים:** שום דבר לא השתנה ⇐ `rolled_back`.
  - **כל כישלון אחר בצעד 3 או אחריו:** `requires_manual_intervention`, הנעילה נשארת, ו-`not_rolled_back` מונה את מה
    שלא נמחק, כמו במחיקה.

## 6. מה לא מטופל

- **אתר שלא עונה:** הסרה של אתר כזה (`force_remove` ואחריו `purge`) לא נתמכת. בדיקת העץ דוחה את הבקשה לפני שמשהו
  משתנה.
- **ביטול של הוספה כשהקלאסטר החדש הפסיק לענות:** ההסרה הרגילה נתקעת ב-`started` ונועלת את ה-CRDB (קטלוג 16). התוצאה
  `requires_manual_intervention`. השחרור: להחזיר את הקלאסטר, או להסיר אותו ב-`force_remove` ואז `purge`, לפי
  קטלוג 16.
- **הגדרות לכל instance (`db_config`) באתר החדש:** האתר מקבל את `default_db_config` של ה-CRDB.
