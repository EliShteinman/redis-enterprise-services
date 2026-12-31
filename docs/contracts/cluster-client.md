# חוזה: השירות שלנו ⇐ cluster-client

מה redis-enterprise-services מצפה לקבל מ-cluster-client: שירות שיושב ברשת של הקלאסטרים, מקבל מאיתנו
בקשה אחת לכל קריאה ל-REST API של קלאסטר, ומעביר אותה. ההתאמה של cluster-client לחוזה באחריות הבעלים שלו.

שמות ה-headers, קודי השגיאה וה-content-type הם החוזה עם ה-cluster-client, ולכן הם קבועים בקוד (`consts/cluster_client.py`), ולא בקונפיג.

---

## 1. רשת וחומת אש

כל קריאה של השירות יוצאת לכתובת אחת קבועה: NGINX (`cluster_client.url`). ה-NGINX בוחר לפי header הרשת את ה-IP והפורט, מוסיף
header של סיסמת ה-DataPower של אותה רשת, ו-header של Host עם כתובת ה-OpenShift בצד השני. ברשתות האחרות הקריאה עוברת
דרך ה-DataPower ל-cluster-client; ברשת של השירות ה-NGINX פונה ישירות ל-cluster-client.

| # | דרישה |
|---|---|
| C0a | כל בקשה נשלחת ל-`cluster_client.url` (ה-NGINX), עם שם הרשת של הקלאסטר ב-header `x-network`. הרשתות הן הרמה השנייה בעץ של `helm/files/clusters.yaml`, והשם נשלח כמו שהוא |
| C0b | את האימות מול ה-DataPower ואת ה-`authorization` של הגישה ל-cluster-client מוסיף הפרוקסי (ה-NGINX). השירות לא שולח פרטי גישה לחומת האש או ל-cluster-client |
| C0d | חומת האש לא מחזירה תשובה משלה כשהיא דוחה בקשה: הבקשה פשוט נכשלת. הסיבה בלוגים של חומת האש |
| C0e | אם הכתובת ב-HTTPS, התעודה נבדקת בבדיקה הרגילה. שגיאת TLS יכולה לקרות גם אחרי שהבקשה נשלחה (חומת האש מפענחת ומצפינה מחדש) |
| C0f | כש-DataPower או cluster-client נכשלים או לא עונים בזמן, ה-NGINX עונה בעצמו (`502` או `504`, גוף שאינו JSON, בלי `x-edge-error`). זה צפוי: השירות מתייחס לתשובה כזו כתוצאה לא ידועה, ובודק לפני שהוא ממשיך |

**כישלון תקשורת:** השירות שלנו מבחין בין "לא נשלח" (החיבור ל-NGINX לא נפתח: חיבור שנדחה, DNS, timeout בהתחברות,
`cluster_client_unreachable`) לבין "נשלח ולא ענה" (שגיאת TLS, timeout בקריאה, חיבור שנסגר, `cluster_client_outcome_unknown`). הקוד נשמר בשגיאה
של הצעד ובלוג. "לא נשלח" הוא שגיאה זמנית: הבקשה לא יצאה מהשירות, ולכן הצעד מנסה שוב בלי לבדוק בקלאסטר. "נשלח ולא ענה"
הוא תוצאה לא ידועה.
בקשה שהספרייה דוחה עוד לפני השליחה (כתובת או header לא תקינים) היא באג אצלנו, ומטופלת כמו `invalid_request`: כישלון מיד,
בלי ניסיון חוזר.

---

## 2. הבקשה

```
POST <cluster_client.url>                                     (ה-NGINX)
x-network: <רשת>
x-edge-method: PUT
x-edge-url: https://<cluster>:9443/v1/bdbs/7
x-target-authorization: Basic <credentials>   (המשתמש המנהל של אותו קלאסטר, מ-helm/files/clusters.yaml)
traceparent: 00-<trace-id>-<span-id>-<flags>
x-target-content-type: application/json
x-target-cluster-state-id: 155          (אופציונלי)

<body, כמו שהוא>
```

