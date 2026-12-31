#requires -Version 5.1
# Atlas of Reading / Windows MySQL 9.2. No login or database access without -Run.
[CmdletBinding()]
param(
    [switch]$Run,
    [ValidatePattern('^[a-zA-Z0-9_]{1,32}$')]
    [string]$AdminUser = 'root'
)
$ErrorActionPreference = 'Stop'
$client = Join-Path $env:ProgramFiles 'MySQL\MySQL Server 9.2\bin\mysql.exe'
$service = Get-CimInstance Win32_Service -Filter "Name='MySQL92'"
$listeners = @(Get-NetTCPConnection -LocalPort 3306 -State Listen)
$servers = @(Get-CimInstance Win32_Process -Filter "Name='mysqld.exe'" |
    Where-Object { !$_.ExecutablePath -or $_.ExecutablePath -eq (Join-Path (Split-Path $client) 'mysqld.exe') })
$allowed = @($servers | Where-Object {
    $_.ProcessId -eq $service.ProcessId -or $_.ParentProcessId -eq $service.ProcessId
} | Select-Object -ExpandProperty ProcessId)
$serverPath = Join-Path (Split-Path $client) 'mysqld.exe'
if ($service.PathName -notmatch ('^"?' + [regex]::Escape($serverPath) + '"?(\s|$)') -or
    $service.State -ne 'Running' -or !$service.ProcessId -or
    $service.ProcessId -notin $allowed -or !$listeners.Count -or
    ($listeners | Where-Object { $_.OwningProcess -notin $allowed }) -or
    $env:COMPUTERNAME -notmatch '^[A-Za-z0-9_-]+$') {
    throw 'Stop: Windows MySQL92 service or listener mismatch.'
}
if (!(Test-Path -LiteralPath $client -PathType Leaf) -or $env:MYSQL_PWD) {
    throw 'Stop: check MySQL CLI installation and inherited password settings.'
}
$options = @(
    '--no-defaults', '--no-login-paths', '--protocol=TCP', '--host=127.0.0.1',
    '--port=3306', '--database=atlas_of_reading', '--ssl-mode=REQUIRED',
    '--batch', '--skip-reconnect', '--skip-auto-rehash', '--local-infile=0',
    '--connect-timeout=5', '--default-character-set=utf8mb4', "--user=$AdminUser"
)
$version = & $client @options --version
if ($LASTEXITCODE -ne 0 -or $version -notmatch 'Ver 9\.2\.') { throw 'Unexpected client version.' }

$sql = @'
START TRANSACTION READ ONLY;
SELECT COUNT(*) INTO @verified
FROM mysql.user
WHERE DATABASE()='atlas_of_reading' AND @@port=3306
  AND LOWER(@@hostname)=LOWER('__HOST__') AND VERSION() LIKE '9.2.%'
  AND CONCAT(User,'@',Host)=CURRENT_USER() AND User='__ADMIN__'
  AND Select_priv='Y' AND Show_view_priv='Y' AND Process_priv='Y'
  AND Trigger_priv='Y' AND Event_priv='Y' AND Execute_priv='Y';
SELECT IF(@verified=1,'VERIFIED','INCOMPLETE') AS scope,
       IF(@verified=1 AND @@global.mandatory_roles <> '',1,0) AS mandatory_roles_present;

SELECT User AS atlas_user,
       CASE WHEN Host IN ('localhost','127.0.0.1','::1') THEN Host
            WHEN Host='%' THEN 'wildcard' ELSE 'other' END AS host_scope,
       account_locked, Grant_priv AS global_grant_option
FROM mysql.user WHERE @verified=1 AND User IN ('atlas_app','atlas_admin','atlas_ro')
ORDER BY User, host_scope;

