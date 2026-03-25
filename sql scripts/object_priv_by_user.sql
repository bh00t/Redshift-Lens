-- =============================================================================
-- 04_grants.sql
-- Source: awslabs/amazon-redshift-utils v_generate_user_grant_revoke_ddl.sql
-- Copied verbatim — only the CREATE OR REPLACE VIEW wrapper removed so it
-- runs as a plain SELECT in QEV2
-- Filtered to ddltype = 'grant' only (you want grants, not revokes)
-- Output: one row per privilege grant
-- =============================================================================

WITH objprivs AS (
    SELECT
         objowner
        ,schemaname
        ,objname
        ,objtype
        ,CASE WHEN split_part(aclstring,'=',1) = ''
              THEN 'PUBLIC'::text
              ELSE translate(trim(split_part(aclstring,'=',1)::text), '"', '')::text
         END::text                                                           AS grantee
        ,translate(trim(split_part(aclstring,'/',2)::text), '"', '')::text  AS grantor
        ,trim(split_part(split_part(aclstring,'=',2),'/',1))::text          AS privilege
        ,CASE WHEN objtype = 'default acl'
                   THEN QUOTE_IDENT(objname)
              WHEN objtype IN ('procedure','function') AND regexp_instr(objname, schemaname) > 0
                   THEN QUOTE_IDENT(objname)
              WHEN objtype IN ('procedure','function','column')
                   THEN QUOTE_IDENT(schemaname) || '.' || QUOTE_IDENT(objname)
              ELSE nvl(QUOTE_IDENT(schemaname) || '.' || QUOTE_IDENT(objname), QUOTE_IDENT(objname))
         END::varchar(5000)                                                  AS fullobjname
        ,CASE WHEN split_part(aclstring,'=',1) = ''
              THEN 'PUBLIC'
              ELSE trim(split_part(aclstring,'=',1))
         END::text                                                           AS splitgrantee
        ,grantseq
        ,colname
    FROM (
        -- TABLE AND VIEW privileges
        SELECT pg_get_userbyid(b.relowner)::text AS objowner,
               trim(c.nspname)::text AS schemaname,
               b.relname::varchar(5000) AS objname,
               CASE WHEN relkind = 'r' THEN 'table' ELSE 'view' END::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.relacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(relacl,1)) AS n FROM pg_catalog.pg_class) NS
        INNER JOIN pg_catalog.pg_class     b ON b.oid = ns.oid AND NS.n <= array_upper(b.relacl,1)
        INNER JOIN pg_catalog.pg_namespace c ON b.relnamespace = c.oid
        WHERE relkind IN ('r','v')

        UNION ALL
        -- TABLE AND VIEW column privileges
        SELECT pg_get_userbyid(c.relowner)::text AS objowner,
               trim(d.nspname)::text AS schemaname,
               c.relname::varchar(5000) AS objname,
               'column'::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.attacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               b.attname::text AS colname
        FROM (SELECT attrelid, generate_series(1, array_upper(attacl,1)) AS n FROM pg_catalog.pg_attribute_info) NS
        INNER JOIN pg_catalog.pg_attribute_info b ON b.attrelid = ns.attrelid AND NS.n <= array_upper(b.attacl,1)
        INNER JOIN pg_catalog.pg_class          c ON b.attrelid = c.oid
        INNER JOIN pg_catalog.pg_namespace      d ON c.relnamespace = d.oid
        WHERE relkind IN ('r','v')

        UNION ALL
        -- SCHEMA privileges
        SELECT pg_get_userbyid(b.nspowner)::text AS objowner,
               null::text AS schemaname,
               b.nspname::varchar(5000) AS objname,
               'schema'::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.nspacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(nspacl,1)) AS n FROM pg_catalog.pg_namespace) NS
        INNER JOIN pg_catalog.pg_namespace b ON b.oid = ns.oid AND NS.n <= array_upper(b.nspacl,1)

        UNION ALL
        -- DATABASE privileges
        SELECT pg_get_userbyid(b.datdba)::text AS objowner,
               null::text AS schemaname,
               b.datname::varchar(5000) AS objname,
               'database'::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.datacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(datacl,1)) AS n FROM pg_catalog.pg_database) NS
        INNER JOIN pg_catalog.pg_database b ON b.oid = ns.oid AND NS.n <= array_upper(b.datacl,1)

        UNION ALL
        -- FUNCTION / PROCEDURE privileges
        SELECT pg_get_userbyid(b.proowner)::text AS objowner,
               trim(c.nspname)::text AS schemaname,
               textin(regprocedureout(b.oid::regprocedure))::varchar(5000) AS objname,
               decode(prorettype, 0, 'procedure', 'function')::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.proacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(proacl,1)) AS n FROM pg_catalog.pg_proc) NS
        INNER JOIN pg_catalog.pg_proc      b ON b.oid = ns.oid AND NS.n <= array_upper(b.proacl,1)
        INNER JOIN pg_catalog.pg_namespace c ON b.pronamespace = c.oid

        UNION ALL
        -- LANGUAGE privileges
        SELECT null::text AS objowner,
               null::text AS schemaname,
               lanname::varchar(5000) AS objname,
               'language'::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.lanacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(lanacl,1)) AS n FROM pg_catalog.pg_language) NS
        INNER JOIN pg_catalog.pg_language b ON b.oid = ns.oid AND NS.n <= array_upper(b.lanacl,1)

        UNION ALL
        -- DEFAULT ACL privileges
        SELECT pg_get_userbyid(b.defacluser)::text AS objowner,
               trim(c.nspname)::text AS schemaname,
               decode(b.defaclobjtype, 'r','tables', 'f','functions', 'p','procedures')::varchar(5000) AS objname,
               'default acl'::text AS objtype,
               TRIM(SPLIT_PART(array_to_string(b.defaclacl,','), ',', NS.n))::varchar(500) AS aclstring,
               NS.n AS grantseq,
               null::text AS colname
        FROM (SELECT oid, generate_series(1, array_upper(defaclacl,1)) AS n FROM pg_catalog.pg_default_acl) NS
        INNER JOIN pg_catalog.pg_default_acl b ON b.oid = ns.oid AND NS.n <= array_upper(b.defaclacl,1)
        LEFT  JOIN pg_catalog.pg_namespace   c ON b.defaclnamespace = c.oid
    )
    WHERE (
        ((split_part(aclstring,'=',1) = split_part(aclstring,'/',2) AND privilege IN ('arwdRxtD','a*r*w*d*R*x*t*D*'))
          OR split_part(aclstring,'=',1) <> split_part(aclstring,'/',2))
        AND split_part(aclstring,'=',1) <> 'rdsdb'
        AND NOT (split_part(aclstring,'=',1) = '' AND split_part(aclstring,'/',2) = 'rdsdb')
    )
)