| # | דרישה | למה |
|---|---|---|
| C0 | cluster-client קורא את `x-edge-method` ואת `x-edge-url` ולא מעביר אותם. כל header שמתחיל ב-`x-target-` מועבר לקלאסטר בלי התחילית (`x-target-authorization` ⇐ `authorization`), ושום header אחר לא מגיע לקלאסטר | ה-cluster-client לא יודע איזה header הוסיפו בדרך (NGINX, DataPower), ולכן מעביר רק את מה שסומן |
| C1 | ה-URL, כולל query string, מועבר לקלאסטר כמו שהוא | שליפות עם `fields` |
| C2 | ה-body מועבר כמו שהוא | |
| C3 | `traceparent` ממשיך לקלאסטר | מעקב מקצה לקצה. ה-trace הוא של הבקשה שהגיעה אלינו |
| C4 | `x-target-cluster-state-id` מועבר לקלאסטר כ-`cluster-state-id`, אם נשלח | עדכון מותנה של DB. היום: עדכון ההרשאות על ה-DB |
| C5 | `x-target-x-task-id` ו-`x-target-x-result-ttl` מועברים לקלאסטר כ-`x-task-id` ו-`x-result-ttl`, אם נשלחו | ב-Active-Active: מזהה task של CRDB שאנחנו קובעים, וזמן שמירת התוצאה. השירות שולח אותם בכל שינוי של CRDB |
| C15 | ה-timeout של cluster-client מול הקלאסטר קצר מה-timeout של ה-NGINX וה-DataPower, וזה קצר מה-timeout שלנו מולם (שלנו: 35 שניות לקריאה, `cluster_client.request_timeout`, ו-5 שניות להתחברות, `cluster_client.connect_timeout`) | cluster-client עונה ראשון, עם קוד משלו. אחרת ה-`504` של ה-NGINX מסתיר את הקוד של ה-cluster-client, וכל קריאה איטית הופכת לתוצאה לא ידועה. התחברות שלא מצליחה (חומת אש שזורקת בשקט) נכשלת מהר |
| C16 | תשובה של הקלאסטר שאינה JSON מוחזרת כ-`response_rejected` | השירות שלנו מתייחס לגוף שאינו JSON בלי `x-edge-error` כתוצאה לא ידועה |

---

## 3. תשובה מהקלאסטר

| # | דרישה | למה |
|---|---|---|
| C6 | ה-status, ה-headers וה-body של הקלאסטר מוחזרים בלי שינוי, גם בשגיאה (4xx/5xx). header של הקלאסטר שמתחיל ב-`x-edge-` לא מוחזר | ההחלטה אצלנו לפי ה-status ולפי `error_code` של הקלאסטר |
| C7 | `cluster-state-id` מוחזר כ-response header | נדרש לעדכון המותנה הבא |
| C8 | ה-schema של cluster-client מאפשר את כל התשובות שהשירות שלנו צריך | אחרת תשובה תקינה נחסמת. הרשימה בסעיף 5 |

---

## 4. שגיאה ש-cluster-client עצמו יצר

השירות שלנו צריך להבחין בין שגיאה של הקלאסטר לבין שגיאה של cluster-client. למשל, 502 יכול להגיע משניהם.

| # | דרישה |
|---|---|
| C9 | כל תשובה ש-cluster-client יצר בעצמו כוללת `x-edge-error` עם קוד. תשובה מהקלאסטר לעולם לא כוללת אותו |
| C10 | הקודים מבחינים בין מה שבוודאות לא הגיע לקלאסטר לבין מה שאולי בוצע בו |
| C11 | ב-`response_rejected` מוחזר גם ה-status המקורי של הקלאסטר, ב-`x-edge-target-status` |

| `x-edge-error` | מתי | הגיע לקלאסטר? | אצלנו | קוד ציבורי |
|---|---|---|---|---|
| `invalid_request` | חסר header או header לא תקין | לא | שגיאה שלנו (`cluster_client_rejected_request`). לא מנסים שוב | `internal_error` |
| `unauthorized` (`401`) | חסר או שגוי ה-`authorization` של הגישה ל-cluster-client, שהפרוקסי מוסיף (C0b) | לא | שגיאה בהגדרות הפרוקסי (`cluster_client_rejected_request`). לא מנסים שוב | `internal_error` |
| `connection_failed` | לא נפתח חיבור לקלאסטר | לא (לא סומכים על זה) | תוצאה לא ידועה: בדיקה בקלאסטר לפני שממשיכים (`cluster_client_connection_failed`) | `cluster_unavailable` |
| `response_rejected` | הקלאסטר ענה, והתשובה לא עמדה ב-schema | כן | 4xx ב-`x-edge-target-status` ⇐ כישלון ודאי, כי הקלאסטר סירב, וביטול. בלי status או 5xx ⇐ תוצאה לא ידועה (`cluster_client_rejected_response`) | `cluster_unavailable` |
| `timeout` | הקלאסטר לא ענה בזמן | לא ידוע | תוצאה לא ידועה (`cluster_client_timeout`). בהסרה בכוח של אתר, `timeout` ו-`connection_failed` הם הסימן שהאתר לא עונה | `cluster_unavailable` |
| כל קוד אחר (למשל `internal_error`) | | לא ידוע | תוצאה לא ידועה (`cluster_client_outcome_unknown`) | `cluster_unavailable` |

