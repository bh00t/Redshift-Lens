-- =============================================================================
-- vw_ddl_script.sql
-- Extract VIEW DDL — chunked to handle any size, no truncation
-- Based on: awslabs/amazon-redshift-utils v_generate_view_ddl.sql
-- Improvement: pg_get_viewdef() output chunked into 20 x 10k SUBSTRING columns
--              (200k capacity) — same pattern as sp_ddl_script.txt for prosrc.
--              Handles views of any size without QEV2 export truncation.
-- =============================================================================

SELECT
     n.nspname                                                       AS schemaname
    ,c.relname                                                       AS viewname

    -- DROP + CREATE header (always short, safe in one column)
    ,'--DROP '
    || CASE STRPOS(LOWER(pg_get_viewdef(c.oid, TRUE)), 'materialized')
           WHEN 8 THEN 'MATERIALIZED '::text
           ELSE ''::text
       END
    || 'VIEW ' + QUOTE_IDENT(n.nspname) + '.' + QUOTE_IDENT(c.relname) + ';\n'
    + CASE STRPOS(LOWER(pg_get_viewdef(c.oid, TRUE)), 'create')
           WHEN 1 THEN ''
           ELSE 'CREATE OR REPLACE VIEW ' + QUOTE_IDENT(n.nspname) + '.' + QUOTE_IDENT(c.relname) + ' AS\n'
      END                                                            AS ddl_header

    -- Body chunked from pg_get_viewdef — 20 x 10k = 200k capacity
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 1      FOR 10000)   AS def1
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 10001  FOR 10000)   AS def2
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 20001  FOR 10000)   AS def3
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 30001  FOR 10000)   AS def4
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 40001  FOR 10000)   AS def5
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 50001  FOR 10000)   AS def6
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 60001  FOR 10000)   AS def7
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 70001  FOR 10000)   AS def8
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 80001  FOR 10000)   AS def9
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 90001  FOR 10000)   AS def10
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 100001 FOR 10000)   AS def11
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 110001 FOR 10000)   AS def12
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 120001 FOR 10000)   AS def13
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 130001 FOR 10000)   AS def14
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 140001 FOR 10000)   AS def15
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 150001 FOR 10000)   AS def16
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 160001 FOR 10000)   AS def17
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 170001 FOR 10000)   AS def18
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 180001 FOR 10000)   AS def19
    ,SUBSTRING(pg_get_viewdef(c.oid, TRUE) FROM 190001 FOR 10000)   AS def20

    ,length(pg_get_viewdef(c.oid, TRUE))                             AS body_length
    ,CASE WHEN length(pg_get_viewdef(c.oid, TRUE)) > 200000
          THEN 'WARNING: exceeds 20-chunk limit, body truncated'
          ELSE 'OK'
     END                                                             AS truncation_flag

FROM pg_catalog.pg_class     AS c
INNER JOIN pg_catalog.pg_namespace AS n ON c.relnamespace = n.oid
WHERE relkind = 'v'
  AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_internal', 'pg_toast')
  AND n.nspname NOT LIKE 'pg_temp%';