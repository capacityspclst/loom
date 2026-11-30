{{/* Environment shared by Langfuse web and worker: (dict "root" $ "ch" <clickhouse svc> "s3Endpoint" <url>) */}}
{{- define "loom.langfuseEnv" -}}
{{- $root := .root }}
{{- $lf := $root.Values.langfuse }}
{{- include "loom.secretEnv" (dict "root" $root "name" "LANGFUSE_DB_PASSWORD" "key" "langfuse-db-password") }}
- name: DATABASE_URL
  value: postgresql://langfuse:$(LANGFUSE_DB_PASSWORD)@{{ include "loom.postgresHost" $root }}:{{ include "loom.postgresPort" $root }}/langfuse{{ include "loom.postgresSslQuery" $root }}
{{ include "loom.secretEnv" (dict "root" $root "name" "SALT" "key" "langfuse-salt") }}
{{ include "loom.secretEnv" (dict "root" $root "name" "ENCRYPTION_KEY" "key" "langfuse-encryption-key") }}
- name: CLICKHOUSE_URL
  value: http://{{ .ch }}:8123
- name: CLICKHOUSE_MIGRATION_URL
  value: clickhouse://{{ .ch }}:9000
- name: CLICKHOUSE_USER
  value: langfuse
{{ include "loom.secretEnv" (dict "root" $root "name" "CLICKHOUSE_PASSWORD" "key" "clickhouse-password") }}
- name: CLICKHOUSE_CLUSTER_ENABLED
  value: "false"
- name: REDIS_HOST
  value: {{ include "loom.valkeyHost" $root | quote }}
- name: REDIS_PORT
  value: {{ include "loom.valkeyPort" $root | quote }}
{{ include "loom.secretEnv" (dict "root" $root "name" "REDIS_AUTH" "key" "valkey-password") }}
{{- if and (not $root.Values.valkey.enabled) $root.Values.valkey.external.tls }}
- name: REDIS_TLS_ENABLED
  value: "true"
{{- end }}
- name: LANGFUSE_S3_EVENT_UPLOAD_BUCKET
  value: {{ $lf.s3.bucket | quote }}
- name: LANGFUSE_S3_EVENT_UPLOAD_REGION
  value: {{ $lf.s3.region | quote }}
- name: LANGFUSE_S3_EVENT_UPLOAD_ENDPOINT
  value: {{ .s3Endpoint | quote }}
- name: LANGFUSE_S3_EVENT_UPLOAD_FORCE_PATH_STYLE
  value: {{ $lf.s3.external.forcePathStyle | quote }}
{{ include "loom.secretEnv" (dict "root" $root "name" "LANGFUSE_S3_EVENT_UPLOAD_ACCESS_KEY_ID" "key" "s3-access-key") }}
{{ include "loom.secretEnv" (dict "root" $root "name" "LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY" "key" "s3-secret-key") }}
- name: TELEMETRY_ENABLED
  value: "false"
- name: NEXTAUTH_URL
  value: {{ include "loom.url" (dict "root" $root "name" "traces") | quote }}
{{- end -}}
