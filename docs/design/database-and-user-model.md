# מודל ה-DB והיוזרים

אילו שדות של ה-DB ושל היוזרים השירות חושף, מאיפה כל ערך מגיע, ומה נשאר בחוץ. הטיפוסים והטווחים המדויקים בחוזה
(`contracts/service-api.md` סעיף 3).

**גרסת DB:** Redis 8.4. ה-modules מובנים בגרסה, ולכן `module_list` לא חלק מהמודל.

---

## 1. כללים

- **כל שדה במודל** חוץ מ-`name` ו-`memory_size` מקבל ברירת מחדל מהקונפיג, וה-UI יכול לדרוס אותה (`creation.md` סעיף 2).
  ל-DB ב-Active-Active יש סט מלא משלו. שדה שלא במודל לא מגיע מה-UI, והקלאסטר קובע אותו. הטיפוסים, ברירות המחדל
  והכללים: `contracts/service-api.md` סעיף 3.

---

## 2. מה השירות מוסיף, ומה לא נשלח

**מה השירות מוסיף לגוף היצירה:**
- `default_user: true` ו-`authentication_redis_pass`, עם `default_user_password` של הקלאסטר (`helm/files/clusters.yaml`). אותה סיסמה בכל ה-DBs של הקלאסטר, בכוונה (החלטת
  הבעלים): זו לא פרצה. חיבור בלי סיסמה נדחה (`NOAUTH`),
  וחיבור עם הסיסמה עובד. הסיסמה לא נכנסת לקלט של הצעד ולא ל-saga record: היא ב-`database.secret_fields` של `redis_api.yaml`, ונמחקת
  מתשובת ה-bdb לפני שהיא נשמרת.
- `tags` מ-`database.default_tags` (היום `[]`). כך השדה קיים תמיד, ועדכון שלו בהמשך יוכל לשמור snapshot.

**לא נשלחים, ולא במודל:**
- **`port`:** הקלאסטר מקצה פורט אוטומטית, גם ב-AA.
- **`tls_mode`:** אין TLS. החיבור הוא בשם משתמש וסיסמה בלבד.
- **`roles_permissions`:** ה-Saga בונה אותו מהיוזרים.
- **`email` ו-`auth_method` של יוזר:** אין מיילים ליוזרים, וברירת המחדל של הקלאסטר היא `regular`.

---

## 3. AA (מתוכנן): שדות שחייבים להיות זהים בין האתרים

לפי התיעוד של `crdb/database_config`:

| רמה | שדות | מה המודל עושה |
|---|---|---|
| חייבים להיות זהים, אחרת הסנכרון נכשל | `version`, `sharding`, `shard_key_regex` | יחסום ערך שונה בין קלאסטרים בצירוף |
| מומלץ שיהיו זהים | `memory_size`, `eviction_policy`, `shards_count`, `shards_placement`, `proxy_policy` | יזהיר |
| מותר שיהיו שונים | `data_persistence`, `aof_policy`, `snapshot_policy`, `replication` | לא בשימוש. אצלנו הם זהים |

**לא יהיה הבדל בין אתרים, חוץ מהיוזרים.** כל הערכים יישלחו ב-`default_db_config`, ו-`instances[].db_config` לא.
Redis מאפשר הבדלים, אבל השירות לא ישתמש בזה.

---

## 4. נשארו מחוץ למודל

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

---

## 5. יוזר, ACL ו-role

| משאב | שדה | מקור | הערה |
|---|---|---|---|
| ACL | `name` | נגזר: `{db}-{user}-acl` | |
| ACL | `acl` | ה-UI (`users[].acl_rule`), מחרוזת ACL גולמית (למשל `+@all ~*`), לא ריקה | |
| role | `name` | נגזר: `{db}-{user}-role` | |
| role | `management` | קונפיג, ברירת מחדל `db_viewer` | |
| role | `resources` | נגזר: `[{type: db, uids: [ה-DB]}]` | מגביל את ה-role ל-DB של היוזר בלבד |
| user | `name` | ה-UI, חובה | המפתח של היוזר. בלי `-`, וכל שם פעם אחת בבקשה. הקלאסטר אוכף ייחודיות, תלוית רישיות |
| user | `password` | ה-UI, חובה, לפחות `redis_rules.password_min_length` תווים (8 כברירת מחדל) | |
| user | `role_uids` | ה-Saga | |

- **`email_alerts` של יוזר חדש דלוק כברירת מחדל**. מה לעשות איתו פתוח: `planned.md`.
