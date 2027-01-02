{{- define "siraloom.fullname" -}}{{ .Release.Name }}-siraloom{{- end -}}
{{- define "siraloom.labels" -}}
app.kubernetes.io/name: siraloom
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end -}}
{{- define "siraloom.secretName" -}}{{ default (printf "%s-secrets" (include "siraloom.fullname" .)) .Values.existingSecret }}{{- end -}}
{{- /* The address of a hospital's own database holds its password: always from a Secret. */ -}}
{{- define "siraloom.databaseSecret" -}}
{{- if .Values.database.externalUrl }}{{ include "siraloom.fullname" . }}-database
{{- else }}{{ required "database.bundled=false needs database.externalUrl, or an existingSecret with the key DATABASE_URL" .Values.existingSecret }}{{ end }}
{{- end -}}
{{- /* A volume size such as 500Gi, 1.5Ti or 2T as a number of GB; 0 when it is written in another way. */ -}}
{{- define "siraloom.sizeInGb" -}}
{{- $n := regexFind "^[0-9.]+" . | default "0" | float64 -}}
{{- if hasSuffix "Ti" . }}{{ mulf $n 1024 }}{{ else if hasSuffix "T" . }}{{ mulf $n 1000 }}{{ else if or (hasSuffix "Gi" .) (hasSuffix "G" .) }}{{ $n }}{{ else }}0{{ end }}
{{- end -}}
{{- define "siraloom.dataClaim" -}}{{ default (printf "%s-data" (include "siraloom.fullname" .)) .Values.storage.data.existingClaim }}{{- end -}}
{{- define "siraloom.refClaim" -}}{{ default (printf "%s-references" (include "siraloom.fullname" .)) .Values.storage.references.existingClaim }}{{- end -}}
{{- define "siraloom.image" -}}{{ .root.Values.image.registry }}/{{ .name }}:{{ .root.Values.image.tag }}{{- end -}}
{{- define "siraloom.backendEnv" -}}
- name: POSTGRES_PASSWORD
  valueFrom: { secretKeyRef: { name: {{ include "siraloom.secretName" . }}, key: POSTGRES_PASSWORD } }
- name: REDIS_PASSWORD
  valueFrom: { secretKeyRef: { name: {{ include "siraloom.secretName" . }}, key: REDIS_PASSWORD } }
- name: LOCAL_AUTH_SECRET
  valueFrom: { secretKeyRef: { name: {{ include "siraloom.secretName" . }}, key: LOCAL_AUTH_SECRET } }
{{- if .Values.database.bundled }}
- name: DATABASE_URL
  value: "postgresql+psycopg://siraloom:$(POSTGRES_PASSWORD)@{{ include "siraloom.fullname" . }}-postgres:5432/siraloom"
{{- else }}
- name: DATABASE_URL
  valueFrom: { secretKeyRef: { name: {{ include "siraloom.databaseSecret" . }}, key: DATABASE_URL } }
{{- end }}
- name: REDIS_URL
  value: "redis://:$(REDIS_PASSWORD)@{{ include "siraloom.fullname" . }}-redis:6379/0"
{{- if and .Values.email.host .Values.email.existingSecret }}
- name: SMTP_USERNAME
  valueFrom: { secretKeyRef: { name: {{ .Values.email.existingSecret }}, key: SMTP_USERNAME } }
- name: SMTP_PASSWORD
  valueFrom: { secretKeyRef: { name: {{ .Values.email.existingSecret }}, key: SMTP_PASSWORD } }
{{- end }}
{{- if .Values.monitoring.existingSecret }}
- name: METRICS_TOKEN
  valueFrom: { secretKeyRef: { name: {{ .Values.monitoring.existingSecret }}, key: METRICS_TOKEN } }
{{- end }}
{{- if .Values.lims.enabled }}
- name: LIMS_MLLP_KEY
  valueFrom: { secretKeyRef: { name: {{ required "lims.keySecret is required when lims.enabled=true" .Values.lims.keySecret }}, key: LIMS_MLLP_KEY } }
{{- end }}
{{- end -}}
{{- define "siraloom.dataMounts" -}}
- { name: data, mountPath: /data/siraloom/artifacts, subPath: artifacts }
- { name: data, mountPath: /data/siraloom/resource-cache, subPath: resource-cache }
- { name: data, mountPath: /data/siraloom/scratch, subPath: scratch }
- { name: references, mountPath: /data/references, readOnly: true }
{{- if .Values.storage.labStorage.existingClaim }}
- { name: lab-storage, mountPath: /data/lab-storage, readOnly: true }
{{- end }}
{{- if .Values.licensing.existingLicenseSecret }}
- { name: license, mountPath: /etc/siraloom/license, readOnly: true }
{{- end }}
{{- end -}}
{{- define "siraloom.dataVolumes" -}}
- name: data
  persistentVolumeClaim: { claimName: {{ include "siraloom.dataClaim" . }} }
- name: references
  persistentVolumeClaim: { claimName: {{ include "siraloom.refClaim" . }}, readOnly: true }
{{- with .Values.storage.labStorage.existingClaim }}
- name: lab-storage
  persistentVolumeClaim: { claimName: {{ . }}, readOnly: true }
{{- end }}
{{- if .Values.licensing.existingLicenseSecret }}
- name: license
  secret: { secretName: {{ .Values.licensing.existingLicenseSecret }} }
{{- end }}
{{- end -}}
{{- define "siraloom.securityContext" -}}
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  fsGroup: 10001
  # Changing the owner of every file of a large volume at each start would take hours.
  fsGroupChangePolicy: OnRootMismatch
  seccompProfile: { type: RuntimeDefault }
{{- end -}}
{{- /* Every pod that uses the database first brings it to this release. A lock in the database lets one pod do it
       while the others wait (migrations/env.py). */ -}}
{{- define "siraloom.migrate" -}}
- name: migrate
  image: {{ include "siraloom.image" (dict "root" . "name" "siraloom-api") }}
  imagePullPolicy: {{ .Values.image.pullPolicy }}
  command: [alembic, upgrade, head]
  env: {{- include "siraloom.backendEnv" . | nindent 4 }}
  envFrom: [{ configMapRef: { name: {{ include "siraloom.fullname" . }}-config } }]
{{- end -}}

{{- /* The folders are made by SIRALOOM's own user. Kubernetes would make them for a subPath as root, and then nothing can
       be written on storage that ignores fsGroup (NFS, hostPath). */ -}}
{{- define "siraloom.folders" -}}
- name: folders
  image: {{ include "siraloom.image" (dict "root" . "name" "siraloom-api") }}
  imagePullPolicy: {{ .Values.image.pullPolicy }}
  command:
    - sh
    - -c
    - |
      cd /volume || exit 1
      for folder in artifacts resource-cache scratch; do
        mkdir -p "$folder" 2>/dev/null
        [ -w "$folder" ] || { echo "The data volume ({{ include "siraloom.dataClaim" . }}) must be writable for user 10001: chown -R 10001:10001 its root folder (folder: $folder)"; exit 1; }
      done
  volumeMounts: [{ name: data, mountPath: /volume }]
{{- end -}}