SELECT u.User AS atlas_user,
       CASE WHEN u.Host IN ('localhost','127.0.0.1','::1') THEN u.Host
            WHEN u.Host='%' THEN 'wildcard' ELSE 'other' END AS host_scope,
       (SELECT COUNT(*) FROM mysql.db d WHERE d.User=u.User AND d.Host=u.Host
         AND DATABASE() LIKE d.Db) AS matching_db_patterns,
       (SELECT COUNT(*) FROM mysql.db d WHERE d.User=u.User AND d.Host=u.Host
         AND REPLACE(d.Db,CONCAT(CHAR(92),'_'),'_') <> DATABASE()) AS other_db_patterns,
       (SELECT COUNT(*) FROM mysql.global_grants g WHERE g.User=u.User AND g.Host=u.Host) AS dynamic_grants,
       (SELECT COUNT(*) FROM mysql.role_edges r WHERE r.TO_USER=u.User AND r.TO_HOST=u.Host) AS roles_received,
       (SELECT COUNT(*) FROM mysql.role_edges r WHERE r.FROM_USER=u.User AND r.FROM_HOST=u.Host) AS granted_as_role,
       (SELECT COUNT(*) FROM mysql.default_roles r WHERE r.User=u.User AND r.Host=u.Host) AS default_roles,
       (SELECT COUNT(*) FROM mysql.proxies_priv p WHERE (p.User=u.User AND p.Host=u.Host)
         OR (p.Proxied_user=u.User AND p.Proxied_host=u.Host)) AS proxy_links
FROM mysql.user u WHERE @verified=1 AND u.User IN ('atlas_app','atlas_admin','atlas_ro')
ORDER BY u.User, host_scope;

SELECT u.User AS atlas_user,
       CASE WHEN u.Host IN ('localhost','127.0.0.1','::1') THEN u.Host
            WHEN u.Host='%' THEN 'wildcard' ELSE 'other' END AS host_scope,
       p.grant_scope,p.PRIVILEGE_TYPE,p.IS_GRANTABLE,COUNT(*) AS grant_count
FROM mysql.user u JOIN (
 SELECT GRANTEE,'global' AS grant_scope,PRIVILEGE_TYPE,IS_GRANTABLE FROM information_schema.USER_PRIVILEGES
 UNION ALL SELECT GRANTEE,IF(REPLACE(TABLE_SCHEMA,CONCAT(CHAR(92),'_'),'_')=DATABASE(),'atlas_db','other_db'),
 PRIVILEGE_TYPE,IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES
 UNION ALL SELECT GRANTEE,IF(TABLE_SCHEMA=DATABASE(),'atlas_table','other_table'),
 PRIVILEGE_TYPE,IS_GRANTABLE FROM information_schema.TABLE_PRIVILEGES
 UNION ALL SELECT GRANTEE,IF(TABLE_SCHEMA=DATABASE(),'atlas_column','other_column'),
 PRIVILEGE_TYPE,IS_GRANTABLE FROM information_schema.COLUMN_PRIVILEGES
) p ON p.GRANTEE=CONCAT(QUOTE(u.User),'@',QUOTE(u.Host))
WHERE @verified=1 AND u.User IN ('atlas_app','atlas_admin','atlas_ro')
GROUP BY u.User,host_scope,p.grant_scope,p.PRIVILEGE_TYPE,p.IS_GRANTABLE
ORDER BY 1,2,3,4;

SELECT User AS atlas_user, IF(Db=DATABASE(),'atlas','other') AS routine_scope,
       COUNT(*) AS routine_grants
FROM mysql.procs_priv WHERE @verified=1 AND User IN ('atlas_app','atlas_admin','atlas_ro')
GROUP BY User,routine_scope;

SELECT @@global.performance_schema AS performance_schema_enabled, @@global.partial_revokes AS partial_revokes,
 (SELECT COUNT(*) FROM mysql.db WHERE User IN ('atlas_app','atlas_admin','atlas_ro')
   AND Db=DATABASE()) AS unescaped_atlas_db_rows,
 (SELECT COUNT(*) FROM information_schema.SCHEMATA
   WHERE SCHEMA_NAME<>DATABASE() AND SCHEMA_NAME LIKE DATABASE()) AS other_schema_name_matches,
 (SELECT COUNT(*) FROM mysql.db WHERE User NOT IN ('atlas_app','atlas_admin','atlas_ro')
   AND (DATABASE() LIKE Db OR Db=DATABASE())) AS other_matching_db_grants,
 (SELECT COUNT(*) FROM mysql.tables_priv WHERE Db=DATABASE()
   AND User NOT IN ('atlas_app','atlas_admin','atlas_ro')) AS other_table_grants,
 (SELECT COUNT(*) FROM mysql.columns_priv WHERE Db=DATABASE()
   AND User NOT IN ('atlas_app','atlas_admin','atlas_ro')) AS other_column_grants,
 (SELECT COUNT(*) FROM mysql.procs_priv WHERE Db=DATABASE()
   AND User NOT IN ('atlas_app','atlas_admin','atlas_ro')) AS other_routine_grants
