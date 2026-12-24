# מטריקות

השירות שולח מטריקות ב-OTLP כש-`telemetry.export_enabled` דלוק, כל `telemetry.metrics_export_interval` (ברירת מחדל: דקה).
ב-Helm זה קורה דרך ה-collector, שכותב אותן ל-Elasticsearch.

## 1. המטריקות של השירות

| מטריקה | סוג | מה היא סופרת | תוויות |
|---|---|---|---|
| `res.operation.ended` | מונה | פעולות שהסתיימו | `operation`, `status`, `error_code` |
| `res.operation.duration` | היסטוגרמה, שניות | כמה זמן רצה פעולה | `operation`, `status` |
| `res.operation.running` | ערך נוכחי | פעולות שרצות עכשיו | `operation` |
| `res.operation.queue.duration` | היסטוגרמה, שניות | כמה זמן פעולה שהתקבלה חיכתה ל-worker פנוי | `operation` |
| `res.operation.never_run` | מונה | פעולות שהתקבלו ונדחו כי השירות היה בכיבוי | |
| `res.operation.abandoned` | מונה | פעולות שנשארו מ-pod שנפל, לפי הסטטוס שבו נסגרו | `status` |
| `res.request.refused` | מונה | בקשות שנענו מיד בשגיאה (4xx או 5xx) | `route`, `error_code` |
| `res.step.duration` | היסטוגרמה, שניות | כמה זמן לקח צעד, כולל הניסיונות החוזרים | `step`, `outcome` |
| `res.step.failed_attempts` | מונה | ניסיונות של צעדים שנכשלו | `step`, `category`, `error_code`, `cluster_error_code` |
| `res.step.compensations` | מונה | צעדים שבוטלו, וצעדים שהביטול שלהם נכשל | `step`, `result` |
| `res.lock.wait.duration` | היסטוגרמה, שניות | כמה זמן פעולה חיכתה לנעילות של ה-DB | `result` |
| `res.cluster.request.duration` | היסטוגרמה, שניות | כמה זמן לקחה בקשה אחת לקלאסטר, דרך ה-cluster-client | `cluster`, `method`, `route`, `result`, `error_code`, `cluster_error_code` |

בנוסף, ספריות ה-OpenTelemetry שולחות מטריקות HTTP כלליות: בקשות שהשירות קיבל ובקשות ששלח.
במטריקות של הבקשות שהתקבלו נשארות רק התוויות `http.method`, `http.scheme`, `http.status_code` ו-`http.target` (התבנית של הנתיב),
כי את ה-`Host` קובע מי ששולח את הבקשה.

- `operation` הוא אחד מהשמות ב-`OperationName`, ו-`status` הוא הסטטוס שהמתאם מקבל.
- `route` הוא התבנית של הנתיב, עם `{uid}` או `{trace_id}` במקום הערך. נתיב שלא קיים בשירות נספר כ-`unknown`.
- `cluster` הוא ה-FQDN מכתובת ה-API.
- `step` הוא שם הצעד בקוד. צעד שמשותף לכמה סוגי אובייקטים כולל גם את הסוג: `CreateResourceStep/database`,
  `DeleteResourceStep/user`.
- `result` של בקשה לקלאסטר: `answered` (הצליחה), `refused` (הקלאסטר סירב, למשל 404 או 409), `cluster_failed`
  (הקלאסטר ענה 5xx) או `no_answer` (לא הגיעה תשובה שאפשר להשתמש בה: רשת, cluster-client או סכמה). `error_code` אומר איזו מהן.
- תווית בלי ערך (למשל `error_code` של פעולה שהצליחה) היא טקסט ריק.
- **שמות של DBs ומשתמשים, `trace_id`, `uid` וסיסמאות לא נכנסים לתוויות.** כל ערך חדש של תווית הוא סדרה נוספת ב-Elastic. את הפעולה הבודדת מוצאים בלוג.

## 2. על מה כדאי לשים התראה

| מצב | תנאי |
|---|---|
| צריך טיפול ידני | `res.operation.ended` או `res.operation.abandoned` עם `status: requires_manual_intervention` |
| ביטול נכשל | `res.step.compensations` עם `result: failed` |
| קלאסטר עסוק | `res.cluster.request.duration` עם `cluster_error_code` שהוא `busy`, `db_busy` או `wrong_cluster_state_id`, לפי `cluster` |
| קלאסטר או cluster-client לא זמינים | `res.cluster.request.duration` עם `result` שהוא `cluster_failed` או `no_answer`, לפי `cluster` |
| חסרים workers | `res.operation.queue.duration` עולה |
| ניסיונות כניסה בלי סיסמה נכונה | `res.request.refused` עם `error_code: unauthenticated` |

## 3. הפורמט ש-Elasticsearch שומר

- מונים והיסטוגרמות נשלחים כ-delta: כל שליחה מכילה רק את מה שקרה מאז הקודמת. ה-exporter של Elasticsearch ב-collector זורק היסטוגרמות מצטברות (cumulative), שהן ברירת המחדל של OpenTelemetry. לכן ספירה לתקופה היא **סכום** של הערכים.
- `res.operation.running` נשלח כערך הנוכחי. מסכמים אותו בין ה-pods, לא לאורך זמן.
- לכל pod יש `service.instance.id` משלו, שנוצר בעלייה, כדי ששני pods לא יכתבו זה על זה.

המטריקות נשמרות ב-data stream בשם `metrics-redis_enterprise_services.otel-default`, בשדות `metrics.<שם המטריקה>` ו-`attributes.<תווית>`.
למשל, פעולות שדורשות טיפול ידני בחמש הדקות האחרונות (ES|QL):

```
FROM metrics-redis_enterprise_services.otel-default
| WHERE @timestamp > NOW() - 5 minutes AND attributes.status == "requires_manual_intervention"
| STATS ended = SUM(metrics.res.operation.ended) BY attributes.operation
```

נבדק ב-Elasticsearch 9.2.3 עם ה-collector של ה-chart (2026-12): מספר הפעולות, הסטטוסים ומספר הצעדים זהים ללוג של השירות.
