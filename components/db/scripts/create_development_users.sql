\set ON_ERROR_STOP on

SET ROLE pinta_owner;

SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qgis_editor') AS create_editor \gset
\if :create_editor
  CREATE ROLE "qgis_editor" LOGIN PASSWORD 'qgis';
\endif

SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qgis_viewer') AS create_viewer \gset
\if :create_viewer
  CREATE ROLE "qgis_viewer" LOGIN PASSWORD 'qgis';
\endif

SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'processing_worker') AS create_pw \gset
\if :create_pw
  CREATE ROLE "processing_worker" LOGIN PASSWORD 'processing_worker';
\endif

SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'backend_user') AS create_backend \gset
\if :create_backend
  CREATE ROLE "backend_user" LOGIN PASSWORD 'backend_user';
\endif

GRANT "pinta_writer" TO "qgis_editor";
GRANT "pinta_reader" TO "qgis_viewer";
GRANT "pinta_processing_worker" TO "processing_worker";

RESET ROLE;

-- Runs as the admin user: it holds ADMIN OPTION on pinta_backend and
-- pinta_airflow. CREATEDB is a
-- role attribute that is not inherited, so the login user needs it itself to
-- clone job databases from the template.
SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'airflow_user') AS create_airflow \gset
\if :create_airflow
  CREATE ROLE "airflow_user" LOGIN CREATEDB PASSWORD 'airflow_user';
\endif

GRANT "pinta_backend" TO "backend_user";
GRANT "pinta_airflow" TO "airflow_user";