WHERE @verified=1;

SELECT
 (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE') AS base_tables,
 (SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE()
   AND UNIQUE_CONSTRAINT_SCHEMA<>DATABASE()) AS fk_out,
 (SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA<>DATABASE()
   AND UNIQUE_CONSTRAINT_SCHEMA=DATABASE()) AS fk_in,
 (SELECT COUNT(*) FROM information_schema.VIEW_TABLE_USAGE WHERE VIEW_SCHEMA=DATABASE()
   AND TABLE_SCHEMA<>DATABASE()) AS view_out,
 (SELECT COUNT(*) FROM information_schema.VIEW_TABLE_USAGE WHERE VIEW_SCHEMA<>DATABASE()
   AND TABLE_SCHEMA=DATABASE()) AS view_in,
 (SELECT COUNT(*) FROM information_schema.VIEW_ROUTINE_USAGE WHERE TABLE_SCHEMA<>DATABASE()
   AND SPECIFIC_SCHEMA=DATABASE()) AS view_routine_in,
 (SELECT COUNT(*) FROM information_schema.VIEW_ROUTINE_USAGE WHERE TABLE_SCHEMA=DATABASE()
   AND SPECIFIC_SCHEMA<>DATABASE()) AS view_routine_out,
 (SELECT COUNT(*) FROM performance_schema.threads WHERE TYPE='FOREGROUND' AND PROCESSLIST_ID<>CONNECTION_ID()
   AND (PROCESSLIST_DB=DATABASE() OR PROCESSLIST_USER IN ('atlas_app','atlas_admin','atlas_ro'))) AS related_sessions
WHERE @verified=1;

WITH objects AS (
 SELECT 'view' AS kind,TABLE_SCHEMA AS db_name,DEFINER,VIEW_DEFINITION AS body FROM information_schema.VIEWS
 UNION ALL SELECT 'routine',ROUTINE_SCHEMA,DEFINER,ROUTINE_DEFINITION FROM information_schema.ROUTINES
 UNION ALL SELECT 'event',EVENT_SCHEMA,DEFINER,EVENT_DEFINITION FROM information_schema.EVENTS
 UNION ALL SELECT 'trigger',TRIGGER_SCHEMA,DEFINER,ACTION_STATEMENT FROM information_schema.TRIGGERS
)
SELECT kind, SUM(db_name=DATABASE()) AS in_atlas,
 SUM(db_name<>DATABASE() AND SUBSTRING_INDEX(DEFINER,'@',1) IN ('atlas_app','atlas_admin','atlas_ro')) AS external_atlas_definers,
 SUM(db_name<>DATABASE() AND LOCATE(DATABASE(),LOWER(body))>0) AS external_text_hits,
 SUM(body IS NULL) AS unreadable_definitions
FROM objects WHERE @verified=1 AND db_name NOT IN ('mysql','sys','performance_schema','information_schema')
GROUP BY kind ORDER BY kind;
ROLLBACK;
SELECT IF(@verified=1,'VERIFIED','INCOMPLETE') AS final_status;
'@
$sql = $sql.Replace('__HOST__', $env:COMPUTERNAME).Replace('__ADMIN__', $AdminUser)
if (!$Run) {
    Write-Host 'Preflight OK. No database connection. Use -Run to start the read-only inventory.'
    return
}
if ([Console]::IsInputRedirected) { throw 'Use an interactive Windows PowerShell 5.1 or PowerShell 7 terminal.' }
Write-Host 'MySQL92 / atlas_of_reading / local read-only inventory. Enter password at the MySQL prompt.'
& $client @options --password "--execute=$sql"
if ($LASTEXITCODE -ne 0) { throw 'Incomplete inventory. Do not use partial results for cleanup.' }
Write-Host 'Query finished. Only VERIFIED results are usable. No file was saved.'
