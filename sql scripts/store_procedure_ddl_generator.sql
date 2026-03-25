-- ███████████████████████████████████████████████████████████████████████████
-- COMPLETE SP/FUNCTION DDL EXTRACTOR — Redshift QEV2 (no E'' escapes)
-- ███████████████████████████████████████████████████████████████████████████

SELECT
    TRIM(n.nspname)                                             AS schema_name,
    TRIM(pi.proname)                                            AS object_name,
    'PROCEDURE'                                                 AS object_type,
    pc.oid                                                      AS proc_oid,
    TRIM(u.usename)                                             AS owner,
    l.lanname                                                   AS language,
    pi.proargnames                                              AS arg_names,
    CASE WHEN pi.prosecdef
         THEN 'SECURITY DEFINER'
         ELSE 'SECURITY INVOKER'
    END                                                         AS security_type,

    TRIM(
        SPLIT_PART(
            CAST(pg_get_functiondef(pc.oid) AS VARCHAR),
            'AS $$',
            1
        )
    ) || chr(10) || 'AS $$'                                     AS ddl_header,

    SUBSTRING(pi.prosrc FROM 1      FOR 10000)                  AS def1,
    SUBSTRING(pi.prosrc FROM 10001  FOR 10000)                  AS def2,
    SUBSTRING(pi.prosrc FROM 20001  FOR 10000)                  AS def3,
    SUBSTRING(pi.prosrc FROM 30001  FOR 10000)                  AS def4,
    SUBSTRING(pi.prosrc FROM 40001  FOR 10000)                  AS def5,
    SUBSTRING(pi.prosrc FROM 50001  FOR 10000)                  AS def6,
    SUBSTRING(pi.prosrc FROM 60001  FOR 10000)                  AS def7,
    SUBSTRING(pi.prosrc FROM 70001  FOR 10000)                  AS def8,
    SUBSTRING(pi.prosrc FROM 80001  FOR 10000)                  AS def9,
    SUBSTRING(pi.prosrc FROM 90001  FOR 10000)                  AS def10,
    SUBSTRING(pi.prosrc FROM 100001 FOR 10000)                  AS def11,
    SUBSTRING(pi.prosrc FROM 110001 FOR 10000)                  AS def12,
    SUBSTRING(pi.prosrc FROM 120001 FOR 10000)                  AS def13,
    SUBSTRING(pi.prosrc FROM 130001 FOR 10000)                  AS def14,
    SUBSTRING(pi.prosrc FROM 140001 FOR 10000)                  AS def15,
    SUBSTRING(pi.prosrc FROM 150001 FOR 10000)                  AS def16,
    SUBSTRING(pi.prosrc FROM 160001 FOR 10000)                  AS def17,
    SUBSTRING(pi.prosrc FROM 170001 FOR 10000)                  AS def18,
    SUBSTRING(pi.prosrc FROM 180001 FOR 10000)                  AS def19,
    SUBSTRING(pi.prosrc FROM 190001 FOR 10000)                  AS def20,
    SUBSTRING(pi.prosrc FROM 200001 FOR 10000)                  AS def21,
    SUBSTRING(pi.prosrc FROM 210001 FOR 10000)                  AS def22,
    SUBSTRING(pi.prosrc FROM 220001 FOR 10000)                  AS def23,
    SUBSTRING(pi.prosrc FROM 230001 FOR 10000)                  AS def24,
    SUBSTRING(pi.prosrc FROM 240001 FOR 10000)                  AS def25,
    SUBSTRING(pi.prosrc FROM 250001 FOR 10000)                  AS def26,
    SUBSTRING(pi.prosrc FROM 260001 FOR 10000)                  AS def27,
    SUBSTRING(pi.prosrc FROM 270001 FOR 10000)                  AS def28,
    SUBSTRING(pi.prosrc FROM 280001 FOR 10000)                  AS def29,
    SUBSTRING(pi.prosrc FROM 290001 FOR 10000)                  AS def30,

    length(pi.prosrc)                                           AS body_length,
    length(pg_get_functiondef(pc.oid))                          AS full_ddl_length,
    CASE WHEN length(pi.prosrc) > 300000
         THEN 'WARNING: exceeds 300k chunk limit'
         WHEN length(pi.prosrc) > 64999
         THEN 'OK: would truncate in original SP'
         ELSE 'OK'
    END                                                         AS truncation_flag

FROM pg_proc_info pi
JOIN pg_proc      pc ON pc.proname       = pi.proname
                     AND pc.pronamespace = pi.pronamespace
JOIN pg_namespace n  ON n.oid            = pi.pronamespace
JOIN pg_user      u  ON u.usesysid       = pi.proowner
JOIN pg_language  l  ON l.oid            = pi.prolang
WHERE pi.prorettype = 0
  AND n.nspname NOT IN ('pg_catalog','information_schema','pg_internal')
  AND pi.proname NOT LIKE 'mv_%'