**הגוף של תשובת שגיאה:** השירות לא קורא אותו להחלטה ולא מעתיק אותו להודעה. ההודעה היא ה-status והקוד, למשל
`the cluster client answered 502 response_rejected (cluster status 200)`, והגוף המלא נרשם בלוג (WARNING) תחת ה-trace. כך
גם בתשובת שגיאה של הקלאסטר: ההודעה היא הבקשה (בלי query string), ה-status וה-`error_code`, והגוף בלוג (INFO).
תשובה בלי `x-edge-error` שהגוף שלה אינו JSON (למשל דף HTML של proxy) היא תוצאה לא ידועה, והגוף נרשם בלוג (WARNING).

**תוצאה לא ידועה:** הצעד בודק בקלאסטר אם הפעולה בוצעה, לפני שהוא ממשיך, מנסה שוב או עוצר להתערבות ידנית. הכללים:
`design/saga-engine-and-state.md` סעיף 5.

---

## 5. תשובות שה-schema חייב לאפשר (C8)

**בשימוש היום:**

| endpoint | שיטה | תשובה |
|---|---|---|
| `/v1/bdbs`, `/v1/bdbs/{uid}` | GET, POST, PUT, DELETE. ה-GET של הרשימה נשלח תמיד עם `?fields=uid,name,roles_permissions` (`DATABASE_API.list_fields` ב-`consts/resource_apis.py`); ה-GET של DB אחד נשלח בלי `fields` | bdb מלא. ברשימה: bdbs חלקיים, רק עם השדות שנשלחו ב-`fields` |
| `/v1/redis_acls[/{uid}]` | GET, POST, PUT, DELETE. PUT עם `{acl}` בלבד | ACL או רשימה. ב-PUT: ה-ACL עם `action_uid`. ב-DELETE: `{action_uid}` |
| `/v1/roles[/{uid}]` | GET, POST, DELETE | role או רשימה. ב-DELETE: `{action_uid}` |
| `/v1/users[/{uid}]` | GET, POST, PUT, DELETE. PUT עם `{password}` בלבד | user או רשימה. ב-PUT: היוזר עם `action_uid`. ב-DELETE: `{action_uid}` |
| `/v1/actions/{uid}` | GET | action |
| `/v1/bdbs/{uid}/upgrade` | POST, עם `{redis_version, preserve_roles}` | ה-DB המלא, עם `action_uid` |
| `/v1/crdbs/{guid}/updates`, `/v1/crdbs/{guid}/upgrade` | POST | task |
| `/v1/nodes` | GET | רשימת nodes, עם `supported_database_versions` |
| `/v1/crdbs`, `/v1/crdbs/{guid}` | GET, POST, PATCH, DELETE | CRDB, או `{"crdbs": [...]}`. ב-POST, PATCH ו-DELETE: task |
| `/v1/crdb_tasks/{id}` | GET | task, או `404` אחרי שהתוצאה פגה |
| כל endpoint | כל שיטה | גוף שגיאה של הקלאסטר: `{error_code, description}` |

**נדרש לתכונות המתוכננות:**

| endpoint | לשם מה |
|---|---|
| `/v1/bdbs` עם `dry_run`, `/v1/cluster/stats/last` | בחירת קלאסטר לפי מקום |
| PUT על `/v1/roles`, ו-`/v1/users/password` | עריכה |
| כל endpoint, כל תשובה | קריאה ישירה לקלאסטר |

---

## 6. סודות

| # | דרישה | למה |
|---|---|---|
| C12 | cluster-client לא רושם ללוג את `x-target-authorization` | |
| C13 | cluster-client לא רושם ללוג סודות מתוך גוף התשובה, גם ב-failure log | תשובות bdb ו-crdb כוללות `authentication_admin_pass` ו-`authentication_redis_pass` בטקסט גלוי. תשובת crdb כוללת גם `instances[].cluster.credentials.password` (בבדיקה ריק, אבל נמחק כמו סוד) |
| C14 | cluster-client לא רושם ללוג את גוף הבקשה של `POST /v1/bdbs`, `POST /v1/users`, `PUT /v1/users`, `PUT /v1/bdbs/{uid}`, `POST /v1/crdbs` ו-`PATCH /v1/crdbs/{guid}`, ובהמשך גם של `/v1/users/password` | הם כוללים סיסמאות. ב-`POST /v1/bdbs`: הסיסמה של `default_user` (`authentication_redis_pass`), וכך גם ב-`PUT /v1/bdbs/{uid}` וב-`PATCH /v1/crdbs/{guid}` כשמחליפים אותה. ב-`POST /v1/crdbs`: אותה סיסמה, ופרטי הגישה של admin לכל קלאסטר |

הדרישות חלות על כל רמות הלוג חוץ מ-DEBUG.