SELECT
     objowner::text                  AS objowner
    ,schemaname::text                AS schemaname
    ,objname::varchar(5000)          AS objname
    ,objtype::text                   AS objtype
    ,grantor::text                   AS grantor
    ,grantee::text                   AS grantee
    ,grantseq
    ,decode(objtype,
            'database',0,'schema',1,'language',1,
            'table',2,'view',2,'column',2,'function',2,'procedure',2,
            'default acl',3)         AS objseq
    ,colname
    -- Full executable GRANT DDL
    ,(CASE WHEN (grantor <> current_user AND grantor <> 'rdsdb' AND objtype <> 'default acl')
           THEN 'SET SESSION AUTHORIZATION ' || QUOTE_IDENT(grantor) || ';' ELSE '' END
    || CASE
         WHEN privilege = 'arwdRxtD' OR privilege = 'a*r*w*d*R*x*t*D*'
         THEN (CASE WHEN objtype = 'default acl'
                    THEN 'ALTER DEFAULT PRIVILEGES for user ' || QUOTE_IDENT(grantor) || nvl(' in schema ' || QUOTE_IDENT(schemaname) || ' ', ' ')
                    ELSE '' END)
              || 'GRANT ALL on ' || fullobjname || ' to ' || splitgrantee
              || CASE WHEN privilege = 'a*r*w*d*R*x*t*D*' THEN ' WITH GRANT OPTION;' ELSE ';' END
         WHEN privilege = 'UC' OR privilege = 'U*C*'
         THEN (CASE WHEN objtype = 'default acl'
                    THEN 'ALTER DEFAULT PRIVILEGES for user ' || QUOTE_IDENT(grantor) || nvl(' in schema ' || QUOTE_IDENT(schemaname) || ' ', ' ')
                    ELSE '' END)
              || 'GRANT ALL on ' || objtype || ' ' || fullobjname || ' to ' || splitgrantee
              || CASE WHEN privilege = 'U*C*' THEN ' WITH GRANT OPTION;' ELSE ';' END
         WHEN privilege = 'CT' OR privilege = 'C*T*'
         THEN (CASE WHEN objtype = 'default acl'
                    THEN 'ALTER DEFAULT PRIVILEGES for user ' || QUOTE_IDENT(grantor) || nvl(' in schema ' || QUOTE_IDENT(schemaname) || ' ', ' ')
                    ELSE '' END)
              || 'GRANT ALL on ' || objtype || ' ' || fullobjname || ' to ' || splitgrantee
              || CASE WHEN privilege = 'C*T*' THEN ' WITH GRANT OPTION;' ELSE ';' END
         ELSE
             CASE WHEN charindex('a',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT INSERT on '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('a*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('r',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT SELECT '||CASE WHEN objtype='column' THEN '('||colname||')' ELSE '' END||' on '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('r*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('w',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT UPDATE '||CASE WHEN objtype='column' THEN '('||colname||')' ELSE '' END||' on '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('w*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('d',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT DELETE on '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('d*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('U',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT USAGE on '||objtype||' '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('U*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('C',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT CREATE on '||objtype||' '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('C*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('T',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT TEMP on '||objtype||' '||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('T*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
          || CASE WHEN charindex('X',privilege)>0 THEN (CASE WHEN objtype='default acl' THEN 'ALTER DEFAULT PRIVILEGES for user '||QUOTE_IDENT(grantor)||nvl(' in schema '||QUOTE_IDENT(schemaname)||' ',' ') ELSE '' END)||'GRANT EXECUTE on '||(CASE WHEN objtype='default acl' THEN '' ELSE objtype||' ' END)||fullobjname||' to '||splitgrantee||(CASE WHEN charindex('X*',privilege)>0 THEN ' WITH GRANT OPTION;' ELSE ';' END) ELSE '' END
       END
    || CASE WHEN (grantor <> current_user AND grantor <> 'rdsdb' AND objtype <> 'default acl')
            THEN 'RESET SESSION AUTHORIZATION;' ELSE '' END
    )::varchar(4000)                 AS ddl

FROM objprivs

ORDER BY objseq, objname, grantseq;

--GRANT EXECUTE ON PROCEDURE sp_extract_ddl() TO username;