UNION ALL

SELECT
    TRIM(n.nspname)                                             AS schema_name,
    TRIM(pi.proname)                                            AS object_name,
    'FUNCTION'                                                  AS object_type,
    pc.oid                                                      AS proc_oid,
    TRIM(u.usename)                                             AS owner,
    l.lanname                                                   AS language,
    pi.proargnames                                              AS arg_names,
    CASE WHEN pi.prosecdef
         THEN 'SECURITY DEFINER'
         ELSE 'SECURITY INVOKER'
    END                                                         AS security_type,

    TRIM(
        SPLIT_PART(
            CAST(pg_get_functiondef(pc.oid) AS VARCHAR),
            'AS $$',
            1
        )
    ) || chr(10) || 'AS $$'                                     AS ddl_header,

    SUBSTRING(pi.prosrc FROM 1      FOR 10000)                  AS def1,
    SUBSTRING(pi.prosrc FROM 10001  FOR 10000)                  AS def2,
    SUBSTRING(pi.prosrc FROM 20001  FOR 10000)                  AS def3,
    SUBSTRING(pi.prosrc FROM 30001  FOR 10000)                  AS def4,
    SUBSTRING(pi.prosrc FROM 40001  FOR 10000)                  AS def5,
    SUBSTRING(pi.prosrc FROM 50001  FOR 10000)                  AS def6,
    SUBSTRING(pi.prosrc FROM 60001  FOR 10000)                  AS def7,
    SUBSTRING(pi.prosrc FROM 70001  FOR 10000)                  AS def8,
    SUBSTRING(pi.prosrc FROM 80001  FOR 10000)                  AS def9,
    SUBSTRING(pi.prosrc FROM 90001  FOR 10000)                  AS def10,
    SUBSTRING(pi.prosrc FROM 100001 FOR 10000)                  AS def11,
    SUBSTRING(pi.prosrc FROM 110001 FOR 10000)                  AS def12,
    SUBSTRING(pi.prosrc FROM 120001 FOR 10000)                  AS def13,
    SUBSTRING(pi.prosrc FROM 130001 FOR 10000)                  AS def14,
    SUBSTRING(pi.prosrc FROM 140001 FOR 10000)                  AS def15,
    SUBSTRING(pi.prosrc FROM 150001 FOR 10000)                  AS def16,
    SUBSTRING(pi.prosrc FROM 160001 FOR 10000)                  AS def17,
    SUBSTRING(pi.prosrc FROM 170001 FOR 10000)                  AS def18,
    SUBSTRING(pi.prosrc FROM 180001 FOR 10000)                  AS def19,
    SUBSTRING(pi.prosrc FROM 190001 FOR 10000)                  AS def20,
    SUBSTRING(pi.prosrc FROM 200001 FOR 10000)                  AS def21,
    SUBSTRING(pi.prosrc FROM 210001 FOR 10000)                  AS def22,
    SUBSTRING(pi.prosrc FROM 220001 FOR 10000)                  AS def23,
    SUBSTRING(pi.prosrc FROM 230001 FOR 10000)                  AS def24,
    SUBSTRING(pi.prosrc FROM 240001 FOR 10000)                  AS def25,
    SUBSTRING(pi.prosrc FROM 250001 FOR 10000)                  AS def26,
    SUBSTRING(pi.prosrc FROM 260001 FOR 10000)                  AS def27,
    SUBSTRING(pi.prosrc FROM 270001 FOR 10000)                  AS def28,
    SUBSTRING(pi.prosrc FROM 280001 FOR 10000)                  AS def29,
    SUBSTRING(pi.prosrc FROM 290001 FOR 10000)                  AS def30,

    length(pi.prosrc)                                           AS body_length,
    length(pg_get_functiondef(pc.oid))                          AS full_ddl_length,
    CASE WHEN length(pi.prosrc) > 300000
         THEN 'WARNING: exceeds 300k chunk limit'
         WHEN length(pi.prosrc) > 64999
         THEN 'OK: would truncate in original SP'
         ELSE 'OK'
    END                                                         AS truncation_flag

FROM pg_proc_info pi
JOIN pg_proc      pc ON pc.proname       = pi.proname
                     AND pc.pronamespace = pi.pronamespace
JOIN pg_namespace n  ON n.oid            = pi.pronamespace
JOIN pg_user      u  ON u.usesysid       = pi.proowner
JOIN pg_language  l  ON l.oid            = pi.prolang
WHERE pi.prorettype != 0
  AND pi.proisagg = FALSE
  AND n.nspname NOT IN ('pg_catalog','information_schema','pg_internal')
  AND pi.proname NOT LIKE 'mv_%'

ORDER BY schema_name, object_type, object_name;
