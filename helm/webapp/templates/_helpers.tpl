{{/* Közös labelek minden erőforrásra */}}
{{- define "webapp.labels" -}}
app.kubernetes.io/part-of: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{/* A Python image teljes neve (backend és load generator is ezt használja) */}}
{{- define "webapp.pythonImage" -}}
{{ .Values.python.image.repository }}:{{ .Values.python.image.tag }}
{{- end -}}

{{/* A backend Service belső URL-je */}}
{{- define "webapp.backendUrl" -}}
{{- if .Values.loadGenerator.config.backendUrl -}}
{{ .Values.loadGenerator.config.backendUrl }}
{{- else -}}
http://python-backend:{{ .Values.python.service.port }}
{{- end -}}
{{- end -}}
